# Design Document: Grandmaster AI UI Multiplatform

## Overview

Fitur ini me-redesign total antarmuka web aplikasi Chess Bot (Flask + Socket.IO) menjadi tampilan "Grandmaster AI" — dark theme premium dengan cyan accent, branding profesional, dan layout responsif yang mendukung mobile, browser desktop, serta native desktop via PyWebView. Backend `app.py` tidak berubah; seluruh perubahan terjadi di layer frontend (`templates/index.html`) dan dua file pendukung desktop (`run_desktop.py`, `requirements-desktop.txt`).

Pendekatan yang dipilih adalah **single-page HTML** (embedded CSS + JS) yang terhubung ke server Flask melalui Socket.IO v4.7.5. Layout menggunakan CSS Grid/Flexbox dengan satu breakpoint utama di 768px untuk switching antara mobile-first dan desktop 2-column.

---

## Architecture Overview

```mermaid
graph TD
    subgraph "Desktop Native"
        RD["run_desktop.py"]
        PW["PyWebView Window\n(Grandmaster AI)"]
    end

    subgraph "Web Browser"
        BR["Chrome / Firefox / Safari / Edge"]
    end

    subgraph "Flask Server (127.0.0.1:5000)"
        APP["app.py\nFlask + Flask-SocketIO"]
        BOT["bot.py\nChessBot (Selenium + Stockfish)"]
        TPL["templates/index.html\n(Single-page UI)"]
    end

    RD -->|"start thread"| APP
    RD -->|"webview.create_window()"| PW
    PW -->|"HTTP GET /"| APP
    BR -->|"HTTP GET /"| APP
    APP -->|"render_template()"| TPL
    APP <-->|"Socket.IO events"| TPL
    APP <-->|"method calls"| BOT
    BOT -->|"socketio_emit_cb()"| APP
```

---

## Data Flow: WebSocket Events → UI Updates

```mermaid
sequenceDiagram
    participant B as bot.py
    participant A as app.py (SocketIO)
    participant UI as index.html (JS)

    Note over B,UI: Startup
    UI->>A: connect
    A->>UI: status_change {status, game_in_progress}
    A->>UI: board_update {fen, turn, current_elo, ...}
    A->>UI: log[] (existing entries)

    Note over B,UI: Game Active
    B->>A: socketio_emit("board_update", payload)
    A->>UI: board_update
    UI->>UI: renderBoard(fen)
    UI->>UI: updateHeader(current_elo, turn)
    UI->>UI: updateLiveMatch(white_player, black_player, eval, depth, time)
    UI->>UI: renderTactical(tactical_opportunities[])
    UI->>UI: updatePlayButton(best_move, bot_status)

    B->>A: socketio_emit("log", entry)
    A->>UI: log {timestamp, emoji, message, level}
    UI->>UI: appendLog() [max 200 entries]

    B->>A: socketio_emit("status_change", {status})
    A->>UI: status_change
    UI->>UI: updateStatusLabel(status)

    Note over B,UI: User Actions
    UI->>A: force_move {move}
    UI->>A: start_bot {game_mode, time_control}
    UI->>A: stop_bot
    UI->>A: pause_bot
    UI->>A: resume_bot
    UI->>A: update_settings {7 fields}
    UI->>A: upload_techniques {filename, content}
    UI->>A: re_sync
    UI->>A: clear_logs
```

---

## File Structure

```
catur/
├── app.py                        # Flask backend (tidak diubah)
├── bot.py                        # ChessBot engine (tidak diubah)
├── run_desktop.py                # NEW: PyWebView launcher
├── requirements-desktop.txt      # NEW: pywebview==4.4.1
└── templates/
    └── index.html                # REDESIGNED: Grandmaster AI UI
```

---

## CSS Design System

### CSS Custom Properties (`:root`)

```css
:root {
    /* Background layers */
    --bg-base:        #0d1117;   /* body background */
    --bg-surface:     #161b22;   /* cards, sidebar, header */
    --bg-elevated:    #1e2832;   /* board dark squares, elevated panels */
    --bg-elevated-2:  #2d3f50;   /* board light squares, hover states */

    /* Accent & semantic colors */
    --accent:         #00d4ff;   /* cyan — CTA, highlights, active states */
    --accent-dim:     rgba(0, 212, 255, 0.15);
    --accent-glow:    rgba(0, 212, 255, 0.3);
    --error:          #ff4d4d;   /* negative eval, error states */
    --success:        #00c853;   /* connected indicator */
    --warning:        #f59e0b;   /* paused state */

    /* Text */
    --text-primary:   #e6edf3;
    --text-muted:     #8b949e;
    --text-dim:       #484f58;

    /* Board */
    --sq-dark:        #1e2832;
    --sq-light:       #2d3f50;

    /* Layout */
    --sidebar-width:  220px;
    --header-height:  56px;
    --bottom-nav-h:   60px;
    --radius:         8px;
    --radius-lg:      12px;

    /* Typography */
    --font-ui:        'Inter', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
    --font-mono:      'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
}
```

