'use strict';
/* ============================================================
   shared.js — logika MURNI (tanpa DOM/chrome.*) dipakai bersama
   content.js, offscreen.js, popup.js. Bisa di-unit-test di Node:
     const S = require('./shared.js');
   ============================================================ */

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

/** Pilih langkah book acak di antara jalur terdalam yang cocok. */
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

/** Parse satu baris `info ...` UCI. Null bila bukan info skor+pv. */
function parseUciInfo(line) {
  if (!/^info\s/.test(line)) return null;
  const m = line.match(/depth\s+(\d+).*?score\s+(cp|mate)\s+(-?\d+).*?\spv\s+(.+)$/);
  if (!m) return null;
  const mm = line.match(/multipv\s+(\d+)/);
  return {
    depth: parseInt(m[1], 10),
    mpv: mm ? parseInt(mm[1], 10) : 1,
    mate: m[2] === 'mate' ? parseInt(m[3], 10) : 0,
    cp: m[2] === 'cp' ? parseInt(m[3], 10) : 0,
    pv: m[4].trim().split(/\s+/)
  };
}

/** Skor info (side-to-move POV) -> white POV {cp, mate}. */
function toWhitePov(info, turn) {
  const sign = turn === 'w' ? 1 : -1;
  if (info.mate) return { cp: 0, mate: info.mate * sign };
  return { cp: info.cp * sign, mate: 0 };
}

/** Normalisasi daftar info -> maksimal 3 line teratas (whitePov desc). */
function collectLines(infos, turn) {
  const arr = Object.keys(infos).map((k) => {
    const s = toWhitePov(infos[k], turn);
    const whitePov = s.mate
      ? (s.mate > 0 ? 10000 - Math.abs(s.mate) : -(10000 - Math.abs(s.mate)))
      : s.cp;
    const pv = infos[k].pv || [];
    return { uci: pv[0] || '', whitePov: whitePov, mate: s.mate, cp: s.cp, pv: pv };
  }).filter((l) => l.uci);
  arr.sort((a, b) => b.whitePov - a.whitePov);
  return arr.slice(0, 3);
}

/**
 * Stealth: pilih langkah agar korelasi engine turun.
 * - scored: [{uci, whitePov}] SUDAH urut desc.
 * - o: {stealth, marginCp, blunderRate, moverIsWhite, mineCp,
 *        isSafe(uci)->bool, rand()->[0,1)}
 * Tak pernah mengembalikan langkah yang isSafe()==false.
 */
function pickVariedMove(bestUci, scored, o) {
  o = o || {};
  const rand = o.rand || Math.random;
  if (!o.stealth || !bestUci || !scored || !scored.length) return bestUci;
  const margin = Math.max(0, o.marginCp == null ? 30 : o.marginCp);
  const safe = o.isSafe || (() => true);
  if (!safe(bestUci)) {
    for (const c of scored) { if (safe(c.uci)) return c.uci; }
    return bestUci;
  }
  const mine = o.mineCp == null ? 0 : o.mineCp;
  if (mine < -200) return bestUci; // kalah: tetap terbaik
  const best = scored[0].whitePov;
  const br = Math.max(0, Math.min(0.2, o.blunderRate == null ? 0.03 : o.blunderRate));
  if (mine > 300 && br > 0 && rand() < br) {
    const pool = scored.filter((c) => best - c.whitePov >= margin && best - c.whitePov <= 120);
    for (let i = pool.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      const t = pool[i]; pool[i] = pool[j]; pool[j] = t;
    }
    for (const c of pool) { if (safe(c.uci)) return c.uci; }
  }
  const near = scored.filter((c) => c.uci !== bestUci && best - c.whitePov <= margin);
  if (near.length && rand() > 0.7) {
    const top = near.slice(0, 3);
    const pick = top[Math.floor(rand() * top.length)];
    if (pick && safe(pick.uci)) return pick.uci;
  }
  return bestUci;
}

/**
 * Bangun FEN placement dari potongan DOM.
 * pieces: [{code:'wp'|'bk'|..., x:1..8 (file a..h), y:1..8 (rank)}]
 * turn: 'w'|'b'. Hak rokade/en-passant tak terbaca DOM -> '-'.
 */
