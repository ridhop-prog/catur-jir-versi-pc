'use strict';
/* ============================================================
   offscreen.js — host engine Stockfish (Worker) + fallback jsce.
   Hidup di offscreen document (punya DOM+Worker, MV3-compliant).
   Menerima via background: {type:'analyze', fen, turn, depth,
     skill, multipv, timeoutMs, variety:{stealth,marginCp,
     blunderRate,mineCp}, reqId}
   Menjawab: {ok, best, lines:[{uci,whitePov,mate,cp,pv}], engine}
   ============================================================ */

const S = (typeof require !== 'undefined')
  ? require('./shared.js')
  : {
      parseUciInfo, toWhitePov, collectLines, pickVariedMove,
      parseTc, thinkBudget
    };

const EngineHost = {
  worker: null,
  kind: 'none',
  pending: null,

  async ensure() {
    if (this.worker) return true;
    const wasmOk = (typeof WebAssembly === 'object');
    if (typeof Worker === 'undefined') return this._fallback();
    if (wasmOk) {
      try { await this._spawn('vendor/stockfish.wasm.js', 8000); this.kind = 'stockfish'; return true; }
      catch (e) { /* coba asm */ }
    }
    try { await this._spawn('vendor/stockfish.js', 8000); this.kind = 'stockfish'; return true; }
    catch (e) { /* fallback */ }
    return this._fallback();
  },

  _fallback() {
    try {
      const g = (typeof window !== 'undefined' ? window : globalThis)['js-chess-engine'];
      if (g && g.Game) { this.kind = 'jsce'; return true; }
    } catch (e) {}
    this.kind = 'none';
    return false;
  },

  _spawn(url, timeoutMs) {
    const self = this;
    return new Promise((resolve, reject) => {
      let w;
      try { w = new Worker(url); }
      catch (e) { reject(e); return; }
      let done = false;
      const timer = setTimeout(() => {
        if (!done) { done = true; try { w.terminate(); } catch (e) {} reject(new Error('timeout')); }
      }, timeoutMs);
      w.onmessage = (e) => {
        if (/uciok/i.test(String((e && e.data) || '')) && !done) {
          done = true; clearTimeout(timer);
          self.worker = w;
          w.onmessage = (ev) => self._onMsg(String((ev && ev.data) || ''));
          try { w.postMessage('uci'); } catch (err) {}
          resolve(true);
        }
      };
      w.onerror = () => {
        if (!done) { done = true; clearTimeout(timer); try { w.terminate(); } catch (e) {} reject(new Error('worker error')); }
      };
      try { w.postMessage('uci'); }
      catch (e) { clearTimeout(timer); reject(e); }
    });
  },

  _onMsg(line) {
    const p = this.pending;
    if (!p) return;
    if (/^info\s/.test(line)) {
      const info = S.parseUciInfo(line);
      if (info) p.infos[info.mpv] = info;
      return;
    }
    if (/^bestmove\b/.test(line)) {
      const parts = line.split(/\s+/);
      const best = parts[1] && parts[1] !== '(none)' ? parts[1] : null;
      const pend = this.pending;
      this.pending = null;
      if (pend) pend.resolve({ best: best, infos: pend.infos });
    }
  },

  analyze(fen, o) {
    o = o || {};
    const depth = o.depth || 12;
    const multipv = o.multipv || 3;
    const skill = o.skill == null ? 20 : o.skill;
    const timeoutMs = o.timeoutMs || (depth * 1500 + 9000);
    const self = this;
    return new Promise((resolve) => {
      if (self.kind !== 'stockfish' || !self.worker) { resolve(null); return; }
      const infos = {};
      self.pending = { infos: infos, resolve: resolve };
      try {
        self.worker.postMessage('setoption name Skill Level value ' + skill);
        self.worker.postMessage('setoption name MultiPV value ' + multipv);
        self.worker.postMessage('position fen ' + fen);
        self.worker.postMessage('go depth ' + depth);
      } catch (e) {
        self.pending = null;
        resolve(null);
        return;
      }
      setTimeout(() => {
        if (self.pending && self.pending.resolve === resolve) {
          try { self.worker.postMessage('stop'); } catch (e) {}
          setTimeout(() => {
            if (self.pending && self.pending.resolve === resolve) {
              self.pending = null;
              const keys = Object.keys(infos);
              resolve(keys.length ? { best: null, infos: infos } : null);
            }
          }, 800);
        }
      }, timeoutMs);
    });
  }
};

/** Mirror jsce via replay (tanpa setBoard di v1). */
function jsceBestMove(verboseHist, jsceLevel) {
  try {
    const NS = (typeof window !== 'undefined' ? window : globalThis)['js-chess-engine'];
    if (!NS || !NS.Game) return null;
    const g = new NS.Game();
    for (const m of verboseHist) {
      g.move(String(m.from).toUpperCase(), String(m.to).toUpperCase());
    }
    const r = g.aiMove(jsceLevel);
    const from = Object.keys(r)[0];
    return (String(from) + String(r[from])).toLowerCase();
  } catch (e) { return null; }
}

async function handleAnalyze(msg) {
  const okEngine = await EngineHost.ensure();
  const turn = msg.turn === 'b' ? 'b' : 'w';
  if (!okEngine || EngineHost.kind === 'none') {
    return { ok: false, best: null, lines: [], engine: 'none' };
  }
  if (EngineHost.kind === 'jsce') {
    const u = jsceBestMove(msg.verboseHist || [], msg.jsceLevel == null ? 2 : msg.jsceLevel);
    return {
      ok: !!u, best: u,
      lines: u ? [{ uci: u, whitePov: 0, mate: 0, cp: 0, pv: [u] }] : [],
      engine: 'jsce'
    };
  }
  const r = await EngineHost.analyze(msg.fen, {
    depth: msg.depth || 12,
    multipv: msg.multipv || 3,
    skill: msg.skill == null ? 20 : msg.skill,
    timeoutMs: msg.timeoutMs
  });
  if (!r) return { ok: false, best: null, lines: [], engine: 'stockfish' };
  const lines = S.collectLines(r.infos, turn);
  const best = r.best || (lines.length ? lines[0].uci : null);
  // NB: variety/blunder stealth diputuskan di content script
  // (punya chess.js untuk guard mate-in-1). Di sini best mentah.
  return { ok: !!best, best: best, lines: lines, engine: 'stockfish' };
}

// Terima pesan dari background service worker.
if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.onMessage) {
  chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
    if (!msg || msg.target !== 'offscreen') return;
    if (msg.type === 'analyze') {
      handleAnalyze(msg).then(sendResponse);
      return true;
    }
    if (msg.type === 'status') {
      EngineHost.ensure().then(() => sendResponse({ engine: EngineHost.kind }));
      return true;
    }
  });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { EngineHost, handleAnalyze, jsceBestMove };
}