### Breakpoints

| Name    | Range          | Layout                                     |
|---------|----------------|--------------------------------------------|
| Mobile  | < 768px        | Single column, bottom nav fixed            |
| Desktop | ≥ 768px        | Sidebar left + 2-column content area       |

---

## Mobile vs Desktop Layout Specs

### Mobile Layout (< 768px)

```
┌─────────────────────────────────────────┐
│  HEADER                                 │
│  ♟ Grandmaster AI          [2850 ELO]  │
│  ● Running                              │
├─────────────────────────────────────────┤
│  LIVE MATCH ANALYSIS                    │
│  Magnus C. vs. DeepBlue v9             │
│  ┌──────────┬──────────┬──────────┐    │
│  │EVAL +1.45│DEPTH  42 │TIME 04:12│    │
│  └──────────┴──────────┴──────────┘    │
├─────────────────────────────────────────┤
│  CHESS BOARD (full width, square)       │
│  ┌─┬─┬─┬─┬─┬─┬─┬─┐                   │
│  │ │ │ │ │ │ │ │ │ 8                  │
│  │ │ │ │ │ │ │ │ │ 7                  │
│  │ │ │ │ │ │ │ │ │ ...                │
│  └─┴─┴─┴─┴─┴─┴─┴─┘                   │
│    a  b  c  d  e  f  g  h             │
│  [Current Position]   [White to move]  │
│  ── Move Indicator (cyan arrow) ────── │
├─────────────────────────────────────────┤
│  [▶ Play e4]              [...]        │
├─────────────────────────────────────────┤
│  TACTICAL OPPORTUNITIES   [3 FOUND]    │
│  ┌───────────────────────────────────┐ │
│  │ MATE IN 4  Qh5+ delivers...  ████│ │
│  │ FORK       Knight attacks...  ███│ │
│  │ PIN        Bishop pins...    ████│ │
│  └───────────────────────────────────┘ │
├─────────────────────────────────────────┤
│  BOTTOM NAV (fixed)                     │
│  [🏠 Home] [📊 Analysis] [🎮 Games] [👤]│
└─────────────────────────────────────────┘
```

**CSS rules for mobile:**
```css
@media (max-width: 767px) {
    .sidebar        { display: none; }
    .bottom-nav     { display: flex; position: fixed; bottom: 0; }
    .content-grid   { display: flex; flex-direction: column; }
    .board-cell     { width: calc((100vw - 32px) / 8); height: calc((100vw - 32px) / 8); }
    .right-panel    { width: 100%; border-left: none; border-top: 1px solid var(--bg-elevated); }
    body            { padding-bottom: var(--bottom-nav-h); }
}
```

### Desktop Layout (≥ 768px)

```
┌────────────┬──────────────────────┬─────────────────────┐
│  SIDEBAR   │  MAIN — LEFT COL     │  MAIN — RIGHT COL   │
│            │                      │                      │
│ 🏠 Home    │  [Chess Board]       │  LIVE MATCH ANALYSIS │
│ 📊 Analysis│  8x8, 60px squares   │  Magnus vs DeepBlue  │
│ 🎮 Games   │                      │  EVAL | DEPTH | TIME │
│ 👤 Profile │  [Current Position]  │                      │
│            │  [White to move]     │  TACTICAL OPPS       │
│  ──────    │  [Move Indicator]    │  ┌─────────────────┐ │
│  EVAL BAR  │                      │  │ MATE IN 4  ████ │ │
│  (vertical)│  [▶ Play e4]  [...]  │  │ FORK       ███  │ │
│            │                      │  │ PIN        ████ │ │
│  ──────    │                      │  └─────────────────┘ │
│ [Start Bot]│                      │                      │
└────────────┴──────────────────────┴─────────────────────┘
```

**CSS rules for desktop:**
```css
@media (min-width: 768px) {
    .bottom-nav     { display: none; }
    .sidebar        { display: flex; width: var(--sidebar-width); position: fixed; left: 0; top: 0; height: 100vh; }
    .app-wrapper    { margin-left: var(--sidebar-width); display: grid; grid-template-columns: 1fr 380px; }
    .board-cell     { width: 60px; height: 60px; }
}
```

---

## Component Breakdown

### 1. Header (`<header>`)

