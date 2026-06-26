# Implementation Plan: Grandmaster AI UI Multiplatform

## Overview
Implementasi redesign total `templates/index.html` menjadi tampilan "Grandmaster AI" dengan dark theme, cyan accent, layout responsif (mobile + desktop), WebSocket integration, serta dua file pendukung desktop (`run_desktop.py`, `requirements-desktop.txt`). Backend `app.py` dan `bot.py` tidak diubah.

## Task Dependency Graph

```json
{
  "waves": [
    { "wave": 1, "tasks": ["1"] },
    { "wave": 2, "tasks": ["2", "3", "4", "6", "7", "8"] },
    { "wave": 3, "tasks": ["5", "9", "10", "11"] },
    { "wave": 4, "tasks": ["12"] },
    { "wave": 5, "tasks": ["13"] },
    { "wave": 6, "tasks": ["14", "15"] }
  ]
}
```

## Tasks

- [x] 1. Setup CSS Design System & HTML Skeleton
  - [x] 1.1 Tulis deklarasi `:root` dengan semua CSS custom properties: background layers (`--bg-base: #0d1117`, `--bg-surface: #161b22`, `--bg-elevated: #1e2832`, `--bg-elevated-2: #2d3f50`), accent colors (`--accent: #00d4ff`, `--accent-dim`, `--accent-glow`, `--error: #ff4d4d`, `--success: #00c853`, `--warning: #f59e0b`), text (`--text-primary: #e6edf3`, `--text-muted: #8b949e`, `--text-dim: #484f58`), board (`--sq-dark: #1e2832`, `--sq-light: #2d3f50`), dan layout (`--sidebar-width: 220px`, `--header-height: 56px`, `--bottom-nav-h: 60px`, `--radius: 8px`, `--radius-lg: 12px`)
  - [x] 1.2 Tambahkan `@import` atau `<link>` Google Fonts untuk Inter (weights 300â€“800) dan JetBrains Mono (weights 400â€“700) dengan fallback lengkap sesuai spec (`--font-ui` dan `--font-mono`)
  - [x] 1.3 Tulis reset CSS (`*, box-sizing: border-box; margin: 0; padding: 0`) dan base `body` styles: `background: var(--bg-base)`, `color: var(--text-primary)`, `font-family: var(--font-ui)`, `min-height: 100vh`, `overflow-x: hidden`
  - [x] 1.4 Definisikan HTML skeleton utama: `<header>`, `<div class="app-wrapper">` yang berisi `<aside id="sidebar">`, `<main class="content-grid">` (left col + right col), dan `<nav id="bottom-nav">`; tambahkan `<div id="disconnect-banner" hidden>`
  - [x] 1.5 Definisikan dua breakpoint utama dalam komentar CSS: Mobile `< 768px` (single column, bottom nav) dan Desktop `â‰¥ 768px` (sidebar + 2-column grid)
  - **Referensi:** Requirement 1.1, 1.5; Design "CSS Design System", "Breakpoints"

- [x] 2. Header Component
  - [x] 2.1 Implementasikan struktur HTML header: sisi kiri (simbol â™Ÿ + teks "GRANDMASTER AI" dengan font-weight 800 dan warna `--accent`), tengah (badge `<span id="elo-badge">â€” ELO</span>` dan badge status bot `<span id="status-badge">`), kanan (dot indikator koneksi + label "Connected"/"Disconnected")
  - [x] 2.2 Styling header: `height: var(--header-height)`, `background: var(--bg-surface)`, `border-bottom: 1px solid var(--bg-elevated)`, flexbox justify-content space-between, `z-index: 100`, `position: sticky; top: 0`
  - [x] 2.3 Implementasikan JS handler `updateELO(elo)`: jika `elo === 0` atau falsy â†’ tampilkan "â€” ELO", else â†’ tampilkan `[N] ELO`; dipanggil saat `board_update.current_elo` diterima
  - [x] 2.4 Implementasikan JS handler `updateBotStatus(status)`: update teks di `#status-badge` menjadi "Running"/"Stopped"/"Paused" + ubah warna dot (hijau/merah/kuning) sesuai status; dipanggil saat `status_change` diterima
  - [x] 2.5 Implementasikan disconnect banner: `#disconnect-banner` fixed di `top: 0`, full width, `background: var(--error)`, `z-index: 9999`; tampil saat `socket.on('disconnect')`, hilang saat `socket.on('connect')`; koneksi indicator di header ikut toggle
  - **Referensi:** Requirement 1.2, 1.3, 1.6, 8.1, 8.4, 8.5, 8.6; Design "Header Component"

