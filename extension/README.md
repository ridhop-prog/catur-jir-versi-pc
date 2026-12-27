# ♚ Grandmaster AI Autoplay — Ekstensi Chrome (Tanpa Python)

Auto-play chess.com **tanpa server Python, tanpa Selenium**.
Engine Stockfish 10 dibundel lokal, jalan di browser.

## Cara pasang (2 menit)

1. Buka `chrome://extensions` → aktifkan **Developer mode**.
2. **Load unpacked** → pilih folder `extension/`.
3. Buka `chess.com/play/online`, login akun **cadangan**.
4. Klik ikon ♞ → **Start**.

## Cara kerja

- **Content script** (`content.js`): baca bidak dari DOM chess.com
  (`.piece.square-XY`), sinkron ke mesin catur, deteksi giliran dari
  perubahan DOM, klik kotak tujuan dengan jitter + jeda manusiawi,
  baca jam, klik antrian game baru.
- **Engine** (`offscreen.html/js` + `vendor/stockfish.*`): Stockfish 10
  dalam Web Worker via offscreen document (MV3-compliant), protokol UCI,
  MultiPV 3 + Skill Level, fallback js-chess-engine bila Worker gagal.
- **Background** (`background.js`): relay pesan + jaga offscreen hidup.
- **Popup**: start/stop/force/sync/resign, warna, level 1–8, kecepatan,
  stealth, auto-antri, auto-resign, max game/sesi, rekor W/D/L.

## Kejujuran soal deteksi (PENTING)

1. **Klik sintetis terdeteksi.** Ekstensi mengklik via `dispatchEvent`
   (`isTrusted=false`). Chess.com *bisa* membedakan ini dari klik manusia
   atau input Selenium. Ini jejak paling jelas — stealth timing/variasi
   hanya menyamarkan perilaku, bukan jejak teknis ini.
2. **Korelasi engine tetap ada**, dikurangi via variasi langkah + blunder
   kecil + floor waktu mikir (bisa dimatikan, tapi makin berisiko).
3. **Pakai akun cadangan.** Anggap banned itu soal waktu, bukan soal
   bisa/tidak. Jangan grinding puluhan game/hari, jangan 100% winrate.

Tidak ada `chrome.debugger` (yang memunculkan banner kuning) — trade-off
sadar demi UX, dengan konsekuensi poin 1 di atas.

## File

| File | Peran |
|---|---|
| `manifest.json` | Manifest V3 |
| `content.js` | Autoplay di halaman chess.com |
| `offscreen.html/js` | Host engine Stockfish |
| `background.js` | Relay + offscreen lifecycle |
| `shared.js` | Logika murni (book/UCI/variety/FEN/waktu) |
| `popup.html/js` | Panel kontrol |
| `vendor/` | chess.js, stockfish (3 file), js-chess-engine |