**Elemen:**
- Kiri: `♟ GRANDMASTER AI` (logo teks, font-weight 800, warna `--accent`)
- Tengah: badge ELO `[N] ELO`, badge status bot `● Running / Stopped / Paused`
- Kanan: indikator koneksi (dot hijau/merah), label "Connected" / "Disconnected"

**Socket.IO bindings:**
- `board_update.current_elo` → update teks ELO
- `status_change.status` → update label status + dot color
- `connect` / `disconnect` → toggle connection indicator

**Disconnected banner:** `<div id="disconnect-banner">` — `position: fixed; top: 0; width: 100%; background: var(--error); z-index: 9999;` — ditampilkan saat disconnect, tersembunyi saat reconnect.

---

### 2. Live Match Analysis Section

**Elemen:**
- Label `LIVE MATCH ANALYSIS` (uppercase, letter-spacing)
- Judul pertandingan: `<span id="white-player"> vs. <span id="black-player">`
- Stats bar: 3 kolom flex dengan label EVAL / DEPTH / TIME
  - `<span id="eval-value">` — warna dinamis (`--accent` jika ≥ 0, `--error` jika < 0)
  - `<span id="depth-value">`
  - `<span id="time-value">`

**Socket.IO bindings:**
- `board_update.white_player`, `.black_player` → judul pertandingan
- `board_update.eval` → nilai + warna EVAL
- `board_update.depth` → DEPTH
- `board_update.time` → TIME (format MM:SS)
- `board_update.game_active === false` → tampilkan "Waiting for game..."

---

### 3. Chess Board Component

**Struktur HTML:**
```html
<div id="board-container">
  <div id="move-indicator-svg"></div>  <!-- SVG overlay untuk panah -->
  <div id="chessboard" class="chessboard">
    <!-- 64 .square[data-file][data-rank] generated by JS -->
  </div>
  <div class="board-labels-files"><!-- a–h --></div>
  <div class="board-labels-ranks"><!-- 1–8 --></div>
</div>
<div class="board-footer">
  <span>Current Position</span>
  <span id="turn-label" class="turn-label">White to move</span>
</div>
```

**Rendering:**
- FEN di-parse dengan fungsi JS ringan (tanpa library catur eksternal)
- Unicode pieces: `♙♘♗♖♕♔` (putih) / `♟♞♝♜♛♚` (hitam)
- Square click → tambah class `.highlighted` dengan `background: var(--accent-dim)`
- `best_move` (format UCI e.g. `"e2e4"`) → render panah SVG cyan di overlay

**Socket.IO bindings:**
- `board_update.fen` → `renderBoard(fen)`
- `board_update.turn` → update `#turn-label`
- `board_update.best_move` → `renderMoveIndicator(from, to)` atau sembunyikan
- `board_update.flipped` → `flipBoard()`

---

### 4. Play Control Panel

**Elemen:**
- Tombol utama `<button id="btn-play">` — state machine:
  - `best_move` ada → `▶ Play [move]`, bg `--accent`, kirim `force_move`
  - `best_move` null → `▶ Calculate`, bg `--accent` semi-transparan
  - `bot_status === "paused"` → `▶ Resume`, kirim `resume_bot`
  - `bot_status === "stopped"` → `Start Bot`, kirim `start_bot`
- Tombol `<button id="btn-more">` (`...`) → dropdown: Pause / Resume / Re-sync

**Dropdown menu:**
```html
<div id="more-menu" class="dropdown-menu" hidden>
  <button data-action="pause">⏸ Pause</button>
  <button data-action="resume">▶ Resume</button>
  <button data-action="resync">🔄 Re-sync</button>
</div>
```

---

### 5. Tactical Opportunities Section

**Elemen:**
- Heading `Tactical Opportunities` + badge `<span id="tactic-count">[N] FOUND`
- Container `<div id="tactical-cards">` — daftar kartu
- Setiap kartu:
  ```html
  <div class="tactic-card">
    <span class="tactic-tag">MATE IN 4</span>
    <p class="tactic-desc">Qh5+ delivers checkmate...</p>
    <div class="prob-bar-outer">
      <div class="prob-bar-fill" style="width: 87%"></div>
    </div>
  </div>
  ```
- Tombol `Show More` — muncul jika > 5 item, toggle `.hidden` pada kartu 6+
- Empty state: `<p class="empty-tactical">No tactical opportunities detected</p>`

**Socket.IO binding:** `board_update.tactical_opportunities[]` → rebuild seluruh kartu, reset Show More ke collapsed.

---

### 6. Navigation (Bottom Nav / Sidebar)

**4 item:** Home · Analysis · Games · Profile