- [x] 3. Live Match Analysis Section
  - [x] 3.1 Implementasikan HTML section: label `LIVE MATCH ANALYSIS` uppercase, elemen judul `<span id="white-player"> vs. <span id="black-player">`, dan stats bar 3 kolom dengan `<span id="eval-value">`, `<span id="depth-value">`, `<span id="time-value">`
  - [x] 3.2 Styling stats bar: CSS grid 3 kolom equal-width, setiap kolom berisi label uppercase kecil (EVAL/DEPTH/TIME) + nilai angka dengan `font-family: var(--font-mono)`, font-weight bold
  - [x] 3.3 Implementasikan JS `updateLiveMatch(data)`: update `#white-player` dan `#black-player` dari `data.white_player` / `data.black_player`; fallback ke "Unknown" jika kosong/tidak hadir; jika `data.game_active === false` atau tidak hadir, tampilkan "Waiting for game..." pada area judul
  - [x] 3.4 Implementasikan JS `updateStatsBar(eval, depth, time)`: set `#eval-value` dengan prefiks "+" jika â‰¥ 0, warna `--accent`; jika < 0, warna `--error`; set `#depth-value` integer; set `#time-value` format MM:SS
  - [x] 3.5 Wire handler ke `socket.on('board_update', handleBoardUpdate)` â€” pastikan `updateLiveMatch` dan `updateStatsBar` dipanggil setiap kali event diterima
  - **Referensi:** Requirement 2.1â€“2.7; Design "Live Match Analysis Section"

- [x] 4. Chess Board Component
  - [x] 4.1 Implementasikan fungsi JS `parseFEN(fen)`: parse string FEN menjadi array 64 elemen (index 0 = a8, index 63 = h1); return null jika FEN tidak valid; tidak menggunakan library catur eksternal
  - [x] 4.2 Implementasikan fungsi JS `renderBoard(fen)`: hanya re-render jika FEN berbeda dari `lastFEN`; generate 64 elemen `<div class="square [light|dark]-sq" data-file data-rank>` dengan piece Unicode (â™™â™˜â™—â™–â™•â™” putih, â™Ÿâ™žâ™â™œâ™›â™š hitam) dalam `<span class="board-piece">`; ukuran piece â‰¥ 70% lebar kotak
  - [x] 4.3 Tambahkan label koordinat: `<div class="board-labels-files">` (aâ€“h) di bawah papan dan `<div class="board-labels-ranks">` (8â€“1) di sisi kiri; keduanya selalu visible
  - [x] 4.4 Implementasikan click handler pada kotak: klik kotak berisi piece â†’ tambah class `.highlighted` (background `var(--accent-dim)`); klik kotak lain atau area luar â†’ hapus semua `.highlighted`
  - [x] 4.5 Tambahkan board footer: label statis "Current Position" + `<span id="turn-label">` yang menampilkan "White to move" / "Black to move" dengan warna `--accent` berdasarkan `board_update.turn`
  - [x] 4.6 Styling board: kotak `--sq-dark: #1e2832`, `--sq-light: #2d3f50`; wrap board dalam `<div id="board-container" style="position: relative">` untuk SVG overlay; tambahkan `<svg id="move-indicator-svg">` sebagai first child
  - **Referensi:** Requirement 3.1â€“3.8; Design "Chess Board Component"

- [x] 5. Move Indicator (SVG Arrow Overlay)
  - [x] 5.1 Implementasikan fungsi JS `squareToPixel(squareName, boardEl)`: konversi nama kotak UCI (contoh: "e2") ke koordinat pixel center; kalkulasi berdasarkan posisi `data-file` dan `data-rank` dari elemen board
  - [x] 5.2 Implementasikan fungsi JS `renderMoveIndicator(fromUCI, toUCI)`: hitung koordinat center dari dan ke; render `<line>` + `<polygon>` arrowhead di `#move-indicator-svg` dengan `stroke="#00d4ff"`, `opacity: 0.85`, `stroke-width: 3`; SVG di-set `position: absolute; top: 0; left: 0; pointer-events: none; width: 100%; height: 100%`
  - [x] 5.3 Implementasikan logic: jika `board_update.best_move` hadir dan bukan null/kosong â†’ panggil `renderMoveIndicator(best_move.slice(0,2), best_move.slice(2,4))`; jika null/tidak hadir â†’ kosongkan `svg.innerHTML = ""`
  - **Referensi:** Requirement 3.5, 3.6; Design "Move Indicator Design"

