"""run_desktop.py — Instant-Open Silent PyWebView Launcher dengan Loading Screen.

Fitur:
- 100% bebas jendela terminal/CMD di Windows (patch CREATE_NO_WINDOW sejak startup).
- Saat di-klik 2x, jendela aplikasi langsung terbuka (<0.3 dtk) menampilkan layar
  Loading App yang halus & elegan sembari server Flask + Dual-Stockfish dimuat di background.
- Anti layar hitam: memverifikasi kesehatan HTTP 200 di port 5000 (pindah otomatis ke
  5001+ jika port 5000 macet), lalu berpindah mulus ke halaman Pilih Mode.
"""
import json
import os
import sys
import time
import socket
import subprocess
import threading
import traceback
import urllib.parse
import urllib.request


def _install_no_console_patch():
    """Pastikan semua proses anak di Windows (Stockfish, ChromeDriver, helper CLI)
    tidak pernah membuka jendela terminal/CMD hitam (tanpa mempengaruhi GUI Chrome)."""
    if os.name != "nt":
        return
    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    new_con = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
    if not getattr(subprocess.Popen, "_gmai_no_win_patched", False):
        _orig_popen_init = subprocess.Popen.__init__

        def _silent_popen_init(self, *args, **kwargs):
            flags = kwargs.get("creationflags", 0) or 0
            if not (flags & new_con):
                kwargs["creationflags"] = flags | no_win
            return _orig_popen_init(self, *args, **kwargs)

        subprocess.Popen.__init__ = _silent_popen_init
        subprocess.Popen._gmai_no_win_patched = True
    try:
        import asyncio.windows_utils as _awu
        if hasattr(_awu, "Popen") and not getattr(_awu.Popen, "_gmai_no_win_patched", False):
            _orig_awu_init = _awu.Popen.__init__

            def _silent_awu_init(self, *args, **kwargs):
                flags = kwargs.get("creationflags", 0) or 0
                if not (flags & new_con):
                    kwargs["creationflags"] = flags | no_win
                return _orig_awu_init(self, *args, **kwargs)

            _awu.Popen.__init__ = _silent_awu_init
            _awu.Popen._gmai_no_win_patched = True
    except Exception:
        pass


_install_no_console_patch()


