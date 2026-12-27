'use strict';
/* ============================================================
   content.js — autoplay di halaman chess.com.
   - Baca papan dari DOM -> sinkron ke chess.js
   - Minta langkah ke engine (offscreen via background)
   - Klik kotak ala manusia (jitter + jeda + kurva waktu)
   - Jam, game-over, antrian game baru, statistik

   CATATAN JUJUR: klik disintesis via dispatchEvent (isTrusted=false)
   sehingga jejaknya LEBIH mudah dibaca anti-cheat dibanding input
   asli Selenium. Pakai akun cadangan. Lihat README.
   ============================================================ */

// Exec hanya di browser-extension (aman diimpor Node untuk tes sintaks).
const G = (typeof Shared !== 'undefined') ? Shared : null;

const S = {
  running: false,
  thinking: false,
  inGame: false,
  board: null,           // Chess instance
  lastDom: [],
  myColor: 'w',          // 'w' | 'b'
  flipped: false,
  lastEval: 0,           // white POV, pion
  lastMove: null,
  engineKind: '?',
  cfg: null,
};

const DEFAULTS = {
  running: false,
  autoColor: 'auto',     // auto | white | black
  level: 4,
  stealth: true,
  varietyMargin: 30,
  blunderRate: 0.03,
  autoQueue: true,
  breakMin: 6,
  breakMax: 18,
  maxGames: 0,
  gamesPlayed: 0,
  speed: 'fast',         // human | fast | turbo
  tc: '5',
  autoResign: false,
  stats: { w: 0, d: 0, l: 0, streak: 0, best: 0 },
  hist: []
};

function cfg() { return S.cfg || DEFAULTS; }
function rand(a, b) { return a + Math.random() * (b - a); }
function gaussJitter(sigma, limit) {
  let v = 0;
  try {
    // Box-Muller
    const u1 = Math.max(1e-9, Math.random()), u2 = Math.random();
    v = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2) * sigma;
  } catch (e) { v = rand(-sigma, sigma); }
  return Math.max(-limit, Math.min(limit, v));
}
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
function log(...a) { try { console.log('[GMA]', ...a); } catch (e) {} }

/* ---------------- storage ---------------- */
function loadCfg() {
  return new Promise((resolve) => {
    try {
      chrome.storage.local.get(DEFAULTS, (v) => { S.cfg = Object.assign({}, DEFAULTS, v); resolve(); });
    } catch (e) { S.cfg = Object.assign({}, DEFAULTS); resolve(); }
  });
}
function saveCfg(patch) {
  S.cfg = Object.assign({}, cfg(), patch);
  try { chrome.storage.local.set(patch); } catch (e) {}
}
function pushStatus() {
  try {
    chrome.storage.local.set({
      status: {
        running: S.running,
        thinking: S.thinking,
        inGame: S.inGame,
        turn: S.board ? S.board.turn() : '?',
        myColor: S.myColor,
        lastMove: S.lastMove,
        eval: Math.round(S.lastEval * 100) / 100,
        engine: S.engineKind
      }
    });
  } catch (e) {}
}