- [x] 6. Play Control Panel
  - [x] 6.1 Implementasikan HTML: `<button id="btn-play">` (tombol utama) + `<button id="btn-more">` (tombol "...") + `<div id="more-menu" class="dropdown-menu" hidden>` dengan tiga item: `data-action="pause"`, `data-action="resume"`, `data-action="resync"`
  - [x] 6.2 Implementasikan state machine JS `updatePlayButton(data)`:
    - `bot_status === "paused"` â†’ label "â–¶ Resume", kirim `resume_bot` saat klik
    - `bot_status === "stopped"` â†’ label "Start Bot", kirim `start_bot` saat klik
    - `best_move` hadir & bukan null â†’ label "â–¶ Play [move]", bg `--accent`, kirim `force_move {move}` dalam â‰¤ 500ms saat klik
    - otherwise â†’ label "â–¶ Calculate", bg `--accent` semi-transparan, disabled atau no-op saat klik
  - [x] 6.3 Implementasikan dropdown "..." toggle: klik `#btn-more` â†’ toggle `hidden` pada `#more-menu`; klik di luar â†’ tutup; item Pause â†’ emit `pause_bot`; Resume â†’ emit `resume_bot`; Re-sync â†’ emit `re_sync`
  - [x] 6.4 Styling tombol utama: full-width atau fixed-width, `border-radius: var(--radius)`, transition warna halus; dropdown absolute-positioned di bawah `#btn-more`, `background: var(--bg-surface)`, `border: 1px solid var(--bg-elevated)`
  - **Referensi:** Requirement 4.1â€“4.6; Design "Play Control Panel"

- [x] 7. Tactical Opportunities Section
  - [x] 7.1 Implementasikan HTML skeleton: heading "Tactical Opportunities" + `<span id="tactic-count">0 FOUND</span>` + `<div id="tactical-cards">` + `<p id="empty-tactical">No tactical opportunities detected</p>` (default visible) + `<button id="btn-show-more" hidden>Show More</button>`
  - [x] 7.2 Implementasikan fungsi JS `renderTacticalCards(opportunities)`: jika array kosong/tidak hadir â†’ tampilkan `#empty-tactical`, sembunyikan `#tactical-cards` dan `#btn-show-more`; else â†’ sembunyikan `#empty-tactical`, render kartu
  - [x] 7.3 Setiap kartu berisi: `<span class="tactic-tag">` (uppercase string tipe taktik), `<p class="tactic-desc">` (description max 80 char, truncate dengan ellipsis), dan probability bar `<div class="prob-bar-outer"><div class="prob-bar-fill" style="width:[rate]%"></div></div>` warna fill `--accent`
  - [x] 7.4 Implementasikan "Show More" logic: jika `opportunities.length > 5` â†’ render 5 pertama, tampilkan `#btn-show-more`; klik â†’ tampilkan semua kartu tersisa, sembunyikan tombol; reset ke collapsed setiap kali `board_update` diterima
  - [x] 7.5 Update `#tactic-count` badge dengan nilai `opportunities.length` setiap rebuild; styling badge: small font, background `var(--bg-elevated)`, border-radius pill
  - **Referensi:** Requirement 5.1â€“5.6; Design "Tactical Opportunities Section"

- [x] 8. Bottom Navigation & Sidebar
  - [x] 8.1 Implementasikan HTML bottom nav `<nav id="bottom-nav">`: 4 item `<button class="nav-item" data-section="[name]">` dengan ikon Unicode/SVG + `<span>` label; urutan: Home (ðŸ ), Analysis (ðŸ“Š), Games (ðŸŽ®), Profile (ðŸ‘¤)
  - [x] 8.2 Implementasikan HTML sidebar `<aside id="sidebar">`: item nav identik dengan bottom nav (ikon + label) + `<div id="eval-bar-vertical">` (vertical eval fill bar) + `<button id="btn-start-sidebar">â–¶ Start Bot</button>` di bagian bawah
  - [x] 8.3 Implementasikan section panels: 4 `<section class="section-panel" id="section-[name]">` â€” `section-home` (default visible), `section-analysis`, `section-games`, `section-profile`; semua hidden kecuali yang active
  - [x] 8.4 Implementasikan JS `navigateTo(sectionName)`: sembunyikan semua `.section-panel`; tampilkan `#section-[sectionName]`; pindahkan class `.active` ke nav-item yang diklik; sinkronisasi state antara bottom-nav dan sidebar
  - [x] 8.5 Styling bottom-nav: `position: fixed; bottom: 0; left: 0; right: 0; height: var(--bottom-nav-h); background: var(--bg-surface); border-top: 1px solid var(--bg-elevated); display: flex; z-index: 50`; item active: `color: var(--accent); font-weight: 700`
  - [x] 8.6 Styling sidebar: `width: var(--sidebar-width); background: var(--bg-surface); border-right: 1px solid var(--bg-elevated); position: fixed; left: 0; top: 0; height: 100vh; display: flex; flex-direction: column`; item active identik dengan bottom-nav active
  - [x] 8.7 Load awal: panggil `navigateTo('home')` saat `DOMContentLoaded`
  - **Referensi:** Requirement 6.1â€“6.6; Design "Navigation (Bottom Nav / Sidebar)"