def _base_dir():
    """Folder EXE (frozen) atau folder script (source)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


_STDOUT_IS_LOG = False


def _init_silent_streams():
    """Saat jalan via pythonw/pyw (tanpa console), sys.stdout/stderr bernilai None.
    Redirect ke grandmaster_debug.log agar Flask/Werkzeug/print tidak error."""
    global _STDOUT_IS_LOG
    try:
        log_path = os.path.join(_base_dir(), "grandmaster_debug.log")
        if sys.stdout is None:
            sys.stdout = open(log_path, "a", encoding="utf-8", buffering=1)
            _STDOUT_IS_LOG = True
        if sys.stderr is None:
            sys.stderr = open(log_path, "a", encoding="utf-8", buffering=1)
    except Exception:
        try:
            devnull = open(os.devnull, "w")
            if sys.stdout is None:
                sys.stdout = devnull
            if sys.stderr is None:
                sys.stderr = devnull
        except Exception:
            pass


def _log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    if _STDOUT_IS_LOG:
        try:
            print(line, flush=True)
            return
        except Exception:
            pass
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        with open(os.path.join(_base_dir(), "grandmaster_debug.log"),
                  "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _popup(title, msg):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, str(msg), str(title), 0x40)
    except Exception:
        pass


def _fast_saved_token():
    """Baca token langsung dari .gmai_token (0ms, tanpa import app dulu)."""
    tok = os.environ.get("GMAI_TOKEN", "").strip()
    if tok:
        return tok
    try:
        with open(os.path.join(_base_dir(), ".gmai_token"), "r", encoding="utf-8") as f:
            parts = f.read().strip().split()
            if parts and len(parts[0]) >= 20:
                return parts[0]
    except Exception:
        pass
    return None


def _dashboard_url(port: int):
    tok = _fast_saved_token()
    if not tok:
        app_mod = sys.modules.get("app")
        if app_mod is not None:
            tok = str(getattr(app_mod, "AUTH_TOKEN", "") or "")
    if tok:
        return f"http://127.0.0.1:{port}?token={urllib.parse.quote(tok, safe='')}"
    return f"http://127.0.0.1:{port}"


_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_healthy(port: int, timeout: float = 0.25) -> bool:
    """Cek cepat (<250ms, tanpa Windows proxy lookup) apakah server Grandmaster AI membalas HTTP 200."""
    url = _dashboard_url(port)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "GrandmasterAI-Health"})
        with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
            if resp.status == 200:
                body = resp.read(4096).decode("utf-8", errors="ignore")
                return "Grandmaster AI" in body
    except Exception:
        pass
    return False


def _can_bind(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _choose_port():
    """Return (port, already_healthy).
    - Jika 5000 bebas -> pakai 5000.
    - Jika 5000 sedang hidup & sehat merespons HTTP 200 Grandmaster AI -> pakai ulang 5000.
    - Jika 5000 macet (proses zombie / dipakai app lain) -> cari port bebas 5001..5030!
    """
    if _can_bind(5000):
        return 5000, False
    if _http_healthy(5000, timeout=0.45):
        return 5000, True
    for candidate in range(5001, 5031):
        if _can_bind(candidate):
            _log(f"Port 5000 sibuk/macet — otomatis pindah ke port sehat {candidate}")
            return candidate, False
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    free_port = s.getsockname()[1]
    s.close()
    return free_port, False


_desktop_window = None


def _clean_shutdown():
    """Hentikan bot/browser (jika sudah ter-import), tutup jendela, dan akhiri proses bersih."""
    try:
        _app_mod = sys.modules.get("app")
        if _app_mod is not None and getattr(_app_mod, "bot", None) is not None:
            _app_mod.bot.stop()
    except Exception:
        pass
    try:
        if _desktop_window is not None:
            _desktop_window.destroy()
    except Exception:
        pass
    os._exit(0)


def start_flask(port: int):
    try:
        os.environ["PORT"] = str(port)
        import app as _app_mod
        _app_mod.APP_SHUTDOWN_HOOK = _clean_shutdown
        _app_mod.socketio.run(
            _app_mod.app,
            host="127.0.0.1",
            port=port,
            allow_unsafe_werkzeug=True,
            log_output=False,
        )
    except Exception:
        _log("FLASK GAGAL START:\n" + traceback.format_exc())


_LOADING_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Grandmaster AI — Memuat</title>
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%; height: 100%;
    background: #f6f7f5;
    color: #111827;
    font-family: 'Segoe UI', 'Inter', system-ui, -apple-system, sans-serif;
    -webkit-font-smoothing: antialiased;
    overflow: hidden;
  }
  body {
    display: flex;
    align-items: center;
    justify-content: center;
    background:
      radial-gradient(640px 420px at 50% 35%, rgba(4, 99, 77, 0.08), transparent 70%),
      #f6f7f5;
    transition: opacity 0.22s ease;
  }
  body.fade-out { opacity: 0; }
  .loader-card {
    width: min(90vw, 410px);
    background: #ffffff;
    border: 1px solid #cdd3cc;
    border-radius: 16px;
    padding: 36px 32px 30px;
    text-align: center;
    box-shadow: 0 2px 6px rgba(17, 24, 39, 0.04), 0 18px 46px rgba(17, 24, 39, 0.07);
    animation: cardIn 0.3s cubic-bezier(.2,.8,.2,1) both;
  }
  @keyframes cardIn {
    from { opacity: 0; transform: translateY(8px) scale(0.99); }
    to   { opacity: 1; transform: translateY(0) scale(1); }
  }
  .logo-wrap {
    position: relative;
    width: 66px; height: 66px;
    margin: 0 auto 20px;
    display: flex; align-items: center; justify-content: center;
  }
  .logo-ring {
    position: absolute; inset: -6px;
    border-radius: 18px;
    border: 2px solid rgba(4, 99, 77, 0.25);
    animation: ringPulse 1.8s ease-out infinite;
  }
  @keyframes ringPulse {
    0%   { transform: scale(0.94); opacity: 0.9; }
    100% { transform: scale(1.16); opacity: 0; }
  }
  .logo-box {
    width: 66px; height: 66px;
    border-radius: 14px;
    background: #04634d;
    color: #ffffff;
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 10px 24px rgba(4, 99, 77, 0.24);
    position: relative; z-index: 2;
  }
  .logo-box svg { width: 32px; height: 32px; fill: currentColor; }
  .title {
    font-size: 1.28rem;
    font-weight: 800;
    letter-spacing: -0.3px;
    color: #111827;
  }
  .subtitle {
    margin-top: 5px;
    font-family: 'Consolas', 'JetBrains Mono', monospace;
    font-size: 0.68rem;
    font-weight: 600;
    letter-spacing: 1.4px;
    text-transform: uppercase;
    color: #6b7280;
  }
  .bar-wrap {
    margin-top: 26px;
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: #f2f4f1;
    border: 1px solid #e1e4df;
    overflow: hidden;
    position: relative;
  }
  .bar-fill {
    height: 100%;
    width: 14%;
    border-radius: 999px;
    background: linear-gradient(90deg, #04634d, #0d9488, #04634d);
    background-size: 200% 100%;
    animation: shimmer 1.6s linear infinite;
    transition: width 0.35s cubic-bezier(.2,.8,.2,1);
  }
  @keyframes shimmer {
    0%   { background-position: 100% 0; }
    100% { background-position: -100% 0; }
  }
  .status-row {
    margin-top: 13px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 0.76rem;
    color: #374151;
  }
  .status-text {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-weight: 500;
  }
  .spinner {
    width: 13px; height: 13px;
    border-radius: 50%;
    border: 2px solid #d1d5db;
    border-top-color: #04634d;
    animation: spin 0.75s linear infinite;
    flex-shrink: 0;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  .pct {
    font-family: 'Consolas', 'JetBrains Mono', monospace;
    font-weight: 700;
    font-size: 0.74rem;
    color: #04634d;
  }
  .err-box {
    display: none;
    margin-top: 16px;
    padding: 11px 13px;
    border-radius: 9px;
    background: #fef2f2;
    border: 1px solid #f5bcbc;
    color: #b91c1c;
    font-size: 0.75rem;
    line-height: 1.45;
    text-align: left;
  }
  .err-box.show { display: block; }
  .foot {
    margin-top: 22px;
    font-family: 'Consolas', 'JetBrains Mono', monospace;
    font-size: 0.66rem;
    color: #6b7280;
  }
</style>
</head>
<body>
  <div class="loader-card">
    <div class="logo-wrap">
      <div class="logo-ring"></div>
      <div class="logo-box"><svg viewBox="0 0 24 24"><path d="M12 2a1.2 1.2 0 0 1 1.2 1.2V4.5h1.5a1 1 0 1 1 0 2h-1.5v1.3c2.3.5 4.2 2.4 4.2 5 0 1.8-.9 3.4-2.1 4.4l.7 2.8H8l.7-2.8C7.5 16.2 6.6 14.6 6.6 12.8c0-2.6 1.9-4.5 4.2-5V6.5H9.3a1 1 0 1 1 0-2h1.5V3.2A1.2 1.2 0 0 1 12 2ZM6 21a1 1 0 0 1 1-1h10a1 1 0 1 1 0 2H7a1 1 0 0 1-1-1Z"/></svg></div>
    </div>
    <div class="title">GRANDMASTER AI</div>
    <div class="subtitle">SUPER-GM CHESS SUITE</div>

    <div class="bar-wrap">
      <div class="bar-fill" id="bar-fill"></div>
    </div>
    <div class="status-row">
      <span class="status-text"><span class="spinner" id="load-spin"></span><span id="load-msg">Membuka aplikasi…</span></span>
      <span class="pct" id="load-pct">12%</span>
    </div>
    <div class="err-box" id="err-box"></div>
    <div class="foot">Dual-Stockfish Pre-Thinking · Mode Senyap Aktif</div>
  </div>
<script>
  window.__setProgress = function(pct, msg) {
    var b = document.getElementById('bar-fill');
    var p = document.getElementById('load-pct');
    var m = document.getElementById('load-msg');
    if (b) b.style.width = Math.max(8, Math.min(100, pct)) + '%';
    if (p) p.textContent = Math.round(pct) + '%';
    if (m && msg) m.textContent = msg;
  };
  window.__showError = function(msg) {
    var e = document.getElementById('err-box');
    var s = document.getElementById('load-spin');
    if (s) s.style.display = 'none';
    if (e) { e.textContent = msg; e.classList.add('show'); }
  };
</script>
</body>
</html>
"""


