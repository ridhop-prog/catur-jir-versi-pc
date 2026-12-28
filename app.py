"""
Chess Bot Web Dashboard - app.py
Flask Web Dashboard to monitor and control the Chess Bot.
Provides high-fidelity real-time telemetry, configuration tuning, and interactive control.

Keamanan anti-takeover:
- Semua akses (HTTP + WebSocket) wajib token akses (env GMAI_TOKEN, atau acak tiap start).
- SECRET_KEY acak tiap start (atau via env SECRET_KEY) — bukan hardcoded.
- CORS hanya untuk origin lokal, bukan "*".
- Debug Werkzeug MATI secara default (nyalakan via DEBUG=1 khusus development).
- Semua konfigurasi dari klien di-whitelist + clamp; upload dibatasi; aksi penting di-rate-limit.
"""

import sys
import os
import re
import hmac
import time
import secrets
from collections import deque, defaultdict
from functools import wraps
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit, disconnect
from bot import ChessBot

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['MAX_CONTENT_LENGTH'] = 512 * 1024  # batasi body HTTP (512 KB)

# ---------- Token akses dashboard ----------
# Tetapkan token tetap untuk HP/EXE via:  $env:GMAI_TOKEN="rahasia-panjang"  (PowerShell)
# Kalau tidak di-set: token dibaca dari file .gmai_token (dibuat otomatis),
# sehingga TETAP SAMA antar restart — tab/bookmark lama tidak basi.
# Hapus file .gmai_token untuk reset token.
def _token_file_path():
    try:
        if getattr(sys, "frozen", False):
            base = os.path.dirname(sys.executable)
        else:
            base = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base = os.getcwd()
    return os.path.join(base, ".gmai_token")

def _read_saved_token():
    try:
        with open(_token_file_path(), "r", encoding="utf-8") as f:
            parts = f.read().strip().split()
    except Exception:
        return None
    if parts and len(parts[0]) >= 20:
        return parts[0]
    return None

def _save_token(tok):
    try:
        with open(_token_file_path(), "w", encoding="utf-8") as f:
            f.write(tok)
        try:
            os.chmod(_token_file_path(), 0o600)
        except Exception:
            pass
    except Exception:
        pass

_TOKEN_FILE = _token_file_path()
if os.environ.get("GMAI_TOKEN"):
    AUTH_TOKEN = os.environ["GMAI_TOKEN"]
    _TOKEN_GENERATED = False
else:
    AUTH_TOKEN = _read_saved_token() or secrets.token_urlsafe(24)
    _save_token(AUTH_TOKEN)
    _TOKEN_GENERATED = True

def _token_ok(tok):
    try:
        return bool(tok) and hmac.compare_digest(str(tok), AUTH_TOKEN)
    except Exception:
        return False

def _http_token_ok():
    tok = request.args.get('token') or request.headers.get('X-Auth-Token')
    if not tok:
        ah = request.headers.get('Authorization', '')
        if ah.lower().startswith('bearer '):
            tok = ah[7:].strip()
    return _token_ok(tok)

# ---------- CORS ketat: hanya origin lokal ----------
def _local_cors_origins():
    try:
        _port = int(os.environ.get("PORT", "5000"))
    except (ValueError, TypeError):
        _port = 5000
    hosts = {"127.0.0.1", "localhost"}
    try:
        import socket as _s
        _lip = _s.gethostbyname(_s.gethostname())
        if _lip:
            hosts.add(_lip)
    except Exception:
        pass
    return ["http://%s:%d" % (h, _port) for h in hosts]

socketio = SocketIO(app, cors_allowed_origins=_local_cors_origins(), async_mode='threading')

# ---------- Auth state koneksi Socket.IO ----------
_authed_sids = set()