**Mobile — Bottom Nav:**
```html
<nav id="bottom-nav">
  <button class="nav-item active" data-section="home">🏠<span>Home</span></button>
  <button class="nav-item" data-section="analysis">📊<span>Analysis</span></button>
  <button class="nav-item" data-section="games">🎮<span>Games</span></button>
  <button class="nav-item" data-section="profile">👤<span>Profile</span></button>
</nav>
```

**Desktop — Sidebar:**
```html
<aside id="sidebar">
  <!-- Identical nav-item elements -->
  <div id="eval-bar-vertical"><!-- vertical fill bar --></div>
  <button id="btn-start-sidebar">▶ Start Bot</button>
</aside>
```

**Section routing (JS):** Klik nav-item → sembunyikan semua `.section-panel`, tampilkan `#section-[name]`, pindahkan `.active` class.

**Active state CSS:**
```css
.nav-item.active { color: var(--accent); font-weight: 700; }
.nav-item.active svg, .nav-item.active .icon { color: var(--accent); }
```

---

### 7. Config Panel (Section: Profile)

**7 field input:**

| Field         | Element              | Default     | Validation              |
|---------------|----------------------|-------------|-------------------------|
| Game Mode     | `<select>`           | `"Rapid"`   | —                       |
| Time Control  | `<input type="text">`| `"10+0"`    | —                       |
| Color         | Toggle button pair   | `"White"`   | —                       |
| Min Delay ms  | `<input type="range">` 0–5000 | 500  | Min ≤ Max               |
| Max Delay ms  | `<input type="range">` 0–5000 | 1500 | Max ≥ Min               |
| Engine Depth  | `<input type="range">` 1–20 | 15     | —                       |
| Speed Mode    | `<select>`           | `"Normal"`  | —                       |

**Save flow:**
1. User klik `Save Settings`
2. Validasi: Min Delay > Max Delay → tampilkan error inline, hentikan pengiriman
3. Kirim `update_settings` dengan payload JSON 7 field
4. Server response `success: true` → toast "Settings saved" selama 2 detik (auto-dismiss)

**Pre-fill:** Data diambil dari field `settings` dalam `board_update` pertama; jika belum ada, gunakan nilai default di atas.

---

### 8. Upload Techniques (Section: Analysis)

**Elemen:**
```html
<div id="upload-section">
  <input type="file" id="file-input" accept=".md,.txt">
  <button id="btn-upload">Upload</button>
  <p id="upload-error" class="error-inline" hidden></p>
  <div id="techniques-badges">
    <!-- badge per item di board_update.techniques.concepts[] -->
  </div>
</div>
```

**Upload flow:**
1. User pilih file → validasi ukuran ≤ 1MB (jika lebih → tampilkan error inline, jangan kirim)
2. Klik Upload → `FileReader.readAsText()` → kirim `upload_techniques {filename, content}`
3. Server emit `techniques_learned {openings, concepts, heuristics}` → tampilkan notifikasi

**Concept badges:**
- `category === "opening"` → `background: #1a3a5c; color: #60a0e0` (biru)
- `category === "tactic"` → `background: #3a2010; color: #e08040` (oranye)
- `category === "endgame"` → `background: #0a2a10; color: #40c060` (hijau)
- Lainnya → `background: var(--bg-elevated); color: var(--text-muted)` (abu-abu)

---

### 9. Log Panel

**Elemen:**
```html
<div id="log-panel">
  <div class="section-header">
    <span>📋 Live Logs</span>
    <button id="btn-clear-logs">CLEAR</button>
  </div>
  <div id="log-container"></div>
</div>
```

**Log entry format:**
```html
<div class="log-entry log-[level]">
  <span class="log-time">HH:MM:SS</span>
  <span class="log-icon">[emoji]</span>
  <span class="log-msg">[message]</span>
</div>
```

**Level → color mapping:**
| Level   | Color            |
|---------|------------------|
| info    | `var(--text-muted)` |
| success | `var(--success)` |
| move    | `var(--accent)`  |
| warn    | `var(--warning)` |
| error   | `var(--error)`   |

**Max entries:** 200. Saat entri ke-201 masuk, hapus entri paling lama (`.log-container.firstChild.remove()`).

---

## Move Indicator Design

Panah dari kotak asal ke kotak tujuan dirender sebagai `<svg>` overlay di atas papan.

```javascript
function renderMoveIndicator(fromUCI, toUCI, boardEl) {
    // fromUCI: "e2", toUCI: "e4" (slice dari best_move "e2e4")
    // Hitung center koordinat piksel dari setiap kotak
    // Render: <line> + <polygon> (arrowhead) dengan stroke="#00d4ff"
    // opacity: 0.85, stroke-width: 3
}
```

Saat `best_move` null/tidak ada: `svg.innerHTML = ""` (kosongkan overlay).

---

## `run_desktop.py` Design