def _ui_progress(win, pct: int, msg: str):
    try:
        win.evaluate_js(f"window.__setProgress && window.__setProgress({int(pct)}, {json.dumps(str(msg))});")
    except Exception:
        pass


def _ui_error(win, msg: str):
    try:
        win.evaluate_js(f"window.__showError && window.__showError({json.dumps(str(msg))});")
    except Exception:
        pass


def _ensure_window_visible(win):
    """Pastikan jendela PyWebView selalu tampil di depan layar (kebal SW_HIDE)."""
    try:
        win.show()
    except Exception:
        pass
    try:
        win.restore()
    except Exception:
        pass
    try:
        win.on_top = True
        time.sleep(0.05)
        win.on_top = False
    except Exception:
        pass


def _boot_and_load(win, port: int, already_up: bool, t0: float):
    """Tunggu server Flask (yang sudah mulai paralel) siap HTTP 200 sembari update progress bar, lalu buka dashboard."""
    _ensure_window_visible(win)
    _ui_progress(win, 28, "Menjalankan server & Dual-Stockfish…")

    if not already_up:
        deadline = time.monotonic() + 20.0
        pct = 38
        ready = False
        while time.monotonic() < deadline:
            if _http_healthy(port, timeout=0.25):
                ready = True
                break
            elapsed = time.monotonic() - t0
            if elapsed < 1.2:
                pct = min(64, pct + 5)
                _ui_progress(win, pct, "Memuat Stockfish Super-GM…")
            elif elapsed < 3.0:
                pct = min(84, pct + 3)
                _ui_progress(win, pct, "Menyiapkan papan & pre-thinking…")
            else:
                pct = min(93, pct + 1)
                _ui_progress(win, pct, "Menghubungkan ke server lokal…")
            time.sleep(0.08)

        if not ready:
            _log(f"Flask tidak merespon HTTP 200 di port {port} dalam 20 detik.")
            _ui_progress(win, 100, "Gagal memuat server")
            _ui_error(win, f"Server lokal tidak merespons di port {port}. Tutup aplikasi dan cek grandmaster_debug.log.")
            return
    else:
        _ui_progress(win, 75, "Menyambung ke server aktif…")

    url = _dashboard_url(port)
    _log(f"Server OK: {url}")
    _ui_progress(win, 100, "Siap! Membuka pilihan mode…")

    # Tampilkan loading screen minimal ~0.75 detik agar transisi halus & terasa responsif
    remain = 0.75 - (time.monotonic() - t0)
    if remain > 0:
        time.sleep(remain)

    try:
        win.evaluate_js("document.body.classList.add('fade-out');")
        time.sleep(0.16)
    except Exception:
        pass

    try:
        win.load_url(url)
    except Exception as e:
        _log(f"win.load_url gagal: {e}")