- [x] 9. Config Panel / Profile Section
  - [x] 9.1 Implementasikan HTML form di `#section-profile`: 7 field â€” Game Mode `<select id="cfg-game-mode">`, Time Control `<input type="text" id="cfg-time-control">`, Color `<div id="cfg-color">` (dua tombol toggle "White"/"Black"), Min Delay `<input type="range" id="cfg-min-delay" min="0" max="5000">`, Max Delay `<input type="range" id="cfg-max-delay" min="0" max="5000">`, Engine Depth `<input type="range" id="cfg-engine-depth" min="1" max="20">`, Speed Mode `<select id="cfg-speed-mode">`; tambahkan `<button id="btn-save-settings">Save Settings</button>` + `<p id="cfg-error" hidden class="error-inline">` + `<div id="toast-saved" hidden>`
  - [x] 9.2 Implementasikan pre-fill: saat `board_update` pertama diterima dengan field `settings`, isi semua 7 field dari data tersebut; jika tidak hadir, gunakan defaults (Game Mode="Rapid", Time Control="10+0", Color="White", Min Delay=500, Max Delay=1500, Engine Depth=15, Speed Mode="Normal")
  - [x] 9.3 Implementasikan validasi save: klik "Save Settings" â†’ cek `min_delay > max_delay` â†’ jika true: tampilkan `#cfg-error` dengan teks "Min delay cannot be greater than max delay", jangan emit; jika false: sembunyikan error, emit `update_settings` dengan payload 7 field
  - [x] 9.4 Implementasikan toast: saat server response `success: true` â†’ tampilkan `#toast-saved` dengan teks "Settings saved", auto-dismiss setelah 2000ms via `setTimeout`
  - [x] 9.5 Styling: setiap field group punya `<label>` uppercase kecil + nilai current di samping slider (update live via `oninput`); color toggle pair: dua `<button>` side-by-side, yang active mendapat border `--accent`
  - **Referensi:** Requirement 9.1â€“9.5; Design "Config Panel (Section: Profile)"

- [x] 10. Upload Techniques / Analysis Section
  - [x] 10.1 Implementasikan HTML di `#section-analysis`: `<input type="file" id="file-input" accept=".md,.txt">`, label deskriptif, `<button id="btn-upload">Upload</button>`, `<p id="upload-error" class="error-inline" hidden></p>`, `<div id="techniques-badges"></div>`
  - [x] 10.2 Implementasikan upload flow JS: klik `#btn-upload` â†’ ambil file dari `#file-input` â†’ cek size â‰¤ 1.048.576 bytes (jika lebih: tampilkan `#upload-error` "File too large (max 1MB)", return) â†’ `FileReader.readAsText()` â†’ saat `onload`: emit `upload_techniques {filename: file.name, content: e.target.result}`
  - [x] 10.3 Implementasikan handler `socket.on('techniques_learned', data)`: tampilkan notifikasi (toast atau inline) "Techniques learned! [openings] openings, [concepts] concepts, [heuristics] heuristics."
  - [x] 10.4 Implementasikan `renderConceptBadges(concepts)`: untuk setiap item di `board_update.techniques.concepts`: `category === "opening"` â†’ bg `#1a3a5c` color `#60a0e0`; `"tactic"` â†’ bg `#3a2010` color `#e08040`; `"endgame"` â†’ bg `#0a2a10` color `#40c060`; lainnya â†’ bg `var(--bg-elevated)` color `var(--text-muted)`; inject ke `#techniques-badges`
  - [x] 10.5 Tambahkan visual styling area upload: border dashed, icon upload, teks "Choose .md or .txt file"; sembunyikan `#upload-error` setiap kali file baru dipilih
  - **Referensi:** Requirement 10.1â€“10.5; Design "Upload Techniques (Section: Analysis)"