**Tujuan:** Meluncurkan server Flask di background thread lalu membuka window PyWebView native.

### Algoritma

```pascal
PROCEDURE run_desktop()
  BEGIN
    // 1. Import guard: pastikan pywebview tersedia
    TRY
      IMPORT webview
    EXCEPT ImportError AS e
      PRINT TO stderr: "PyWebView initialization failed: " + str(e) + ". Desktop mode unavailable."
      EXIT(1)
    END TRY

    // 2. Start Flask di thread terpisah
    flask_thread ← Thread(target=start_flask, daemon=True)
    flask_thread.start()

    // 3. Poll sampai server siap (max 10 detik)
    url ← "http://127.0.0.1:5000"
    FOR attempt IN range(50):
      TRY
        response ← urllib.request.urlopen(url, timeout=0.2)
        IF response.status == 200 THEN BREAK
      EXCEPT: pass
      END TRY
      time.sleep(0.2)
    END FOR

    // 4. Buat PyWebView window
    TRY
      window ← webview.create_window(
        title     = "Grandmaster AI",
        url       = url,
        width     = 1280,
        height    = 800,
        resizable = True
      )
      webview.start()
    EXCEPT Exception AS e
      PRINT TO stderr: "PyWebView initialization failed: " + str(e) + ". Desktop mode unavailable."
      EXIT(1)
    END TRY
  END

PROCEDURE start_flask()
  BEGIN
    IMPORT app, socketio FROM app
    socketio.run(app, host="127.0.0.1", port=5000, allow_unsafe_werkzeug=True)
  END
```

### Implementasi Python

```python
"""run_desktop.py — PyWebView launcher untuk Grandmaster AI Chess Bot"""

import sys
import time
import threading
import urllib.request

def start_flask():
    from app import app, socketio
    socketio.run(app, host="127.0.0.1", port=5000,
                 allow_unsafe_werkzeug=True, log_output=False)

def wait_for_server(url: str, timeout: float = 10.0) -> bool:
    """Poll server sampai siap atau timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.3):
                return True
        except Exception:
            time.sleep(0.2)
    return False

def main():
    try:
        import webview
    except ImportError as e:
        print(f"PyWebView initialization failed: {e}. Desktop mode unavailable.",
              file=sys.stderr)
        sys.exit(1)

    # Start Flask server di daemon thread
    flask_thread = threading.Thread(target=start_flask, daemon=True)
    flask_thread.start()

    url = "http://127.0.0.1:5000"
    if not wait_for_server(url):
        print("PyWebView initialization failed: Flask server did not start. "
              "Desktop mode unavailable.", file=sys.stderr)
        sys.exit(1)

    try:
        webview.create_window(
            title="Grandmaster AI",
            url=url,
            width=1280,
            height=800,
            resizable=True,
            min_size=(375, 600)
        )
        webview.start()
    except Exception as e:
        print(f"PyWebView initialization failed: {e}. Desktop mode unavailable.",
              file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
```

### `requirements-desktop.txt`

```
pywebview==4.4.1
```

---

## WebSocket Event Reference

### Events Diterima dari Server (`on(...)`)

| Event          | Payload Fields                                                                                     | UI Handler                                      |
|----------------|----------------------------------------------------------------------------------------------------|-------------------------------------------------|
| `board_update` | `fen`, `turn`, `game_in_progress`, `is_my_turn`, `flipped`, `target_elo`, `current_elo`, `techniques.concepts` | `handleBoardUpdate(data)` — orkestrasi semua update |
| `log`          | `timestamp`, `emoji`, `message`, `level`                                                           | `appendLog(entry)`                              |
| `status_change`| `status`, `game_in_progress`                                                                       | `updateBotStatus(data)`                         |

**Extended `board_update` fields** (UI menghandle jika hadir, gracefully ignore jika tidak):

| Field                    | Tipe          | UI Target                            |
|--------------------------|---------------|--------------------------------------|
| `current_elo`            | int           | Header ELO badge                     |
| `turn`                   | `"white"`/`"black"` | Turn label, header badge          |
| `best_move`              | string (UCI)  | Play button label, move indicator    |
| `bot_status`             | string        | Play button state                    |
| `white_player`           | string        | Match title                          |
| `black_player`           | string        | Match title                          |
| `eval`                   | float         | EVAL value + color                   |
| `depth`                  | int           | DEPTH value                          |
| `time`                   | string MM:SS  | TIME value                           |
| `game_active`            | bool          | "Waiting for game..." fallback       |
| `tactical_opportunities` | array         | Tactical cards rebuild               |
| `settings`               | object        | Config panel pre-fill                |
| `techniques.concepts`    | array         | Concept badges di Analysis section   |