/* ---------------- DOM chess.com ---------------- */
const BOARD_SELS = ['chess-board', 'wc-chess-board', '.board', '#board-play-computer'];
function boardEl() {
  for (const s of BOARD_SELS) {
    try {
      const el = document.querySelector(s);
      if (el && el.offsetParent !== null) return el;
    } catch (e) {}
  }
  return null;
}
function parsePieces() {
  const bd = boardEl();
  if (!bd) return [];
  const out = [];
  let nodes = [];
  try { nodes = bd.querySelectorAll('.piece'); } catch (e) { return []; }
  const seen = {};
  nodes.forEach((el) => {
    try {
      const cls = (el.getAttribute('class') || '').split(/\s+/);
      const code = cls.find((c) => c.length === 2 && (c[0] === 'w' || c[0] === 'b') && 'prnbqk'.indexOf(c[1]) >= 0);
      const sqc = cls.find((c) => c.indexOf('square-') === 0);
      if (!code || !sqc) return;
      const xy = sqc.replace('square-', '');
      if (!/^[1-8][1-8]$/.test(xy)) return;
      const x = parseInt(xy[0], 10), y = parseInt(xy[1], 10);
      if (seen[x + '_' + y]) return; // dedup animasi drag
      seen[x + '_' + y] = 1;
      out.push({ code: code, x: x, y: y });
    } catch (e) {}
  });
  return G.normPieces(out);
}
function detectFlipped() {
  try {
    const bd = boardEl();
    if (bd && /flipped/i.test(bd.getAttribute('class') || '')) return true;
  } catch (e) {}
  try {
    const wk = parsePieces().find((p) => p.code === 'wk');
    if (wk && wk.y >= 7) return true;
  } catch (e) {}
  return false;
}
function readClock() {
  const sels = ['.clock-component.clock-bottom', '.clock-bottom', '#board-layout-player-bottom .clock-component'];
  for (const s of sels) {
    try {
      const els = document.querySelectorAll(s);
      for (const el of els) {
        if (!el || el.offsetParent === null) continue;
        const t = (el.textContent || '').trim();
        const v = parseClockText(t);
        if (v != null) return v;
      }
    } catch (e) {}
  }
  return null;
}
function parseClockText(t) {
  try {
    t = String(t).replace(/\s+/g, '');
    const parts = t.split(':');
    let v = null;
    if (parts.length === 2) v = parseInt(parts[0], 10) * 60 + parseFloat(parts[1]);
    else if (parts.length === 1 && t) v = parseFloat(t);
    return (v != null && isFinite(v) && v >= 0) ? v : null;
  } catch (e) {}
  return null;
}
function gameOverModalBtn() {
  const sels = ["button[data-cy='game-over-modal-new-game-button']", '.game-over-modal-new-game-button'];
  for (const s of sels) {
    try {
      const el = document.querySelector(s);
      if (el && el.offsetParent !== null) return el;
    } catch (e) {}
  }
  return null;
}

/* ---------------- klik manusiawi ---------------- */
function dispatchAt(el, x, y) {
  const r = el.getBoundingClientRect();
  const cx = r.left + x, cy = r.top + y;
  const base = { bubbles: true, cancelable: true, composed: true, clientX: cx, clientY: cy, button: 0 };
  try {
    el.dispatchEvent(new PointerEvent('pointerdown', Object.assign({}, base, { buttons: 1, pointerId: 1, isPrimary: true })));
    el.dispatchEvent(new MouseEvent('mousedown', Object.assign({}, base, { buttons: 1 })));
    el.dispatchEvent(new PointerEvent('pointerup', Object.assign({}, base, { buttons: 0, pointerId: 1, isPrimary: true })));
    el.dispatchEvent(new MouseEvent('mouseup', Object.assign({}, base, { buttons: 0 })));
    el.dispatchEvent(new MouseEvent('click', Object.assign({}, base, { buttons: 0 })));
    return true;
  } catch (e) { return false; }
}
function clickSquare(fileIdx, rankIdx) {
  const bd = boardEl();
  if (!bd) return false;
  const r = bd.getBoundingClientRect();
  if (r.width < 50) return false;
  const p = G.squareToXY(fileIdx, rankIdx, r.width, r.height, S.flipped);
  const jx = gaussJitter(2.2, 6), jy = gaussJitter(2.2, 6);
  return dispatchAt(bd, p.x + jx, p.y + jy);
}
function uciToFR(uci) {
  const f = 'abcdefgh'.indexOf(uci[0]) + 1;
  const r = parseInt(uci[1], 10);
  const tf = 'abcdefgh'.indexOf(uci[2]) + 1;
  const tr = parseInt(uci[3], 10);
  return { f: f, r: r, tf: tf, tr: tr, promo: uci[4] };
}
async function clickPromotion() {
  await sleep(rand(120, 300));
  const sels = ['.promotion-piece.q', '.promotion-piece.wq', '.promotion-piece.bq', "[class*='promotion-piece']"];
  for (const s of sels) {
    try {
      const els = document.querySelectorAll(s);
      for (const el of els) {
        if (el && el.offsetParent !== null) { el.click(); return true; }
      }
    } catch (e) {}
  }
  return false;
}

