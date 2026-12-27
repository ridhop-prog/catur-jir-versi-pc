'use strict';
/* ============================================================
   Catur Lokal — 100% berjalan di browser, tanpa server.
   Aturan: chess.js (vendor) · Engine: Stockfish 10 (worker,
   vendor) dengan fallback js-chess-engine (vendor, tanpa worker).
   ============================================================ */

const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
let toastTimer = null;
function toast(msg, ms) {
  const t = $('toast');
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, ms || 2200);
}

const store = {
  get(k, d) {
    try {
      const v = localStorage.getItem('gma_' + k);
      return v == null ? d : JSON.parse(v);
    } catch (e) { return d; }
  },
  set(k, v) {
    try { localStorage.setItem('gma_' + k, JSON.stringify(v)); } catch (e) {}
  }
};

/* ================= settings ================= */
const STARTPOS = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const settings = Object.assign(
  { mode: 'play', color: 'random', tc: '3|2', level: 4, variety: true, book: true, sound: true },
  store.get('settings', {})
);
function saveSettings() { store.set('settings', settings); }

/* ================= suara WebAudio (tanpa file) ================= */
const Sfx = {
  ctx: null,
  ensure() {
    if (!settings.sound) return null;
    try {
      if (!this.ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        this.ctx = new AC();
      }
      if (this.ctx.state === 'suspended') this.ctx.resume();
      return this.ctx;
    } catch (e) { return null; }
  },
  tone(f0, f1, dur, type, vol, at) {
    const ctx = this.ensure();
    if (!ctx) return;
    try {
      const t = ctx.currentTime + (at || 0);
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = type || 'triangle';
      o.frequency.setValueAtTime(f0, t);
      o.frequency.exponentialRampToValueAtTime(Math.max(40, f1), t + dur);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol || 0.12, t + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g); g.connect(ctx.destination);
      o.start(t); o.stop(t + dur + 0.02);
    } catch (e) {}
  },
  play(kind) {
    if (!settings.sound) return;
    if (kind === 'check') { this.tone(880, 880, 0.09, 'sine', 0.1, 0); this.tone(660, 660, 0.12, 'sine', 0.1, 0.09); }
    else if (kind === 'capture') { this.tone(300, 140, 0.13, 'sawtooth', 0.08, 0); }
    else if (kind === 'castle') { this.tone(400, 400, 0.07, 'triangle', 0.1, 0); this.tone(520, 520, 0.08, 'triangle', 0.1, 0.07); }
    else if (kind === 'end') { this.tone(523, 523, 0.1, 'sine', 0.1, 0); this.tone(659, 659, 0.1, 'sine', 0.1, 0.1); this.tone(784, 784, 0.16, 'sine', 0.1, 0.2); }
    else if (kind === 'start') { this.tone(523, 523, 0.09, 'sine', 0.09, 0); }
    else { this.tone(520, 380, 0.08, 'triangle', 0.1, 0); }
  }
};
function soundForLastMove() {
  const h = game.history({ verbose: true });
  if (!h.length || h.length <= soundedPly) return;
  soundedPly = h.length;
  const m = h[h.length - 1];
  if (m.san.indexOf('#') >= 0) Sfx.play('end');
  else if (m.san.indexOf('+') >= 0) Sfx.play('check');
  else if (m.flags.indexOf('c') >= 0 || m.flags.indexOf('e') >= 0) Sfx.play('capture');
  else if (m.flags.indexOf('k') >= 0 || m.flags.indexOf('q') >= 0) Sfx.play('castle');
  else Sfx.play('move');
}