def _authed(fn):
    """Tolak event dari socket yang belum lolos token."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if request.sid not in _authed_sids:
            try:
                disconnect()
            except Exception:
                pass
            return {'success': False, 'message': 'Unauthorized: token akses tidak valid.'}
        return fn(*args, **kwargs)
    return wrapper

@socketio.on('disconnect')
def handle_disconnect(*args):
    try:
        _authed_sids.discard(request.sid)
    except Exception:
        pass

# ---------- Rate limit sederhana (in-memory) ----------
_rate_buckets = defaultdict(deque)

def _throttle_ok(key, limit, window_sec):
    if len(_rate_buckets) > 10000:
        _rate_buckets.clear()
    now = time.monotonic()
    dq = _rate_buckets[key]
    while dq and now - dq[0] > window_sec:
        dq.popleft()
    if len(dq) >= limit:
        return False
    dq.append(now)
    return True

def _throttled(name, limit, window_sec):
    """Return dict error jika melewati batas, else None."""
    try:
        sid = request.sid
    except Exception:
        sid = request.remote_addr if request else '?'
    if not _throttle_ok("%s:%s" % (sid, name), limit, window_sec):
        return {'success': False, 'message': 'Terlalu sering — coba lagi sebentar.'}
    return None

# ---------- Validasi konfigurasi dari klien (whitelist + clamp) ----------
_TC_RE = re.compile(r'^[0-9][0-9\|\+\.\: ]{0,15}$')
_CFG_ENUMS = {
    'game_mode': {'online', 'computer', 'coach', 'friend'},
    'color': {'auto', 'white', 'black'},
    'my_color': {'auto', 'white', 'black'},
    'flipped_board': {'auto', 'yes', 'no'},
    'speed_mode': {'gm_byone', 'human', 'fast', 'turbo', 'instant'},
    'opening_repertoire': {'auto', 'alien', 'london', 'fried_liver', 'vienna', 'stafford', 'kings_gambit', 'smith_morra', 'queens_gambit', 'none'},
    'arrow_mode': {'all', 'best'},
    'arrow_size': {'small', 'medium', 'large'},
}
_CFG_INT = {
    'engine_depth': (1, 28),
    'target_elo': (0, 3500),
    'max_games_session': (0, 500),
    'variety_margin': (0, 150),
}
_CFG_FLOAT = {
    'min_delay': (0.0, 10.0),
    'max_delay': (0.0, 10.0),
    'blunder_rate': (0.0, 0.2),
    'break_min': (0.0, 120.0),
    'break_max': (0.0, 180.0),
    'resign_threshold': (-1000.0, 1000.0),
}
_CFG_BOOL = {
    'auto_play', 'engine_only_mode', 'auto_premove', 'auto_resign',
    'auto_draw_accept', 'stealth_mode', 'blitz_2800_mode', 'turbochess_enabled',
    'show_arrows', 'show_arrow_pct', 'prethinking_enabled',
}

def _clamp_num(v, lo, hi, cast):
    try:
        n = cast(v)
    except (ValueError, TypeError):
        return None
    try:
        if n != n or n in (float('inf'), float('-inf')):
            return None
    except Exception:
        return None
    return max(lo, min(hi, n))

def sanitize_config(data):
    """Whitelist + clamp. Key tak dikenal / nilai jahat dibuang diam-diam."""
    clean = {}
    if not isinstance(data, dict):
        return clean
    for k, allowed in _CFG_ENUMS.items():
        if k in data:
            v = str(data[k]).strip().lower()
            if v in allowed:
                clean[k] = v
    if 'time_control' in data:
        v = str(data['time_control']).strip()
        if _TC_RE.match(v):
            clean['time_control'] = v
    for k, (lo, hi) in _CFG_INT.items():
        if k in data:
            n = _clamp_num(data[k], lo, hi, int)
            if n is not None:
                clean[k] = n
    for k, (lo, hi) in _CFG_FLOAT.items():
        if k in data:
            n = _clamp_num(data[k], lo, hi, float)
            if n is not None:
                clean[k] = n
    for k in _CFG_BOOL:
        if k in data:
            clean[k] = bool(data[k])
    if 'min_delay' in clean and 'max_delay' in clean and clean['max_delay'] < clean['min_delay']:
        clean['min_delay'], clean['max_delay'] = clean['max_delay'], clean['min_delay']
    return clean

MAX_TECHNIQUES_CHARS = 256_000

# ---------- Security headers ----------
@app.after_request
def _security_headers(resp):
    resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
    resp.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    resp.headers.setdefault('Referrer-Policy', 'no-referrer')
    resp.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
    resp.headers.setdefault(
        'Content-Security-Policy',
        "default-src 'self'; "
        "script-src 'self' https: 'unsafe-inline'; "
        "style-src 'self' https: 'unsafe-inline'; "
        "font-src 'self' https: data:; "
        "img-src 'self' data: https:; "
        "connect-src 'self' ws: wss: http: https:; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'self'")
    return resp

@app.errorhandler(404)
def _nf(_e):
    return jsonify({'success': False, 'message': 'Not found'}), 404

@app.errorhandler(500)
def _se(_e):
    # Jangan bocorkan traceback ke klien.
    return jsonify({'success': False, 'message': 'Internal error'}), 500

_LOCK_HTML = """<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Grandmaster AI - Terkunci</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#f8fafc;color:#0f172a;font-family:'Inter',system-ui,sans-serif}form{background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:30px 26px;width:min(92vw,360px);text-align:center;box-shadow:0 12px 32px rgba(15,23,42,.08)}h1{font-size:1.05rem;font-weight:700;letter-spacing:-.2px;margin:0 0 6px;color:#0f172a}p{font-size:.76rem;color:#64748b;line-height:1.5}input{width:100%;box-sizing:border-box;background:#f8fafc;border:1px solid #e2e8f0;color:#0f172a;border-radius:10px;padding:11px 12px;font-size:.85rem;margin:10px 0;outline:none}input:focus{border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.1)}button{width:100%;background:#0f172a;border:none;border-radius:10px;padding:12px;font-weight:600;cursor:pointer;color:#ffffff}button:hover{background:#1e293b}.err{color:#dc2626;font-size:.72rem;min-height:1.2em}</style>
</head><body><form method="get" action="/">
<h1>Grandmaster AI</h1><p>Dashboard terkunci. Masukkan token akses (file .gmai_token di folder aplikasi, console server, atau env GMAI_TOKEN).</p>
<div class="err">__ERR__</div>
<input type="password" name="token" placeholder="Token akses" autocomplete="off" autofocus>
<button type="submit">Buka Dashboard</button></form></body></html>"""

# Create a callback to emit socketio events from within the ChessBot class
def socketio_emit_cb(event, data):
    socketio.emit(event, data)

# Instantiate the global chess bot
bot = ChessBot(socketio_emit_cb=socketio_emit_cb)

@app.route('/')
def index():
    if not _http_token_ok():
        bad = 'token' in request.args
        return _LOCK_HTML.replace('__ERR__', 'Token salah / belum diisi.' if bad else ''), 401
    return render_template('index.html')

@socketio.on('connect')
def handle_connect(auth=None):
    tok = auth.get('token') if isinstance(auth, dict) else None
    if tok is None:
        try:
            tok = request.args.get('token')
        except Exception:
            tok = None
    if not _token_ok(tok):
        try:
            emit('auth_error', {'message': 'Token akses salah. Masukkan token yang benar.'})
        except Exception:
            pass
        try:
            disconnect()
        except Exception:
            pass
        return False
    _authed_sids.add(request.sid)
    # Send current state to newly connected client
    emit('status_change', {
        'status': 'Running' if bot.driver and bot.is_running else 'Stopped',
        'is_running': bool(bot.is_running),
        'game_in_progress': bot.game_in_progress,
        'engine_only_mode': bool(getattr(bot, "engine_only_mode", False))
    })
    try:
        flipped = bot._is_board_flipped()
    except Exception:
        import chess as _chess
        flipped = (bot.my_color == _chess.BLACK)
    _fb = getattr(bot, "flipped_board", "auto")
    if _fb == "auto":
        _my_color_str = "auto"
    else:
        import chess as _chess2
        _my_color_str = "white" if bot.my_color == _chess2.WHITE else "black"
    emit('board_update', {
        'fen': bot.board.fen(),
        'turn': 'white' if bot.board.turn == 1 else 'black',
        'game_in_progress': bot.game_in_progress,
        'is_my_turn': bot.is_my_turn,
        'flipped': flipped,
        'suggested_move': getattr(bot, "suggested_move", None),
        'move_arrows': getattr(bot, "move_arrows", []),
        'my_color': _my_color_str,
        'color': _my_color_str,
        'flipped_board': _fb,
        'game_mode': getattr(bot, "game_mode", "online"),
        'time_control': getattr(bot, "time_control", "5"),
        'speed_mode': getattr(bot, "speed_mode", "fast"),
        'engine_depth': getattr(bot, "engine_depth", 18),
        'show_arrows': getattr(bot, "show_arrows", True),
        'arrow_mode': getattr(bot, "arrow_mode", "all"),
        'show_arrow_pct': getattr(bot, "show_arrow_pct", True),
        'arrow_size': getattr(bot, "arrow_size", "medium"),
        'prethinking_enabled': getattr(bot, "prethinking_enabled", True),
        'variety_margin': getattr(bot, "variety_margin", 30),
        'blunder_rate': getattr(bot, "blunder_rate", 0.03),
        'break_min': getattr(bot, "break_min", 1.0),
        'break_max': getattr(bot, "break_max", 2.5),
        'resign_threshold': getattr(bot, "resign_threshold", -8.0),
        'tactics': getattr(bot, "tactic_stats", {"fork": 0, "pin": 0, "skewer": 0, "attack": 0}),
        'eval_history': getattr(bot, "eval_history", [])[-120:],
        'last_eval': getattr(bot, "last_eval_score", 0.0),
        'game_history': getattr(bot, "game_history", [])[-10:],
        'stats': bot.get_stats(),
        'engine_status': {
            'local_available': bool(bot._find_stockfish_binary()),
            'path': bot._find_stockfish_binary(),
            'turbochess': bot._turbochess_status(),
        },
        'auto_play': getattr(bot, "auto_play", True),
        'engine_only_mode': getattr(bot, "engine_only_mode", False),
        'opening_repertoire': getattr(bot, "opening_repertoire", "auto"),
        'active_strategy_name': getattr(bot, "active_strategy_name", ""),
        'auto_premove': getattr(bot, "auto_premove", False),
        'predicted_premove': getattr(bot, "predicted_premove", None),
        'auto_resign': getattr(bot, "auto_resign", False),
        'auto_draw_accept': getattr(bot, "auto_draw_accept", False),
        'stealth_mode': getattr(bot, "stealth_mode", True),
        'turbochess_enabled': getattr(bot, "turbochess_enabled", True),
        'max_games_session': getattr(bot, "max_games_session", 0),
        'games_this_session': getattr(bot, "games_this_session", 0),
        'target_elo': getattr(bot, "target_elo", 0),
        'current_elo': getattr(bot, "current_elo", 0),
        'blitz_2800_mode': getattr(bot, "blitz_2800_mode", False),
        'account': getattr(bot, "logged_in_user", None),
        'saved_account': getattr(bot, "saved_account_user", None),
        'saved_accounts': bot._saved_usernames(),
        'techniques': {
            'markdown': getattr(bot, "techniques_markdown", ""),
            'openings': getattr(bot, "learned_openings", []),
            'piece_values': getattr(bot, "learned_piece_values", {}),
            'heuristics': getattr(bot, "learned_heuristics", {}),
            'concepts': getattr(bot, "learned_concepts", [])
        }
    })
    # Send all existing logs
    for log_entry in bot.logs:
        emit('log', log_entry)

@socketio.on('start_bot')
@_authed
def handle_start_bot(data=None, *args):
    tl = _throttled('start_bot', 15, 60)
    if tl:
        return tl
    if getattr(bot, "_login_in_progress", False):
        return {'success': False, 'message': 'Proses login sedang berjalan, mohon tunggu.'}
    if not bot.is_running:
        user = ""
        pw = ""
        if data and isinstance(data, dict):
            config_update = sanitize_config(data)
            # Pastikan mode dibedakan tegas:
            # - engine_only_mode=True  -> hanya engine (auto_play=False, nol gerak bot)
            # - engine_only_mode=False -> mode bot penuh dengan engine (auto_play=True kecuali dimatikan)
            if bool(data.get('engine_only_mode', False)):
                config_update['engine_only_mode'] = True
                config_update['auto_play'] = False
            else:
                config_update['engine_only_mode'] = False
                if 'auto_play' not in config_update:
                    config_update['auto_play'] = True
            if config_update:
                bot.set_config(config_update)
            user = str(data.get('username', '') or data.get('email', '') or '').strip()
            pw = data.get('password', '')
        else:
            bot.set_config({'engine_only_mode': False, 'auto_play': True})

        if user and pw and isinstance(pw, str):
            if not (3 <= len(user) <= 64) or not (4 <= len(pw) <= 128):
                return {'success': False, 'message': 'Username 3-64 karakter, password 4-128 karakter.'}
            remember = bool(data.get('remember', False))

            def _login_and_start():
                ok = bot.login_account(user, pw, remember)
                if ok:
                    if not bot.is_running:
                        bot.start()
                else:
                    bot.log("Login tidak berhasil, bot tidak dijalankan.", "error")

            import threading
            threading.Thread(target=_login_and_start, daemon=True).start()
            return {'success': True, 'message': 'Sedang login dan memulai bot...'}

        bot.start()
        return {'success': True, 'message': 'Bot launched successfully'}
    return {'success': False, 'message': 'Bot is already running'}

@socketio.on('stop_bot')
@_authed
def handle_stop_bot(*args):
    tl = _throttled('stop_bot', 10, 60)
    if tl:
        return tl
    if bot.is_running:
        bot.stop()
        return {'success': True, 'message': 'Bot stopped successfully'}
    return {'success': False, 'message': 'Bot is not running'}

@socketio.on('pause_bot')
@_authed
def handle_pause_bot(*args):
    tl = _throttled('pause_bot', 20, 60)
    if tl:
        return tl
    if bot.is_running:
        bot.is_paused = True
        bot.log("Bot paused by user.", "warn")
        return {'success': True, 'message': 'Bot paused'}
    return {'success': False, 'message': 'Bot is not running'}

@socketio.on('resume_bot')
@_authed
def handle_resume_bot(*args):
    tl = _throttled('resume_bot', 20, 60)
    if tl:
        return tl
    if bot.is_running:
        bot.is_paused = False
        bot.log("Bot resumed by user.", "success")
        if bot.driver:
            bot.trigger_re_sync()
        return {'success': True}
    return {'success': False, 'message': 'Bot is not running'}

@socketio.on('update_settings')
@_authed
def handle_update_settings(data):
    tl = _throttled('update_settings', 60, 60)
    if tl:
        return tl
    clean = sanitize_config(data)
    if not clean:
        return {'success': False, 'message': 'Tidak ada pengaturan valid.'}
    bot.set_config(clean)
    return {'success': True, 'message': 'Settings updated successfully'}

@socketio.on('toggle_blitz_2800')
@_authed
def handle_toggle_blitz_2800(data):
    tl = _throttled('toggle_blitz_2800', 20, 60)
    if tl:
        return tl
    enabled = bool(data.get('enabled', True)) if isinstance(data, dict) else True
    bot.set_config({'blitz_2800_mode': enabled})
    return {'success': True, 'blitz_2800_mode': enabled}

@socketio.on('force_move')
@_authed
def handle_force_move(*args):
    tl = _throttled('force_move', 8, 60)
    if tl:
        return tl
    if not bot.driver:
        return {'success': False, 'message': 'Browser is not open. Start bot first.'}
    if not bot.game_in_progress:
        return {'success': False, 'message': 'No active game detected.'}
    
    # Run the move in a separate thread so we don't block the WebSocket connection
    def make_move_async():
        bot.make_best_move()
        
    import threading
    threading.Thread(target=make_move_async, daemon=True).start()
    return {'success': True, 'message': 'Move calculation initiated'}

@socketio.on('re_sync')
@_authed
def handle_re_sync(*args):
    tl = _throttled('re_sync', 8, 60)
    if tl:
        return tl
    if not bot.driver:
        return {'success': False, 'message': 'Browser is not open. Start bot first.'}
        
    bot.trigger_re_sync()
    return {'success': True, 'message': 'Board re-sync initiated'}

@socketio.on('get_pgn')
@_authed
def handle_get_pgn(*args):
    try:
        return {'success': True, 'pgn': bot.get_pgn()}
    except Exception as e:
        return {'success': False, 'message': str(e)}

@app.route('/pgn')
def download_pgn():
    if not _http_token_ok():
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    return bot.get_pgn(), 200, {'Content-Type': 'text/plain; charset=utf-8'}

@socketio.on('resign')
@_authed
def handle_resign(*args):
    tl = _throttled('resign', 5, 60)
    if tl:
        return tl
    if not bot.driver:
        return {'success': False, 'message': 'Browser is not open.'}
    import threading
    threading.Thread(target=bot.try_resign, daemon=True).start()
    return {'success': True, 'message': 'Resign initiated'}

@socketio.on('offer_draw')
@_authed
def handle_offer_draw(*args):
    tl = _throttled('offer_draw', 5, 60)
    if tl:
        return tl
    if not bot.driver:
        return {'success': False, 'message': 'Browser is not open.'}
    import threading
    threading.Thread(target=bot.try_offer_draw, daemon=True).start()
    return {'success': True, 'message': 'Draw offer initiated'}

@socketio.on('reset_stats')
@_authed
def handle_reset_stats(*args):
    tl = _throttled('reset_stats', 10, 60)
    if tl:
        return tl
    bot.reset_stats()
    return {'success': True, 'stats': bot.get_stats()}

@socketio.on('clear_logs')
@_authed
def handle_clear_logs(*args):
    bot.logs = []
    return {'success': True}

@socketio.on('upload_techniques')
@_authed
def handle_upload_techniques(data):
    tl = _throttled('upload_techniques', 4, 300)
    if tl:
        return tl
    if data and isinstance(data, dict) and isinstance(data.get('markdown'), str):
        md = data['markdown']
        if 0 < len(md) <= MAX_TECHNIQUES_CHARS:
            bot.load_techniques_from_markdown(md)
            return {'success': True, 'message': 'Chess techniques learned successfully!'}
        return {'success': False, 'message': 'Ukuran techniques di luar batas (max %d KB).' % (MAX_TECHNIQUES_CHARS // 1024)}
    return {'success': False, 'message': 'Invalid techniques format'}

@socketio.on('login_account')
@_authed
def handle_login_account(data):
    # Ketat: percobaan login dibatasi agar akun chess.com tidak terkunci.
    tl = _throttled('login_account', 5, 600)
    if tl:
        return tl
    if not isinstance(data, dict):
        return {'success': False, 'message': 'Format tidak valid.'}
    user = str(data.get('username', '') or data.get('email', '') or '').strip()
    pw = data.get('password', '')
    if not isinstance(pw, str):
        return {'success': False, 'message': 'Format tidak valid.'}
    if not (3 <= len(user) <= 64) or not (4 <= len(pw) <= 128):
        return {'success': False, 'message': 'Username 3-64 karakter, password 4-128 karakter.'}
    remember = bool(data.get('remember', False))
    import threading
    threading.Thread(target=bot.login_account, args=(user, pw, remember), daemon=True).start()
    return {'success': True, 'message': 'Login dimulai — pantau log.'}

@socketio.on('get_saved_account')
@_authed
def handle_get_saved_account(data=None, *args):
    """Isi kolom username & password dashboard dari akun tersimpan tanpa langsung membuka browser."""
    tl = _throttled('get_saved_account', 20, 600)
    if tl:
        return tl
    if not isinstance(data, dict) or not data.get('username'):
        return {'success': False, 'message': 'Username tidak valid.'}
    user = str(data.get('username') or '').strip()
    if not user or len(user) > 64 or user not in bot._saved_usernames():
        return {'success': False, 'message': 'Akun tidak ada di daftar tersimpan.'}
    pw = bot._load_vault_password(user) or ''
    return {'success': True, 'username': user, 'password': pw}

@socketio.on('login_saved')
@_authed
def handle_login_saved(data=None, *args):
    tl = _throttled('login_saved', 5, 600)
    if tl:
        return tl
    if getattr(bot, "_login_in_progress", False):
        return {'success': False, 'message': 'Proses login sedang berjalan, mohon tunggu.'}
    user = None
    if isinstance(data, dict):
        config_update = sanitize_config(data)
        if config_update:
            bot.set_config(config_update)
        if data.get('username') is not None:
            user = str(data.get('username') or '').strip()
            if not user or len(user) > 64:
                return {'success': False, 'message': 'Username tidak valid.'}
            if user not in bot._saved_usernames():
                return {'success': False, 'message': 'Akun tidak ada di daftar tersimpan.'}

    def _login_saved_and_start():
        ok = bot.login_saved(user)
        if ok:
            if not bot.is_running:
                bot.start()
        else:
            bot.log("Login akun tersimpan gagal, bot tidak dijalankan.", "error")

    import threading
    threading.Thread(target=_login_saved_and_start, daemon=True).start()
    return {'success': True, 'message': 'Masuk dengan akun tersimpan & memulai bot...'}

@socketio.on('forget_account')
@_authed
def handle_forget_account(data=None, *args):
    tl = _throttled('forget_account', 10, 600)
    if tl:
        return tl
    user = None
    if isinstance(data, dict) and data.get('username') is not None:
        user = str(data.get('username') or '').strip()
        if not user or len(user) > 64:
            return {'success': False, 'message': 'Username tidak valid.'}
    bot.forget_saved_account(user)
    return {'success': True, 'message': 'Akun tersimpan dilupakan.'}

_USERNAME_RE = re.compile(r'^[A-Za-z0-9_]{3,25}$')
_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

@socketio.on('signup_account')
@_authed
def handle_signup_account(data):
    # Sangat ketat: cegah pembuatan akun massal + penguncian.
    tl = _throttled('signup_account', 2, 3600)
    if tl:
        return tl
    if not isinstance(data, dict):
        return {'success': False, 'message': 'Format tidak valid.'}
    user = str(data.get('username', '') or '').strip()
    email = str(data.get('email', '') or '').strip()
    pw = data.get('password', '')
    if not isinstance(pw, str):
        return {'success': False, 'message': 'Format tidak valid.'}
    if not _USERNAME_RE.match(user):
        return {'success': False, 'message': 'Username 3-25 karakter (huruf/angka/underscore).'}
    if len(email) > 100 or not _EMAIL_RE.match(email):
        return {'success': False, 'message': 'Email tidak valid.'}
    if not (4 <= len(pw) <= 128):
        return {'success': False, 'message': 'Password 4-128 karakter.'}
    import threading
    threading.Thread(target=bot.signup_account, args=(user, email, pw), daemon=True).start()
    return {'success': True, 'message': 'Pengisian form dimulai — pantau log.'}

@socketio.on('signup_check')
@_authed
def handle_signup_check(*args):
    tl = _throttled('signup_check', 10, 600)
    if tl:
        return tl
    ok = bot.signup_check_status()
    return {'success': True, 'logged_in': bool(ok)}

APP_SHUTDOWN_HOOK = None

@socketio.on('shutdown_app')
@_authed
def handle_shutdown_app(*args):
    """Tutup aplikasi desktop & hentikan bot/browser/server background secara bersih."""
    import threading, time as _t
    def _do_exit():
        _t.sleep(0.25)
        try:
            if callable(APP_SHUTDOWN_HOOK):
                APP_SHUTDOWN_HOOK()
                return
        except Exception:
            pass
        try:
            bot.stop()
        except Exception:
            pass
        os._exit(0)
    threading.Thread(target=_do_exit, daemon=True).start()
    return {'success': True, 'message': 'Menutup aplikasi...'}


def _lan_ip():
    try:
        import socket as _s
        return _s.gethostbyname(_s.gethostname())
    except Exception:
        return None

if __name__ == '__main__':
    # Force output encoding to UTF-8 to support Emojis on Windows terminals if supported
    try:
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    except Exception:
        pass

    # HOST/PORT bisa dioverride via env agar HP satu WiFi bisa connect:
    #   Windows PowerShell:  $env:HOST="0.0.0.0"; python app.py
    #   Linux/macOS:         HOST=0.0.0.0 python app.py
    _host = os.environ.get("HOST", "127.0.0.1")
    try:
        _port = int(os.environ.get("PORT", "5000"))
    except (ValueError, TypeError):
        _port = 5000
    # Debug Werkzeug MATI default (bahaya di production/EXE). Nyalakan via DEBUG=1.
    _debug = os.environ.get("DEBUG", "") == "1"

    print("\n" + "="*60)
    print(" >>> AUTOMATED CHESS BOT DASHBOARD STARTED SUCCESSFULLY <<<")
    print(f"      Laptop : http://{_host}:{_port}")
    _lan = _lan_ip()
    if _lan and _host == "0.0.0.0":
        print(f"      HP (satu WiFi): http://{_lan}:{_port}")
        print("      Aplikasi Flutter: isi Server URL dengan alamat HP di atas")
    else:
        print("      (HP butuh HOST=0.0.0.0 — lihat README_FLUTTER.md)")
    if _TOKEN_GENERATED:
        print(f"      TOKEN AKSES (tetap antar restart): {AUTH_TOKEN}")
        print(f"      (tersimpan di: {_TOKEN_FILE} — hapus file itu untuk reset)")
        print("      (Token tetap manual: set env GMAI_TOKEN sebelum start)")
    else:
        print("      Token akses: memakai GMAI_TOKEN dari environment")
    if _host == "0.0.0.0":
        print("      PERINGATAN: server terbuka ke LAN — JANGAN bagikan token/URL ke orang lain!")
    if _debug:
        print("      PERINGATAN: DEBUG=1 aktif — matikan untuk pemakaian normal!")
    print("="*60 + "\n")

    # Auto-open browser biar 1-klik langsung jalan (skip kalau NO_BROWSER=1).
    # Guard WERKZEUG_RUN_MAIN biar nggak kebuka 2x karena debug reloader.
    if os.environ.get("NO_BROWSER", "") != "1":
        try:
            import threading as _th
            import webbrowser as _wb
            import urllib.parse as _up
            _open_host = "127.0.0.1" if _host == "0.0.0.0" else _host
            _url = f"http://{_open_host}:{_port}?token={_up.quote(AUTH_TOKEN, safe='')}"
            if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.debug:
                _th.Timer(1.5, lambda: _wb.open(_url)).start()
                print(f"      Browser dibuka otomatis: {_url}")
        except Exception:
            pass

    socketio.run(app, host=_host, port=_port, debug=_debug, allow_unsafe_werkzeug=True)