def _serve_via_browser(port: int, start_server: bool = False):
    if start_server:
        threading.Thread(target=start_flask, args=(port,), daemon=True).start()
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        if _http_healthy(port, timeout=0.25):
            break
        time.sleep(0.1)
    url = _dashboard_url(port)
    _log(f"Fallback browser: {url}")
    try:
        import webbrowser
        webbrowser.open(url)
    except Exception:
        pass
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


def main():
    global _desktop_window
    _init_silent_streams()
    _log("=== Grandmaster AI starting ===")
    t0 = time.monotonic()

    # Mulai pilih port & hidupkan Flask SECARA PARALEL dengan inisialisasi jendela PyWebView
    # sehingga loading 2x lebih cepat dan bebas macet proxy!
    port, already_up = _choose_port()
    if not already_up:
        threading.Thread(target=start_flask, args=(port,), daemon=True).start()

    try:
        import webview
        _log("pywebview OK")
    except Exception as e:
        _log(f"pywebview import gagal: {e}\n{traceback.format_exc()}")
        _serve_via_browser(port, start_server=False)
        return

    try:
        win = webview.create_window(
            title="Grandmaster AI",
            html=_LOADING_HTML,
            width=1280,
            height=800,
            resizable=True,
            min_size=(375, 600),
            background_color="#f6f7f5",
        )
        _desktop_window = win
        webview.start(func=_boot_and_load, args=(win, port, already_up, t0))
        _clean_shutdown()
    except Exception as e:
        _log(f"webview.start gagal: {e}\n{traceback.format_exc()}")
        _serve_via_browser(port, start_server=False)


if __name__ == "__main__":
    main()