/* ---------------- sinkronisasi posisi ---------------- */
function matchLegalMove(dom) {
  // cocokkan tepat 1 langkah legal -> histori utuh
  const target = {};
  dom.forEach((p) => { target[p.x + '_' + p.y] = p.code; });
  const found = [];
  const moves = S.board.moves({ verbose: true });
  for (const m of moves) {
    S.board.move({ from: m.from, to: m.to, promotion: m.promotion });
    let ok = true;
    for (let sq = 0; sq < 64 && ok; sq++) {
      const f = (sq % 8) + 1, rk = 8 - Math.floor(sq / 8);
      const piece = S.board.get('abcdefgh'[f - 1] + rk);
      const dc = target[f + '_' + rk];
      if (!piece) { if (dc) ok = false; }
      else if (dc !== piece.color + piece.type) ok = false;
    }
    S.board.undo();
    if (ok) { found.push(m); if (found.length > 1) break; }
  }
  return found.length === 1 ? found[0] : null;
}
function rebuildFromDom(dom) {
  // Fallback buta: placement dari DOM, giliran = posisi awal ? putih : warna kita.
  // (kompromi yang sama seperti bot.py; histori repetisi bisa terpengaruh)
  const turn = dom.length === 32 ? 'w' : S.myColor;
  const fen = G.domPiecesToFen(dom, turn);
  const nb = new Chess();
  if (!nb.load(fen)) return false;
  S.board = nb;
  return true;
}

/* ---------------- evaluasi & kompleksitas ---------------- */
function complexity() {
  try {
    const moves = S.board.moves({ verbose: true });
    let caps = 0, checks = 0;
    const n = Math.min(moves.length, 40);
    for (let i = 0; i < moves.length && i < 40; i++) {
      const m = moves[i];
      if (m.flags.indexOf('c') >= 0 || m.flags.indexOf('e') >= 0) caps++;
      if (checks < 6 && m.san.indexOf('+') >= 0) checks++;
    }
    let pieces = 0;
    try {
      const b = S.board.board();
      for (const row of b) for (const sq of row) if (sq) pieces++;
    } catch (e) { pieces = 20; }
    let cx = 1 + (Math.min(moves.length, 40) - 20) * 0.008 + Math.min(caps, 8) * 0.03 + Math.min(checks, 6) * 0.05;
    if (pieces <= 10) cx -= 0.15;
    else if (pieces >= 24) cx += 0.05;
    void n;
    return Math.max(0.7, Math.min(1.5, cx));
  } catch (e) { return 1; }
}
function allowsMate(uci) {
  // true = AMAN (tidak memberi mate-in-1 ke lawan)
  try {
    const t = new Chess(S.board.fen());
    const m = t.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    if (!m) return false;
    const replies = t.moves({ verbose: true });
    for (let i = 0; i < replies.length && i < 60; i++) {
      const r = replies[i];
      t.move({ from: r.from, to: r.to, promotion: r.promotion });
      const mate = t.in_checkmate();
      t.undo();
      if (mate) return false;
    }
    return true;
  } catch (e) { return false; }
}
function mateIn1() {
  try {
    const moves = S.board.moves({ verbose: true });
    for (const m of moves) {
      S.board.move({ from: m.from, to: m.to, promotion: m.promotion });
      const mate = S.board.in_checkmate();
      S.board.undo();
      if (mate) return m.from + m.to + (m.promotion || '');
    }
  } catch (e) {}
  return null;
}

