'use strict';
/* ============================================================
   background.js — service worker MV3. Tugas:
   1. Pastikan offscreen document (host Stockfish) ada.
   2. Relay pesan content script <-> offscreen.
   ============================================================ */

const OFFSCREEN_PATH = 'offscreen.html';

async function hasOffscreen() {
  try {
    if (chrome.offscreen && chrome.offscreen.hasDocument) {
      return await chrome.offscreen.hasDocument();
    }
    const contexts = await chrome.runtime.getContexts({
      contextTypes: ['OFFSCREEN_DOCUMENT'],
      documentUrls: [chrome.runtime.getURL(OFFSCREEN_PATH)]
    });
    return contexts.length > 0;
  } catch (e) { return false; }
}

async function ensureOffscreen() {
  if (await hasOffscreen()) return true;
  try {
    await chrome.offscreen.createDocument({
      url: OFFSCREEN_PATH,
      reasons: ['WORKERS'],
      justification: 'Menjalankan engine catur Stockfish lokal untuk analisis posisi.'
    });
    return true;
  } catch (e) { return false; }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || !msg.type) return;
  if (msg.type === 'analyze' || msg.type === 'status') {
    (async () => {
      const ok = await ensureOffscreen();
      if (!ok) {
        sendResponse({ ok: false, best: null, lines: [], engine: 'none' });
        return;
      }
      try {
        const res = await chrome.runtime.sendMessage(
          Object.assign({}, msg, { target: 'offscreen' })
        );
        sendResponse(res || { ok: false, best: null, lines: [], engine: 'none' });
      } catch (e) {
        sendResponse({ ok: false, best: null, lines: [], engine: 'none', error: String(e) });
      }
    })();
    return true; // respons async
  }
});

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { OFFSCREEN_PATH };
}