- [x] 11. Log Panel
  - [x] 11.1 Implementasikan HTML `#log-panel` di `#section-home` (atau bagian kanan desktop): section header dengan label "ðŸ“‹ Live Logs" + `<button id="btn-clear-logs">CLEAR</button>`; `<div id="log-container"></div>` dengan `overflow-y: auto`, `font-family: var(--font-mono)`, `font-size: 0.75rem`
  - [x] 11.2 Implementasikan fungsi JS `appendLog(entry)`: buat `<div class="log-entry log-[level]">` berisi `<span class="log-time">HH:MM:SS</span>`, `<span class="log-icon">[entry.emoji]</span>`, `<span class="log-msg">[entry.message]</span>`; gunakan `textContent` (bukan innerHTML) untuk `log-msg` dan `log-time`; scroll container ke bawah setelah append
  - [x] 11.3 Implementasikan max entries 200: setelah append, jika `#log-container.children.length > 200` â†’ hapus `firstChild` satu per satu sampai 200; jangan rebuild seluruh list
  - [x] 11.4 Level color mapping via CSS class: `.log-info .log-msg { color: var(--text-muted) }`, `.log-success .log-msg { color: var(--success) }`, `.log-move .log-msg { color: var(--accent) }`, `.log-warn .log-msg { color: var(--warning) }`, `.log-error .log-msg { color: var(--error); font-weight: 600 }`
  - [x] 11.5 Wire ke socket: `socket.on('log', appendLog)` dan emit `clear_logs` saat klik `#btn-clear-logs` (lalu kosongkan `#log-container`)
  - **Referensi:** Requirement 8.3; Design "Log Panel"

- [x] 12. WebSocket Integration (Socket.IO Client)
  - [x] 12.1 Inisialisasi Socket.IO: `const socket = io({ transports: ['websocket'] })` dalam blok `DOMContentLoaded`; pastikan script Socket.IO v4.7.5 di-load dari CDN sebelum block JS utama
  - [x] 12.2 Implementasikan master handler `handleBoardUpdate(data)` yang memanggil: `renderBoard(data.fen)`, `updateHeader(data.current_elo, data.turn)`, `updateLiveMatch(data)`, `updateStatsBar(data.eval, data.depth, data.time)`, `renderMoveIndicator(...)`, `renderTacticalCards(data.tactical_opportunities)`, `updatePlayButton(data)`, `renderConceptBadges(data.techniques?.concepts)`, `prefillConfig(data.settings)` â€” setiap sub-call gracefully handle field yang tidak hadir
  - [x] 12.3 Register semua event listeners:
    - `socket.on('connect', ...)` â†’ sembunyikan disconnect banner, tampilkan "Connected"
    - `socket.on('disconnect', ...)` â†’ tampilkan disconnect banner
    - `socket.on('board_update', handleBoardUpdate)`
    - `socket.on('log', appendLog)`
    - `socket.on('status_change', updateBotStatus)`
    - `socket.on('techniques_learned', handleTechniquesLearned)`
  - [x] 12.4 Implementasikan semua emit calls dengan payload yang benar:
    - `start_bot {game_mode, time_control, target_elo}`
    - `stop_bot {}`
    - `pause_bot {}`
    - `resume_bot {}`
    - `force_move {move: string}`
    - `re_sync {}`
    - `update_settings {game_mode, time_control, color, min_delay, max_delay, engine_depth, speed_mode}`
    - `upload_techniques {filename, content}`
    - `clear_logs {}`
  - [x] 12.5 Pastikan koneksi berhasil dalam â‰¤ 2 detik setelah `DOMContentLoaded`; tampilkan indikator "Connected" berwarna `--success` saat connect; Socket.IO auto-reconnect setiap 3 detik adalah bawaan library (tidak perlu kode tambahan)
  - **Referensi:** Requirement 8.1â€“8.6; Design "WebSocket Event Reference", "Data Flow"