/* ---------------- engine (via background) ---------------- */
function askEngine(fen, turn, depth, skill, multipv, timeoutMs, jsceLevel, verboseHist) {
  return new Promise((resolve) => {
    let done = false;
    const to = setTimeout(() => {
      if (!done) { done = true; resolve({ ok: false, best: null, lines: [], engine: 'timeout' }); }
    }, (timeoutMs || 8000) + 4000);
    try {
      chrome.runtime.sendMessage(
        { type: 'analyze', fen: fen, turn: turn, depth: depth, skill: skill, multipv: multipv, timeoutMs: timeoutMs, jsceLevel: jsceLevel, verboseHist: verboseHist },
        (res) => {
          if (!done) { done = true; clearTimeout(to); resolve(res || { ok: false }); }
        }
      );
    } catch (e) {
      if (!done) { done = true; clearTimeout(to); resolve({ ok: false }); }
    }
  });
}

/* ---------------- pilihan langkah + stealth ---------------- */
function blunderPick() {
  try {
    const moves = S.board.moves({ verbose: true });
    if (!moves.length) return null;
    let pool = moves.filter((m) => m.piece !== 'q');
    if (pool.length < 4) pool = moves;
    for (let i = 0; i < 20; i++) {
      const m = pool[Math.floor(Math.random() * pool.length)];
      const u = m.from + m.to + (m.promotion || '');
      if (allowsMate(u)) return u;
    }
    return null;
  } catch (e) { return null; }
}

/* ---------------- eksekusi giliran ---------------- */
async function ourTurn() {
  if (S.thinking || !S.running || !S.inGame) return;
  S.thinking = true; pushStatus();
  const t0 = Date.now();
  try {
    const c = cfg();
    const remaining = readClock();
    // darurat: tercepat
    if (remaining != null && remaining < 5) {
      const em = mateIn1() || firstCheckOrCapture() || firstLegal();
      if (em) { await doExecute(em, 0.02); }
      return;
    }
    // mat dalam 1: selalu ambil (manusia pun begitu)
    const mate = mateIn1();
    if (mate) {
      await thinkPause(remaining, 0.4, 1.0);
      await doExecute(mate, 0);
      return;
    }
    // book
    const bk = G.bookPick(S.board.history());
    if (bk) {
      const m = S.board.move(bk.san, { sloppy: true });
      if (m) {
        const u = m.from + m.to + (m.promotion || '');
        S.board.undo();
        await thinkPause(remaining, 0.5, 1.4);
        await doExecute(u, 0);
        return;
      }
    }
    // engine
    const tc = G.parseTc(c.tc);
    const lv = G.levelCfg(c.level);
    const cx = complexity();
    const budget = G.thinkBudget(remaining, tc.incSec, tc.baseMin, cx, 5);
    const res = await askEngine(
      S.board.fen(), S.board.turn(), lv.depth, lv.skill, 3,
      Math.max(600, Math.min(4000, budget * 1000)), lv.jsce,
      S.board.history({ verbose: true })
    );
    S.engineKind = (res && res.engine) || '?';
    let best = res && res.best;
    const lines = (res && res.lines) || [];
    if (!best && lines.length) best = lines[0].uci;
    if (!best) best = firstLegal();
    if (!best) return;
    // stealth variety
    if (c.stealth && lines.length > 1) {
      const mineCp = S.myColor === 'w' ? S.lastEval * 100 : -S.lastEval * 100;
      if (!(mineCp < -200)) {
        if (mineCp > 300 && Math.random() < (c.blunderRate || 0)) {
          const bl = blunderPick();
          if (bl) best = bl;
        } else {
          best = G.pickVariedMove(best,
            lines.map((l) => ({ uci: l.uci, whitePov: l.whitePov })),
            {
              stealth: true,
              marginCp: c.varietyMargin,
              blunderRate: 0, // blunder ditangani sendiri di atas
              mineCp: mineCp,
              isSafe: (u) => allowsMate(u)
            });
        }
      }
    }
    // update eval dari sudut pandang putih
    const top = lines.find((l) => l.uci === best) || lines[0];
    if (top) S.lastEval = top.mate ? (top.mate > 0 ? 8 : -8) : top.cp / 100;
    await thinkPause(remaining, null, null);
    await doExecute(best, 0);
  } finally {
    S.thinking = false; pushStatus();
  }
  void t0;
}

