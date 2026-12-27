# ♚ Catur Lokal — Web Tanpa Server, Tanpa Python

Buka `index.html`, langsung main. Tidak ada `python app.py`, tidak ada
internet wajib, tidak ada akun.

## Cara membuka

| Cara | Engine | Keterangan |
|---|---|---|
| Klik 2x `index.html` (file://) | 🔶 Mode ringan | Chrome memblokir Worker di file://, otomatis fallback |
| Static server / hosting | ⚡ Stockfish 10 | Kekuatan penuh + 3 line analisis |

Static server sekali klik (butuh sekali saja, tanpa Python):

- VS Code → ekstensi **Live Server** → Open
- Atau: `npx serve web`
- Atau hosting gratis: GitHub Pages / Netlify / Cloudflare Pages
  (upload isi folder `web/`)

Semua file engine sudah **dibundel lokal** di `web/vendor/` (tidak perlu
CDN, bisa offline total):

- `chess.min.js` — aturan catur (chess.js 0.10.3)
- `stockfish.js` / `stockfish.wasm.js` / `stockfish.wasm` — Stockfish 10
- `js-chess-engine.min.js` — fallback ringan tanpa Worker

## Fitur

- **Main vs Komputer**: pilih warna (putih/hitam/acak), level 1–8,
  kontrol waktu (∞/1+0/3+2/5+0/10+0) + increment, jam countdown sungguhan.
- **Analisis Bebas**: langkahkan dua sisi, evaluasi otomatis (depth 12,
  3 line), grafik eval, undo, flip, hint 💡, load PGN.
- **Notasi + navigasi**: daftar langkah klik-melompat, tombol ⏮ ◀ ▶ ⏭,
  shortcut ← → Home End, mode tonton dengan tombol ● LIVE
  (langkah baru otomatis memangkas masa depan ala lichess).
- **Setup posisi**: tempel FEN untuk dianalisis atau dimainkan dari situ,
  plus salin FEN.
- **Suara WebAudio**: langkah/makan/skak/rokade/akhir game, tanpa file
  audio, bisa dimatikan.
- **Opening book**: 8 jalur (Italian, Ruy Lopez, Najdorf, French,
  Caro-Kann, London, QGD, KID) dengan variasi acak.
- **Gaya manusia**: variasi langkah + blunder kecil (bisa dimatikan).
- **PGN**: lihat, salin otomatis, unduh `.pgn`.
- **Statistik** W/D/L + streak + riwayat 10 game (klik = buka di analisis),
  tersimpan di `localStorage`.

## Keterbatasan (jujur)

- Engine browser = **Stockfish 10 (2018)**, bukan Stockfish 17 di laptop.
  Masih jauh di atas manusia, tapi analisisnya kalah tajam dari versi bot.
- Mode ringan (file://) = js-chess-engine, kira-kira level klub menengah.
- Tidak ada otomasi chess.com di sini — itu tetap tugas `bot.py`.