### Events Dikirim ke Server (`emit(...)`)

| Event               | Payload                                              | Trigger                          |
|---------------------|------------------------------------------------------|----------------------------------|
| `start_bot`         | `{game_mode, time_control, target_elo}`              | Tombol Start Bot                 |
| `stop_bot`          | `{}`                                                 | Dropdown menu → Stop             |
| `pause_bot`         | `{}`                                                 | Dropdown menu → Pause            |
| `resume_bot`        | `{}`                                                 | Dropdown / Play button (paused)  |
| `force_move`        | `{move: "e2e4"}`                                     | Tombol `▶ Play [move]`          |
| `re_sync`           | `{}`                                                 | Dropdown menu → Re-sync          |
| `update_settings`   | `{game_mode, time_control, color, min_delay, max_delay, engine_depth, speed_mode}` | Save Settings button |
| `upload_techniques` | `{filename: string, content: string}`                | Upload button                    |
| `clear_logs`        | `{}`                                                 | CLEAR button di log panel        |

---

## Error Handling & Edge Cases

| Kondisi                                  | Behavior                                                              |
|------------------------------------------|-----------------------------------------------------------------------|
| `current_elo === 0` atau tidak hadir     | Tampilkan "— ELO"                                                     |
| `white_player` / `black_player` kosong  | Tampilkan "Unknown" untuk field yang kosong                           |
| `game_active === false`                  | Tampilkan "Waiting for game..." di area judul pertandingan            |
| `best_move` null / tidak hadir           | Tombol "▶ Calculate", sembunyikan move indicator                     |
| `tactical_opportunities` kosong/tidak ada| Tampilkan "No tactical opportunities detected", sembunyikan kartu    |
| Min Delay > Max Delay saat save          | Error inline, jangan kirim `update_settings`                         |
| File upload > 1MB                        | Error inline "File too large (max 1MB)", jangan kirim                |
| WebSocket disconnect                     | Banner merah "Disconnected", auto-reconnect setiap 3 detik (Socket.IO built-in) |
| WebSocket reconnect                      | Hapus banner, tampilkan "Connected"                                   |
| PyWebView import error                   | Print ke stderr + exit(1)                                             |
| Flask tidak siap dalam 10 detik          | Print ke stderr + exit(1)                                             |

---

## Testing Strategy

### Unit Testing Approach

Fungsi JavaScript murni dapat diuji secara terisolasi:
- `parseFEN(fen)` → validasi 64 squares + giliran
- `formatEval(value)` → sign prefix dan warna
- `formatTime(seconds)` → format MM:SS
- `renderMoveIndicator(from, to)` → koordinat SVG
- `validateSettings(settings)` → min/max delay constraint

### Property-Based Testing

**Library:** fast-check (JavaScript)

```javascript
// Property: parseFEN selalu menghasilkan array 64 elemen
fc.property(fc.constantFrom(...validFENStrings), (fen) => {
    const board = parseFEN(fen);
    return board.length === 64;
});

// Property: formatEval selalu mengembalikan string dengan prefiks +/-
fc.property(fc.float({min: -20, max: 20}), (val) => {
    const result = formatEval(val);
    return typeof result === 'string' && (result.startsWith('+') || result.startsWith('-') || result === '0.00');
});

// Property: validateSettings menolak min > max
fc.property(
    fc.integer({min: 1, max: 5000}),
    fc.integer({min: 1, max: 5000}),
    (min, max) => {
        const result = validateSettings({min_delay: min, max_delay: max});
        if (min > max) return result.valid === false;
        return result.valid === true;
    }
);
```

### Integration Testing

- Koneksi Socket.IO end-to-end dengan Flask dev server
- Verify `board_update` dari server me-trigger render ulang papan
- Verify `force_move` emit sampai ke `handle_force_move` di `app.py`

---

## Performance Considerations

- **Board render:** Gunakan `innerHTML` rebuild hanya saat FEN benar-benar berubah (bandingkan dengan lastFEN sebelum render)
- **Log DOM:** Hapus node tertua satu per satu saat > 200 entries; hindari rebuild seluruh log list
- **Tactical cards:** Ganti seluruh `innerHTML` container pada setiap `board_update` (data biasanya kecil ≤ 5 item)
- **SVG arrow:** Satu elemen SVG overlay, update `innerHTML` saja (bukan recreate element)
- **Socket.IO:** Gunakan `transports: ['websocket']` untuk menghindari polling fallback di PyWebView

---

## Security Considerations