- [x] 13. Responsive Layout (CSS Breakpoints)
  - [x] 13.1 Implementasikan media query Mobile `@media (max-width: 767px)`: `.sidebar { display: none }`, `.bottom-nav { display: flex }`, `.content-grid { display: flex; flex-direction: column }`, `.board-cell` width = `calc((100vw - 32px) / 8)`, `.right-panel { width: 100%; border-left: none; border-top: 1px solid var(--bg-elevated) }`, `body { padding-bottom: var(--bottom-nav-h) }`
  - [x] 13.2 Implementasikan media query Desktop `@media (min-width: 768px)`: `.bottom-nav { display: none }`, `.sidebar { display: flex; position: fixed; left: 0; top: 0; height: 100vh }`, `.app-wrapper { margin-left: var(--sidebar-width); display: grid; grid-template-columns: 1fr 380px }`, `.board-cell { width: 60px; height: 60px }`
  - [x] 13.3 Pastikan layout mobile mengikuti urutan vertikal yang benar: header â†’ live match â†’ papan catur â†’ panel kontrol â†’ tactical opportunities â†’ (log panel) â†’ bottom nav
  - [x] 13.4 Pastikan tidak ada horizontal scroll pada viewport â‰¥ 320px; gunakan `max-width: 100%` dan `overflow-x: hidden` pada semua container utama
  - [x] 13.5 Validasi visual di viewport 375px (mobile), 768px (breakpoint), dan 1280px (desktop) â€” dokumentasikan minimal dalam komentar HTML
  - **Referensi:** Requirement 7.1â€“7.4; Design "Mobile vs Desktop Layout Specs"

- [x] 14. run_desktop.py (PyWebView Launcher)
  - [x] 14.1 Buat file `run_desktop.py` di root project (`D:\game ngeselin\catur\run_desktop.py`) dengan docstring dan semua import yang dibutuhkan (`sys`, `time`, `threading`, `urllib.request`)
  - [x] 14.2 Implementasikan fungsi `start_flask()`: import `app` dan `socketio` dari `app.py` (lazy import di dalam fungsi) dan panggil `socketio.run(app, host="127.0.0.1", port=5000, allow_unsafe_werkzeug=True, log_output=False)`
  - [x] 14.3 Implementasikan fungsi `wait_for_server(url, timeout=10.0)`: poll `urllib.request.urlopen(url, timeout=0.3)` setiap 0.2 detik sampai sukses atau timeout; return `True` jika berhasil, `False` jika timeout
  - [x] 14.4 Implementasikan fungsi `main()`:
    - Import guard: `try: import webview except ImportError as e: print(f"PyWebView initialization failed: {e}. Desktop mode unavailable.", file=sys.stderr); sys.exit(1)`
    - Start Flask di daemon thread: `threading.Thread(target=start_flask, daemon=True).start()`
    - Poll server: jika `wait_for_server` return False â†’ print error + `sys.exit(1)`
    - Create window: `webview.create_window(title="Grandmaster AI", url=url, width=1280, height=800, resizable=True, min_size=(375, 600))`
    - `webview.start()` dalam try/except Exception â†’ print error + `sys.exit(1)`
  - [x] 14.5 Tambahkan guard `if __name__ == "__main__": main()` di akhir file
  - **Referensi:** Requirement 7.5, 7.6, 7.8; Design "`run_desktop.py` Design"

- [x] 15. requirements-desktop.txt
  - [x] 15.1 Buat file `requirements-desktop.txt` di root project (`D:\game ngeselin\catur\requirements-desktop.txt`) dengan satu entri: `pywebview==4.4.1`
  - **Referensi:** Requirement 7.7; Design "`requirements-desktop.txt`"


## Notes

- **Urutan implementasi yang disarankan:** 1 â†’ 2â€“8 (paralel) â†’ 9â€“11 (paralel) â†’ 12 â†’ 13 â†’ 14â€“15
- **File yang dimodifikasi:** `templates/index.html` (utama); `run_desktop.py` dan `requirements-desktop.txt` (baru)
- **File yang TIDAK diubah:** `app.py`, `bot.py` â€” seluruh perubahan di layer frontend
- **Socket.IO version:** v4.7.5 dari CDN `cdnjs.cloudflare.com`, load via `<script>` sebelum JS utama
- **Fonts:** Google Fonts CDN (Inter + JetBrains Mono); pastikan ada `preconnect` hint untuk performa
- **FEN parsing:** Vanilla JS tanpa library catur eksternal; bandingkan `lastFEN` sebelum re-render board
- **Security:** Gunakan `textContent` (bukan `innerHTML`) untuk semua data dari server (log messages, player names, eval values) agar terhindar dari XSS injection
- **Performance:** Log panel max 200 entries â€” hapus `firstChild` satu per satu, jangan rebuild seluruh list; board hanya re-render saat FEN berubah
- **PyWebView:** Versi di-pin ke `4.4.1` di `requirements-desktop.txt`; error handling wajib print ke `stderr` + `exit(1)`