/* ================= opening book ================= */
const BOOK = [
  { name: 'Italian Game', moves: ['e4','e5','Nf3','Nc6','Bc4','Bc5','c3','Nf6','d3','d6'] },
  { name: 'Ruy Lopez', moves: ['e4','e5','Nf3','Nc6','Bb5','a6','Ba4','Nf6','O-O','Be7'] },
  { name: 'Sicilian Najdorf', moves: ['e4','c5','Nf3','d6','d4','cxd4','Nxd4','Nf6','Nc3','a6'] },
  { name: 'French Defense', moves: ['e4','e6','d4','d5','Nc3','Nf6','e5','Nfd7','f4','c5'] },
  { name: 'Caro-Kann', moves: ['e4','c6','d4','d5','Nc3','dxe4','Nxe4','Bf5','Ng3','Bg6'] },
  { name: 'London System', moves: ['d4','d5','Bf4','Nf6','e3','e6','Nf3','c5','c3','Nc6'] },
  { name: 'Queen Gambit', moves: ['d4','d5','c4','e6','Nc3','Nf6','Bg5','Be7','e3','O-O'] },
  { name: 'Kings Indian', moves: ['d4','Nf6','c4','g6','Nc3','Bg7','e4','d6','Nf3','O-O'] }
];
function stripSan(s) { return String(s).replace(/[+#?!]+$/, ''); }
function bookPick(historySans) {
  const clean = historySans.map(stripSan);
  let cands = [], bestDepth = -1;
  for (const line of BOOK) {
    if (line.moves.length <= clean.length) continue;
    let ok = true;
    for (let i = 0; i < clean.length; i++) {
      if (stripSan(line.moves[i]) !== clean[i]) { ok = false; break; }
    }
    if (!ok) continue;
    if (line.moves.length > bestDepth) { bestDepth = line.moves.length; cands = [line]; }
    else if (line.moves.length === bestDepth) { cands.push(line); }
  }
  if (!cands.length) return null;
  const line = cands[Math.floor(Math.random() * cands.length)];
  return { san: line.moves[clean.length], name: line.name };
}

/* ================= levels ================= */
const LEVELS = [null,
  { name: 'Pemula', skill: 0, depth: 6, jsce: 0 },
  { name: 'Mudah', skill: 3, depth: 8, jsce: 0 },
  { name: 'Sedang', skill: 6, depth: 9, jsce: 1 },
  { name: 'Menengah', skill: 9, depth: 10, jsce: 1 },
  { name: 'Kuat', skill: 12, depth: 11, jsce: 2 },
  { name: 'Mahir', skill: 15, depth: 12, jsce: 2 },
  { name: 'Master', skill: 18, depth: 13, jsce: 3 },
  { name: 'Grandmaster', skill: 20, depth: 15, jsce: 3 }
];
function levelCfg() { return LEVELS[clamp(settings.level | 0, 1, 8)]; }

/* ================= state ================= */
let game = new Chess();
let playerColor = 'w';
let flipped = false;
let manualFlip = false;
let selected = null;
let targets = []; // verbose moves dari selected
let bestHl = null;
let thinking = false;
let gameActive = true;
let evalHist = [];
let rootFen = STARTPOS;
let viewPly = null; // null = live; angka = melihat histori
let soundedPly = 0;
let clocks = null; // {w,b,inc,stamp} ms
let clockTimer = null;
let analyzeToken = 0;

/* ================= engine manager ================= */
const Engine = {
  kind: 'none', // stockfish | jsce | none
  worker: null,
  ready: false,
  queue: Promise.resolve(),

  setStatus(txt) {
    $('engine-badge').textContent = 'Engine: ' + txt;
    $('engine-status').textContent = txt;
  },

  async init() {
    this.setStatus('memuat…');
    const wasmOk = (typeof WebAssembly === 'object');
    if (typeof Worker !== 'undefined') {
      if (wasmOk) {
        try { await this._spawn('vendor/stockfish.wasm.js', 7000); return this._done('stockfish'); }
        catch (e) { /* lanjut fallback */ }
      }
      try { await this._spawn('vendor/stockfish.js', 7000); return this._done('stockfish'); }
      catch (e) { /* lanjut fallback */ }
    }
    if (this._jsceAvailable()) {
      this.kind = 'jsce';
      this.setStatus('🔶 Mode ringan (tanpa worker)');
      return;
    }
    this.kind = 'none';
    this.setStatus('⚪ Tanpa engine — papan manual');
  },

  _done(kind) {
    this.kind = kind;
    this.setStatus(kind === 'stockfish' ? '⚡ Stockfish 10 siap' : '🔶 Mode ringan');
  },

  _jsceAvailable() {
    try {
      const g = window['js-chess-engine'];
      return !!(g && g.Game);
    } catch (e) { return false; }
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
        const line = String((e && e.data) || '');
        if (/uciok/i.test(line) && !done) {
          done = true; clearTimeout(timer);
          self.worker = w;
          self.ready = true;
          w.onmessage = (ev) => self._onMsg(String((ev && ev.data) || ''));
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

  _pending: null,

  _onMsg(line) {
    const p = this._pending;
    if (!p) return;
    if (/^info\s/.test(line)) {
      // multipv kadang absen (MultiPV=1) -> default 1
      const m = line.match(/depth\s+(\d+).*?score\s+(cp|mate)\s+(-?\d+).*?\spv\s+(.+)$/);
      if (m) {
        const mm = line.match(/multipv\s+(\d+)/);
        const mpv = mm ? parseInt(mm[1], 10) : 1;
        p.infos[mpv] = {
          depth: parseInt(m[1], 10),
          mate: m[2] === 'mate' ? parseInt(m[3], 10) : 0,
          cp: m[2] === 'cp' ? parseInt(m[3], 10) : 0,
          pv: m[4].trim().split(/\s+/)
        };
      }
      return;
    }
    if (/^bestmove\b/.test(line)) {
      const parts = line.split(/\s+/);
      const best = parts[1] && parts[1] !== '(none)' ? parts[1] : null;
      const pend = this._pending;
      this._pending = null;
      if (pend) pend.resolve({ best: best, infos: pend.infos });
    }
  },

  // Analisis satu posisi. Callback serial agar worker tidak tabrakan.
  analyze(fen, opts) {
    opts = opts || {};
    const depth = opts.depth || 12;
    const multipv = opts.multipv || 3;
    const skill = (opts.skill == null) ? 20 : opts.skill;
    const self = this;
    const run = () => new Promise((resolve) => {
      if (self.kind !== 'stockfish' || !self.worker) { resolve(null); return; }
      const infos = {};
      self._pending = { infos: infos, resolve: resolve };
      try {
        self.worker.postMessage('setoption name Skill Level value ' + skill);
        self.worker.postMessage('setoption name MultiPV value ' + multipv);
        self.worker.postMessage('position fen ' + fen);
        self.worker.postMessage('go depth ' + depth);
      } catch (e) {
        self._pending = null;
        resolve(null);
        return;
      }
      setTimeout(() => {
        if (self._pending && self._pending.resolve === resolve) {
          try { self.worker.postMessage('stop'); } catch (e) {}
          // beri 800ms terakhir untuk bestmove, lalu paksa selesai
          setTimeout(() => {
            if (self._pending && self._pending.resolve === resolve) {
              self._pending = null;
              const keys = Object.keys(infos);
              resolve(keys.length ? { best: null, infos: infos } : null);
            }
          }, 800);
        }
      }, depth * 1500 + 9000);
    });
    const chained = this.queue.then(run);
    this.queue = chained.catch(() => null);
    return chained;
  }
};

/* ---- js-chess-engine fallback (mirror via replay) ---- */
const Jsce = {
  replay(verboseHist) {
    const NS = window['js-chess-engine'];
    if (!NS || !NS.Game) return null;
    const g = new NS.Game();
    try {
      for (const m of verboseHist) {
        g.move(String(m.from).toUpperCase(), String(m.to).toUpperCase());
      }
      return g;
    } catch (e) { return null; }
  },
  bestMove(fen, verboseHist, jsceLevel) {
    const g = this.replay(verboseHist);
    if (!g) return null;
    try {
      const r = g.aiMove(jsceLevel);
      const from = Object.keys(r)[0];
      const to = r[from];
      return (String(from) + String(to)).toLowerCase();
    } catch (e) { return null; }
  }
};

/* ================= skor ================= */
// info engine (side-to-move POV) -> white POV {cp, mate}
function toWhitePov(info, turn) {
  const sign = turn === 'w' ? 1 : -1;
  if (info.mate) return { cp: 0, mate: info.mate * sign };
  return { cp: info.cp * sign, mate: 0 };
}
function materialWhitePov(g) {
  const val = { p: 100, n: 320, b: 330, r: 500, q: 900, k: 0 };
  let s = 0;
  for (const row of g.board()) {
    for (const sq of row) {
      if (!sq) continue;
      s += (sq.color === 'w' ? 1 : -1) * (val[sq.type] || 0);
    }
  }
  return s;
}

/* ================= navigasi histori ================= */
let viewCache = { ply: -2, g: null };
function positionAt(ply) {
  const t = new Chess(rootFen);
  const hist = game.history({ verbose: true }).slice(0, ply);
  for (const m of hist) {
    if (!t.move({ from: m.from, to: m.to, promotion: m.promotion })) break;
  }
  return t;
}
function viewGame() {
  if (viewPly == null) return game;
  if (viewCache.ply === viewPly && viewCache.g) return viewCache.g;
  const t = positionAt(viewPly);
  viewCache = { ply: viewPly, g: t };
  return t;
}
function liveLen() { return game.history().length; }
function goPly(n) {
  if (thinking) { toast('Tunggu komputer melangkah…'); return; }
  n = clamp(n, 0, liveLen());
  viewPly = (n >= liveLen()) ? null : n;
  viewCache = { ply: -2, g: null };
  selected = null; targets = []; bestHl = null;
  renderBoard(); renderMoveList(); renderTactics();
}
function goLive() { goPly(liveLen()); }
// Kembali ke live dan pangkas masa depan (seperti lichess).
function ensureLiveForMove() {
  if (viewPly == null) return;
  game = positionAt(viewPly);
  evalHist = evalHist.filter((e) => e.ply <= viewPly);
  soundedPly = Math.min(soundedPly, viewPly);
  viewPly = null;
  viewCache = { ply: -2, g: null };
}
function renderMoveList() {
  const el = $('move-list');
  const sans = game.history();
  if (!sans.length) {
    el.innerHTML = '<span style="color:var(--text-3);">Belum ada langkah</span>';
    return;
  }
  const cur = viewPly == null ? sans.length : viewPly;
  const base = rootFen === STARTPOS ? 0 : startMoveNo() - 1;
  let blackFirst = false;
  try { blackFirst = rootFen.split(' ')[1] === 'b'; } catch (e) {}
  let html = '';
  for (let i = 0; i < sans.length; i += 2) {
    const no = Math.ceil((i + 1) / 2) + base;
    html += '<span class="mv-no">' + no + (blackFirst && i === 0 ? '…' : '.') + '</span> ';
    html += '<span class="mv' + (cur === i + 1 ? ' cur' : '') + '" data-ply="' + (i + 1) + '">' + sans[i] + '</span> ';
    if (sans[i + 1]) {
      html += '<span class="mv' + (cur === i + 2 ? ' cur' : '') + '" data-ply="' + (i + 2) + '">' + sans[i + 1] + '</span> ';
    }
  }
  el.innerHTML = html;
  el.querySelectorAll('.mv').forEach((d) => {
    d.addEventListener('click', () => goPly(parseInt(d.getAttribute('data-ply'), 10)));
  });
  if (viewPly == null) el.scrollTop = el.scrollHeight;
}
function startMoveNo() {
  try { return parseInt(rootFen.split(' ')[5] || '1', 10) || 1; }
  catch (e) { return 1; }
}

/* ================= render papan ================= */
const PIECES = {
  wk: '♔', wq: '♕', wr: '♖', wb: '♗', wn: '♘', wp: '♙',
  bk: '♚', bq: '♛', br: '♜', bb: '♝', bn: '♞', bp: '♟'
};
const FILES = ['a','b','c','d','e','f','g','h'];
function renderBoard() {
  const el = $('chessboard');
  const vg = viewGame();
  const b = vg.board(); // rank8 dulu
  let html = '';
  const fileAt = (c) => flipped ? 7 - c : c;
  const rankAt = (r) => flipped ? r + 1 : 8 - r;
  html += '<div class="coord-label"></div>';
  for (let c = 0; c < 8; c++) html += '<div class="coord-label">' + FILES[fileAt(c)] + '</div>';
  html += '<div class="coord-label"></div>';
  for (let r = 0; r < 8; r++) {
    html += '<div class="coord-label">' + rankAt(r) + '</div>';
    for (let c = 0; c < 8; c++) {
      const br = flipped ? 7 - r : r;
      const bc = flipped ? 7 - c : c;
      const sq = b[br][bc];
      const name = FILES[bc] + (8 - br);
      let cls = ((r + c) % 2 === 0) ? 'light' : 'dark';
      if (selected === name) cls += ' sel';
      if (bestHl && (bestHl.from === name || bestHl.to === name)) cls += ' best';
      const t = targets.find((m) => m.to === name);
      if (t) cls += (t.flags.indexOf('c') >= 0 || t.flags.indexOf('e') >= 0) ? ' tgt-cap' : ' tgt';
      let glyph = '';
      if (sq) {
        glyph = PIECES[sq.color + sq.type] || '';
        const white = sq.color === 'w';
        glyph = '<span class="piece" style="color:' + (white ? '#fff' : '#111') + ';text-shadow:0 1px 3px rgba(0,0,0,.4);">' + glyph + '</span>';
      }
      html += '<div class="square ' + cls + '" data-sq="' + name + '">' + glyph + '</div>';
    }
    html += '<div class="coord-label">' + rankAt(r) + '</div>';
  }
  html += '<div class="coord-label"></div>';
  for (let c = 0; c < 8; c++) html += '<div class="coord-label">' + FILES[fileAt(c)] + '</div>';
  html += '<div class="coord-label"></div>';
  el.innerHTML = html;
  el.querySelectorAll('.square').forEach((d) => {
    d.addEventListener('click', () => onSquare(d.getAttribute('data-sq')));
  });
  $('fen-display').textContent = 'FEN: ' + vg.fen().split(' ')[0];
  if (viewPly != null) {
    $('move-count').textContent = 'Melihat ' + viewPly + '/' + liveLen();
    $('turn-indicator').textContent = '👁 Melihat langkah ' + viewPly;
  } else {
    $('move-count').textContent = 'Langkah ' + Math.ceil(liveLen() / 2 + 0.5);
    if (gameActive) {
      $('turn-indicator').textContent = game.turn() === 'w' ? '⚪ Putih melangkah' : '⚫ Hitam melangkah';
    }
  }
  $('nav-live').hidden = (viewPly == null);
}

/* ================= interaksi ================= */
function sideEnabled(sq) {
  if (settings.mode === 'analyze') return true;
  const p = game.get(sq);
  return !!(p && p.color === playerColor && game.turn() === playerColor && !thinking && gameActive);
}
function onSquare(sq) {
  if (viewPly != null) { goLive(); return; }
  if (!gameActive && settings.mode === 'play') return;
  if (selected && targets.some((m) => m.to === sq)) {
    const promos = targets.filter((m) => m.to === sq && m.promotion);
    if (promos.length) { showPromo(sq); return; }
    doPlayerMove(selected, sq, undefined);
    return;
  }
  const p = game.get(sq);
  const can = settings.mode === 'analyze'
    ? !!(p && p.color === game.turn())
    : sideEnabled(sq);
  if (can) {
    selected = sq;
    targets = game.moves({ square: sq, verbose: true });
    bestHl = null;
    renderBoard();
  } else {
    selected = null; targets = [];
    renderBoard();
  }
}
function showPromo(toSq) {
  const color = game.turn();
  const box = $('promo-box');
  box.innerHTML = '';
  const glyphs = color === 'w'
    ? { q: '♕', r: '♖', b: '♗', n: '♘' }
    : { q: '♛', r: '♜', b: '♝', n: '♞' };
  ['q', 'r', 'b', 'n'].forEach((p) => {
    const btn = document.createElement('button');
    btn.textContent = glyphs[p];
    btn.addEventListener('click', () => {
      $('promo-overlay').classList.remove('open');
      doPlayerMove(selected, toSq, p);
    });
    box.appendChild(btn);
  });
  $('promo-overlay').classList.add('open');
}
$('promo-overlay').addEventListener('click', (e) => {
  if (e.target.id === 'promo-overlay') e.target.classList.remove('open');
});

/* ================= jam ================= */
function parseTc(tc) {
  if (tc === 'inf' || tc == null) return null;
  const parts = String(tc).split('|');
  const base = parseFloat(parts[0]) || 5;
  const inc = parts.length > 1 ? (parseFloat(parts[1]) || 0) : 0;
  return { base: base, inc: inc };
}
function fmtClock(ms) {
  const s = Math.max(0, ms) / 1000;
  const m = Math.floor(s / 60);
  const sec = s - m * 60;
  if (ms < 20000) return m + ':' + sec.toFixed(1).padStart(4, '0');
  return m + ':' + String(Math.floor(sec)).padStart(2, '0');
}
function resetClocks() {
  stopClockTick();
  const tc = parseTc(settings.tc);
  if (!tc || settings.mode !== 'play') { clocks = null; renderClocks(); return; }
  clocks = { w: tc.base * 60000, b: tc.base * 60000, inc: tc.inc * 1000, stamp: Date.now() };
  renderClocks();
  clockTimer = setInterval(tickClock, 100);
}
function stopClockTick() {
  if (clockTimer) { clearInterval(clockTimer); clockTimer = null; }
}
function stampClock() { if (clocks) clocks.stamp = Date.now(); }
function tickClock() {
  if (!clocks || !gameActive) return;
  const now = Date.now();
  const dt = now - clocks.stamp;
  clocks.stamp = now;
  const side = game.turn();
  clocks[side] -= dt;
  if (clocks[side] <= 0) {
    clocks[side] = 0;
    renderClocks();
    onFlag(side);
    return;
  }
  renderClocks();
}
function renderClocks() {
  const row = $('clock-row');
  if (!clocks) { row.style.display = 'none'; return; }
  row.style.display = 'flex';
  const cw = $('clock-w'), cb = $('clock-b');
  cw.textContent = '♔ ' + fmtClock(clocks.w);
  cb.textContent = '♚ ' + fmtClock(clocks.b);
  cw.classList.toggle('active', game.turn() === 'w' && gameActive);
  cb.classList.toggle('active', game.turn() === 'b' && gameActive);
  cw.classList.toggle('low', clocks.w < 10000);
  cb.classList.toggle('low', clocks.b < 10000);
}

/* ================= langkah & alur game ================= */
function applyUci(uci) {
  const from = uci.slice(0, 2), to = uci.slice(2, 4);
  const promo = uci.length > 4 ? uci[4] : undefined;
  const m = game.move({ from: from, to: to, promotion: promo });
  return !!m;
}
function moverDidMove(prevTurn) {
  if (clocks) {
    clocks[prevTurn] += clocks.inc;
    stampClock();
  }
}
function afterMove() {
  selected = null; targets = [];
  renderBoard();
  renderMoveList();
  renderTactics();
  soundForLastMove();
  if (game.game_over() || (clocks && (clocks.w <= 0 || clocks.b <= 0))) {
    finishGame();
    return;
  }
  if (settings.mode === 'analyze') {
    scheduleAnalyze();
    return;
  }
  if (game.turn() !== playerColor) engineTurn();
  else quickEval();
}
function doPlayerMove(from, to, promotion) {
  ensureLiveForMove();
  const prev = game.turn();
  const m = game.move({ from: from, to: to, promotion: promotion });
  if (!m) return;
  moverDidMove(prev);
  bestHl = null;
  afterMove();
  quickEval();
}
function allowsMateIn1(fenAfter, victimColor) {
  try {
    const t = new Chess(fenAfter);
    if (t.turn() !== victimColor) return false;
    for (const r of t.moves({ verbose: true })) {
      t.move({ from: r.from, to: r.to, promotion: r.promotion });
      const mate = t.in_checkmate();
      t.undo();
      if (mate) return true;
    }
    return false;
  } catch (e) { return true; }
}
function randomLegalUci() {
  const ms = game.moves({ verbose: true });
  if (!ms.length) return null;
  const m = ms[Math.floor(Math.random() * ms.length)];
  return m.from + m.to + (m.promotion || '');
}
function engineTurn() {
  if (!gameActive || game.game_over()) return;
  thinking = true;
  $('turn-indicator').textContent = '🤔 Komputer berpikir…';
  const pause = 350 + Math.random() * 550;
  setTimeout(async () => {
    if (!gameActive || game.game_over()) { thinking = false; return; }
    try {
      // 1. book
      if (settings.book) {
        const b = bookPick(game.history());
        if (b) {
          const m = game.move(b.san);
          if (m) {
            moverDidMove(game.turn() === 'w' ? 'b' : 'w');
            toast('📖 ' + b.name);
            thinking = false;
            afterMove();
            quickEval();
            return;
          }
        }
      }
      // 2. engine
      const uci = await engineBestUci();
      thinking = false;
      if (!uci || !applyUci(uci)) {
        const fb = randomLegalUci();
        if (fb) applyUci(fb);
      }
      moverDidMove(game.turn() === 'w' ? 'b' : 'w');
      afterMove();
      quickEval();
    } catch (e) {
      thinking = false;
      afterMove();
    }
  }, pause);
}
async function engineBestUci() {
  const fen = game.fen();
  const cfg = levelCfg();
  if (Engine.kind === 'stockfish') {
    const r = await Engine.analyze(fen, { depth: cfg.depth, multipv: 3, skill: cfg.skill });
    const lines = collectLines(r, game.turn());
    if (!lines.length) return randomLegalUci();
    // variasi manusiawi
    if (settings.variety && lines.length > 1) {
      const best = lines[0].whitePov;
      const near = lines.filter((l) => best - l.whitePov <= 45);
      if (near.length > 1 && Math.random() > 0.7) {
        const pick = near[1 + Math.floor(Math.random() * Math.min(2, near.length - 1))];
        if (pick && !allowsMateIn1After(pick.uci)) return pick.uci;
      }
      // blunder kecil saat menang besar
      const mine = game.turn() === 'w' ? best : -best;
      if (mine > 300 && Math.random() < 0.03) {
        const pool = game.moves({ verbose: true });
        for (let i = 0; i < 12; i++) {
          const m = pool[Math.floor(Math.random() * pool.length)];
          const u = m.from + m.to + (m.promotion || '');
          const t = new Chess(fen);
          if (t.move({ from: m.from, to: m.to, promotion: m.promotion }) && !allowsMateIn1(t.fen(), t.turn())) {
            toast('🎭 Komputer sedikit lengah…');
            return u;
          }
        }
      }
    }
    const u = lines[0].uci;
    // validasi selalu
    const ok = game.moves({ verbose: true }).some((m) => (m.from + m.to + (m.promotion || '')) === u);
    return ok ? u : randomLegalUci();
  }
  if (Engine.kind === 'jsce') {
    const u = Jsce.bestMove(fen, game.history({ verbose: true }), cfg.jsce);
    if (u) {
      const ok = game.moves({ verbose: true }).some((m) => (m.from + m.to) === u.slice(0, 4));
      if (ok) return u.slice(0, 4);
    }
    return randomLegalUci();
  }
  return randomLegalUci(); // tanpa engine: acak legal
}
function allowsMateIn1After(uci) {
  try {
    const t = new Chess(game.fen());
    const m = t.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    if (!m) return true;
    return allowsMateIn1(t.fen(), t.turn());
  } catch (e) { return true; }
}
function collectLines(result, turn) {
  if (!result || !result.infos) return [];
  const arr = Object.keys(result.infos).map((k) => {
    const info = result.infos[k];
    const s = toWhitePov(info, turn);
    const whitePov = s.mate ? (s.mate > 0 ? 10000 - Math.abs(s.mate) : -(10000 - Math.abs(s.mate))) : s.cp;
    return { uci: (info.pv && info.pv[0]) || '', whitePov: whitePov, mate: s.mate, cp: s.cp, pv: info.pv || [] };
  }).filter((l) => l.uci);
  arr.sort((a, b) => b.whitePov - a.whitePov);
  return arr.slice(0, 3);
}
function pvToSans(fen, pv, max) {
  try {
    const t = new Chess(fen);
    const out = [];
    for (const u of pv.slice(0, max || 6)) {
      const m = t.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] });
      if (!m) break;
      out.push(m.san);
    }
    // format bernomor dari posisi berjalan
    let no = 1;
    try {
      const parts = fen.split(' ');
      no = parseInt(parts[5] || '1', 10);
      let wtm = parts[1] === 'w';
      let s = '';
      out.forEach((san, i) => {
        if (wtm) s += no + '. ' + san + ' ';
        else { s += (i === 0 ? no + '… ' : '') + san + ' '; if (!wtm) no++; }
        wtm = !wtm;
      });
      return s.trim();
    } catch (e) { return out.join(' '); }
  } catch (e) { return ''; }
}

/* ---- evaluasi cepat untuk bar & grafik ---- */
let quickTimer = null;
function quickEval() {
  if (Engine.kind !== 'stockfish') {
    const s = materialWhitePov(game);
    pushEval(s / 100, 0);
    renderEval({ cp: s, mate: 0 }, []);
    return;
  }
  clearTimeout(quickTimer);
  quickTimer = setTimeout(async () => {
    const tok = ++analyzeToken;
    const r = await Engine.analyze(game.fen(), { depth: 8, multipv: 1, skill: 20 });
    if (tok !== analyzeToken || !r) return;
    const lines = collectLines(r, game.turn());
    if (!lines.length) return;
    const l = lines[0];
    pushEval(l.mate ? (l.mate > 0 ? 8 : -8) : l.cp / 100, l.mate);
    renderEval({ cp: l.cp, mate: l.mate }, []);
  }, 250);
}
function scheduleAnalyze() {
  clearTimeout(quickTimer);
  quickTimer = setTimeout(async () => {
    const tok = ++analyzeToken;
    const cfg = levelCfg();
    const r = await Engine.analyze(game.fen(), { depth: 12, multipv: 3, skill: cfg.skill });
    if (tok !== analyzeToken || !r) return;
    const lines = collectLines(r, game.turn());
    if (!lines.length) return;
    const l = lines[0];
    pushEval(l.mate ? (l.mate > 0 ? 8 : -8) : l.cp / 100, l.mate);
    renderEval({ cp: l.cp, mate: l.mate }, lines);
  }, 450);
}
function pushEval(score, mate) {
  evalHist.push({ ply: game.history().length, score: score, mate: mate || 0 });
  if (evalHist.length > 200) evalHist = evalHist.slice(-200);
  drawGraph();
}
function renderEval(s, lines) {
  const score = s.mate ? (s.mate > 0 ? 8 : -8) : s.cp / 100;
  const el = $('eval-score');
  const bar = $('eval-bar');
  if (s.mate) {
    el.textContent = (s.mate > 0 ? '+M' : '-M') + Math.abs(s.mate);
  } else {
    el.textContent = (score >= 0 ? '+' : '') + score.toFixed(2);
  }
  el.className = 'eval-score' + (score >= 0.3 ? ' positive' : (score <= -0.3 ? ' negative' : ''));
  const pct = 50 + clamp(score * 4, -45, 45);
  bar.style.width = pct + '%';
  const list = $('path-list');
  if (lines && lines.length) {
    list.innerHTML = lines.map((l, i) => {
      const sans = pvToSans(game.fen(), l.pv, 6) || l.uci;
      const txt = l.mate
        ? ((l.mate > 0 ? '+M' : '-M') + Math.abs(l.mate))
        : ((l.whitePov >= 0 ? '+' : '') + (l.whitePov / 100).toFixed(2));
      return '<div class="path-item"><span class="path-rank">' + (i + 1) + '</span>' +
        '<span class="path-moves"></span><span class="path-score">' + txt + '</span></div>';
    }).join('');
    list.querySelectorAll('.path-item').forEach((d, i) => {
      d.querySelector('.path-moves').textContent = pvToSans(game.fen(), lines[i].pv, 6) || lines[i].uci;
    });
    $('eval-depth').textContent = '· Depth ' + levelCfg().depth;
  }
}
function drawGraph() {
  const cv = $('eval-graph');
  try {
    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth || 300, h = 44;
    cv.width = w * dpr; cv.height = h * dpr;
    const ctx = cv.getContext('2d');
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);
    if (!evalHist.length) {
      ctx.fillStyle = '#6b7684';
      ctx.font = '10px JetBrains Mono, monospace';
      ctx.fillText('Belum ada data eval', 8, h / 2 + 3);
      return;
    }
    const vals = evalHist.map((p) => clamp(p.score, -8, 8));
    ctx.strokeStyle = 'rgba(255,255,255,0.08)';
    ctx.beginPath(); ctx.moveTo(0, h / 2); ctx.lineTo(w, h / 2); ctx.stroke();
    ctx.strokeStyle = '#2dd4bf'; ctx.lineWidth = 1.5;
    ctx.beginPath();
    vals.forEach((v, i) => {
      const x = vals.length === 1 ? w - 2 : 2 + (i / (vals.length - 1)) * (w - 4);
      const y = h / 2 - (v / 8) * (h / 2 - 4);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
  } catch (e) {}
}
function renderTactics() {
  const ms = viewGame().moves({ verbose: true });
  let checks = 0, caps = 0;
  for (const m of ms) {
    if (m.san.indexOf('+') >= 0) checks++;
    if (m.flags.indexOf('c') >= 0 || m.flags.indexOf('e') >= 0) caps++;
  }
  const mat = materialWhitePov(viewGame()) / 100;
  $('tac-row').innerHTML =
    '<div class="tactic-badge">Langkah ' + ms.length + '</div>' +
    '<div class="tactic-badge">Skak ' + checks + '</div>' +
    '<div class="tactic-badge">Makan ' + caps + '</div>' +
    '<div class="tactic-badge">Material ' + (mat >= 0 ? '+' : '') + (Math.round(mat * 10) / 10) + '</div>';
}

/* ================= akhir game & statistik ================= */
function getStats() {
  return store.get('stats', { w: 0, d: 0, l: 0, streak: 0, best: 0 });
}
function saveStats(s) { store.set('stats', s); renderStats(); }
function renderStats() {
  const s = getStats();
  const games = s.w + s.d + s.l;
  $('stat-w').textContent = s.w;
  $('stat-d').textContent = s.d;
  $('stat-l').textContent = s.l;
  $('stat-wr').textContent = (games ? Math.round(100 * s.w / games) : 0) + '%';
  $('stat-streak').textContent = s.streak;
  $('stat-best').textContent = s.best;
  $('header-stats').textContent = s.w + '/' + s.d + '/' + s.l;
}
function getHistory() { return store.get('hist', []); }
function renderHistory() {
  const h = getHistory();
  const el = $('history-list');
  if (!h.length) { el.innerHTML = ''; return; }
  el.innerHTML = h.slice(-5).reverse().map((g, i) => {
    const icon = g.outcome === 'win' ? '✅' : (g.outcome === 'loss' ? '❌' : '🤝');
    return '<div class="hist-item" data-i="' + i + '">' + icon + ' ' + g.result +
      ' — ' + g.moves + ' langkah · ' + g.date + '</div>';
  }).join('');
  el.querySelectorAll('.hist-item').forEach((d) => {
    d.addEventListener('click', () => {
      const g = getHistory().slice(-5).reverse()[parseInt(d.getAttribute('data-i'), 10)];
      if (g && g.pgn) loadPgnToAnalyze(g.pgn);
    });
  });
}
function recordGame(result, reason) {
  const s = getStats();
  let outcome = 'unknown';
  if (result === '1-0') outcome = playerColor === 'w' ? 'win' : 'loss';
  else if (result === '0-1') outcome = playerColor === 'b' ? 'win' : 'loss';
  else outcome = 'draw';
  if (outcome === 'win') { s.w++; s.streak++; s.best = Math.max(s.best, s.streak); }
  else if (outcome === 'loss') { s.l++; s.streak = 0; }
  else { s.d++; s.streak = 0; }
  saveStats(s);
  const h = getHistory();
  const now = new Date();
  h.push({
    result: result, outcome: outcome, reason: reason,
    moves: game.history().length,
    pgn: buildPgn(result),
    date: now.toLocaleDateString('id-ID') + ' ' + now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })
  });
  store.set('hist', h.slice(-10));
  renderHistory();
}
function gameResult() {
  if (game.in_checkmate()) return { result: game.turn() === 'w' ? '0-1' : '1-0', reason: 'skakmat' };
  if (game.in_stalemate()) return { result: '1/2-1/2', reason: 'stalemate' };
  if (game.insufficient_material()) return { result: '1/2-1/2', reason: 'material kurang' };
  if (game.in_threefold_repetition()) return { result: '1/2-1/2', reason: 'repetisi 3x' };
  if (game.in_draw()) return { result: '1/2-1/2', reason: 'remis (50 langkah)' };
  return null;
}
function finishGame(reason, forcedResult) {
  gameActive = false;
  thinking = false;
  stopClockTick();
  const r = forcedResult || gameResult() || { result: '*', reason: reason || 'selesai' };
  if (settings.mode === 'play' && r.result !== '*') recordGame(r.result, r.reason);
  const msg = r.result === '1/2-1/2' ? '🤝 Remis — ' + r.reason
    : ((settings.mode === 'play' && ((r.result === '1-0') === (playerColor === 'w')))
      ? '🏆 Kamu menang! (' + r.reason + ')' : '🏁 ' + r.result + ' — ' + r.reason);
  $('turn-indicator').textContent = msg;
  toast(msg);
  renderBoard();
}
function onFlag(side) {
  if (!gameActive) return;
  let result, reason = 'waktu habis';
  if (game.insufficient_material()) { result = '1/2-1/2'; reason = 'waktu + material kurang'; }
  else result = side === 'w' ? '0-1' : '1-0';
  finishGame(reason, { result: result, reason: reason });
}

/* ================= PGN ================= */
function buildPgn(result) {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const date = now.getFullYear() + '.' + pad(now.getMonth() + 1) + '.' + pad(now.getDate());
  const white = settings.mode === 'play' ? (playerColor === 'w' ? 'Saya' : 'Komputer') : 'Putih';
  const black = settings.mode === 'play' ? (playerColor === 'b' ? 'Saya' : 'Komputer') : 'Hitam';
  game.header('Event', 'Catur Lokal (' + settings.mode + ')');
  game.header('Site', 'Offline');
  game.header('Date', date);
  game.header('Round', '-');
  game.header('White', white);
  game.header('Black', black);
  game.header('Result', result || '*');
  return game.pgn();
}
function showPgn() {
  const box = $('pgn-box'), txt = $('pgn-text');
  box.hidden = false;
  txt.value = buildPgn(game.game_over() ? (gameResult() || {}).result || '*' : '*');
  txt.select();
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt.value).then(
        () => toast('📄 PGN disalin'),
        () => {}
      );
    }
  } catch (e) {}
}