- Socket.IO server menggunakan `cors_allowed_origins="*"` — acceptable karena server hanya bind ke `127.0.0.1` (localhost), tidak exposed ke jaringan
- `FileReader.readAsText()` berjalan sepenuhnya di client; konten dikirim ke server hanya via Socket.IO ke localhost
- Input dari server diperlakukan sebagai data (bukan HTML); gunakan `textContent` bukan `innerHTML` untuk pesan log dan nama player
- Untuk field yang menampilkan nilai numerik (ELO, eval, depth), parse dan format ulang di JS daripada langsung inject ke DOM

---

## Dependencies

| Dependency                     | Versi    | Cara Muat                          | Digunakan Untuk                   |
|--------------------------------|----------|------------------------------------|-----------------------------------|
| Socket.IO client               | 4.7.5    | CDN (`cdnjs.cloudflare.com`)       | WebSocket ke Flask                |
| Inter font                     | —        | Google Fonts CDN (dengan fallback) | Tipografi UI utama                |
| JetBrains Mono font            | —        | Google Fonts CDN (dengan fallback) | Log panel, nilai monospace        |
| pywebview                      | 4.4.1    | `pip install -r requirements-desktop.txt` | Desktop native window    |
| Flask, Flask-SocketIO          | existing | `app.py` (tidak diubah)           | Backend server                    |

Tidak ada JavaScript library tambahan (chart, chess engine, framework) — seluruh logika board rendering menggunakan vanilla JS.

---

## Architecture

Lihat bagian **Architecture Overview** dan **Data Flow: WebSocket Events → UI Updates** di atas untuk diagram lengkap.

Ringkasan: single-page HTML (`templates/index.html`) terhubung ke Flask + Flask-SocketIO via Socket.IO v4.7.5. PyWebView (`run_desktop.py`) membungkus server Flask menjadi window native desktop. Tidak ada perubahan pada `app.py` atau `bot.py`.

---

## Components and Interfaces

Lihat bagian **Component Breakdown** di atas untuk detail setiap komponen berikut interface HTML/JS-nya:
- Header
- Live Match Analysis Section
- Chess Board Component
- Play Control Panel
- Tactical Opportunities Section
- Navigation (Bottom Nav / Sidebar)
- Config Panel
- Upload Techniques
- Log Panel

---

## Data Models

### `board_update` Payload (dari server)

```typescript
interface BoardUpdate {
    fen: string;                          // FEN string posisi papan
    turn: "white" | "black";             // Giliran bermain
    game_in_progress: boolean;
    is_my_turn: boolean;
    flipped: boolean;                     // Apakah papan di-flip
    target_elo: number;                   // Target ELO (0 = disabled)
    current_elo: number;                  // ELO saat ini
    techniques: {
        concepts: TechniqueConcept[];
        openings: Opening[];
        piece_values: Record<string, number>;
        heuristics: Record<string, number>;
    };
    // Extended fields (optional, UI gracefully handles absence):
    best_move?: string;                   // UCI format e.g. "e2e4"
    bot_status?: "running" | "paused" | "stopped";
    white_player?: string;
    black_player?: string;
    eval?: number;                        // Evaluation score (pawn units)
    depth?: number;                       // Engine search depth
    time?: string;                        // Format "MM:SS"
    game_active?: boolean;
    tactical_opportunities?: TacticalOpportunity[];
    settings?: BotSettings;
}

interface TacticalOpportunity {
    tag: string;                          // e.g. "MATE IN 4", "FORK"
    description: string;                  // max 80 chars
    success_rate: number;                 // 0–100
}

interface TechniqueConcept {
    name: string;
    category: "opening" | "tactic" | "endgame" | string;
    level: string;
    desc: string;
}

interface BotSettings {
    game_mode: string;
    time_control: string;
    color: "White" | "Black";
    min_delay: number;                    // ms, 0–5000
    max_delay: number;                    // ms, 0–5000
    engine_depth: number;                 // 1–20
    speed_mode: string;
}
```

### `status_change` Payload

```typescript
interface StatusChange {
    status: "Running" | "Stopped" | "Paused";
    game_in_progress: boolean;
}
```

### `log` Payload

```typescript
interface LogEntry {
    timestamp: string;   // "HH:MM:SS"
    emoji: string;       // e.g. "✅", "❌", "⚠️"
    message: string;
    level: "info" | "success" | "error" | "warn" | "move";
}
```

### UI State Model (JavaScript)

```typescript
interface UIState {
    connected: boolean;
    lastBoardUpdate: BoardUpdate | null;
    currentSection: "home" | "analysis" | "games" | "profile";
    showMoreTactics: boolean;           // false = collapsed (max 5)
    selectedSquare: string | null;      // e.g. "e4"
    settingsDirty: boolean;
    uploadError: string | null;
    settingsError: string | null;
}
```

---

## Correctness Properties

### Property 1: ELO Display Consistency