function firstLegal() {
  try {
    const ms = S.board.moves({ verbose: true });
    if (!ms.length) return null;
    const m = ms[0];
    return m.from + m.to + (m.promotion || '');
  } catch (e) { return null; }
}
function firstCheckOrCapture() {
  try {
    const ms = S.board.moves({ verbose: true });
    const chk = ms.find((m) => m.san.indexOf('+') >= 0);
    if (chk) return chk.from + chk.to + (chk.promotion || '');
    const cap = ms.find((m) => m.flags.indexOf('c') >= 0 || m.flags.indexOf('e') >= 0);
    if (cap) return cap.from + cap.to + (cap.promotion || '');
  } catch (e) {}
  return null;
}

async function thinkPause(remaining, minS, maxS) {
  const c = cfg();
  const cx = complexity();
  let lo, hi;
  if (c.speed === 'turbo') { lo = 0.01; hi = 0.08; }
  else if (c.speed === 'human') { lo = 1.0; hi = 3.0; }
  else { lo = 0.1; hi = 0.4; }
  if (minS != null) { lo = minS; hi = maxS || minS; }
  // floor manusiawi saat waktu longgar (stealth)
  if (c.stealth) {
    if (c.speed === 'turbo' && (remaining == null || remaining > 20)) { lo = Math.max(lo, 0.22); hi = Math.max(hi, 0.37); }
    if (c.speed === 'fast' && (remaining == null || remaining > 40)) { lo = Math.max(lo, 0.7); hi = Math.max(hi, 1.3); }
  }
  lo *= cx; hi *= cx;
  if (remaining != null) {
    // jangan makan seluruh sisa waktu
    hi = Math.min(hi, Math.max(0.05, remaining - 1.5));
    lo = Math.min(lo, hi);
  }
  await sleep(rand(lo, hi) * 1000);
}

async function doExecute(uci, extraDelay) {
  if (!S.running || !S.inGame) return false;
  const bd = boardEl();
  if (!bd) return false;
  // validasi legal di posisi internal
  let okMove = null;
  try {
    okMove = S.board.moves({ verbose: true }).find((m) =>
      (m.from + m.to + (m.promotion || '')) === uci);
  } catch (e) {}
  if (!okMove) {
    // coba toleransi promosi
    try {
      okMove = S.board.moves({ verbose: true }).find((m) =>
        (m.from + m.to) === uci.slice(0, 4));
    } catch (e) {}
  }
  if (!okMove) return false;
  if (extraDelay) await sleep(extraDelay * 1000);
  const fr = uciToFR(uci);
  // pastikan masih giliran kita & papan tak berubah saat mikir
  const fresh = parsePieces();
  if (!G.piecesEqual(fresh, S.lastDom)) return false;
  if (S.board.turn() !== S.myColor) return false;

  if (!clickSquare(fr.f, fr.r)) return false;
  await sleep(cfg().speed === 'turbo' ? rand(10, 30) : (cfg().speed === 'fast' ? rand(30, 80) : rand(150, 350)));
  if (!clickSquare(fr.tf, fr.tr)) return false;
  if (fr.promo || (okMove.promotion)) await clickPromotion();
  await sleep(cfg().speed === 'turbo' ? 60 : 150);
  // verifikasi DOM berubah, lalu catat internal
  const after = parsePieces();
  S.board.move({ from: okMove.from, to: okMove.to, promotion: okMove.promotion });
  S.lastDom = after;
  S.lastMove = uci;
  pushStatus();
  return true;
}
function uciToFR(uci) {
  return {
    f: 'abcdefgh'.indexOf(uci[0]) + 1,
    r: parseInt(uci[1], 10),
    tf: 'abcdefgh'.indexOf(uci[2]) + 1,
    tr: parseInt(uci[3], 10),
    promo: uci[4]
  };
}