/* ================= kontrol ================= */
function newGame(startFen) {
  if (startFen) {
    const t = new Chess();
    if (!t.load(String(startFen).trim())) { toast('FEN tidak valid'); return false; }
    game = t;
    rootFen = game.fen();
  } else {
    game = new Chess();
    rootFen = STARTPOS;
  }
  selected = null; targets = []; bestHl = null;
  thinking = false; gameActive = true;
  evalHist = [];
  soundedPly = 0;
  viewPly = null;
  viewCache = { ply: -2, g: null };
  analyzeToken++;
  if (settings.mode === 'play') {
    playerColor = settings.color === 'random' ? (Math.random() < 0.5 ? 'w' : 'b') : (settings.color === 'white' ? 'w' : 'b');
    if (!manualFlip) flipped = playerColor === 'b';
  }
  resetClocks();
  renderBoard();
  renderMoveList();
  renderTactics();
  renderEval({ cp: 20, mate: 0 }, []);
  drawGraph();
  Sfx.play('start');
  toast(settings.mode === 'play'
    ? (playerColor === 'w' ? 'Kamu Putih — silakan melangkah' : 'Kamu Hitam — komputer melangkah dulu')
    : 'Mode analisis — bebas melangkah dua sisi');
  if (settings.mode === 'play' && game.turn() !== playerColor) engineTurn();
  else if (settings.mode === 'analyze') scheduleAnalyze();
  else quickEval();
  return true;
}
function loadFenInput(asPlay) {
  const raw = ($('cfg-fen').value || '').trim();
  if (!raw) { toast('Tempel FEN dulu'); return; }
  if (asPlay) {
    settings.mode = 'play';
    syncModeButtons();
    manualFlip = false;
  } else {
    settings.mode = 'analyze';
    syncModeButtons();
  }
  saveSettings();
  if (newGame(raw)) {
    toast(asPlay ? 'Main dari posisi ini' : 'Posisi dimuat ke analisis');
  }
}
function loadPgnToAnalyze(pgn) {
  const t = new Chess();
  if (!t.load_pgn(pgn)) { toast('PGN tidak valid'); return; }
  settings.mode = 'analyze';
  syncModeButtons();
  game = t;
  // root = FEN awal game (dukung PGN ber-header FEN)
  rootFen = STARTPOS;
  try {
    const m = String(pgn).match(/\[FEN\s+"([^"]+)"\]/);
    if (m) {
      const rt = new Chess();
      if (rt.load(m[1].trim())) rootFen = rt.fen();
    }
  } catch (e) { rootFen = STARTPOS; }
  gameActive = !game.game_over();
  selected = null; targets = []; bestHl = null;
  viewPly = null;
  viewCache = { ply: -2, g: null };
  evalHist = [];
  soundedPly = 0;
  resetClocks();
  renderBoard(); renderMoveList(); renderTactics();
  scheduleAnalyze();
  toast('Game dimuat ke mode analisis');
}
function syncModeButtons() {
  document.querySelectorAll('.mode-btn').forEach((b) => {
    b.classList.toggle('active', b.getAttribute('data-mode') === settings.mode);
  });
}

