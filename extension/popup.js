'use strict';
/* popup.js — panel kontrol ekstensi. Baca/tulis chrome.storage,
   kirim perintah ke content script di tab aktif. */
const DEFAULTS = {
  running: false, autoColor: 'auto', level: 4, stealth: true,
  varietyMargin: 30, blunderRate: 0.03, autoQueue: true,
  breakMin: 6, breakMax: 18, maxGames: 0, gamesPlayed: 0,
  speed: 'fast', tc: '5', autoResign: false,
  stats: { w: 0, d: 0, l: 0, streak: 0, best: 0 }, hist: []
};

function $(id) { return document.getElementById(id); }

function load() {
  chrome.storage.local.get(DEFAULTS, (v) => {
    const c = Object.assign({}, DEFAULTS, v);
    $('cfg-color').value = c.autoColor;
    $('cfg-level').value = c.level;
    $('cfg-speed').value = c.speed;
    $('cfg-stealth').checked = !!c.stealth;
    $('cfg-queue').checked = !!c.autoQueue;
    $('cfg-resign').checked = !!c.autoResign;
    $('cfg-max').value = c.maxGames;
    renderStatus(c);
  });
}

function renderStatus(c) {
  const s = c.status || {};
  const st = c.stats || DEFAULTS.stats;
  $('status').innerHTML =
    'Status: <b>' + (c.running ? (s.inGame ? 'Bermain' : 'Aktif') : 'Berhenti') + '</b><br>' +
    'Warna: <b>' + (s.myColor === 'w' ? 'Putih' : (s.myColor === 'b' ? 'Hitam' : '—')) + '</b> · ' +
    'Giliran: <b>' + (s.turn === 'w' ? 'Putih' : (s.turn === 'b' ? 'Hitam' : '—')) + '</b><br>' +
    'Eval: <b>' + (s.eval == null ? '—' : (s.eval >= 0 ? '+' : '') + s.eval) + '</b> · ' +
    'Engine: <b>' + (s.engine || '?') + '</b><br>' +
    'Rekor: <b>' + st.w + '/' + st.d + '/' + st.l + '</b> · Game sesi: <b>' + (c.gamesPlayed || 0) + '</b>' +
    (s.lastMove ? '<br>Terakhir: <b>' + s.lastMove + '</b>' : '');
  $('btn-start').disabled = !!c.running;
  $('btn-stop').disabled = !c.running;
}

function sendCmd(cmd) {
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    if (!tabs || !tabs[0]) return;
    chrome.tabs.sendMessage(tabs[0].id, { cmd: cmd }, () => { void chrome.runtime.lastError; });
  });
}

function bind() {
  $('btn-start').addEventListener('click', () => {
    chrome.storage.local.set({ running: true }, () => { sendCmd('start'); load(); });
  });
  $('btn-stop').addEventListener('click', () => {
    chrome.storage.local.set({ running: false }, () => { sendCmd('stop'); load(); });
  });
  $('btn-force').addEventListener('click', () => sendCmd('force'));
  $('btn-sync').addEventListener('click', () => sendCmd('sync'));
  $('btn-resign').addEventListener('click', () => sendCmd('resign'));
  const put = (k, v) => chrome.storage.local.set({ [k]: v });
  $('cfg-color').addEventListener('change', (e) => put('autoColor', e.target.value));
  $('cfg-level').addEventListener('change', (e) => put('level', Math.max(1, Math.min(8, parseInt(e.target.value, 10) || 4))));
  $('cfg-speed').addEventListener('change', (e) => put('speed', e.target.value));
  $('cfg-stealth').addEventListener('change', (e) => put('stealth', e.target.checked));
  $('cfg-queue').addEventListener('change', (e) => put('autoQueue', e.target.checked));
  $('cfg-resign').addEventListener('change', (e) => put('autoResign', e.target.checked));
  $('cfg-max').addEventListener('change', (e) => put('maxGames', Math.max(0, parseInt(e.target.value, 10) || 0)));
  chrome.storage.onChanged.addListener(() => load());
}

if (typeof chrome !== 'undefined' && chrome.storage) {
  document.addEventListener('DOMContentLoaded', () => { bind(); load(); });
}