/* ---------------- loop utama ---------------- */
let dirty = true;
function observe() {
  try {
    const obs = new MutationObserver(() => { dirty = true; });
    obs.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  } catch (e) {}
}
async function tick() {
  if (!S.running) return;
  try {
    // modal game-over -> antrian
    const modalBtn = gameOverModalBtn();
    if (modalBtn && S.inGame) {
      S.inGame = false;
      recordIfOver('modal');
      pushStatus();
    }
    if (modalBtn && !S.inGame) {
      await handleRequeue(modalBtn);
      return;
    }
    const bd = boardEl();
    if (!bd) {
      if (S.inGame) { S.inGame = false; pushStatus(); }
      return;
    }
    const dom = parsePieces();
    if (!dom.length) return;
    if (!S.inGame) {
      startGame(dom);
      return;
    }
    if (!G.piecesEqual(dom, S.lastDom)) {
      const matched = matchLegalMove(dom);
      if (matched) {
        S.board.move({ from: matched.from, to: matched.to, promotion: matched.promotion });
        S.lastDom = dom;
        S.lastMove = matched.from + matched.to;
        pushStatus();
      } else {
        rebuildFromDom(dom);
        S.lastDom = dom;
      }
    }
    // akhir game internal
    if (S.inGame && S.board.game_over()) {
      recordIfOver('board');
      S.inGame = false;
      pushStatus();
      return;
    }
    // auto resign
    if (S.inGame && cfg().autoResign && S.board.turn() === S.myColor) {
      const mine = S.myColor === 'w' ? S.lastEval : -S.lastEval;
      if (mine < -8 && S.board.history().length >= 20) {
        log('auto-resign');
        await clickResign();
        S.inGame = false;
        pushStatus();
        return;
      }
    }
    if (S.inGame && S.board.turn() === S.myColor && !S.thinking) {
      await ourTurn();
    }
    dirty = false;
  } catch (e) { log('tick: ' + e); }
}
function startGame(dom) {
  S.board = new Chess();
  S.inGame = true;
  S.thinking = false;
  S.lastEval = 0;
  S.lastMove = null;
  // warna
  const manual = cfg().autoColor;
  if (manual === 'white') { S.myColor = 'w'; }
  else if (manual === 'black') { S.myColor = 'b'; }
  else {
    S.flipped = detectFlipped();
    S.myColor = S.flipped ? 'b' : 'w';
  }
  if (manual !== 'auto') S.flipped = detectFlipped();
  // posisi awal internal
  if (dom.length !== 32) rebuildFromDom(dom);
  S.lastDom = dom;
  log('game start as ' + S.myColor);
  pushStatus();
  if (S.board.turn() === S.myColor) ourTurn();
}
async function handleRequeue(btn) {
  const c = cfg();
  if ((c.maxGames || 0) > 0 && (c.gamesPlayed || 0) >= c.maxGames) {
    log('limit sesi tercapai, berhenti');
    saveCfg({ running: false });
    S.running = false;
    pushStatus();
    return;
  }
  if (!c.autoQueue) return;
  const brk = rand(c.breakMin || 6, Math.max(c.breakMin || 6, c.breakMax || 18));
  log('istirahat ' + Math.round(brk) + 's');
  const t0 = Date.now();
  while (Date.now() - t0 < brk * 1000) {
    if (!S.running) return;
    await sleep(1000);
  }
  if (!S.running) return;
  try { btn.click(); } catch (e) {}
  await sleep(4000);
  S.inGame = false;
  S.lastDom = [];
  pushStatus();
}
function recordIfOver(src) {
  try {
    if (!S.board || !S.board.game_over()) return;
    const res = S.board.result();
    let outcome = 'unknown';
    if (res === '1-0') outcome = S.myColor === 'w' ? 'win' : 'loss';
    else if (res === '0-1') outcome = S.myColor === 'b' ? 'win' : 'loss';
    else outcome = 'draw';
    const st = Object.assign({ w: 0, d: 0, l: 0, streak: 0, best: 0 }, cfg().stats);
    if (outcome === 'win') { st.w++; st.streak++; st.best = Math.max(st.best, st.streak); }
    else if (outcome === 'loss') { st.l++; st.streak = 0; }
    else { st.d++; st.streak = 0; }
    const hist = (cfg().hist || []).slice(-9);
    hist.push({ result: res, outcome: outcome, reason: src, moves: S.board.history().length, date: new Date().toISOString().slice(0, 16).replace('T', ' ') });
    saveCfg({ stats: st, hist: hist, gamesPlayed: (cfg().gamesPlayed || 0) + 1 });
  } catch (e) {}
}
async function clickResign() {
  const sels = ["button[data-cy='resign-button']", "//button[contains(@aria-label,'Resign')]", "//button[contains(.,'Menyerah')]"];
  for (const s of sels) {
    try {
      const el = s.indexOf('//') === 0
        ? document.evaluate(s, document, null, 9, null).singleNodeValue
        : document.querySelector(s);
      if (el && el.offsetParent !== null) {
        el.click();
        await sleep(700);
        // konfirmasi
        const cs = ["button[data-cy='confirm-resign']", "//button[contains(.,'Ya')]", "//button[contains(.,'Yes')]"];
        for (const c2 of cs) {
          try {
            const ce = c2.indexOf('//') === 0
              ? document.evaluate(c2, document, null, 9, null).singleNodeValue
              : document.querySelector(c2);
            if (ce && ce.offsetParent !== null) { ce.click(); break; }
          } catch (e) {}
        }
        return true;
      }
    } catch (e) {}
  }
  return false;
}