/* ================= wiring ================= */
function initUi() {
  document.querySelectorAll('.mode-btn').forEach((b) => {
    b.addEventListener('click', () => {
      settings.mode = b.getAttribute('data-mode');
      saveSettings(); syncModeButtons();
      manualFlip = false;
      newGame();
    });
  });
  document.querySelectorAll('.color-btn').forEach((b) => {
    b.addEventListener('click', () => {
      document.querySelectorAll('.color-btn').forEach((x) => x.classList.remove('active'));
      b.classList.add('active');
      settings.color = b.getAttribute('data-color');
      saveSettings();
      newGame();
    });
  });
  const syncColorBtns = () => {
    document.querySelectorAll('.color-btn').forEach((x) => {
      x.classList.toggle('active', x.getAttribute('data-color') === settings.color);
    });
  };
  syncColorBtns();

  const tc = $('cfg-tc');
  tc.value = settings.tc;
  tc.addEventListener('change', () => { settings.tc = tc.value; saveSettings(); resetClocks(); });

  const lv = $('cfg-level');
  lv.value = settings.level;
  const lvName = () => {
    $('cfg-level-val').textContent = settings.level;
    $('cfg-level-name').textContent = '· ' + levelCfg().name;
  };
  lvName();
  lv.addEventListener('input', () => {
    settings.level = parseInt(lv.value, 10);
    saveSettings(); lvName();
  });

  const vv = $('cfg-variety');
  vv.checked = !!settings.variety;
  vv.addEventListener('change', () => { settings.variety = vv.checked; saveSettings(); });

  const bk = $('cfg-book');
  bk.checked = !!settings.book;
  bk.addEventListener('change', () => { settings.book = bk.checked; saveSettings(); });

  const snd = $('cfg-sound');
  snd.checked = !!settings.sound;
  snd.addEventListener('change', () => {
    settings.sound = snd.checked; saveSettings();
    if (snd.checked) Sfx.play('start');
  });

  $('btn-load-fen').addEventListener('click', () => loadFenInput(false));
  $('btn-play-fen').addEventListener('click', () => loadFenInput(true));
  $('btn-copy-fen').addEventListener('click', () => {
    const f = game.fen();
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(f).then(() => toast('FEN disalin'), () => {});
      } else { toast(f); }
    } catch (e) { toast(f); }
  });

  $('btn-new').addEventListener('click', () => newGame());
  $('nav-first').addEventListener('click', () => goPly(0));
  $('nav-prev').addEventListener('click', () => goPly((viewPly == null ? liveLen() : viewPly) - 1));
  $('nav-next').addEventListener('click', () => goPly((viewPly == null ? liveLen() : viewPly) + 1));
  $('nav-last').addEventListener('click', () => goLive());
  $('nav-live').addEventListener('click', () => goLive());
  document.addEventListener('keydown', (e) => {
    const t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')) return;
    if (e.key === 'ArrowLeft') { e.preventDefault(); goPly((viewPly == null ? liveLen() : viewPly) - 1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); goPly((viewPly == null ? liveLen() : viewPly) + 1); }
    else if (e.key === 'Home') { e.preventDefault(); goPly(0); }
    else if (e.key === 'End') { e.preventDefault(); goLive(); }
  });
  $('btn-flip').addEventListener('click', () => {
    flipped = !flipped; manualFlip = true; renderBoard();
  });
  $('btn-undo').addEventListener('click', () => {
    if (thinking) return;
    if (settings.mode === 'play') {
      game.undo();
      if (game.turn() !== playerColor) game.undo();
    } else {
      game.undo();
    }
    if (viewPly != null) goLive();
    gameActive = !game.game_over();
    selected = null; targets = []; bestHl = null;
    evalHist.pop(); drawGraph();
    soundedPly = Math.min(soundedPly, game.history().length);
    renderBoard(); renderMoveList(); renderTactics();
    if (settings.mode === 'analyze') scheduleAnalyze(); else quickEval();
  });
  $('btn-hint').addEventListener('click', async () => {
    if (Engine.kind !== 'stockfish') { toast('Hint butuh Stockfish (mode ringan aktif)'); return; }
    toast('💡 Menganalisis…');
    const r = await Engine.analyze(game.fen(), { depth: levelCfg().depth, multipv: 1, skill: 20 });
    const lines = collectLines(r, game.turn());
    if (!lines.length || !lines[0].uci) { toast('Tidak ada saran'); return; }
    const u = lines[0].uci;
    bestHl = { from: u.slice(0, 2), to: u.slice(2, 4) };
    renderBoard();
    const t = new Chess(game.fen());
    const m = t.move({ from: bestHl.from, to: bestHl.to, promotion: u[4] });
    toast('💡 Saran: ' + (m ? m.san : u));
  });
  $('btn-resign').addEventListener('click', () => {
    if (settings.mode !== 'play' || !gameActive) return;
    if (!confirm('Yakin menyerah?')) return;
    finishGame('menyerah', { result: playerColor === 'w' ? '0-1' : '1-0', reason: 'menyerah' });
  });
  $('btn-pgn').addEventListener('click', showPgn);
  $('btn-download').addEventListener('click', () => {
    const blob = new Blob([buildPgn('*')], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'catur-lokal.pgn';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });
  $('btn-reset-stats').addEventListener('click', () => {
    if (!confirm('Reset statistik?')) return;
    saveStats({ w: 0, d: 0, l: 0, streak: 0, best: 0 });
    store.set('hist', []);
    renderHistory();
  });

  $('book-count').textContent = BOOK.length + ' jalur';
  $('book-list').innerHTML = BOOK.map((l) =>
    '<div style="padding:4px 0;border-bottom:1px solid var(--line);"><b>' + l.name +
    '</b><br><span style="font-family:var(--font-mono);font-size:0.68rem;">' +
    l.moves.join(' ') + '</span></div>').join('');

  renderStats();
  renderHistory();
}

/* ================= init ================= */
(async function init() {
  initUi();
  syncModeButtons();
  newGame();
  await Engine.init();
  // segarkan evaluasi awal setelah engine siap
  if (settings.mode === 'analyze') scheduleAnalyze();
  else quickEval();
})();