**Validates: Requirements 1.3**

Untuk setiap `board_update` yang diterima, nilai yang ditampilkan di header HARUS sama persis dengan `current_elo` dari payload (atau "—" jika 0 / tidak hadir).

```javascript
// fast-check property test
fc.property(fc.integer({min: 0, max: 9999}), (elo) => {
    handleBoardUpdate({ current_elo: elo });
    const displayed = document.getElementById('elo-display').textContent;
    if (elo === 0) return displayed === '— ELO';
    return displayed === `${elo} ELO`;
});
```

### Property 2: Board Faithfulness

**Validates: Requirements 3.4**

Untuk setiap FEN valid yang diterima, jumlah piece yang dirender pada DOM HARUS sama dengan jumlah piece dalam FEN.

```javascript
fc.property(fc.constantFrom(...VALID_FEN_SAMPLES), (fen) => {
    renderBoard(fen);
    const rendered = document.querySelectorAll('.board-piece').length;
    const expected = countPiecesInFEN(fen);
    return rendered === expected;
});
```

### Property 3: Tactical Count Accuracy

**Validates: Requirements 5.1**

Badge `[N] FOUND` HARUS selalu sama dengan `tactical_opportunities.length` dari `board_update` terbaru.

```javascript
fc.property(fc.array(fc.record({
    tag: fc.string(), description: fc.string(), success_rate: fc.integer({min:0, max:100})
}), {maxLength: 10}), (tactics) => {
    handleBoardUpdate({ tactical_opportunities: tactics });
    const badge = parseInt(document.getElementById('tactic-count').textContent);
    return badge === tactics.length;
});
```

### Property 4: Settings Validation Invariant

**Validates: Requirements 9.5**

`update_settings` TIDAK BOLEH dikirim ke server jika `min_delay > max_delay`.

```javascript
fc.property(
    fc.integer({min: 0, max: 5000}),
    fc.integer({min: 0, max: 5000}),
    (min, max) => {
        let emitted = false;
        socket.on('update_settings', () => { emitted = true; });
        submitSettings({ min_delay: min, max_delay: max });
        if (min > max) return emitted === false;
        return true; // valid case: may or may not emit depending on other state
    }
);
```

### Property 5: Log Cap

**Validates: Requirements 8.3**

Jumlah entri di log container TIDAK BOLEH melebihi 200 pada waktu kapanpun.

```javascript
fc.property(fc.array(fc.record({
    timestamp: fc.string(), emoji: fc.string(), message: fc.string(), level: fc.string()
}), {minLength: 1, maxLength: 500}), (entries) => {
    entries.forEach(e => appendLog(e));
    return document.querySelectorAll('#log-container .log-entry').length <= 200;
});
```

### Property 6: Play Button State Exclusivity

**Validates: Requirements 4.1, 4.2, 4.5, 4.6**

Pada waktu kapanpun, tombol play HARUS berada di tepat satu dari empat state yang valid.

```javascript
const VALID_STATES = ['▶ Calculate', /^▶ Play [a-h][1-8]/, '▶ Resume', 'Start Bot'];
fc.property(fc.record({
    best_move: fc.option(fc.string()),
    bot_status: fc.constantFrom('running', 'paused', 'stopped')
}), (data) => {
    handleBoardUpdate(data);
    const label = document.getElementById('btn-play').textContent.trim();
    return VALID_STATES.some(s => s instanceof RegExp ? s.test(label) : label === s);
});
```

---

## Error Handling

| Kondisi                                  | Behavior                                                              |
|------------------------------------------|-----------------------------------------------------------------------|
| `current_elo === 0` atau tidak hadir     | Tampilkan "— ELO"                                                     |
| `white_player` / `black_player` kosong  | Tampilkan "Unknown" untuk field yang kosong                           |
| `game_active === false`                  | Tampilkan "Waiting for game..." di area judul pertandingan            |
| `best_move` null / tidak hadir           | Tombol "▶ Calculate", sembunyikan move indicator                     |
| `tactical_opportunities` kosong/tidak ada| Tampilkan "No tactical opportunities detected"                       |
| Min Delay > Max Delay saat save          | Error inline di bawah slider, jangan kirim `update_settings`         |
| File upload > 1MB                        | Error inline "File too large (max 1MB)", jangan kirim                |
| WebSocket disconnect                     | Banner merah "Disconnected", auto-reconnect tiap 3 detik             |
| WebSocket reconnect                      | Hapus banner, tampilkan kembali "Connected"                          |
| PyWebView import error                   | Print ke stderr: "PyWebView initialization failed: [err]. Desktop mode unavailable." + exit(1) |
| Flask tidak siap dalam 10 detik          | Print ke stderr + exit(1)                                            |