/* ---------------- perintah popup ---------------- */
function onCommand(cmd) {
  if (cmd === 'start') {
    saveCfg({ running: true });
    S.running = true;
    S.inGame = false;
    S.lastDom = [];
    dirty = true;
    pushStatus();
  } else if (cmd === 'stop') {
    saveCfg({ running: false });
    S.running = false;
    S.thinking = false;
    pushStatus();
  } else if (cmd === 'force') {
    if (S.inGame && S.board && S.board.turn() === S.myColor) ourTurn();
  } else if (cmd === 'sync') {
    const dom = parsePieces();
    if (dom.length) {
      rebuildFromDom(dom);
      S.lastDom = dom;
      pushStatus();
    }
  } else if (cmd === 'resign') {
    clickResign();
  }
}

/* ---------------- init (guarded) ---------------- */
async function init() {
  if (typeof Chess === 'undefined' || !G) {
    log('dependensi belum siap');
    return;
  }
  S.board = new Chess();
  await loadCfg();
  S.running = !!cfg().running;
  observe();
  setInterval(() => { if (dirty || S.running) tick(); }, 500);
  pushStatus();
  log('content siap');
}

if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.id) {
  try {
    chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
      if (msg && msg.cmd) {
        Promise.resolve(onCommand(msg.cmd)).then(() => sendResponse({ ok: true }));
        return true;
      }
    });
    if (chrome.storage && chrome.storage.onChanged) {
      chrome.storage.onChanged.addListener((chg, area) => {
        if (area === 'local' && chg.running) {
          S.running = !!chg.running.newValue;
          if (S.running) { S.inGame = false; S.lastDom = []; }
          pushStatus();
        }
      });
    }
  } catch (e) {}
  init();
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { parseClockText, uciToFR };
}