function domPiecesToFen(pieces, turn) {
  const grid = [];
  for (let r = 0; r < 8; r++) grid.push(new Array(8).fill(null));
  for (const p of pieces) {
    if (!p || p.x < 1 || p.x > 8 || p.y < 1 || p.y > 8 || !p.code) continue;
    const color = p.code[0] === 'w' ? 'w' : 'b';
    const t = (p.code[1] || 'p').toLowerCase();
    const ch = color === 'w' ? t.toUpperCase() : t;
    grid[8 - p.y][p.x - 1] = ch;
  }
  const rows = grid.map((row) => {
    let s = '', empty = 0;
    for (const c of row) {
      if (!c) { empty++; continue; }
      if (empty) { s += empty; empty = 0; }
      s += c;
    }
    if (empty) s += empty;
    return s;
  });
  return rows.join('/') + ' ' + (turn === 'b' ? 'b' : 'w') + ' - - 0 1';
}

/** Normalisasi + sort snapshot DOM agar perbandingan stabil. */
function normPieces(pieces) {
  return (pieces || []).slice().sort((a, b) =>
    (a.x - b.x) || (a.y - b.y) || String(a.code).localeCompare(String(b.code)));
}
function piecesEqual(a, b) {
  const na = normPieces(a), nb = normPieces(b);
  if (na.length !== nb.length) return false;
  for (let i = 0; i < na.length; i++) {
    if (na[i].x !== nb[i].x || na[i].y !== nb[i].y || na[i].code !== nb[i].code) return false;
  }
  return true;
}

/**
 * Kotak papan -> piksel dalam rect elemen (matematika murni, testable).
 * fileIdx/rankIdx 1..8. flipped=true berarti hitam di bawah.
 * jitter digeser pemanggil.
 */
function squareToXY(fileIdx, rankIdx, rectW, rectH, flipped) {
  const col = flipped ? 8 - fileIdx : fileIdx - 1;
  const row = flipped ? rankIdx - 1 : 8 - rankIdx;
  return { x: (col + 0.5) * (rectW / 8), y: (row + 0.5) * (rectH / 8) };
}

/** Level 1..8 -> {skill, depth, jsce} untuk ketiga engine. */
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
function levelCfg(level) {
  const l = Math.max(1, Math.min(8, parseInt(level, 10) || 4));
  return LEVELS[l];
}

/** Parse kontrol waktu '3|2' -> {baseMin, incSec}. */
function parseTc(tc) {
  const s = String(tc == null ? '5' : tc).trim().toLowerCase().replace(/\s+/g, '');
  if (!s || s.indexOf('d') >= 0) {
    const n = parseFloat(s.replace('d', '')) || 1;
    return { baseMin: n * 24 * 60, incSec: 0, daily: true };
  }
  const parts = s.split('|');
  return {
    baseMin: parseFloat(parts[0]) || 5,
    incSec: parts.length > 1 ? (parseFloat(parts[1]) || 0) : 0,
    daily: false
  };
}

/**
 * Budget mikir engine (detik): sisa/28 + 85% increment, anti-flag.
 * cx: kompleksitas 0.7..1.5. maxThink: batas atas konfigurasi.
 */
function thinkBudget(remaining, incSec, baseMin, cx, maxThink) {
  cx = Math.max(0.7, Math.min(1.5, cx == null ? 1 : cx));
  maxThink = maxThink || 5;
  if (remaining == null) {
    const dflt = baseMin <= 2 ? 0.3 : (baseMin <= 5 ? 0.8 : (baseMin <= 15 ? 1.2 : 2.0));
    return Math.max(0.1, Math.min(dflt * cx, maxThink));
  }
  let budget = remaining / 28 + (incSec || 0) * 0.85;
  if (baseMin <= 2 && !(incSec > 0)) budget = Math.min(budget, remaining / 20);
  budget *= cx;
  budget = Math.max(0.08, Math.min(budget, maxThink));
  const safety = remaining < 10 ? 1.2 : (remaining < 30 ? 0.8 : 0.4);
  return Math.max(0.05, Math.min(budget, remaining - safety));
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    BOOK, stripSan: stripSan, bookPick,
    parseUciInfo, toWhitePov, collectLines, pickVariedMove,
    domPiecesToFen, normPieces, piecesEqual, squareToXY,
    parseTc, thinkBudget, LEVELS, levelCfg
  };
}
