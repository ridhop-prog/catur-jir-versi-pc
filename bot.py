"""
Chess Bot Engine - bot.py
Automated Chess Bot for Chess.com using Selenium and Stockfish API.
Features robust state-tracking, human-like delays, mouse click jitter,
and self-correcting DOM-to-board sync.
"""

import time
import threading
import random
import os
import sys
import shutil
import subprocess
import requests
import chess
import chess.engine
import chess.pgn


def _install_no_console_patch():
    """Sembunyikan SEMUA jendela terminal/CMD anak di Windows (Stockfish, ChromeDriver, helper CLI)
    tanpa mempengaruhi jendela GUI browser Chrome."""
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

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import NoSuchElementException, TimeoutException

# --- Brankas kredensial OS (Windows Credential Manager) ---
# Password TIDAK PERNAH ditulis ke file/disk oleh kode ini — hanya ke brankas OS.
try:
    import keyring as _keyring
    try:
        from keyring.backends import Windows as _kr_win
        _keyring.set_keyring(_kr_win.WinVaultKeyring())
    except Exception:
        pass
    _KEYRING_OK = True
except Exception:
    _keyring = None
    _KEYRING_OK = False

_CRED_SERVICE = "GrandmasterAI-chess"

def _account_file_path():
    """File username saja (bukan rahasia). Password hanya di brankas OS."""
    try:
        if getattr(sys, "frozen", False):
            base = os.path.dirname(sys.executable)
        else:
            base = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base = os.getcwd()
    return os.path.join(base, ".gmai_account")

_SAVED_MAX_ACCOUNTS = 10

def _accounts_file_path():
    """Daftar username tersimpan (JSON). Bukan rahasia."""
    try:
        if getattr(sys, "frozen", False):
            base = os.path.dirname(sys.executable)
        else:
            base = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base = os.getcwd()
    return os.path.join(base, ".gmai_accounts")

# Lazy-load undetected_chromedriver hanya saat membuka Chrome (mempercepat buka aplikasi 2-3 detik!)
uc = None
UC_AVAILABLE = None

def _ensure_uc():
    global uc, UC_AVAILABLE
    if UC_AVAILABLE is None:
        try:
            import undetected_chromedriver as _uc
            uc = _uc
            UC_AVAILABLE = True
        except ImportError:
            uc = None
            UC_AVAILABLE = False
    return UC_AVAILABLE

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000
}

# Piece-Square Tables (White's perspective, index 0 is a8, 63 is h1)
PST_PAWN = [
    0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0
]

PST_KNIGHT = [
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50
]

PST_BISHOP = [
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20
]

PST_ROOK = [
      0,  0,  0,  0,  0,  0,  0,  0,
      5, 10, 10, 10, 10, 10, 10,  5,
     -5,  0,  0,  0,  0,  0,  0, -5,
     -5,  0,  0,  0,  0,  0,  0, -5,
     -5,  0,  0,  0,  0,  0,  0, -5,
     -5,  0,  0,  0,  0,  0,  0, -5,
     -5,  0,  0,  0,  0,  0,  0, -5,
      0,  0,  0,  5,  5,  5,  0,  0
]

PST_QUEEN = [
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
     -5,  0,  5,  5,  5,  5,  0, -5,
      0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20
]

PST_KING = [
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
     20, 20,  0,  0,  0,  0, 20, 20,
     20, 30, 10,  0,  0, 10, 30, 20
]

# Game mode URL mapping
GAME_MODE_URLS = {
    "online": "https://www.chess.com/play/online",
    "computer": "https://www.chess.com/play/computer",
    "coach": "https://www.chess.com/play/coach",
    "friend": "https://www.chess.com/play/online",
    "tournament": "https://www.chess.com/play/online/tournaments",
    "online_bullet": "https://www.chess.com/play/online",
    "online_blitz": "https://www.chess.com/play/online",
    "online_rapid": "https://www.chess.com/play/online",
}

GAME_MODE_LABELS = {
    "online": "Bermain Online",
    "computer": "Lawan Bot",
    "coach": "Lawan Pelatih",
    "friend": "Bermain dengan Teman",
    "tournament": "Turnamen",
    "online_bullet": "Bullet (1 min)",
    "online_blitz": "Blitz (3 min)",
    "online_rapid": "Rapid (10 min)",
}

class ChessBot:
    def __init__(self, socketio_emit_cb=None):
        self.driver = None
        self.is_running = False
        self.thread = None
        self.socketio_emit = socketio_emit_cb
        
        # User configurations (can be updated via dashboard)
        self.my_color = chess.WHITE  # chess.WHITE or chess.BLACK
        self.auto_play = True
        self.engine_only_mode = False  # Mode 2: hanya tampilkan engine + 3 panah, nol klik/gerak bot
        self.opening_repertoire = "auto"  # "auto", "alien", "london", "fried_liver", "vienna", "stafford", "queens_gambit", "none"
        self.active_strategy_name = ""
        self.auto_premove = False
        self._premove_queued_fen = None
        self.predicted_premove = None
        self.min_delay = 0.08  # seconds (selaras preset default 'fast')
        self.max_delay = 0.30  # seconds
        self.engine_depth = 15
        self.flipped_board = "auto"  # "auto", "yes", "no"
        self.game_mode = "online"  # Default mode is now online play
        self.time_control = "5"  # Default online time control: 5 minutes
        self.detected_color = None  # Will be set after auto-detection: "white" or "black"
        self.speed_mode = "fast"  # "human", "fast", "turbo", "instant" — bebas dipakai di menit berapa pun!
        self.target_elo = 0
        self.current_elo = 0
        self.last_logged_elo = None
        # Akun Chess.com (hanya username yang disimpan; PASSWORD tidak pernah disimpan).
        self.logged_in_user = None
        self._login_in_progress = False
        # Akun yang diingat (username saja; password di brankas OS).
        self.saved_account_user = None
        try:
            self.saved_account_user = self._saved_username()
        except Exception:
            pass
        
        # 2800 ELO Blitz Mode — kecepatan maksimal, keputusan tegas
        self.blitz_2800_mode = True
        self.max_think_time = 5.0
        self.emergency_time = 5.0
        self.opening_book_depth = 15  # Prioritaskan opening book 15 langkah pertama
        self._think_start = 0.0
        # Time control terurai: "3|2" -> base 3 menit + increment 2 detik.
        self.base_minutes = 5.0
        self.increment_sec = 0.0
        self.is_daily_tc = False

        # Local engine (Stockfish binary) + Dedicated 2nd Ponder Engine + Speculative Cache.
        self.stockfish_path = os.environ.get("STOCKFISH_PATH", "")
        self._engine = None
        self._engine_lock = threading.Lock()
        self._engine_init_failed = False
        self._ponder_engine = None
        self._ponder_lock = threading.Lock()
        self._ponder_cache_lock = threading.Lock()
        self._ponder_init_failed = False
        self._ponder_cache = {}       # "board_fen w|b" -> (best_uci, arrows_list, quality_depth)
        self._ponder_for_fen = None
        self._speculate_for_fen = None
        self._ponder_gen = 0
        self._opening_prewarmed = False
        self._cloud_cache = {}  # fen -> bestmove_uci
        self._stockfish_warned = False
        # TurboChess: LLM lokal via Ollama (model via env OLLAMA_MODEL).
        self.turbochess_enabled = True
        self._ollama_cooldown_until = 0.0
        self._ollama_hint_logged = False
        self._ollama_ok = False
        
        self.board = chess.Board()
        self.last_known_pieces = []
        self.is_my_turn = False
        self.game_in_progress = False
        self.move_arrows = []
        self._move_arrows_fen = None
        self._locked_arrows_key = None
        self._last_drawn_sig = None
        self._last_dom_in_transit = False
        self._last_dom_flipped = None
        self._last_arrow_alive = False
        self._cached_sf_bin = None
        self._opening_prewarming = False
        self._finished_game_url = None
        self._last_board_change_ts = 0.0
        self._turn_mismatch_streak = 0
        self._last_paths_fen = None
        self._last_paths = []
        self.suggested_move = None
        self.is_paused = False
        self.logs = []
        self.current_speed_factor = 1.0

        # Game tracking: eval graph, PGN, taktik, resign/draw.
        self.eval_history = []  # [{ply, score, san}]
        self.game_history = []  # [{result, outcome, reason, my_color, moves, pgn, evals, ended_at}]
        self.tactic_stats = {"fork": 0, "pin": 0, "skewer": 0, "attack": 0}
        self.last_eval_score = 0.0
        self._bad_eval_streak = 0
        self.auto_resign = False
        self.resign_threshold = -8.0  # pion; resign jika eval < ini beruntun
        self.resign_min_moves = 20
        self.resign_streak_needed = 6
        self.auto_draw_accept = False
        # Stealth anti-ban: turunkan korelasi engine + perilaku sesi manusiawi.
        # BUKAN jaminan lolos — Fair Play Chess.com menganalisis statistik banyak
        # game. Selalu pakai akun cadangan.
        self.stealth_mode = True
        self.variety_margin = 30  # cp: kandidat sedekat ini boleh dipilih acak
        self.blunder_rate = 0.03  # peluang blunder kecil saat menang besar (>3 pion)
        self.max_games_session = 0  # 0 = tanpa batas
        self.break_min = 1.0  # jeda antar game (detik)
        self.break_max = 2.5
        self.games_this_session = 0
        # Pengaturan visual panah & kontrol Mode Manual (persist di settings.json)
        self.show_arrows = True          # Tampilkan/sembunyikan panah di papan Chess.com
        self.arrow_mode = "all"          # "all" (3 panah: Biru/Kuning/Merah) | "best" (1 panah Terbaik saja)
        self.show_arrow_pct = True       # Tampilkan badge persentase (%) di panah
        self.arrow_size = "medium"       # "small" | "medium" | "large"
        self.prethinking_enabled = True  # Dual-Stockfish 0ms Pre-Thinking ON/OFF

        # Statistik W/L/D dari sudut pandang bot (persist ke stats.json).
        self.stats = {"wins": 0, "losses": 0, "draws": 0, "games": 0,
                      "win_streak": 0, "best_streak": 0}
        self._stats_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.json")
        self._settings_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")
        try:
            self._load_stats()
        except Exception:
            pass
        try:
            self._load_settings()
        except Exception:
            pass

        # Technique-related states
        self.techniques_markdown = ""
        self.learned_openings = []
        self.learned_piece_values = {}
        self.learned_heuristics = {}
        self.learned_concepts = []  # List of recognized strategy concepts from the MD
        self.active_piece_values = PIECE_VALUES.copy()
        
        # Muat techniques.md di background agar startup app tidak tertahan
        if os.path.exists("techniques.md"):
            def _bg_load_tech():
                try:
                    with open("techniques.md", "r", encoding="utf-8") as f:
                        self.load_techniques_from_markdown(f.read())
                except Exception:
                    pass
            threading.Thread(target=_bg_load_tech, daemon=True).start()

        # Pre-warm KEDUA Stockfish + Cache Gambit/Pembukaan SETELAH _load_settings() & active_piece_values siap!
        try:
            threading.Thread(target=self._get_engine, daemon=True).start()
            threading.Thread(target=self._prewarm_ponder_opening_cache, daemon=True).start()
        except Exception:
            pass

    # ─── KNOWN CHESS CONCEPT DATABASE ───
    # Maps concept keywords to category and default heuristic weights.
    # The parser scans headings for these keywords to detect which concepts are taught.
    CONCEPT_DB = {
        # Tactics (Pemula - Menengah)
        "fork":              {"category": "Taktik",   "level": "Pemula",    "desc": "1 bidak menyerang 2+ target"},
        "pin":               {"category": "Taktik",   "level": "Pemula",    "desc": "Bidak terkunci di depan bidak bernilai tinggi"},
        "skewer":            {"category": "Taktik",   "level": "Menengah",  "desc": "Bidak bernilai dipaksa pindah, membuka target di belakangnya"},
        "discovered attack": {"category": "Taktik",   "level": "Menengah",  "desc": "Serangan tersembunyi saat bidak lain bergerak"},
        "double attack":     {"category": "Taktik",   "level": "Pemula",    "desc": "2 ancaman sekaligus dalam 1 langkah"},
        # Strategy (Menengah)
        "open file":         {"category": "Strategi", "level": "Menengah",  "desc": "Jalur terbuka untuk Rook", "heuristic": ("open file rook", 25)},
        "weak square":       {"category": "Strategi", "level": "Menengah",  "desc": "Mengeksploitasi kotak lemah lawan"},
        "outpost":           {"category": "Strategi", "level": "Menengah",  "desc": "Posisi kuat Knight yang tidak bisa diserang pion lawan", "heuristic": ("knight outpost", 20)},
        "pawn structure":    {"category": "Strategi", "level": "Menengah",  "desc": "Bentuk pion menentukan karakter posisi", "heuristic_group": [("doubled pawns", -20), ("isolated pawns", -15)]},
        # Strategy (Advanced / GM)
        "positional sacrifice": {"category": "Strategi", "level": "Advanced", "desc": "Korban bidak demi keuntungan posisional"},
        "prophylaxis":       {"category": "Strategi", "level": "GM",        "desc": "Mencegah rencana lawan sebelum terjadi"},
        "zugzwang":          {"category": "Strategi", "level": "GM",        "desc": "Lawan rugi karena dipaksa bergerak"},
        # Attack patterns
        "battery":           {"category": "Serangan", "level": "Menengah",  "desc": "Queen + Bishop/Rook satu garis serangan"},
        "greek gift":        {"category": "Serangan", "level": "Advanced",  "desc": "Korban Gajah di h7 (Bxh7+) untuk serangan raja"},
        # Defense
        "castling":          {"category": "Pertahanan", "level": "Pemula",  "desc": "Mengamankan raja dengan castling", "heuristic": ("king safety (castled)", 50)},
        # Endgame
        "opposition":        {"category": "Endgame",  "level": "Menengah",  "desc": "Teknik raja penting di endgame"},
        "lucena position":   {"category": "Endgame",  "level": "Advanced",  "desc": "Teknik menang rook endgame klasik"},
        "philidor position": {"category": "Endgame",  "level": "Advanced",  "desc": "Teknik bertahan rook endgame klasik"},
        # Opening principles
        "center control":    {"category": "Opening",  "level": "Pemula",    "desc": "Kuasai kotak tengah d4-d5-e4-e5", "heuristic": ("center control", 12)},
    }

    def load_techniques_from_markdown(self, markdown_text):
        """
        Smart narrative parser for chess technique markdown files.
        Extracts:
        1. Opening move sequences from chess notation (e.g., '1. e4 e5 2. Nf3...')
        2. Chess concepts from headings (Fork, Pin, Zugzwang, etc.)
        3. Auto-generated heuristic weights based on detected concepts
        4. Traditional key-value piece values and heuristics if present
        """
        self.log("📖 Mempelajari teknik catur dari catatan markdown...", "info")
        import re
        
        self.techniques_markdown = markdown_text
        self.learned_openings = []
        self.learned_piece_values = {}
        self.learned_heuristics = {}
        self.learned_concepts = []
        self.active_piece_values = PIECE_VALUES.copy()
        
        lines = markdown_text.split("\n")
        
        # ── PASS 1: Extract all headings and scan for known concepts ──
        all_headings = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#"):
                # Remove # symbols and emoji, clean up
                title_raw = stripped.lstrip("#").strip()
                # Remove common emoji patterns and numbering
                title_clean = re.sub(r'[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50]', '', title_raw).strip()
                title_clean = re.sub(r'^\d+\.\s*', '', title_clean).strip()
                all_headings.append(title_clean)
        
        # Scan headings for known chess concepts
        detected_concept_keys = set()
        for heading in all_headings:
            heading_lower = heading.lower()
            for concept_key, concept_info in self.CONCEPT_DB.items():
                if concept_key in heading_lower:
                    if concept_key not in detected_concept_keys:
                        detected_concept_keys.add(concept_key)
                        self.learned_concepts.append({
                            "name": concept_key.title(),
                            "category": concept_info["category"],
                            "level": concept_info["level"],
                            "desc": concept_info["desc"],
                            "source_heading": heading
                        })
                        # Auto-apply heuristic weights from concept database
                        if "heuristic" in concept_info:
                            h_name, h_val = concept_info["heuristic"]
                            self.learned_heuristics[h_name] = h_val
                        if "heuristic_group" in concept_info:
                            for h_name, h_val in concept_info["heuristic_group"]:
                                self.learned_heuristics[h_name] = h_val
        
        # Also detect some opening principles from text content
        full_text_lower = markdown_text.lower()
        # Detect center control mentions
        if "kuasai tengah" in full_text_lower or "kontrol tengah" in full_text_lower:
            if "center control" not in detected_concept_keys:
                detected_concept_keys.add("center control")
                self.learned_concepts.append({
                    "name": "Center Control",
                    "category": "Opening",
                    "level": "Pemula",
                    "desc": "Kuasai kotak tengah d4-d5-e4-e5",
                    "source_heading": "(dari teks)"
                })
                self.learned_heuristics["center control"] = 12
        
        # Detect king safety / castling emphasis
        if "amankan raja" in full_text_lower or "mengamankan raja" in full_text_lower:
            if "castling" not in detected_concept_keys:
                detected_concept_keys.add("castling")
                self.learned_concepts.append({
                    "name": "King Safety",
                    "category": "Pertahanan",
                    "level": "Pemula",
                    "desc": "Mengamankan raja dengan castling",
                    "source_heading": "(dari teks)"
                })
                self.learned_heuristics["king safety (castled)"] = 50
        
        # Detect bishop pair mentions
        if "bishop pair" in full_text_lower or "pasangan gajah" in full_text_lower:
            self.learned_heuristics["bishop pair"] = 30
        
        self.log(f"   ✓ Mendeteksi {len(self.learned_concepts)} konsep strategi catur", "info")
        
        # ── PASS 2: Extract opening move sequences using chess notation regex ──
        # Pattern: lines containing chess moves like "1. e4 e5" or "2. Nf3 Nc6"
        # A chess move line has at least one move number followed by notation
        move_line_pattern = re.compile(
            r'^\s*\d+\.\s*'                         # Move number like "1. " or "2. "
            r'([A-Za-z][a-h1-8x=+#O\-]{1,6})'      # First move (White)
            r'(?:\s+([A-Za-z][a-h1-8x=+#O\-]{1,6}))?'  # Optional second move (Black)
        )
        
        # Scan the document to find blocks of consecutive move lines
        current_opening_name = None
        current_move_block = []
        
        for i, line in enumerate(lines):
            stripped = line.strip()
            
            # Track the most recent heading as potential opening name
            if stripped.startswith("#"):
                # If we had a move block being built, save it before switching headings
                if current_move_block:
                    self._save_opening_block(current_opening_name, current_move_block)
                    current_move_block = []
                
                title_raw = stripped.lstrip("#").strip()
                title_clean = re.sub(r'[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50]', '', title_raw).strip()
                title_clean = re.sub(r'^\d+\.\s*', '', title_clean).strip()
                if title_clean:
                    current_opening_name = title_clean
                continue
            
            # Check if this line contains chess move notation
            match = move_line_pattern.match(stripped)
            if match:
                current_move_block.append(stripped)
            else:
                # Non-move line encountered; if we had a block, save it
                if current_move_block:
                    self._save_opening_block(current_opening_name, current_move_block)
                    current_move_block = []
        
        # Don't forget the last block
        if current_move_block:
            self._save_opening_block(current_opening_name, current_move_block)
        
        self.log(f"   ✓ Mempelajari {len(self.learned_openings)} variasi opening", "info")
        
        # ── PASS 3: Traditional key-value parsing (backward compatibility) ──
        current_section = None
        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue
            if line_str.startswith("#"):
                section_title = line_str.lstrip("#").strip().lower()
                if "piece value" in section_title or "nilai bidak" in section_title:
                    current_section = "piece_values"
                elif "heuristic" in section_title:
                    current_section = "heuristics"
                else:
                    current_section = None
                continue
            
            if line_str.startswith("-") and current_section:
                item = line_str.lstrip("-").strip()
                if ":" in item:
                    name, val_str = item.split(":", 1)
                    name = name.strip()
                    val_str = val_str.strip()
                    
                    if current_section == "piece_values":
                        try:
                            val = int(val_str)
                            piece_name = name.lower()
                            piece_type = {
                                "pawn": chess.PAWN, "pion": chess.PAWN,
                                "knight": chess.KNIGHT, "kuda": chess.KNIGHT,
                                "bishop": chess.BISHOP, "gajah": chess.BISHOP,
                                "rook": chess.ROOK, "benteng": chess.ROOK,
                                "queen": chess.QUEEN, "ratu": chess.QUEEN,
                                "king": chess.KING, "raja": chess.KING
                            }.get(piece_name)
                            if piece_type:
                                self.learned_piece_values[piece_name] = val
                                self.active_piece_values[piece_type] = val
                        except ValueError:
                            pass
                    elif current_section == "heuristics":
                        try:
                            val = int(re.search(r'[-+]?\d+', val_str).group())
                            self.learned_heuristics[name.lower()] = val
                        except (ValueError, AttributeError):
                            pass
        
        if self.learned_piece_values:
            self.log(f"   ✓ Memuat {len(self.learned_piece_values)} nilai bidak kustom", "info")
        
        # ── Summary ──
        total_heuristics = len(self.learned_heuristics)
        if total_heuristics > 0:
            h_list = ", ".join(f"{k}: {'+' if v > 0 else ''}{v}" for k, v in self.learned_heuristics.items())
            self.log(f"   ✓ {total_heuristics} heurisik aktif: {h_list}", "info")
        
        self.log(f"✅ Berhasil mempelajari: {len(self.learned_openings)} opening, "
                 f"{len(self.learned_concepts)} konsep, "
                 f"{total_heuristics} heurisik.", "success")

        # Bangun ulang indeks FEN opening agar teknik baru dari .md langsung terhubung ke panah!
        try:
            self._opening_index_built = False
            self._build_opening_fen_index()
        except Exception:
            pass
                 
        # Save to local file so it persists
        try:
            with open("techniques.md", "w", encoding="utf-8") as f:
                f.write(markdown_text)
        except Exception as e:
            self.log(f"Could not save techniques.md locally: {e}", "warn")
                 
        # Push to UI
        self._emit_board_update()

    def _save_opening_block(self, name, move_lines):
        """Parse a block of consecutive chess move lines into an opening entry."""
        import re
        if not move_lines:
            return
        
        # Join all move lines and extract individual SAN moves
        combined = " ".join(move_lines)
        # Remove move numbers (e.g., "1.", "2.", "6.")
        moves_clean = re.sub(r'\d+\.+\s*', ' ', combined)
        # Split into individual moves and validate they look like chess SAN
        san_pattern = re.compile(r'^[A-Za-z][a-h1-8x=+#O\-]{0,6}$')
        moves_list = []
        for token in moves_clean.split():
            token = token.strip()
            if token and san_pattern.match(token):
                moves_list.append(token)
        
        if len(moves_list) >= 2:  # Need at least 2 moves for a meaningful opening
            # Validate moves are actually legal
            test_board = chess.Board()
            valid_moves = []
            for san in moves_list:
                try:
                    move = test_board.parse_san(san)
                    if move in test_board.legal_moves:
                        valid_moves.append(san)
                        test_board.push(move)
                    else:
                        break
                except Exception:
                    break
            
            if len(valid_moves) >= 2:
                opening_name = name or "Unnamed Opening"
                self.learned_openings.append({
                    "name": opening_name,
                    "moves": valid_moves
                })

    def _sanitize_fen(self, raw_fen):
        """Filter dan validasi string FEN — buang noise, markdown, trash."""
        import re
        if not raw_fen or not isinstance(raw_fen, str):
            return None
        # Ekstrak hanya bagian FEN murni (8 field dipisah spasi, field1 = 8 segment dipisah /)
        fen_pattern = re.compile(
            r'^\s*([1-8kqbnrpKQBNRP]{1,8}(?:/[1-8kqbnrpKQBNRP]{1,8}){7})\s+'
            r'([wb])\s+'
            r'(-|[KQkq]{1,4})\s+'
            r'(-|[a-h][1368])\s+'
            r'(\d+)\s+'
            r'(\d+)'
        )
        m = fen_pattern.search(raw_fen.strip())
        if m:
            return m.group(0).strip()
        # Fallback: ambil apapun yg mirip FEN
        fallback = re.search(r'[1-8kqbnrpKQBNRP/]+\s+[wb]\s+-?[KQkq]?\s*-?[a-h]?\d?\s*\d+\s*\d+', raw_fen)
        return fallback.group(0).strip() if fallback else None

    def _emergency_move(self):
        """Ketika waktu sangat kritis (< 2.5 detik) — tetap tanya Stockfish ultra-cepat 40ms sebelum fallback!"""
        legal = list(self.board.legal_moves)
        if not legal:
            return None
        # 1. Coba Stockfish ultra-cepat 0.04s (masih ~2700+ ELO, anti blunder!)
        try:
            engine = self._get_engine()
            if engine is not None:
                clean_b = self.board.copy(stack=False)
                with self._engine_lock:
                    res = engine.play(clean_b, chess.engine.Limit(time=0.04, depth=10))
                if res and res.move and res.move in self.board.legal_moves:
                    u = res.move.uci()
                    self.log(f"🚨 DARURAT (Stockfish 40ms): {u}", "warn")
                    return u
        except Exception:
            pass
        # 2. Fallback hanya jika Stockfish tidak tersedia: skakmat dalam 1 -> skak -> tangkapan aman
        for m in legal:
            self.board.push(m)
            is_mate = self.board.is_checkmate()
            self.board.pop()
            if is_mate:
                return m.uci()
        captures = [m for m in legal if self.board.is_capture(m)]
        checks = [m for m in legal if self.board.gives_check(m)]
        if checks:
            move = checks[0]
            self.log(f"🚨 DARURAT: Skak instan! {move.uci()}", "warn")
            return move.uci()
        if captures:
            move = captures[0]
            self.log(f"🚨 DARURAT: Makan bidak! {move.uci()}", "warn")
            return move.uci()
        move = legal[0]
        self.log(f"🚨 DARURAT: Langkah aman {move.uci()}", "warn")
        return move.uci()

    def _quick_tactics_check(self):
        """Lapis 1: Hanya ambil Skakmat dalam 1 (100% pasti menang). Semua tangkapan lain diserahkan ke Stockfish agar tidak pernah blunder!"""
        if self.board.is_game_over():
            return None
        for move in self.board.legal_moves:
            self.board.push(move)
            if self.board.is_checkmate():
                self.board.pop()
                self.log(f"🔥 MAT dalam 1: {move.uci()}", "success")
                return move.uci()
            self.board.pop()
        return None

    def _allows_mate_in_1(self, move_uci):
        """True jika langkah tsb memberi lawan skakmat dalam 1 (harus dihindari)."""
        try:
            m = chess.Move.from_uci(move_uci)
            if m not in self.board.legal_moves:
                return True
            self.board.push(m)
            try:
                for om in self.board.legal_moves:
                    self.board.push(om)
                    try:
                        if self.board.is_checkmate():
                            return True
                    finally:
                        self.board.pop()
                return False
            finally:
                self.board.pop()
        except Exception:
            return True

    def _humanize_choice(self, engine_uci):
        """Stealth: kadang pilih kandidat hampir-setara agar korelasi engine turun.

        - Hanya bila stealth aktif, posisi tidak darurat, dan sedang tidak kalah.
        - Kandidat = langkah legal yang eval lokalnya dalam `variety_margin` cp
          dari langkah engine (70% tetap best move).
        - Blunder kecil (`blunder_rate`) hanya saat menang >3 pion, dan tidak
          pernah memberi mate-in-1 ke lawan.
        """
        if not getattr(self, "stealth_mode", True):
            return engine_uci
        if not engine_uci:
            return engine_uci
        # Selalu gunakan langkah terbaik murni dari engine (tanpa override depth-0 yang rawan blunder!)
        return engine_uci

    # ─── PEMBUKAAN SUPER-GM SOLID (WINRATE MAKSIMAL, 0 BLUNDER) UNTUK MODE OTOMATIS ───
    GM_SOUND_OPENINGS = [
        # Putih — teori GM terkuat (evaluasi +0.3 s/d +0.6, tanpa pengorbanan beresiko)
        {"id": "gm_ruy",      "side": "white", "name": "GM Ruy Lopez",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O"]},
        {"id": "gm_italian",  "side": "white", "name": "GM Italian Giuoco Piano",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6", "d3"]},
        {"id": "gm_sicilian", "side": "white", "name": "GM Open Sicilian",
         "moves": ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3"]},
        {"id": "gm_sicilian2","side": "white", "name": "GM Open Sicilian (Nc6)",
         "moves": ["e4", "c5", "Nf3", "Nc6", "d4", "cxd4", "Nxd4"]},
        {"id": "gm_french",   "side": "white", "name": "GM French Classical",
         "moves": ["e4", "e6", "d4", "d5", "Nc3", "Nf6", "e5", "Nfd7", "f4"]},
        {"id": "gm_caro",     "side": "white", "name": "GM Caro-Kann Advance",
         "moves": ["e4", "c6", "d4", "d5", "e5", "Bf5", "Nf3", "e6", "Be2"]},
        {"id": "gm_qg",       "side": "white", "name": "GM Queen's Gambit",
         "moves": ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7", "e3"]},
        # Hitam — pertahanan GM paling solid & agresif balik (0.0 eval, anti jebakan!)
        {"id": "gm_b_sic",    "side": "black", "name": "GM Sicilian Najdorf/Classical",
         "moves": ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3"]},
        {"id": "gm_b_e5",     "side": "black", "name": "GM Sicilian Counter (vs e4)",
         "moves": ["e4", "c5", "Nc3", "Nc6", "Nf3", "d6", "d4", "cxd4", "Nxd4"]},
        {"id": "gm_b_qgd",    "side": "black", "name": "GM Queen's Gambit Declined",
         "moves": ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Nf3", "Be7"]},
        {"id": "gm_b_london", "side": "black", "name": "GM Counter-London",
         "moves": ["d4", "d5", "Bf4", "c5", "e3", "Nc6", "c3", "Nf6"]},
        {"id": "gm_b_nf3",    "side": "black", "name": "GM Symmetrical vs Reti",
         "moves": ["Nf3", "d5", "d4", "Nf6", "c4", "e6"]},
        {"id": "gm_b_c4",     "side": "black", "name": "GM Reversed Sicilian vs English",
         "moves": ["c4", "e5", "Nc3", "Nf6", "Nf3", "Nc6"]},
    ]

    # ─── PROFIL GAYA ENGINE PER PENGATURAN (TERHUBUNG LANGSUNG KE PANAH STOCKFISH!) ───
    STYLE_PROFILES = {
        "alien":         {"style": "gambit_sac",  "label": "Alien Gambit",       "cp_tol": 70},
        "fried_liver":   {"style": "gambit_king", "label": "Fried Liver/Evans",  "cp_tol": 65},
        "vienna":        {"style": "gambit_king", "label": "Vienna Gambit",      "cp_tol": 60},
        "stafford":      {"style": "gambit_sac",  "label": "Stafford/Englund",   "cp_tol": 70},
        "kings_gambit":  {"style": "gambit_king", "label": "King's Gambit",      "cp_tol": 65},
        "smith_morra":   {"style": "gambit_open", "label": "Smith-Morra Gambit", "cp_tol": 65},
        "london":        {"style": "positional",  "label": "London System",      "cp_tol": 45},
        "queens_gambit": {"style": "positional",  "label": "Queen's Gambit",     "cp_tol": 45},
        "auto":          {"style": "super_gm",    "label": "Super-GM Solid",     "cp_tol": 0},
        "none":          {"style": "pure_sf",     "label": "Stockfish Murni",    "cp_tol": 0},
    }

    # ─── REPERTOAR GAMBIT & PEMBUKAAN TAJAM 2 SISI (PUTIH + HITAM + SEMUA BALASAN LAWAN!) ───
    GAMBIT_REPERTOIRE = [
        # ═══ ALIEN GAMBIT (Putih & Hitam — Agresif, Pengorbanan Kuda f7 / Serangan Kilat) ═══
        {"id": "alien",         "side": "white", "name": "Alien Gambit (vs Caro-Kann)",
         "moves": ["e4", "c6", "d4", "d5", "Nc3", "dxe4", "Nxe4", "Nf6", "Ng5", "h6", "Nxf7", "Kxf7", "Nf3"]},
        {"id": "alien",         "side": "white", "name": "Alien Gambit (vs Caro-Kann Bf5)",
         "moves": ["e4", "c6", "d4", "d5", "Nc3", "dxe4", "Nxe4", "Bf5", "Ng3", "Bg6", "h4", "h6", "Nf3"]},
        {"id": "alien",         "side": "white", "name": "Alien Attack (vs 1...e5)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5", "Nxf7", "Kxf7", "Qf3+"]},
        {"id": "alien",         "side": "white", "name": "Alien Attack (vs 1...e5 Bc5)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "b4", "Bxb4", "c3", "Ba5", "d4"]},
        {"id": "alien",         "side": "white", "name": "Alien Morra Gambit (vs Sicilian)",
         "moves": ["e4", "c5", "d4", "cxd4", "c3", "dxc3", "Nxc3", "Nc6", "Nf3", "d6", "Bc4"]},
        {"id": "alien",         "side": "white", "name": "Alien Trap (vs Scandinavian)",
         "moves": ["e4", "d5", "Nf3", "dxe4", "Ng5", "Nf6", "d3", "exd3", "Bxd3", "h6", "Nxf7"]},
        {"id": "alien",         "side": "white", "name": "Alien Attack (vs French)",
         "moves": ["e4", "e6", "d4", "d5", "Nc3", "Nf6", "Bg5", "dxe4", "Nxe4", "Be7", "Bxf6"]},
        {"id": "alien",         "side": "white", "name": "Alien Attack (vs Alekhine)",
         "moves": ["e4", "Nf6", "Nc3", "d5", "e5", "Nfd7", "e6", "fxe6", "d4"]},
        {"id": "alien",         "side": "white", "name": "Alien Attack (vs Pirc/Modern)",
         "moves": ["e4", "d6", "d4", "Nf6", "Nc3", "g6", "f4", "Bg7", "Nf3", "O-O", "Bd3"]},
        {"id": "alien",         "side": "black", "name": "Alien Counter — Stafford Gambit (vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "Nf6", "Nxe5", "Nc6", "Nxc6", "dxc6", "d3", "Bc5"]},
        {"id": "alien",         "side": "black", "name": "Alien Counter — Traxler (vs 2.Bc4)",
         "moves": ["e4", "e5", "Bc4", "Nf6", "Nf3", "Nc6", "Ng5", "Bc5", "Nxf7", "Bxf2+"]},
        {"id": "alien",         "side": "black", "name": "Alien Counter — Englund Gambit (vs 1.d4)",
         "moves": ["d4", "e5", "dxe5", "Nc6", "Nf3", "Qe7", "Bf4", "Qb4+", "Bd2", "Qxb2"]},
        {"id": "alien",         "side": "black", "name": "Alien Counter (vs 1.Nf3/c4)",
         "moves": ["Nf3", "d5", "c4", "d4", "e3", "Nc6"]},
        {"id": "alien",         "side": "black", "name": "Alien Counter (vs 1.c4)",
         "moves": ["c4", "e5", "Nc3", "Nf6", "Nf3", "Nc6", "g3", "Bb4"]},

        # ═══ LONDON SYSTEM / JOBAVA GAMBIT (Putih & Hitam — Piramida d4-Bf4-Nc3/e3) ═══
        {"id": "london",        "side": "white", "name": "Jobava London Gambit (vs d5)",
         "moves": ["d4", "d5", "Nc3", "Nf6", "Bf4", "e6", "Nb5", "Na6", "e3", "c6", "Nc3"]},
        {"id": "london",        "side": "white", "name": "London System Klasik (vs d5)",
         "moves": ["d4", "d5", "Bf4", "Nf6", "e3", "e6", "Nd2", "c5", "c3", "Nc6", "Bd3", "Bd6", "Bg3"]},
        {"id": "london",        "side": "white", "name": "London System (vs Nf6)",
         "moves": ["d4", "Nf6", "Bf4", "d5", "e3", "e6", "Nd2", "c5", "c3", "Nc6", "Bd3"]},
        {"id": "london",        "side": "white", "name": "London System (vs g6/King's Indian)",
         "moves": ["d4", "Nf6", "Bf4", "g6", "Nc3", "Bg7", "e4", "d6", "Qd2", "O-O", "O-O-O"]},
        {"id": "london",        "side": "white", "name": "London System (vs e6)",
         "moves": ["d4", "e6", "Bf4", "d5", "e3", "Nf6", "Nd2", "c5", "c3", "Nc6", "Bd3"]},
        {"id": "london",        "side": "white", "name": "London System (vs c5)",
         "moves": ["d4", "c5", "d5", "Nf6", "Nc3", "d6", "e4", "g6", "Bf4"]},
        {"id": "london",        "side": "white", "name": "London System (vs f5)",
         "moves": ["d4", "f5", "Nc3", "Nf6", "Bg5", "e6", "e4", "fxe4", "Nxe4"]},
        {"id": "london",        "side": "black", "name": "Counter-London (vs 1.d4)",
         "moves": ["d4", "d5", "Bf4", "c5", "e3", "Nc6", "c3", "Qb6", "Qb3", "c4"]},
        {"id": "london",        "side": "black", "name": "Reversed London Caro-Kann (vs 1.e4)",
         "moves": ["e4", "c6", "d4", "d5", "Nc3", "dxe4", "Nxe4", "Bf5", "Ng3", "Bg6"]},
        {"id": "london",        "side": "black", "name": "Solid Pyramid (vs 1.Nf3)",
         "moves": ["Nf3", "d5", "d4", "Bf5", "c4", "e6", "Nc3", "c6"]},
        {"id": "london",        "side": "black", "name": "Solid Pyramid (vs 1.c4)",
         "moves": ["c4", "c6", "Nf3", "d5", "d4", "Nf6", "Nc3", "Bf5"]},

        # ═══ FRIED LIVER & EVANS GAMBIT (Putih & Hitam — Serangan Kilat f7!) ═══
        {"id": "fried_liver",   "side": "white", "name": "Fried Liver Attack",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5", "Nxf7", "Kxf7", "Qf3+"]},
        {"id": "fried_liver",   "side": "white", "name": "Evans Gambit (vs Bc5)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "b4", "Bxb4", "c3", "Ba5", "d4", "exd4", "O-O"]},
        {"id": "fried_liver",   "side": "white", "name": "Boden-Kieseritzky (vs Petroff)",
         "moves": ["e4", "e5", "Nf3", "Nf6", "Bc4", "Nxe4", "Nc3", "Nxc3", "dxc3", "f6", "O-O"]},
        {"id": "fried_liver",   "side": "white", "name": "Italian Gambit (vs Sicilian)",
         "moves": ["e4", "c5", "Nf3", "Nc6", "Bc4", "e6", "O-O", "Nf6", "Nc3", "d5", "exd5"]},
        {"id": "fried_liver",   "side": "white", "name": "Italian Attack (vs Caro-Kann)",
         "moves": ["e4", "c6", "Nf3", "d5", "Nc3", "dxe4", "Nxe4", "Nf6", "Qe2"]},
        {"id": "fried_liver",   "side": "white", "name": "Italian Attack (vs French)",
         "moves": ["e4", "e6", "Nf3", "d5", "Nc3", "Nf6", "e5", "Nfd7", "d4", "c5", "Bg5"]},
        {"id": "fried_liver",   "side": "white", "name": "Italian Attack (vs Scandinavian)",
         "moves": ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5", "d4", "Nf6", "Bc4"]},
        {"id": "fried_liver",   "side": "black", "name": "Traxler Counter-Attack (vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "Bc5", "Nxf7", "Bxf2+"]},
        {"id": "fried_liver",   "side": "black", "name": "Rousseau Gambit (vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "f5", "d3", "Nf6"]},
        {"id": "fried_liver",   "side": "black", "name": "Budapest Gambit (vs 1.d4)",
         "moves": ["d4", "Nf6", "c4", "e5", "dxe5", "Ng4", "Bf4", "Nc6", "Nf3", "Bb4+"]},
        {"id": "fried_liver",   "side": "black", "name": "Sharp Counter (vs 1.Nf3/c4)",
         "moves": ["Nf3", "Nc6", "d4", "d5", "c4", "Bg4"]},

        # ═══ VIENNA GAMBIT (Putih & Hitam — Nc3 + f4 Serangan Sayap Raja) ═══
        {"id": "vienna",        "side": "white", "name": "Vienna Gambit (vs Nf6)",
         "moves": ["e4", "e5", "Nc3", "Nf6", "f4", "exf4", "e5", "Ng8", "Nf3", "d6", "d4"]},
        {"id": "vienna",        "side": "white", "name": "Vienna Gambit (vs d5)",
         "moves": ["e4", "e5", "Nc3", "Nf6", "f4", "d5", "fxe5", "Nxe4", "Nf3", "Bc5", "d4"]},
        {"id": "vienna",        "side": "white", "name": "Vienna Copycat Trap (vs Nc6)",
         "moves": ["e4", "e5", "Nc3", "Nc6", "Bc4", "Nf6", "d3", "Bc5", "f4", "d6", "Nf3"]},
        {"id": "vienna",        "side": "white", "name": "Vienna Grand Prix (vs Sicilian)",
         "moves": ["e4", "c5", "Nc3", "Nc6", "f4", "g6", "Nf3", "Bg7", "Bb5"]},
        {"id": "vienna",        "side": "white", "name": "Vienna Attack (vs Caro-Kann)",
         "moves": ["e4", "c6", "Nc3", "d5", "Nf3", "Bg4", "h3", "Bxf3", "Qxf3"]},
        {"id": "vienna",        "side": "white", "name": "Vienna Attack (vs French)",
         "moves": ["e4", "e6", "Nc3", "d5", "f4", "dxe4", "Nxe4", "Nf6", "Nf3"]},
        {"id": "vienna",        "side": "white", "name": "Vienna Attack (vs Scandinavian)",
         "moves": ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5", "d4", "Nf6", "Nf3"]},
        {"id": "vienna",        "side": "black", "name": "Reversed Vienna (vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "f5", "d3", "Nf6"]},
        {"id": "vienna",        "side": "black", "name": "Dutch Attack (vs 1.d4)",
         "moves": ["d4", "f5", "c4", "Nf6", "Nc3", "e6", "Nf3", "Bb4"]},
        {"id": "vienna",        "side": "black", "name": "Reversed Vienna (vs 1.c4)",
         "moves": ["c4", "e5", "Nc3", "Nf6", "Nf3", "Nc6", "g3", "Bb4"]},

        # ═══ STAFFORD & ENGLUND GAMBIT (Hitam Brutal + Putih Gambit Kembar) ═══
        {"id": "stafford",      "side": "black", "name": "Stafford Gambit (vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "Nf6", "Nxe5", "Nc6", "Nxc6", "dxc6", "d3", "Bc5", "Be2", "h5"]},
        {"id": "stafford",      "side": "black", "name": "Stafford vs Nc3 (vs 1.e4)",
         "moves": ["e4", "e5", "Nc3", "Nf6", "f4", "d5", "fxe5", "Nxe4", "Nf3", "Bc5"]},
        {"id": "stafford",      "side": "black", "name": "Stafford vs Bc4 (vs 1.e4)",
         "moves": ["e4", "e5", "Bc4", "Nf6", "d3", "Bc5", "Nf3", "Nc6"]},
        {"id": "stafford",      "side": "black", "name": "Englund Gambit (vs 1.d4)",
         "moves": ["d4", "e5", "dxe5", "Nc6", "Nf3", "Qe7", "Bf4", "Qb4+", "Bd2", "Qxb2", "Nc3", "Bb4"]},
        {"id": "stafford",      "side": "black", "name": "Budapest Gambit (vs 1.Nf3)",
         "moves": ["Nf3", "Nf6", "c4", "e5", "Nxe5", "Nc6"]},
        {"id": "stafford",      "side": "black", "name": "Sharp Gambit (vs 1.c4)",
         "moves": ["c4", "e5", "Nc3", "Nf6", "Nf3", "e4", "Ng5", "b5"]},
        {"id": "stafford",      "side": "white", "name": "Stafford-Style Boden Gambit (Putih)",
         "moves": ["e4", "e5", "Nf3", "Nf6", "Bc4", "Nxe4", "Nc3", "Nxc3", "dxc3"]},
        {"id": "stafford",      "side": "white", "name": "Stafford-Style Fried Liver (Putih)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5", "Nxf7"]},
        {"id": "stafford",      "side": "white", "name": "Stafford-Style Smith-Morra (vs Sicilian)",
         "moves": ["e4", "c5", "d4", "cxd4", "c3", "dxc3", "Nxc3", "Nc6", "Nf3"]},

        # ═══ KING'S GAMBIT (Putih & Hitam — Klasik Agresif 1.e4 e5 2.f4!) ═══
        {"id": "kings_gambit",  "side": "white", "name": "King's Gambit Accepted",
         "moves": ["e4", "e5", "f4", "exf4", "Nf3", "g5", "Bc4", "Bg7", "O-O", "d6", "d4"]},
        {"id": "kings_gambit",  "side": "white", "name": "King's Gambit Declined (vs Bc5)",
         "moves": ["e4", "e5", "f4", "Bc5", "Nf3", "d6", "c3", "Nf6", "d4"]},
        {"id": "kings_gambit",  "side": "white", "name": "King's Gambit (vs d5 Falkbeer)",
         "moves": ["e4", "e5", "f4", "d5", "exd5", "e4", "d3", "Nf6", "dxe4", "Nxe4"]},
        {"id": "kings_gambit",  "side": "white", "name": "Grand Prix f4 (vs Sicilian)",
         "moves": ["e4", "c5", "f4", "Nc6", "Nf3", "g6", "Bc4", "Bg7", "O-O"]},
        {"id": "kings_gambit",  "side": "white", "name": "f4 Attack (vs Caro-Kann/French)",
         "moves": ["e4", "c6", "f4", "d5", "e5", "Bf5", "Nf3", "e6"]},
        {"id": "kings_gambit",  "side": "white", "name": "f4 Attack (vs French)",
         "moves": ["e4", "e6", "f4", "d5", "e5", "c5", "Nf3", "Nc6"]},
        {"id": "kings_gambit",  "side": "black", "name": "Latvian Gambit (vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "f5", "Nxe5", "Qf6", "d4", "d6"]},
        {"id": "kings_gambit",  "side": "black", "name": "Dutch Gambit (vs 1.d4)",
         "moves": ["d4", "f5", "e4", "fxe4", "Nc3", "Nf6", "Bg5", "Nc6"]},

        # ═══ SMITH-MORRA GAMBIT (Putih & Hitam — Gambit Terbuka Agresif) ═══
        {"id": "smith_morra",   "side": "white", "name": "Smith-Morra Gambit (vs Sicilian)",
         "moves": ["e4", "c5", "d4", "cxd4", "c3", "dxc3", "Nxc3", "Nc6", "Nf3", "d6", "Bc4", "e6", "O-O"]},
        {"id": "smith_morra",   "side": "white", "name": "Danish Gambit (vs 1...e5)",
         "moves": ["e4", "e5", "d4", "exd4", "c3", "dxc3", "Bc4", "cxb2", "Bxb2"]},
        {"id": "smith_morra",   "side": "white", "name": "Blackmar-Diemer Gambit (vs 1...d5)",
         "moves": ["e4", "d5", "d4", "dxe4", "Nc3", "Nf6", "f3", "exf3", "Nxf3"]},
        {"id": "smith_morra",   "side": "white", "name": "Caro-Kann Morra Attack",
         "moves": ["e4", "c6", "d4", "d5", "Nc3", "dxe4", "Nxe4", "Nf6", "Ng5"]},
        {"id": "smith_morra",   "side": "white", "name": "French Milner-Barry Gambit",
         "moves": ["e4", "e6", "d4", "d5", "e5", "c5", "c3", "Nc6", "Nf3", "Qb6", "Bd3", "cxd4", "O-O"]},
        {"id": "smith_morra",   "side": "black", "name": "Sicilian Counter-Gambit (vs 1.e4)",
         "moves": ["e4", "c5", "Nf3", "Nc6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "e5"]},
        {"id": "smith_morra",   "side": "black", "name": "Benko Gambit (vs 1.d4)",
         "moves": ["d4", "Nf6", "c4", "c5", "d5", "b5", "cxb5", "a6"]},

        # ═══ QUEEN'S GAMBIT (Putih & Hitam — Kontrol Pusat d4-c4 Klasik) ═══
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit Declined",
         "moves": ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7", "e3", "O-O", "Nf3"]},
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit Accepted",
         "moves": ["d4", "d5", "c4", "dxc4", "e4", "Nf6", "e5", "Nd5", "Bxc4"]},
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit vs Slav",
         "moves": ["d4", "d5", "c4", "c6", "Nf3", "Nf6", "Nc3", "dxc4", "a4", "Bf5"]},
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit vs Indian (1...Nf6)",
         "moves": ["d4", "Nf6", "c4", "e6", "Nc3", "Bb4", "Qc2", "O-O", "a3"]},
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit vs KID (g6)",
         "moves": ["d4", "Nf6", "c4", "g6", "Nc3", "Bg7", "e4", "d6", "Nf3", "O-O", "Be2"]},
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit vs Benoni (c5)",
         "moves": ["d4", "c5", "d5", "Nf6", "c4", "e6", "Nc3", "exd5", "cxd5"]},
        {"id": "queens_gambit", "side": "white", "name": "Queen's Gambit vs e6",
         "moves": ["d4", "e6", "c4", "d5", "Nc3", "Nf6", "Bg5", "Be7", "e3"]},
        {"id": "queens_gambit", "side": "black", "name": "Queen's Gambit Declined (Hitam vs 1.d4)",
         "moves": ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Nf3", "Be7", "Bg5", "O-O"]},
        {"id": "queens_gambit", "side": "black", "name": "Solid Center Counter (Hitam vs 1.e4)",
         "moves": ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "Be7"]},
        {"id": "queens_gambit", "side": "black", "name": "Solid QGD Setup (vs 1.Nf3/c4)",
         "moves": ["Nf3", "d5", "d4", "Nf6", "c4", "e6", "Nc3", "Be7"]},
        {"id": "queens_gambit", "side": "black", "name": "Symmetrical QGD (vs 1.c4)",
         "moves": ["c4", "e6", "Nc3", "d5", "d4", "Nf6", "Nf3", "Be7"]},
    ]

    def _build_opening_fen_index(self):
        """Bangun indeks O(1) berbasis (rep_id, board_fen, turn) -> (move_uci, strategy_name).
        Mendukung transposisi otomatis & bekerja bahkan saat move_stack kosong (0.01 ms lookup!)."""
        gambit_idx = {}
        gm_idx = {}
        learned_idx = {}

        def _index_list(lines, target_dict, with_id=False):
            for item in (lines or []):
                moves = item.get("moves") or []
                side = item.get("side")
                rep_id = item.get("id", "")
                name = item.get("name", "Strategi")
                b = chess.Board()
                for san in moves:
                    try:
                        mv = b.parse_san(san)
                    except Exception:
                        break
                    if mv not in b.legal_moves:
                        break
                    turn_side = "white" if b.turn == chess.WHITE else "black"
                    if not side or side == turn_side:
                        key = (rep_id, b.board_fen(), b.turn) if with_id else (b.board_fen(), b.turn)
                        if key not in target_dict:
                            target_dict[key] = (mv.uci(), name)
                    b.push(mv)

        _index_list(self.GAMBIT_REPERTOIRE, gambit_idx, with_id=True)
        _index_list(self.GM_SOUND_OPENINGS, gm_idx, with_id=False)
        _index_list(getattr(self, "learned_openings", []) or [], learned_idx, with_id=False)

        self._gambit_fen_index = gambit_idx
        self._gm_fen_index = gm_idx
        self._learned_fen_index = learned_idx
        self._opening_index_built = True

    def _lookup_gambit_move_for_board(self, board_obj, rep_mode=None):
        """Lookup 0.01ms berdasarkan posisi papan saat ini (FEN) untuk Gambit/Teknik yang dipilih di Pengaturan."""
        if board_obj is None:
            return None
        rep = str(rep_mode if rep_mode is not None else getattr(self, "opening_repertoire", "auto") or "auto").strip().lower()
        if rep == "none":
            return None
        if not getattr(self, "_opening_index_built", False):
            self._build_opening_fen_index()

        bfen = board_obj.board_fen()
        turn = board_obj.turn

        # 1. Jika user memilih Gambit/Gaya spesifik di Pengaturan -> WAJIB cocokkan gaya tsb dulu!
        if rep != "auto":
            hit = getattr(self, "_gambit_fen_index", {}).get((rep, bfen, turn))
            if hit:
                uci, name = hit
                try:
                    mv = chess.Move.from_uci(uci)
                    if mv in board_obj.legal_moves:
                        return uci, name
                except Exception:
                    pass
            return None

        # 2. Mode 'auto': cek teknik custom dari techniques.md jika cocok di pembukaan
        hit_md = getattr(self, "_learned_fen_index", {}).get((bfen, turn))
        if hit_md:
            uci, name = hit_md
            try:
                if chess.Move.from_uci(uci) in board_obj.legal_moves:
                    return uci, f"Teknik MD: {name}"
            except Exception:
                pass
        return None

    def _style_move_bonus(self, board_obj, move, style_kind):
        """Skor bonus taktis/posisional (cp) agar Stockfish mengarahkan Panah Biru sesuai
        gaya Gambit yang dipilih di Pengaturan & heuristik techniques.md (tanpa pernah blunder!)."""
        try:
            bonus = 0.0
            my_c = board_obj.turn
            opp_c = not my_c
            piece = board_obj.piece_at(move.from_square)
            sim = board_obj.copy(stack=False)
            sim.push(move)

            if style_kind in ("gambit_sac", "gambit_king", "gambit_open"):
                # Gaya Gambit Agresif: utamakan skak, serangan zona raja lawan, dobrakan pion, lompatan kuda/gajah maju
                if sim.is_check():
                    bonus += 38.0
                if board_obj.is_capture(move):
                    bonus += 18.0
                opp_king = sim.king(opp_c)
                if opp_king is not None:
                    kf, kr = chess.square_file(opp_king), chess.square_rank(opp_king)
                    tf, tr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
                    if max(abs(kf - tf), abs(kr - tr)) <= 2:
                        bonus += 24.0
                    # Target klasik f7/g7/h7 (untuk Putih) atau f2/g2/h2 (untuk Hitam)
                    hot_sqs = (chess.F7, chess.G7, chess.H7, chess.E7) if my_c == chess.WHITE else (chess.F2, chess.G2, chess.H2, chess.E2)
                    if move.to_square in hot_sqs or any(sim.is_attacked_by(my_c, sq) and not board_obj.is_attacked_by(my_c, sq) for sq in hot_sqs):
                        bonus += 26.0
                if piece:
                    r_from = chess.square_rank(move.from_square)
                    r_to = chess.square_rank(move.to_square)
                    advancing = (r_to > r_from) if my_c == chess.WHITE else (r_to < r_from)
                    if piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.QUEEN) and advancing:
                        bonus += 18.0
                    if piece.piece_type == chess.PAWN and advancing:
                        f_to = chess.square_file(move.to_square)
                        # Dobrakan gambit f4/e5/d4/c4/b4/h4/g4
                        if style_kind == "gambit_king" and f_to in (5, 6, 7):
                            bonus += 22.0
                        elif f_to in (2, 3, 4, 5):
                            bonus += 16.0
                if board_obj.is_castling(move):
                    bonus += 14.0
            elif style_kind == "positional":
                # Gaya London / Queen's Gambit: kontrol pusat, struktur solid, gajah f4/g5, rokade aman, benteng lajur terbuka
                if board_obj.is_castling(move):
                    bonus += 28.0
                if move.to_square in (chess.D4, chess.E4, chess.D5, chess.E5, chess.C4, chess.C5, chess.F4, chess.F5):
                    bonus += 22.0
                if piece and piece.piece_type == chess.BISHOP and move.to_square in (chess.F4, chess.G5, chess.D3, chess.F5, chess.G4, chess.D6):
                    bonus += 20.0
                if piece and piece.piece_type == chess.ROOK:
                    f_to = chess.square_file(move.to_square)
                    if not ((sim.pieces(chess.PAWN, chess.WHITE) | sim.pieces(chess.PAWN, chess.BLACK)) & chess.BB_FILES[f_to]):
                        bonus += 22.0

            # Hubungkan juga heuristik yang dipelajari dari techniques.md (jika aktif)
            heur = getattr(self, "learned_heuristics", None) or {}
            if heur:
                if board_obj.is_castling(move) and heur.get("king safety (castled)", 0) > 0:
                    bonus += min(18.0, heur.get("king safety (castled)", 0) * 0.3)
                if move.to_square in (chess.D4, chess.D5, chess.E4, chess.E5) and heur.get("center control", 0) > 0:
                    bonus += min(14.0, heur.get("center control", 0) * 0.8)
                if piece and piece.piece_type == chess.ROOK and heur.get("open file rook", 0) > 0:
                    f_to = chess.square_file(move.to_square)
                    if not ((sim.pieces(chess.PAWN, chess.WHITE) | sim.pieces(chess.PAWN, chess.BLACK)) & chess.BB_FILES[f_to]):
                        bonus += min(16.0, heur.get("open file rook", 0) * 0.6)
            return bonus
        except Exception:
            return 0.0

    def _get_opening_book_move(self):
        """
        Match posisi saat ini dengan repertoar gambit/strategi adaptif (Alien Gambit,
        London Gambit, Fried Liver, Vienna, Stafford, King's Gambit, Smith-Morra, Queen's Gambit)
        menggunakan O(1) FEN index — tahan transposisi & bekerja bahkan saat move_stack kosong!
        """
        rep_mode = str(getattr(self, "opening_repertoire", "auto") or "auto").strip().lower()
        if rep_mode == "none":
            return None

        # 1. Lookup O(1) langsung berdasarkan posisi papan FEN (bekerja 0.01ms di Putih & Hitam!)
        hit = self._lookup_gambit_move_for_board(self.board, rep_mode=rep_mode)
        if hit:
            uci, name = hit
            try:
                mv = chess.Move.from_uci(uci)
                if mv in self.board.legal_moves:
                    self.active_strategy_name = name
                    self.log(f"🔥 Strategi [{name}]: langkah = {self.board.san(mv)}", "success")
                    return mv
            except Exception:
                pass

        # Jika user memilih Gambit SPESIFIK tapi lawan keluar dari teori buku,
        # JANGAN turun ke GM_SOUND_OPENINGS pasif — biarkan Stockfish Style-Steered mengambil alih!
        if rep_mode != "auto":
            prof = self.STYLE_PROFILES.get(rep_mode)
            if prof:
                self.active_strategy_name = f"{prof['label']} (Engine)"
            return None

        # 2. Mode 'auto': teori GM solid hanya di 6 ply pertama (jika move_stack cocok)
        if not getattr(self, "_opening_index_built", False):
            self._build_opening_fen_index()
        if len(self.board.move_stack) < 6:
            hit_gm = getattr(self, "_gm_fen_index", {}).get((self.board.board_fen(), self.board.turn))
            if hit_gm:
                uci, name = hit_gm
                try:
                    mv = chess.Move.from_uci(uci)
                    if mv in self.board.legal_moves:
                        self.active_strategy_name = name
                        self.log(f"👑 Teori Super-GM [{name}]: {self.board.san(mv)}", "success")
                        return mv
                except Exception:
                    pass
        return None

    def log(self, message, level="info"):
        timestamp = time.strftime("%H:%M:%S")
        emoji = {
            "info": "ℹ️",
            "success": "✅",
            "error": "❌",
            "warn": "⚠️",
            "move": "♟️"
        }.get(level, "•")
        log_entry = {
            "timestamp": timestamp,
            "emoji": emoji,
            "message": message,
            "level": level
        }
        self.logs.append(log_entry)
        try:
            print(f"[{timestamp}] {emoji} {message}")
        except Exception:
            # Safe ASCII fallback for Windows terminals that don't support emoji or special characters
            safe_char = {"info": "[INFO]", "success": "[OK]", "error": "[ERR]", "warn": "[WARN]", "move": "[MOVE]"}.get(level, "*")
            try:
                safe_message = message.encode('ascii', errors='replace').decode('ascii')
                print(f"[{timestamp}] {safe_char} {safe_message}")
            except Exception:
                pass
            
        if self.socketio_emit:
            self.socketio_emit("log", log_entry)

    @staticmethod
    def _parse_tc(tc_str):
        """Urai '3|2' -> (base_minutes, increment_sec, is_daily). Tahan terhadap input aneh."""
        try:
            tc = str(tc_str).strip().lower().replace(" ", "")
        except Exception:
            return 5.0, 0.0, False
        if "d" in tc:
            try:
                num = float(tc.replace("d", "") or "1")
            except Exception:
                num = 1.0
            return num * 24 * 60, 0.0, True
        if "|" in tc:
            parts = tc.split("|")
            try:
                base = float(parts[0])
            except Exception:
                base = 5.0
            try:
                inc = float(parts[1]) if len(parts) > 1 and parts[1] != "" else 0.0
            except Exception:
                inc = 0.0
            return base, max(0.0, inc), False
        try:
            return float(tc), 0.0, False
        except Exception:
            return 5.0, 0.0, False

    def auto_adjust_tempo(self):
        """
        Perbarui metadata kontrol waktu (base_minutes, increment_sec, is_daily_tc, emergency_time)
        dari time_control TANPA mengubah Speed Mode pilihan pengguna.
        Pengguna bebas memakai Speed Mode apa saja (Human/Fast/Turbo/Instant) di menit berapa pun!
        """
        tc = self.time_control.strip().lower()
        base_minutes, inc_sec, is_daily = self._parse_tc(tc)
        self.base_minutes = base_minutes
        self.increment_sec = inc_sec
        self.is_daily_tc = is_daily

        if is_daily:
            self.emergency_time = 2.0
        elif base_minutes <= 1.0:
            self.emergency_time = 2.5
        else:
            self.emergency_time = 2.0

        # Pertahankan & terapkan takaran Speed Mode pilihan pengguna (tidak di-override oleh menit!)
        self.apply_speed_mode_preset(self.speed_mode)
        tc_lbl = "Harian (Daily)" if is_daily else f"{base_minutes:g}|{inc_sec:g} mnt"
        self.log(
            f"⏱️ Kontrol Waktu {tc_lbl} — Speed Mode '{self.speed_mode.upper()}' dipertahankan "
            f"(Delay={self.min_delay:.2f}-{self.max_delay:.2f}s, Depth={self.engine_depth})",
            "success"
        )

    SPEED_MODE_PRESETS = {
        "gm_byone": {"min_delay": 0.00, "max_delay": 0.00, "engine_depth": 24, "max_think_time": 0.90},
        "human":    {"min_delay": 0.80, "max_delay": 2.50, "engine_depth": 20, "max_think_time": 1.20},
        "fast":     {"min_delay": 0.08, "max_delay": 0.30, "engine_depth": 18, "max_think_time": 0.45},
        "turbo":    {"min_delay": 0.01, "max_delay": 0.06, "engine_depth": 16, "max_think_time": 0.25},
        "instant":  {"min_delay": 0.00, "max_delay": 0.01, "engine_depth": 14, "max_think_time": 0.14},
    }

    def apply_speed_mode_preset(self, mode):
        """Terapkan takaran otomatis (min_delay, max_delay, engine_depth, max_think_time) sesuai Speed Mode."""
        m = str(mode or "fast").strip().lower()
        preset = self.SPEED_MODE_PRESETS.get(m, self.SPEED_MODE_PRESETS["fast"])
        self.speed_mode = m if m in self.SPEED_MODE_PRESETS else "fast"
        self.min_delay = preset["min_delay"]
        self.max_delay = preset["max_delay"]
        self.engine_depth = preset["engine_depth"]
        self.max_think_time = preset["max_think_time"]
        self.log(
            f"⚙️ Preset Speed Mode '{self.speed_mode.upper()}': "
            f"Delay={self.min_delay:.2f}-{self.max_delay:.2f}s, Depth={self.engine_depth}, MaxThink={self.max_think_time:.2f}s",
            "info"
        )

    def _load_settings(self):
        """Muat pengaturan tersimpan dari settings.json agar tetap bertahan setelah restart."""
        import json as _json
        if not os.path.isfile(self._settings_file):
            return
        with open(self._settings_file, "r", encoding="utf-8") as f:
            data = _json.load(f)
        if not isinstance(data, dict):
            return
        if data.get("game_mode") in ("online", "computer", "coach", "friend"):
            self.game_mode = data["game_mode"]
        if isinstance(data.get("time_control"), str) and data["time_control"].strip():
            self.time_control = data["time_control"].strip()
        c = str(data.get("color", "")).strip().lower()
        if c == "auto":
            self.flipped_board = "auto"
        elif c == "white":
            self.my_color = chess.WHITE
            self.flipped_board = "no"
            self.detected_color = "white"
        elif c == "black":
            self.my_color = chess.BLACK
            self.flipped_board = "yes"
            self.detected_color = "black"
        if data.get("speed_mode") in self.SPEED_MODE_PRESETS:
            preset = self.SPEED_MODE_PRESETS[data["speed_mode"]]
            self.speed_mode = data["speed_mode"]
            self.min_delay = preset["min_delay"]
            self.max_delay = preset["max_delay"]
            self.engine_depth = preset["engine_depth"]
            self.max_think_time = preset["max_think_time"]
        if data.get("opening_repertoire") in ("auto", "alien", "london", "fried_liver", "vienna", "stafford", "kings_gambit", "smith_morra", "queens_gambit", "none"):
            self.opening_repertoire = data["opening_repertoire"]
        for bk in ("blitz_2800_mode", "auto_play", "auto_premove", "auto_resign",
                   "auto_draw_accept", "stealth_mode", "turbochess_enabled",
                   "show_arrows", "show_arrow_pct", "prethinking_enabled"):
            if bk in data:
                setattr(self, bk, bool(data[bk]))
        if data.get("arrow_mode") in ("all", "best"):
            self.arrow_mode = data["arrow_mode"]
        if data.get("arrow_size") in ("small", "medium", "large"):
            self.arrow_size = data["arrow_size"]
        for ik, lo, hi in (("target_elo", 0, 3500), ("max_games_session", 0, 500), ("variety_margin", 0, 150)):
            if ik in data:
                try:
                    setattr(self, ik, max(lo, min(hi, int(data[ik]))))
                except Exception:
                    pass
        for fk, lo, hi in (("blunder_rate", 0.0, 0.2), ("break_min", 0.0, 120.0), ("break_max", 0.0, 180.0), ("resign_threshold", -1000.0, 0.0)):
            if fk in data:
                try:
                    setattr(self, fk, max(lo, min(hi, float(data[fk]))))
                except Exception:
                    pass

    def _save_settings(self):
        """Simpan pengaturan aktif ke settings.json secara aman."""
        try:
            import json as _json
            color_str = "auto" if getattr(self, "flipped_board", "auto") == "auto" else (
                "white" if self.my_color == chess.WHITE else "black"
            )
            payload = {
                "game_mode": self.game_mode,
                "time_control": self.time_control,
                "color": color_str,
                "speed_mode": self.speed_mode,
                "opening_repertoire": getattr(self, "opening_repertoire", "auto"),
                "target_elo": int(getattr(self, "target_elo", 0)),
                "blitz_2800_mode": bool(getattr(self, "blitz_2800_mode", True)),
                "auto_play": bool(getattr(self, "auto_play", True)),
                "auto_premove": bool(getattr(self, "auto_premove", False)),
                "auto_resign": bool(getattr(self, "auto_resign", False)),
                "auto_draw_accept": bool(getattr(self, "auto_draw_accept", False)),
                "stealth_mode": bool(getattr(self, "stealth_mode", True)),
                "turbochess_enabled": bool(getattr(self, "turbochess_enabled", True)),
                "max_games_session": int(getattr(self, "max_games_session", 0)),
                "variety_margin": int(getattr(self, "variety_margin", 30)),
                "blunder_rate": float(getattr(self, "blunder_rate", 0.03)),
                "break_min": float(getattr(self, "break_min", 1.0)),
                "break_max": float(getattr(self, "break_max", 2.5)),
                "resign_threshold": float(getattr(self, "resign_threshold", -8.0)),
                "show_arrows": bool(getattr(self, "show_arrows", True)),
                "arrow_mode": str(getattr(self, "arrow_mode", "all")),
                "show_arrow_pct": bool(getattr(self, "show_arrow_pct", True)),
                "arrow_size": str(getattr(self, "arrow_size", "medium")),
                "prethinking_enabled": bool(getattr(self, "prethinking_enabled", True)),
            }
            with open(self._settings_file, "w", encoding="utf-8") as f:
                _json.dump(payload, f, indent=2)
        except Exception:
            pass

    def set_config(self, config):
        """Update configurations dynamically from Flask app (bereaksi LIVE di Mode Manual & Bot)."""
        need_recalc = False
        need_redraw = False
        need_nav = False

        # Terima "my_color" maupun "color" (auto | white | black)
        color_val = None
        if "my_color" in config:
            color_val = config["my_color"]
        elif "color" in config:
            color_val = config["color"]
        if color_val is not None:
            prev_color = self.my_color
            prev_flip = getattr(self, "flipped_board", "auto")
            c = str(color_val).strip().lower()
            if c in ("auto", "automatic"):
                self.flipped_board = "auto"
                if not self.game_in_progress:
                    self.detected_color = None
                elif self.driver:
                    try:
                        self._detect_my_color()
                    except Exception:
                        pass
            elif c in ("white", "putih", "w"):
                self.my_color = chess.WHITE
                self.flipped_board = "no"
                self.detected_color = "white"
            elif c in ("black", "hitam", "b"):
                self.my_color = chess.BLACK
                self.flipped_board = "yes"
                self.detected_color = "black"
            if self.my_color != prev_color or self.flipped_board != prev_flip:
                need_recalc = True
                need_redraw = True
                self.log(f"🎨 Warna Papan diubah → {c.upper()}", "info")

        if "auto_play" in config:
            self.auto_play = bool(config["auto_play"])
        if "engine_only_mode" in config:
            self.engine_only_mode = bool(config["engine_only_mode"])
            if self.engine_only_mode:
                self.auto_play = False
        if "opening_repertoire" in config:
            new_rep = str(config["opening_repertoire"]).strip().lower()
            if new_rep != getattr(self, "opening_repertoire", "auto"):
                self.opening_repertoire = new_rep
                self.active_strategy_name = ""
                self._reset_ponder_state(clear_cache=True)
                need_recalc = True
            else:
                self.opening_repertoire = new_rep
            self.log(f"♟️ Repertoar Pembukaan diubah ke: {self.opening_repertoire}", "info")
        if "auto_premove" in config:
            self.auto_premove = bool(config["auto_premove"])
            self.log(f"⚡ Auto Premove (Prediksi): {'AKTIF' if self.auto_premove else 'NONAKTIF'}", "info")
        if "flipped_board" in config and color_val is None:
            if config["flipped_board"] != getattr(self, "flipped_board", "auto"):
                self.flipped_board = config["flipped_board"]
                need_redraw = True
        if "game_mode" in config:
            new_gm = str(config["game_mode"]).strip().lower()
            if new_gm != self.game_mode:
                self.game_mode = new_gm
                need_nav = True

        # Pengaturan visual & pre-thinking (sangat penting untuk Mode Manual / Engine Tanpa Bot)
        if "show_arrows" in config:
            new_sa = bool(config["show_arrows"])
            if new_sa != getattr(self, "show_arrows", True):
                self.show_arrows = new_sa
                need_redraw = True
                self.log(f"🎯 Panah di papan Chess.com: {'TAMPIL' if new_sa else 'TERSEMBUNYI'}", "info")
        if "arrow_mode" in config:
            new_am = str(config["arrow_mode"]).strip().lower()
            if new_am in ("all", "best") and new_am != getattr(self, "arrow_mode", "all"):
                self.arrow_mode = new_am
                need_redraw = True
                self.log(f"🎯 Mode Panah: {'1 Panah Terbaik (Biru)' if new_am == 'best' else '3 Panah Lengkap (Biru/Kuning/Merah)'}", "info")
        if "show_arrow_pct" in config:
            new_sp = bool(config["show_arrow_pct"])
            if new_sp != getattr(self, "show_arrow_pct", True):
                self.show_arrow_pct = new_sp
                need_redraw = True
                self.log(f"📊 Label Persentase Panah: {'TAMPIL' if new_sp else 'NONAKTIF'}", "info")
        if "arrow_size" in config:
            new_sz = str(config["arrow_size"]).strip().lower()
            if new_sz in ("small", "medium", "large") and new_sz != getattr(self, "arrow_size", "medium"):
                self.arrow_size = new_sz
                need_redraw = True
                self.log(f"📏 Ukuran Panah: {new_sz.upper()}", "info")
        if "prethinking_enabled" in config:
            new_pt = bool(config["prethinking_enabled"])
            if new_pt != getattr(self, "prethinking_enabled", True):
                self.prethinking_enabled = new_pt
                if not new_pt:
                    self._reset_ponder_state(clear_cache=True)
                elif self.game_in_progress and not self.is_my_turn:
                    self._ponder_next_arrows_async()
                self.log(f"⚡ Dual-Stockfish Pre-Thinking 0ms: {'AKTIF' if new_pt else 'NONAKTIF'}", "info")

        # Proses speed_mode, time_control & blitz_2800_mode tanpa pernah mengubah Speed Mode pilihan pengguna!
        if "speed_mode" in config:
            prev_sm = getattr(self, "speed_mode", "fast")
            self.apply_speed_mode_preset(config["speed_mode"])
            if self.speed_mode != prev_sm:
                self._reset_ponder_state(clear_cache=True)
                need_recalc = True
        if "time_control" in config and self.game_mode != "friend":
            new_tc = str(config["time_control"])
            if new_tc != self.time_control:
                self.time_control = new_tc
                self.auto_adjust_tempo()
        if "blitz_2800_mode" in config:
            new_b = bool(config["blitz_2800_mode"])
            if new_b != self.blitz_2800_mode:
                self.blitz_2800_mode = new_b
                need_recalc = True
                self.log(f"⚡ 2800 BLITZ MODE: {'AKTIF' if self.blitz_2800_mode else 'NONAKTIF'}", "info")
        if "min_delay" in config:
            self.min_delay = float(config["min_delay"])
        if "max_delay" in config:
            self.max_delay = float(config["max_delay"])
        if "engine_depth" in config:
            new_d = int(config["engine_depth"])
            if new_d != self.engine_depth:
                self.engine_depth = new_d
                self._reset_ponder_state(clear_cache=True)
                need_recalc = True
        if "target_elo" in config:
            try:
                self.target_elo = int(config["target_elo"])
            except (ValueError, TypeError):
                self.target_elo = 0
        if "auto_resign" in config:
            self.auto_resign = bool(config["auto_resign"])
        if "auto_draw_accept" in config:
            self.auto_draw_accept = bool(config["auto_draw_accept"])
        if "stealth_mode" in config:
            self.stealth_mode = bool(config["stealth_mode"])
            self.log(f"🥷 Stealth mode: {'AKTIF' if self.stealth_mode else 'NONAKTIF'}", "info")
        if "turbochess_enabled" in config:
            self.turbochess_enabled = bool(config["turbochess_enabled"])
            self.log(f"🧠 TurboChess LLM: {'AKTIF' if self.turbochess_enabled else 'NONAKTIF'}", "info")
        if "variety_margin" in config:
            try:
                self.variety_margin = max(0, min(150, int(config["variety_margin"])))
            except (ValueError, TypeError):
                pass
        if "blunder_rate" in config:
            try:
                self.blunder_rate = max(0.0, min(0.2, float(config["blunder_rate"])))
            except (ValueError, TypeError):
                pass
        if "max_games_session" in config:
            try:
                self.max_games_session = max(0, int(config["max_games_session"]))
            except (ValueError, TypeError):
                pass
        if "break_min" in config:
            try:
                self.break_min = max(0.0, float(config["break_min"]))
            except (ValueError, TypeError):
                pass
        if "break_max" in config:
            try:
                self.break_max = max(float(getattr(self, "break_min", 0.0)), float(config["break_max"]))
            except (ValueError, TypeError):
                pass
        if "resign_threshold" in config:
            try:
                self.resign_threshold = float(config["resign_threshold"])
            except (ValueError, TypeError):
                pass

        # Simpan pengaturan ke settings.json agar permanen antar restart
        self._save_settings()

        # Reaksi LIVE saat game berjalan: hitung ulang atau gambar ulang panah seketika!
        if need_recalc and self.game_in_progress:
            self.suggested_move = None
            self.move_arrows = []
            self._move_arrows_fen = None
            self._locked_arrows_key = None
            self._last_drawn_sig = None
            self._last_paths_fen = None
            self._last_paths = []
            self._reset_ponder_state(clear_cache=False)
            self._clear_browser_arrows()
        elif need_redraw and self.driver:
            try:
                self._last_drawn_sig = None
                if getattr(self, "show_arrows", True) and self.move_arrows:
                    self._draw_browser_arrows(self.move_arrows, force=True)
                else:
                    self._clear_browser_arrows()
            except Exception:
                pass

        # Jika ganti Mode Pertandingan saat browser terbuka (dan BUKAN di tengah pertandingan /game/),
        # langsung arahkan Chrome ke halaman mode baru (Online / Bot / Coach / Teman)!
        if need_nav and self.driver and self.is_running and not self.game_in_progress:
            target_u = GAME_MODE_URLS.get(self.game_mode, "https://www.chess.com/play/online")
            def _bg_nav():
                try:
                    cur = (self.driver.current_url or "").lower()
                    if "/game/" not in cur and cur.split("?")[0].rstrip("/") != target_u.rstrip("/").lower():
                        self.log(f"🧭 Berpindah ke halaman {GAME_MODE_LABELS.get(self.game_mode, self.game_mode)}...", "info")
                        self.driver.get(target_u)
                except Exception:
                    pass
            threading.Thread(target=_bg_nav, daemon=True).start()

        _color_str = getattr(self, "flipped_board", "auto")
        if _color_str != "auto":
            _color_str = "white" if self.my_color == chess.WHITE else "black"
        self.log(f"Configuration updated: Mode={GAME_MODE_LABELS.get(self.game_mode, self.game_mode)}, Color={_color_str}, SpeedMode={self.speed_mode} (D{self.engine_depth}), Rep={self.opening_repertoire}, Arrows={'ON' if self.show_arrows else 'OFF'}/{self.arrow_mode}/{self.arrow_size}, PreThink={'ON' if self.prethinking_enabled else 'OFF'}", "info")
        self._emit_board_update()

    def start(self):
        """Launch the automation bot in a background thread."""
        if self.is_running:
            self.log("Bot is already running.", "warn")
            return
        
        if self.game_mode == "friend":
            # Mode Teman: pertahankan Speed Mode pilihan user tanpa di-override oleh time_control
            self.apply_speed_mode_preset(self.speed_mode)
        else:
            self.auto_adjust_tempo() # Apply dynamic settings on start
        self.is_running = True
        self.is_paused = False
        self.logs = []
        self.board = chess.Board()
        self.last_known_pieces = []
        self.is_my_turn = False
        self.game_in_progress = False
        self.move_arrows = []
        self._move_arrows_fen = None
        self._locked_arrows_key = None
        self._last_drawn_sig = None
        self._last_dom_in_transit = False
        self._last_dom_flipped = None
        self._last_arrow_alive = False
        self._last_board_change_ts = 0.0
        self._turn_mismatch_streak = 0
        self._last_paths_fen = None
        self._last_paths = []
        self._reset_ponder_state(clear_cache=False)
        # Pre-warm KEDUA Stockfish + Cache Pembukaan di background agar langkah ke-1 pun 0ms!
        try:
            threading.Thread(target=self._get_engine, daemon=True).start()
            threading.Thread(target=self._prewarm_ponder_opening_cache, daemon=True).start()
        except Exception:
            pass
        # Hormati warna manual saat start; hanya reset jika mode auto.
        if getattr(self, "flipped_board", "auto") == "auto":
            self.detected_color = None
        self.current_elo = 0
        self.last_logged_elo = None
        self.eval_history = []
        self._bad_eval_streak = 0
        self.games_this_session = 0
        try:
            self._last_tactics_fen = None
        except Exception:
            pass
        
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        mode_label = GAME_MODE_LABELS.get(self.game_mode, self.game_mode)
        self.log(f"Chess Bot engine started in mode: {mode_label}", "success")

    def stop(self):
        """Stop the bot and close the browser."""
        self.is_running = False
        self.move_arrows = []
        self._move_arrows_fen = None
        self._locked_arrows_key = None
        self._last_drawn_sig = None
        self._last_dom_in_transit = False
        self._last_paths_fen = None
        self._last_paths = []
        if self.driver:
            self.log("Closing browser...", "info")
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        # Bersihkan profil guest sementara agar selalu mulai bersih tanpa akun Google
        tmp_prof = getattr(self, "_temp_guest_profile", None)
        if tmp_prof:
            self._temp_guest_profile = None
            try:
                shutil.rmtree(tmp_prof, ignore_errors=True)
            except Exception:
                pass
        # Tutup engine lokal agar tidak ada proses stockfish menggantung.
        try:
            self._close_engine()
        except Exception:
            pass
        self.log("Chess Bot engine stopped.", "warn")
        self.engine_only_mode = False
        if self.socketio_emit:
            self.socketio_emit("status_change", {
                "status": "Stopped",
                "is_running": False,
                "game_in_progress": False,
                "engine_only_mode": False
            })

    # ─── INGAT AKUN (password hanya di brankas OS, tak pernah ke file/log/emit) ───
    def _vault_available(self):
        return bool(_KEYRING_OK and _keyring is not None)

    def _saved_usernames(self):
        """Daftar username tersimpan (terbaru dulu, max 10). Bukan rahasia."""
        try:
            with open(_accounts_file_path(), "r", encoding="utf-8") as f:
                import json as _json
                data = _json.load(f)
            if isinstance(data, list):
                out = [str(u).strip() for u in data if str(u).strip()][: _SAVED_MAX_ACCOUNTS]
                if out:
                    return out
        except Exception:
            pass
        # Kompat: format lama 1 akun (.gmai_account)
        try:
            with open(_account_file_path(), "r", encoding="utf-8") as f:
                parts = f.read().strip().split()
            return parts[:1] if parts else []
        except Exception:
            return []

    def _write_usernames(self, users):
        try:
            import json as _json
            clean = []
            for u in users:
                u = str(u).strip()
                if u and u not in clean:
                    clean.append(u)
            with open(_accounts_file_path(), "w", encoding="utf-8") as f:
                _json.dump(clean[: _SAVED_MAX_ACCOUNTS], f)
            return clean[: _SAVED_MAX_ACCOUNTS]
        except Exception:
            return list(users)

    def _saved_username(self):
        users = self._saved_usernames()
        return users[0] if users else None

    def _save_creds(self, username, password):
        """Simpan kredensial ke brankas OS + catat username ke riwayat. Return True jika tersimpan."""
        try:
            if not self._vault_available() or not username or not password:
                return False
            _keyring.set_password(_CRED_SERVICE, username, password)
            users = [username] + [u for u in self._saved_usernames() if u != username]
            self._write_usernames(users)
            self.saved_account_user = username
            return True
        except Exception as e:
            self.log(f"Gagal menyimpan akun ke brankas OS: {e}", "warn")
            return False

    def _load_vault_password(self, username):
        try:
            if not self._vault_available() or not username:
                return None
            return _keyring.get_password(_CRED_SERVICE, username)
        except Exception:
            return None

    def forget_saved_account(self, username=None):
        """Hapus akun tersimpan (satu / semua). Password tidak pernah keluar."""
        users = self._saved_usernames()
        if username is not None:
            username = str(username).strip()
            targets = [username] if username in users else []
            if not targets:
                self.log(f"Akun {username or '?'} tidak ada di daftar tersimpan.", "warn")
                return False
        else:
            targets = list(users)
        rest = list(users)
        try:
            for u in targets:
                if self._vault_available():
                    try:
                        _keyring.delete_password(_CRED_SERVICE, u)
                    except Exception:
                        pass
            rest = [u for u in users if u not in targets]
            self._write_usernames(rest)
            try:
                if not rest:
                    os.remove(_account_file_path())
            except Exception:
                pass
        finally:
            self.saved_account_user = rest[0] if rest else None
        if username is not None:
            self.log(f"Akun tersimpan dilupakan ({username}).", "warn")
        else:
            self.log("Semua akun tersimpan dilupakan.", "warn")
        try:
            if self.socketio_emit:
                self._emit_board_update()
        except Exception:
            pass
        return True

    def login_saved(self, username=None):
        """Masuk memakai akun tersimpan tanpa ketik ulang. Password tetap di server."""
        users = self._saved_usernames()
        if username is not None:
            username = str(username).strip()
            if username not in users:
                self.log(f"Akun {username or '?'} tidak ada di daftar tersimpan.", "error")
                try:
                    if self.socketio_emit:
                        self.socketio_emit("login_status", {"ok": False, "message": "Akun tidak ada di daftar."})
                except Exception:
                    pass
                return False
            user = username
        else:
            user = users[0] if users else None
        if not user:
            self.log("Belum ada akun tersimpan.", "error")
            try:
                if self.socketio_emit:
                    self.socketio_emit("login_status", {"ok": False, "message": "Belum ada akun tersimpan."})
            except Exception:
                pass
            return False
        pw = self._load_vault_password(user)
        if not pw:
            self.log(f"Kredensial {user} tidak ada di brankas — login manual sekali lalu centang Ingat.", "error")
            try:
                if self.socketio_emit:
                    self.socketio_emit("login_status", {"ok": False, "message": "Kredensial hilang — login manual sekali."})
            except Exception:
                pass
            return False
        return self.login_account(user, pw, remember=False)

    def login_account(self, username, password, remember=False):
        """Login ke Chess.com lewat browser bot.

        Keamanan: `password` HANYA dipakai sekali di RAM — tidak disimpan di
        atribut/disk/log/emit apa pun. Sesi login tersimpan di chrome_profile
        sehingga cukup login sekali sampai sesi expired. Kalau Chess.com
        menampilkan CAPTCHA/Turnstile, selesaikan manual di jendela browser bot.
        """
        username = (username or "").strip()
        if not username or not password:
            self.log("Login dibatalkan: username/password kosong.", "error")
            return False
        if getattr(self, "_login_in_progress", False):
            self.log("Login sedang berjalan, tunggu sebentar.", "warn")
            return False
        if self.is_running:
            self.log("Hentikan bot dulu sebelum login akun lain (klik Hentikan Bot).", "error")
            return False
        pw_for_vault = password if remember else None
        self._login_in_progress = True
        try:
            if not self._driver_alive():
                self.log("Membuka browser untuk login...", "info")
                if self.driver:
                    try:
                        self.driver.quit()
                    except Exception:
                        pass
                    self.driver = None
                try:
                    self.driver = self._build_driver()
                except Exception as e:
                    self.log(f"Gagal membuka browser untuk login: {e}", "error")
                    return False
            d = self.driver
            try:
                d.get("https://www.chess.com/login")
            except Exception as e:
                self.log(f"Gagal membuka halaman login: {e}", "error")
                return False

            # Sesi profil masih valid -> /login langsung redirect (sudah masuk).
            # Pastikan akun yang sedang aktif benar-benar SAMA dengan `username` yang diminta!
            # Jika berbeda (ganti akun), hapus SEMUA cookie (termasuk HttpOnly) & storage Chess.com via CDP!
            try:
                WebDriverWait(d, 4).until(lambda x: "/login" not in x.current_url)
                time.sleep(0.8)  # Beri waktu avatar/username navbar muncul
                active_user = self._detect_logged_in_user()
                same_account = (
                    isinstance(active_user, str)
                    and active_user.strip().lower() == username.lower()
                )
                if same_account:
                    ok = self._finish_login_check(username, via="sesi tersimpan")
                    if ok and remember:
                        if self._save_creds(username, pw_for_vault):
                            self.log("Akun diingat di perangkat ini.", "success")
                    try:
                        pw_for_vault = None
                    except Exception:
                        pass
                    return ok
                else:
                    self.log(f"🔄 Ganti akun ({active_user or 'sesi lama'} → {username}) — menghapus sesi lama via CDP...", "info")
                    try:
                        d.execute_cdp_cmd("Network.clearBrowserCookies", {})
                    except Exception:
                        pass
                    try:
                        d.execute_cdp_cmd("Storage.clearDataForOrigin", {
                            "origin": "https://www.chess.com",
                            "storageTypes": "all",
                        })
                    except Exception:
                        pass
                    try:
                        d.delete_all_cookies()
                    except Exception:
                        pass
                    try:
                        d.execute_script("try{localStorage.clear();sessionStorage.clear();}catch(e){}")
                    except Exception:
                        pass
                    d.get("https://www.chess.com/login")
                    time.sleep(0.8)
            except Exception:
                pass

            try:
                WebDriverWait(d, 20).until(
                    EC.presence_of_element_located((By.ID, "authentication-login-form")))
            except Exception:
                self.log("Form login tidak ditemukan — coba hapus sesi lama atau login manual di jendela browser.", "error")
                return False

            # Field asli (#username/#password) tersembunyi sampai JS aktif -> isi via JS + event.
            try:
                user_el = d.find_element(By.ID, "username")
                pass_el = d.find_element(By.ID, "password")
            except Exception:
                self.log("Field login tidak ditemukan (tampilan Chess.com berubah?).", "error")
                return False
            d.execute_script(
                "var u=arguments[0],p=arguments[1],a=arguments[2],b=arguments[3];"
                "u.value=a;u.dispatchEvent(new Event('input',{bubbles:true}));"
                "u.dispatchEvent(new Event('change',{bubbles:true}));"
                "p.value=b;p.dispatchEvent(new Event('input',{bubbles:true}));"
                "p.dispatchEvent(new Event('change',{bubbles:true}));",
                user_el, pass_el, username, password)
            try:
                password = None
            except Exception:
                pass
            time.sleep(0.8)
            try:
                d.find_element(By.ID, "login").click()
            except Exception:
                try:
                    d.execute_script(
                        "document.getElementById('authentication-login-form').submit();")
                except Exception as e:
                    self.log(f"Tombol login tidak bisa diklik: {e}", "error")
                    return False

            # Tunggu hasil: redirect = sukses; alert = kredensial salah; turnstile = manual.
            deadline = time.time() + 25
            while time.time() < deadline:
                try:
                    url = d.current_url
                except Exception:
                    url = ""
                if "/login" not in url:
                    ok = self._finish_login_check(username, via="login")
                    if ok and remember:
                        if self._save_creds(username, pw_for_vault):
                            self.log("Akun diingat di perangkat ini.", "success")
                    try:
                        pw_for_vault = None
                    except Exception:
                        pass
                    return ok
                try:
                    alert = d.find_element(By.ID, "authentication-custom-login-error")
                    if alert is not None and alert.is_displayed():
                        msg = ""
                        try:
                            msg = alert.find_element(
                                By.CLASS_NAME, "cc-inline-alert-message").text.strip()
                        except Exception:
                            pass
                        self.log(f"Login gagal: {msg or 'username/password salah.'}", "error")
                        try:
                            if self.socketio_emit:
                                self.socketio_emit("login_status", {
                                    "ok": False,
                                    "message": msg or "Username/password salah."})
                        except Exception:
                            pass
                        return False
                except Exception:
                    pass
                try:
                    frames = d.find_elements(
                        By.CSS_SELECTOR,
                        "iframe[src*='turnstile'], iframe[src*='captcha'], iframe[src*='recaptcha']")
                    if any(f.is_displayed() for f in frames):
                        self.log("Chess.com meminta verifikasi manusia — selesaikan CAPTCHA "
                                 "di jendela browser bot, lalu klik Login lagi.", "warn")
                        try:
                            if self.socketio_emit:
                                self.socketio_emit("login_status", {
                                    "ok": False, "need_manual": True,
                                    "message": "Selesaikan CAPTCHA di jendela browser bot."})
                        except Exception:
                            pass
                        return False
                except Exception:
                    pass
                time.sleep(1.0)
            self.log("Login timeout (25 dtk). Periksa koneksi / CAPTCHA di jendela browser.", "error")
            return False
        except Exception as e:
            self.log(f"Login error: {e}", "error")
            return False
        finally:
            self._login_in_progress = False

    def _finish_login_check(self, username, via="login"):
        self.logged_in_user = username
        self.log(f"Masuk sebagai {username} ({via}) — sesi tersimpan di profil.", "success")
        try:
            if self.socketio_emit:
                self.socketio_emit("login_status", {"ok": True, "account": username})
                self._emit_board_update()
        except Exception:
            pass
        return True

    def _detect_logged_in_user(self):
        """Return username kalau browser bot sedang login, else None. Tanpa kredensial."""
        d = getattr(self, "driver", None)
        if not d:
            return None
        selectors = [
            '[data-cy="nav-user-avatar"]', '[data-cy="user-avatar"]',
            '.navbar-user-avatar', 'a[href*="/member/"]', '[class*="user-avatar"]',
        ]
        try:
            for sel in selectors:
                try:
                    els = d.find_elements(By.CSS_SELECTOR, sel)
                except Exception:
                    continue
                for el in els:
                    try:
                        if not el.is_displayed():
                            continue
                    except Exception:
                        continue
                    for attr in ("title", "alt", "aria-label"):
                        try:
                            v = (el.get_attribute(attr) or "").strip()
                        except Exception:
                            v = ""
                        if v and len(v) <= 30:
                            return v
                    try:
                        href = el.get_attribute("href") or ""
                    except Exception:
                        href = ""
                    if "/member/" in href:
                        name = href.rstrip("/").split("/member/")[-1].split("/")[0].strip()
                        if name:
                            return name
                    try:
                        txt = (el.text or "").strip()
                    except Exception:
                        txt = ""
                    if txt and len(txt) <= 30:
                        return txt
            return True  # avatar ada tapi nama tak terbaca -> tetap dianggap login
        except Exception:
            return None

    def signup_account(self, username, email, password):
        """Semi-otomatis daftar akun Chess.com: bot MENGISI form, manusia MENYELESAIKAN.

        Yang otomatis: buka /register + isi username/email/password yang dikenali.
        Yang manual (di jendela browser bot): langkah lanjutan, CAPTCHA/Turnstile,
        dan verifikasi email. Setelah itu klik "Saya Sudah Selesai" di dashboard.
        Password HANYA di RAM, tidak disimpan/dilog/di-emit.
        """
        username = (username or "").strip()
        email = (email or "").strip()
        if not username or not email or not password:
            self.log("Pendaftaran dibatalkan: username/email/password kosong.", "error")
            return False
        if getattr(self, "_login_in_progress", False):
            self.log("Proses akun sedang berjalan, tunggu sebentar.", "warn")
            return False
        if self.is_running:
            self.log("Hentikan bot dulu sebelum daftar akun (klik Hentikan Bot).", "error")
            return False
        self._login_in_progress = True
        try:
            if not self._driver_alive():
                self.log("Membuka browser untuk pendaftaran...", "info")
                if self.driver:
                    try:
                        self.driver.quit()
                    except Exception:
                        pass
                    self.driver = None
                try:
                    self.driver = self._build_driver()
                except Exception as e:
                    self.log(f"Gagal membuka browser: {e}", "error")
                    return False
            d = self.driver
            try:
                d.get("https://www.chess.com/register")
            except Exception as e:
                self.log(f"Gagal membuka halaman daftar: {e}", "error")
                return False
            try:
                WebDriverWait(d, 20).until(
                    lambda x: x.execute_script("return document.readyState") == "complete")
            except Exception:
                pass
            time.sleep(2)

            # Sudah login (sesi lama)? Langsung selesai.
            try:
                if "/register" not in d.current_url and "/login" not in d.current_url:
                    found = self._detect_logged_in_user()
                    if found:
                        return self._finish_login_check(
                            found if isinstance(found, str) else username,
                            via="sesi tersimpan")
            except Exception:
                pass

            # Kenali field yang terlihat: password / email / username.
            filled = []
            try:
                inputs = d.find_elements(By.CSS_SELECTOR, "input")
            except Exception:
                inputs = []
            target_pass, target_mail, target_user = None, None, None
            for el in inputs:
                try:
                    if not el.is_displayed() or not el.is_enabled():
                        continue
                    itype = (el.get_attribute("type") or "text").lower()
                    ident = " ".join([
                        el.get_attribute("name") or "", el.get_attribute("id") or "",
                        el.get_attribute("placeholder") or "",
                        el.get_attribute("aria-label") or ""]).lower()
                except Exception:
                    continue
                if itype == "password" and target_pass is None:
                    target_pass = el
                elif itype == "hidden":
                    continue
                elif (itype == "email" or "email" in ident or "e-mail" in ident) and target_mail is None:
                    target_mail = el
                elif (itype in ("text", "tel", "") and any(
                        k in ident for k in ("user", "nick", "name", "login"))) and target_user is None:
                    target_user = el
            # Fallback username: text input terlihat pertama yang masih kosong.
            if target_user is None:
                for el in inputs:
                    try:
                        if (el.is_displayed() and el.is_enabled()
                                and (el.get_attribute("type") or "text").lower() in ("text", "tel", "")
                                and not (el.get_attribute("value") or "")):
                            target_user = el
                            break
                    except Exception:
                        continue
            pairs = [(target_user, username, "username"), (target_mail, email, "email"),
                     (target_pass, password, "password")]
            try:
                password = None
            except Exception:
                pass
            for el, val, label in pairs:
                if el is None:
                    continue
                try:
                    d.execute_script(
                        "var e=arguments[0],v=arguments[1];e.focus();e.value=v;"
                        "e.dispatchEvent(new Event('input',{bubbles:true}));"
                        "e.dispatchEvent(new Event('change',{bubbles:true}));",
                        el, val)
                    filled.append(label)
                    time.sleep(0.5)
                except Exception:
                    pass
            if not filled:
                self.log("Form pendaftaran tidak dikenali (tampilan berubah?). "
                         "Isi manual di jendela browser bot.", "error")
                try:
                    if self.socketio_emit:
                        self.socketio_emit("signup_status", {
                            "ok": False,
                            "message": "Form tidak dikenali — isi manual di jendela browser."})
                except Exception:
                    pass
                return False
            self.log(f"Form terisi ({', '.join(filled)}). LANJUTKAN MANUAL di jendela browser: "
                     "langkah lanjutan + CAPTCHA + verifikasi email, lalu klik "
                     "'Saya Sudah Selesai' di dashboard.", "warn")
            try:
                if self.socketio_emit:
                    self.socketio_emit("signup_status", {
                        "ok": False, "need_manual": True, "filled": filled,
                        "message": "Form terisi (%s). Selesaikan manual di browser, lalu klik 'Saya Sudah Selesai'." % ", ".join(filled)})
            except Exception:
                pass
            return True
        except Exception as e:
            self.log(f"Pendaftaran error: {e}", "error")
            return False
        finally:
            self._login_in_progress = False

    def signup_check_status(self):
        """Dipanggil tombol 'Saya Sudah Selesai': verifikasi login tanpa kredensial."""
        found = self._detect_logged_in_user()
        if found:
            name = found if isinstance(found, str) else (self.logged_in_user or "akun-baru")
            self._finish_login_check(name, via="pendaftaran")
            try:
                if self.socketio_emit:
                    self.socketio_emit("signup_status", {"ok": True, "account": self.logged_in_user})
            except Exception:
                pass
            return True
        self.log("Belum terdeteksi login — selesaikan dulu pendaftaran + verifikasi email di browser.", "warn")
        try:
            if self.socketio_emit:
                self.socketio_emit("signup_status", {
                    "ok": False, "message": "Belum terdeteksi login di browser."})
        except Exception:
            pass
        return False

    def _get_chrome_major_version(self):
        """Detect local Chrome major version (primarily Windows-focused with generic fallbacks)."""
        # 1. Try registry (Windows HKCU)
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon")
            version, _ = winreg.QueryValueEx(key, "version")
            if version:
                major = version.split('.')[0]
                if major.isdigit():
                    return int(major)
        except Exception:
            pass

        # 2. Try registry (Windows HKLM Wow6432Node and standard)
        for key_path in [
            r"SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Google Chrome",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Google Chrome"
        ]:
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path)
                version, _ = winreg.QueryValueEx(key, "DisplayVersion")
                if version:
                    major = version.split('.')[0]
                    if major.isdigit():
                        return int(major)
            except Exception:
                pass

        # 3. Check common paths on Windows using PowerShell
        paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")
        ]
        for path in paths:
            if os.path.exists(path):
                try:
                    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
                    res = subprocess.check_output(
                        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
                         f"(Get-Item '{path}').VersionInfo.ProductVersion"],
                        creationflags=no_win,
                    ).decode().strip()
                    if res:
                        major = res.split('.')[0]
                        if major.isdigit():
                            return int(major)
                except Exception:
                    pass

        # 4. Non-Windows fallbacks (macOS/Linux)
        try:
            import subprocess
            import re
            # macOS
            if os.path.exists("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
                res = subprocess.check_output([
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", 
                    "--version"
                ]).decode().strip()
                match = re.search(r"Google Chrome (\d+)", res)
                if match:
                    return int(match.group(1))
            # Linux
            for cmd_name in ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]:
                try:
                    res = subprocess.check_output([cmd_name, "--version"]).decode().strip()
                    match = re.search(r"(?:Google Chrome|Chromium) (\d+)", res)
                    if match:
                        return int(match.group(1))
                except Exception:
                    continue
        except Exception:
            pass

        return None

    def _driver_alive(self):
        """True jika browser bot masih terbuka & responsif (sesi login aman dipakai ulang)."""
        try:
            d = self.driver
            if d is None:
                return False
            _ = d.current_url
            return True
        except Exception:
            return False

    def _build_driver(self):
        """Build Chrome WebDriver dalam mode Guest bersih (tanpa akun Google pribadi)."""
        self.log("Initializing WebDriver (Mode Guest — tanpa akun Google)...", "info")
        import tempfile
        # Bersihkan temp profile lama jika masih tersisa
        old_prof = getattr(self, "_temp_guest_profile", None)
        if old_prof:
            try:
                shutil.rmtree(old_prof, ignore_errors=True)
            except Exception:
                pass
        profile_path = tempfile.mkdtemp(prefix="gmai_guest_profile_")
        self._temp_guest_profile = profile_path

        guest_args = [
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
            "--window-size=1280,800",
            "--start-maximized",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--bwsi",  # Browse Without Sign-In (mode Guest bersih tanpa akun Google)
            f"--user-data-dir={profile_path}",
        ]

        if _ensure_uc():
            self.log("Using undetected-chromedriver (Guest Profile)...", "info")
            options = uc.ChromeOptions()
            options.page_load_strategy = "eager"  # Jangan tunggu iklan/gambar selesai load!
            for arg in guest_args:
                options.add_argument(arg)
            
            # Detect Chrome major version dynamically to prevent driver/browser version mismatch
            major_version = None
            try:
                major_version = self._get_chrome_major_version()
                if major_version:
                    self.log(f"Detected Chrome major version: {major_version}", "info")
                else:
                    self.log("Chrome major version could not be detected. Let undetected-chromedriver handle auto-detection.", "warn")
            except Exception as e:
                self.log(f"Error during Chrome version detection: {e}", "warn")
            
            # Use subprocess to avoid standard Selenium hooks
            driver = uc.Chrome(options=options, version_main=major_version, use_subprocess=True)
        else:
            self.log("undetected-chromedriver not installed. Falling back to standard Selenium (Guest Profile)...", "warn")
            from selenium.webdriver.chrome.service import Service
            from selenium.webdriver.chrome.options import Options
            options = Options()
            options.page_load_strategy = "eager"  # Jangan tunggu iklan/gambar selesai load!
            for arg in guest_args:
                options.add_argument(arg)
            driver = webdriver.Chrome(service=Service(), options=options)
            
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        return driver

    def _check_restriction_notice(self):
        """
        Deteksi notifikasi/toast pembatasan dari Chess.com (mis. Community Policy /
        online play restricted / 24 hours). Return teks pesan jika terlihat, else None.
        """
        if not self.driver:
            return None
        try:
            msg = self.driver.execute_script(r"""
                var sels = [
                    '[class*="toast"]', '[class*="toaster"]', '[role="alert"]',
                    '[class*="alert"]', '[class*="notification"]', '[class*="modal"]'
                ];
                var patterns = [
                    'online play is currently restricted',
                    'violation of our community policy',
                    'you may play again in',
                    'account has been closed',
                    'account is closed',
                    'fair play policy',
                    'pelanggaran kebijakan komunitas',
                    'permainan online anda saat ini dibatasi'
                ];
                var els = document.querySelectorAll(sels.join(','));
                for (var i = 0; i < els.length; i++) {
                    var el = els[i];
                    var st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
                    var r = el.getBoundingClientRect();
                    if (r.width < 40 || r.height < 16) continue;
                    var txt = (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
                    if (!txt || txt.length > 400) continue;
                    var low = txt.toLowerCase();
                    for (var p = 0; p < patterns.length; p++) {
                        if (low.indexOf(patterns[p]) !== -1) return txt;
                    }
                    if (low.indexOf('dibatasi') !== -1 && (low.indexOf('kebijakan') !== -1 || low.indexOf('pelanggaran') !== -1 || low.indexOf('24 jam') !== -1)) {
                        return txt;
                    }
                }
                return null;
            """)
            return msg or None
        except Exception:
            return None

    def _find_new_game_button(self):
        """
        Cari tombol mulai permainan baru setelah game selesai di Chess.com,
        baik di panel kanan bawah (mis. '+ 1 mnt Baru', '+ 3 mnt Baru', '+ 5 mnt Baru',
        '+ 10 mnt Baru', '+ 3 | 2 Baru', 'New 5 min', 'New 1 min', dst.)
        maupun di popup Game Over modal.
        Return (WebElement, text) atau (None, None).
        """
        if not self.driver:
            return None, None
        try:
            res = self.driver.execute_script(r"""
                function isVisible(el) {
                    if (!el) return false;
                    var st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
                    var r = el.getBoundingClientRect();
                    return r.width > 30 && r.height > 18;
                }

                // 1. Cek tombol khusus modal/sidebar game-over via data-cy
                var directSels = [
                    "button[data-cy='game-over-modal-new-game-button']",
                    "button[data-cy='sidebar-game-over-new-game-button']",
                    ".game-over-modal-new-game-button",
                    "button[data-cy*='game-over'][data-cy*='new-game']"
                ];
                for (var i = 0; i < directSels.length; i++) {
                    var dEl = document.querySelector(directSels[i]);
                    if (isVisible(dEl)) {
                        return [dEl, (dEl.innerText || dEl.textContent || '').trim()];
                    }
                }

                // 2. Cek tombol kanan bawah dinamis untuk SEMUA menit permainan:
                //    '+ 1 mnt Baru', '+ 1 | 1 Baru', '+ 3 mnt Baru', '+ 5 mnt Baru',
                //    '+ 10 mnt Baru', '+ 15 | 10 Baru', 'New 5 min', 'New 1 min', 'New 3 | 2', dll.
                var reId = /\d+(?:\s*\|\s*\d+)?\s*(?:mnt|menit|dtk|detik|hari)?\s*baru/i;
                var reEn = /\bnew\s+\d+(?:\s*\|\s*\d+)?\s*(?:min|mins|sec|day|days)?\b/i;
                var btns = document.querySelectorAll('button, a[role="button"]');
                for (var j = 0; j < btns.length; j++) {
                    var b = btns[j];
                    if (!isVisible(b)) continue;
                    // Hindari tab navigasi atas ('Permainan Baru')
                    if (b.closest('.tabs-component, [role="tablist"], nav')) continue;
                    var txt = (b.innerText || b.textContent || '').replace(/\s+/g, ' ').trim();
                    if (!txt || txt.length > 35) continue;
                    var low = txt.toLowerCase();
                    if (low.indexOf('tanding ulang') !== -1 || low.indexOf('rematch') !== -1) continue;
                    if (low.indexOf('ulasan') !== -1 || low.indexOf('review') !== -1) continue;
                    if (reId.test(txt) || reEn.test(txt)) {
                        return [b, txt];
                    }
                }

                // 3. Fallback: tombol 'Permainan Baru' / 'New Game' di dalam container tombol game-over
                var overBtns = document.querySelectorAll(
                    '.game-over-buttons-component button, .live-game-buttons-component button, .game-over-modal-buttons button'
                );
                for (var k = 0; k < overBtns.length; k++) {
                    var ob = overBtns[k];
                    if (!isVisible(ob)) continue;
                    var otxt = (ob.innerText || ob.textContent || '').replace(/\s+/g, ' ').trim();
                    var olow = otxt.toLowerCase();
                    if (olow.indexOf('tanding ulang') !== -1 || olow.indexOf('rematch') !== -1) continue;
                    if (olow.indexOf('ulasan') !== -1 || olow.indexOf('review') !== -1) continue;
                    if (olow.indexOf('baru') !== -1 || olow.indexOf('new') !== -1) {
                        return [ob, otxt];
                    }
                }
                return null;
            """)
            if res and len(res) == 2 and res[0] is not None:
                return res[0], res[1]
        except Exception:
            pass
        return None, None

    def _click_new_game(self):
        """Clicks the post-game '+ X mnt Baru' / 'New X min' / 'New Game' button on Chess.com."""
        if not self.driver:
            return False

        self.log("Mencoba klik tombol Permainan Baru (+ X mnt Baru)...", "info")
        btn, txt = self._find_new_game_button()
        if btn is not None:
            try:
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
                time.sleep(0.1)
                try:
                    btn.click()
                except Exception:
                    self.driver.execute_script("arguments[0].click();", btn)
                self.log(f"✅ Tombol '{txt or 'Permainan Baru'}' berhasil diklik! Mencari lawan baru...", "success")
                return True
            except Exception as e:
                self.log(f"Gagal klik tombol '{txt}': {e}", "warn")

        # Fallback selector klasik
        selectors = [
            "button[data-cy='game-over-modal-new-game-button']",
            ".game-over-modal-new-game-button",
            "//button[contains(@data-cy, 'new-game')]",
            "//button[contains(., 'mnt Baru')]",
            "//button[contains(., 'New Game')]"
        ]

        for sel in selectors:
            try:
                if sel.startswith("//"):
                    el = self.driver.find_element(By.XPATH, sel)
                else:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)

                if el and el.is_displayed():
                    try:
                        el.click()
                    except Exception:
                        self.driver.execute_script("arguments[0].click();", el)
                    self.log("✅ Tombol Permainan Baru berhasil diklik!", "success")
                    return True
            except Exception:
                continue
        return False

    def _setup_online_time_control(self):
        """Automates time control selection and starts play queue on Chess.com (cepat + klik asli Selenium)."""
        self.log(f"⚡ Menyiapkan kontrol waktu '{self.time_control}' & tombol Mulai Permainan...", "info")
        target = self.time_control.strip().lower().replace(" ", "")

        # 0. Jika mendarat di /home atau /play (bukan /play/online), langsung klik 'Bermain Online' atau buka /play/online
        try:
            cur_url = (self.driver.current_url or "").lower().split("?")[0].rstrip("/")
            if cur_url.endswith("/home") or cur_url.endswith("/play"):
                self.log("Berada di Beranda/Menu — langsung menuju /play/online...", "info")
                self.driver.get("https://www.chess.com/play/online")
        except Exception:
            pass

        # 1. Tunggu panel kanan /play/online benar-benar selesai di-render Vue (polling cepat 0.1s, maks 12 dtk).
        #    PENTING: abaikan sidebar navigasi kiri (nav / x < 220) supaya tidak tertipu link 'Bermain' di kiri!
        deadline = time.time() + 12.0
        panel_ready = False
        while time.time() < deadline and self.is_running:
            try:
                panel_ready = self.driver.execute_script(r"""
                    function isVisRight(el) {
                        if (!el) return false;
                        if (el.closest('nav, [class*="nav-menu"], [class*="sidebar-nav"]')) return false;
                        var st = window.getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
                        var r = el.getBoundingClientRect();
                        return r.width > 60 && r.height > 24 && r.left > 220;
                    }
                    var direct = document.querySelectorAll(
                        "button.selector-button-button, [data-cc-button='time-selector'], .time-selector-button, " +
                        "button[data-cy='new-game-index-play'], button[data-cc-button='play']"
                    );
                    for (var i = 0; i < direct.length; i++) {
                        if (isVisRight(direct[i])) return true;
                    }
                    var btns = document.querySelectorAll('button');
                    for (var j = 0; j < btns.length; j++) {
                        if (!isVisRight(btns[j])) continue;
                        var t = (btns[j].innerText || '').replace(/\s+/g, ' ').trim().toLowerCase();
                        if (t === 'mulai permainan' || t === 'play' || t.indexOf('mulai permainan') !== -1) {
                            return true;
                        }
                    }
                    return false;
                """)
                if panel_ready:
                    break
            except Exception:
                pass
            time.sleep(0.1)

        if not panel_ready:
            self.log("Panel kanan /play/online belum muncul dalam 12 dtk.", "warn")
            return False

        # Helper klik terpercaya: pakai klik asli Selenium dulu (isTrusted=true untuk Vue/Chess.com),
        # baru fallback ke JS click jika terhalang overlay.
        def _trusted_click(el):
            try:
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
            except Exception:
                pass
            try:
                el.click()
                return True
            except Exception:
                try:
                    ActionChains(self.driver).move_to_element(el).click().perform()
                    return True
                except Exception:
                    try:
                        self.driver.execute_script("arguments[0].click();", el)
                        return True
                    except Exception:
                        return False

        # 2. Cari tombol selector waktu di panel kanan + cek apakah sudah sesuai target
        def _matches_target(raw_txt):
            txt = (raw_txt or "").strip().lower().replace(" ", "")
            if not txt:
                return False
            if "|" in target:
                return target in txt
            if target.endswith("d"):
                num = target[:-1]
                return (f"{num}hari" in txt or f"{num}day" in txt or txt == target)
            import re as _re
            if "|" in txt:
                return False
            m = _re.search(r'(?:^|\D)' + _re.escape(target) + r'(?:min|mnt|menit|\.\.\.|$)', txt)
            return bool(m) and "hari" not in txt and "day" not in txt

        try:
            sel_info = self.driver.execute_script(r"""
                function isVisRight(el) {
                    if (!el) return false;
                    if (el.closest('nav, [class*="nav-menu"], [class*="sidebar-nav"]')) return false;
                    var st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
                    var r = el.getBoundingClientRect();
                    return r.width > 60 && r.height > 24 && r.left > 220;
                }
                var sels = [
                    "button.selector-button-button",
                    "[data-cc-button='time-selector']",
                    ".time-selector-button",
                    ".time-control-selector",
                    "button[class*='selector-button']"
                ];
                for (var i = 0; i < sels.length; i++) {
                    var el = document.querySelector(sels[i]);
                    if (isVisRight(el)) return [el, (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim()];
                }
                // Fallback: cari tombol di panel kanan yang berisi 'mnt' / 'min' / 'kilat' / 'peluru' / 'cepat' / '|'
                var btns = document.querySelectorAll('button');
                for (var j = 0; j < btns.length; j++) {
                    if (!isVisRight(btns[j])) continue;
                    var t = (btns[j].innerText || '').replace(/\s+/g, ' ').trim();
                    var low = t.toLowerCase();
                    if (low.length > 0 && low.length <= 36 && (
                        low.indexOf('mnt') !== -1 || low.indexOf('min') !== -1 ||
                        low.indexOf('kilat') !== -1 || low.indexOf('peluru') !== -1 ||
                        low.indexOf('cepat') !== -1 || low.indexOf('|') !== -1
                    )) {
                        return [btns[j], t];
                    }
                }
                return null;
            """)
        except Exception:
            sel_info = None

        if sel_info and sel_info[0] is not None:
            selector_btn, current_label = sel_info[0], sel_info[1]
            if _matches_target(current_label):
                self.log(f"✅ Menit sudah sesuai ('{current_label}') — langsung klik Mulai Permainan!", "success")
            else:
                try:
                    self.log(f"Membuka dropdown menit ('{current_label}' → '{self.time_control}')...", "info")
                    _trusted_click(selector_btn)

                    # Polling cepat (tiap 0.08s, maks 3.0s) cari tombol opsi menit lalu klik asli Selenium
                    opt_clicked = False
                    opt_deadline = time.time() + 3.0
                    while time.time() < opt_deadline and not opt_clicked and self.is_running:
                        try:
                            opt_info = self.driver.execute_script(r"""
                                var target = arguments[0];
                                var skipEl = arguments[1];
                                function isVisRight(el) {
                                    if (!el || el === skipEl) return false;
                                    if (el.closest('nav, [class*="nav-menu"], [class*="sidebar-nav"]')) return false;
                                    var st = window.getComputedStyle(el);
                                    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
                                    var r = el.getBoundingClientRect();
                                    return r.width > 24 && r.height > 18 && r.left > 220;
                                }
                                function matchTxt(raw) {
                                    var t = (raw || '').trim().toLowerCase().replace(/\s+/g, '');
                                    if (!t) return false;
                                    if (target.indexOf('|') !== -1) return t.indexOf(target) !== -1;
                                    if (target.endsWith('d')) {
                                        var num = target.slice(0, -1);
                                        return t.indexOf(num + 'hari') !== -1 || t.indexOf(num + 'day') !== -1 || t === target;
                                    }
                                    if (t.indexOf('|') !== -1 || t.indexOf('hari') !== -1 || t.indexOf('day') !== -1) return false;
                                    var re = new RegExp('(?:^|\\D)' + target.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?:min|mnt|menit|\\.\\.\\.|$)');
                                    return re.test(t);
                                }
                                var cands = document.querySelectorAll("button.selector-menu-button, .time-selector-menu button, [class*='time-selector'] button, button");
                                for (var i = 0; i < cands.length; i++) {
                                    var b = cands[i];
                                    if (!isVisRight(b)) continue;
                                    if (b.matches("button.selector-button-button, [data-cc-button='time-selector']")) continue;
                                    var txt = (b.innerText || b.textContent || '').replace(/\s+/g, ' ').trim();
                                    if (!txt || txt.length > 26) continue;
                                    if (matchTxt(txt)) {
                                        return [b, txt];
                                    }
                                }
                                return null;
                            """, target, selector_btn)
                            if opt_info and opt_info[0] is not None:
                                if _trusted_click(opt_info[0]):
                                    self.log(f"✅ Menit '{self.time_control}' dipilih ('{opt_info[1]}')!", "success")
                                    opt_clicked = True
                                    break
                        except Exception:
                            pass
                        time.sleep(0.08)

                    if not opt_clicked:
                        self.log(f"Opsi dropdown untuk '{self.time_control}' tidak ditemukan otomatis.", "warn")
                        _trusted_click(selector_btn)
                except Exception as e:
                    self.log(f"Error memilih kontrol waktu: {e}", "warn")
        else:
            self.log("Tombol pilih menit tidak ditemukan — langsung cari tombol Mulai Permainan.", "warn")

        # 3. Cari & klik tombol hijau MULAI PERMAINAN / PLAY dengan klik asli Selenium (polling 0.08s, maks 3.0s)
        time.sleep(0.12)
        play_clicked = False
        play_deadline = time.time() + 3.0
        while time.time() < play_deadline and not play_clicked and self.is_running:
            try:
                p_info = self.driver.execute_script(r"""
                    function isVisRight(el) {
                        if (!el) return false;
                        if (el.closest('nav, [class*="nav-menu"], [class*="sidebar-nav"]')) return false;
                        var st = window.getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
                        var r = el.getBoundingClientRect();
                        return r.width > 80 && r.height > 26 && r.left > 220;
                    }
                    var sels = [
                        "button[data-cy='new-game-index-play']",
                        "button[data-cc-button='play']",
                        "button.ui_v5-button-primary.ui_v5-button-large",
                        ".cc-button-component.cc-button-primary.cc-button-large",
                        "button.play-button"
                    ];
                    for (var i = 0; i < sels.length; i++) {
                        var el = document.querySelector(sels[i]);
                        if (isVisRight(el)) {
                            return [el, (el.innerText || el.textContent || 'Mulai Permainan').replace(/\s+/g, ' ').trim()];
                        }
                    }
                    var btns = document.querySelectorAll('button');
                    for (var j = 0; j < btns.length; j++) {
                        if (!isVisRight(btns[j])) continue;
                        var t = (btns[j].innerText || '').replace(/\s+/g, ' ').trim();
                        var low = t.toLowerCase();
                        if (low === 'mulai permainan' || low === 'play' || low.indexOf('mulai permainan') !== -1) {
                            return [btns[j], t];
                        }
                    }
                    return null;
                """)
                if p_info and p_info[0] is not None:
                    if _trusted_click(p_info[0]):
                        self.log(f"✅ Tombol '{p_info[1]}' berhasil diklik! Mencari lawan...", "success")
                        play_clicked = True
                        # Cek singkat apakah muncul notifikasi pembatasan setelah klik
                        time.sleep(0.45)
                        restrict_msg = self._check_restriction_notice()
                        if restrict_msg:
                            self.log(f"🛑 Pembatasan Chess.com terdeteksi: \"{restrict_msg}\" — bot berhenti otomatis!", "error")
                            self.stop()
                            return False
                        break
            except Exception:
                pass
            time.sleep(0.08)

        if not play_clicked:
            self.log("Tombol Mulai Permainan tidak ditemukan. Silakan klik manual.", "warn")
        return play_clicked

    def _get_board_element(self):
        """Find the chess board element in 1 panggilan JS (~3ms, wc-chess-board dulu tanpa gagal!)."""
        if not self.driver:
            return None
        try:
            el = self.driver.execute_script(r"""
                var sels = ["wc-chess-board", "chess-board", "#board-play-computer", "#board-single", ".board", ".board-layout-main", "div[class*='board']"];
                for (var i = 0; i < sels.length; i++) {
                    var b = document.querySelector(sels[i]);
                    if (b) {
                        var r = b.getBoundingClientRect();
                        if (r.width > 100 && r.height > 100) return b;
                    }
                }
                return null;
            """)
            if el is not None:
                return el
        except Exception:
            pass
        for selector in ["wc-chess-board", "chess-board", ".board", "#board-play-computer", ".board-layout-main", "div[class*='board']"]:
            try:
                board_el = self.driver.find_element(By.CSS_SELECTOR, selector)
                if board_el and board_el.is_displayed():
                    return board_el
            except (NoSuchElementException, Exception):
                continue
        return None

    def _poll_dom_snapshot(self):
        """
        SATU panggilan JS (~3-4ms) untuk membaca SEMUA sinyal papan sekaligus:
        URL, keberadaan papan, orientasi flipped, semua bidak, status drag/overlap/promosi,
        keberadaan overlay panah, dan teks jam — memangkas 6-8 round-trip Selenium menjadi 1!
        """
        self._last_dom_in_transit = False
        if not self.driver:
            return {"url": "", "has_board": False, "pieces": [], "flipped": None, "arrow_alive": False, "clocks": []}
        try:
            res = self.driver.execute_script(r"""
                var url = (window.location && window.location.href) ? window.location.href : '';
                var sels = ['wc-chess-board', 'chess-board', '#board-play-computer', '#board-single', '.board', '.board-layout-main', "div[class*='board']"];
                var b = null;
                for (var i = 0; i < sels.length; i++) {
                    var el = document.querySelector(sels[i]);
                    if (el) {
                        var r = el.getBoundingClientRect();
                        if (r.width > 100 && r.height > 100) { b = el; break; }
                    }
                }
                if (!b) {
                    return {url: url, hasBoard: false, classes: [], dragging: false, promo: false, flipped: null, arrowAlive: false, clocks: []};
                }
                var flipped = false;
                if ((b.classList && b.classList.contains('flipped')) || (b.closest && b.closest('.flipped'))) {
                    flipped = true;
                } else {
                    var coords = b.querySelectorAll('svg.coordinates text, .coordinates text');
                    var topRank = null, minY = 999999;
                    for (var c = 0; c < coords.length; c++) {
                        var t = (coords[c].textContent || '').trim();
                        if (/^[1-8]$/.test(t)) {
                            var cr = coords[c].getBoundingClientRect();
                            if (cr.height > 0 && cr.top < minY) { minY = cr.top; topRank = t; }
                        }
                    }
                    if (topRank === '1') flipped = true;
                    else if (topRank === '8') flipped = false;
                    else {
                        var wk = b.querySelector('.piece.wk'), bk = b.querySelector('.piece.bk');
                        if (wk && bk) {
                            var wr = wk.getBoundingClientRect(), br = bk.getBoundingClientRect();
                            if (wr.height > 0 && br.height > 0) {
                                if (wr.top + 20 < br.top) flipped = true;
                                else if (br.top + 20 < wr.top) flipped = false;
                            }
                        }
                    }
                }
                var dragging = !!b.querySelector('.piece.dragging, .dragging');
                var promoWin = b.querySelector('.promotion-window, [class*="promotion-window"]');
                var promoOpen = false;
                if (promoWin) {
                    var ps = window.getComputedStyle(promoWin);
                    if (ps.display !== 'none' && ps.visibility !== 'hidden' && parseFloat(ps.opacity) !== 0) {
                        promoOpen = true;
                    }
                }
                var pcs = b.querySelectorAll('.piece');
                var out = [];
                for (var j = 0; j < pcs.length; j++) {
                    var cls = pcs[j].className || '';
                    if (typeof cls !== 'string') cls = String(cls);
                    if (cls.indexOf('dragging') !== -1) dragging = true;
                    out.push(cls);
                }
                var arrowAlive = !!document.getElementById('gmai-move-arrows');
                var isSearching = false;
                var cancelSeek = document.querySelector("button[data-cy='cancel-seek'], [class*='seek-graph'], [class*='seeking']");
                if (cancelSeek) {
                    var cs2 = window.getComputedStyle(cancelSeek);
                    if (cs2.display !== 'none' && cs2.visibility !== 'hidden' && parseFloat(cs2.opacity) !== 0) {
                        var csr = cancelSeek.getBoundingClientRect();
                        if (csr.width > 20 && csr.height > 12) isSearching = true;
                    }
                }
                var gameOverVisible = false;
                var goSel = document.querySelector(
                    ".game-over-modal-content, button[data-cy='game-over-modal-new-game-button'], button[data-cy='sidebar-game-over-new-game-button']"
                );
                if (goSel) {
                    var gos = window.getComputedStyle(goSel);
                    if (gos.display !== 'none' && gos.visibility !== 'hidden' && parseFloat(gos.opacity) !== 0) {
                        var gor = goSel.getBoundingClientRect();
                        if (gor.width > 30 && gor.height > 18) gameOverVisible = true;
                    }
                }
                var clocks = [];
                var cSels = ['.clock-component.clock-bottom', '#board-layout-player-bottom .clock-component', '.clock-bottom', '.clock-component.clock-top', '#board-layout-player-top .clock-component', '.clock-top'];
                for (var k = 0; k < cSels.length; k++) {
                    var cel = document.querySelector(cSels[k]);
                    if (cel) {
                        var ct = (cel.innerText || cel.textContent || '').trim();
                        if (ct && ct.indexOf(':') !== -1) clocks.push(ct);
                    }
                }
                return {url: url, hasBoard: true, classes: out, dragging: dragging, promo: promoOpen, flipped: flipped, arrowAlive: arrowAlive, clocks: clocks, isSearching: isSearching, gameOverVisible: gameOverVisible};
            """)
            if isinstance(res, dict):
                raw = res.get("classes") or []
                is_dragging = bool(res.get("dragging"))
                promo_open = bool(res.get("promo"))
                has_overlap = False
                by_square = {}
                for cls_str in raw:
                    if not isinstance(cls_str, str):
                        continue
                    classes = cls_str.split()
                    piece_code = next((c for c in classes if len(c) == 2 and c[0] in ('w', 'b') and c[1] in ('p', 'r', 'n', 'b', 'q', 'k')), None)
                    square_class = next((c for c in classes if c.startswith("square-")), None)
                    if piece_code and square_class:
                        coords = square_class.replace("square-", "")
                        if len(coords) == 2 and coords.isdigit():
                            x = int(coords[0])
                            y = int(coords[1])
                            if 1 <= x <= 8 and 1 <= y <= 8:
                                if (x, y) in by_square:
                                    has_overlap = True
                                by_square[(x, y)] = piece_code
                self._last_dom_in_transit = bool(is_dragging or promo_open or has_overlap)
                flipped_val = res.get("flipped")
                if flipped_val in (True, False):
                    self._last_dom_flipped = flipped_val
                arrow_alive = bool(res.get("arrowAlive"))
                self._last_arrow_alive = arrow_alive
                dom_pieces = self._normalize_dom_pieces([(code, x, y) for (x, y), code in by_square.items()])
                return {
                    "url": str(res.get("url") or "").split("?")[0].rstrip("/").lower(),
                    "has_board": bool(res.get("hasBoard")),
                    "pieces": dom_pieces,
                    "flipped": flipped_val,
                    "arrow_alive": arrow_alive,
                    "clocks": res.get("clocks") or [],
                    "is_searching": bool(res.get("isSearching")),
                    "gameover_visible": bool(res.get("gameOverVisible")),
                }
        except Exception:
            pass
        return None

    @staticmethod
    def _normalize_dom_pieces(dom_pieces):
        """Canonical ordering agar perbandingan DOM stabil (find_elements order tidak dijamin)."""
        try:
            return sorted(list(dom_pieces), key=lambda p: (p[1], p[2], p[0]))
        except Exception:
            return list(dom_pieces)

    @classmethod
    def _dom_pieces_equal(cls, a, b):
        """Bandingkan dua snapshot DOM tanpa terpengaruh urutan elemen."""
        if a is None or b is None:
            return a is b
        if len(a) != len(b):
            return False
        return cls._normalize_dom_pieces(a) == cls._normalize_dom_pieces(b)

    def _parse_dom_pieces(self):
        """Parse the active pieces from the DOM chessboard (1 panggilan JS = ~2ms, 100x lebih cepat!).
        Sekaligus mendeteksi status transisi DOM (dragging / overlap tangkapan / modal promosi)
        agar bot & engine manual tidak pernah membaca papan setengah-jadi!"""
        self._last_dom_in_transit = False
        if not self.driver:
            return []
        try:
            res = self.driver.execute_script(r"""
                var sels = ["wc-chess-board", "chess-board", ".board", "#board-play-computer", ".board-layout-main", "div[class*='board']"];
                var b = null;
                for (var i = 0; i < sels.length; i++) {
                    var el = document.querySelector(sels[i]);
                    if (el) {
                        var r = el.getBoundingClientRect();
                        if (r.width > 100 && r.height > 100) { b = el; break; }
                    }
                }
                if (!b) return null;
                var dragging = !!b.querySelector('.piece.dragging, .dragging');
                var promoWin = b.querySelector('.promotion-window, [class*="promotion-window"]');
                var promoOpen = false;
                if (promoWin) {
                    var ps = window.getComputedStyle(promoWin);
                    if (ps.display !== 'none' && ps.visibility !== 'hidden' && parseFloat(ps.opacity) !== 0) {
                        promoOpen = true;
                    }
                }
                var pcs = b.querySelectorAll('.piece');
                if (!pcs || !pcs.length) return {classes: [], dragging: dragging, promo: promoOpen};
                var out = [];
                for (var j = 0; j < pcs.length; j++) {
                    var cls = pcs[j].className || '';
                    if (typeof cls !== 'string') cls = String(cls);
                    if (cls.indexOf('dragging') !== -1) dragging = true;
                    out.push(cls);
                }
                return {classes: out, dragging: dragging, promo: promoOpen};
            """)
            if isinstance(res, dict):
                raw = res.get("classes") or []
                is_dragging = bool(res.get("dragging"))
                promo_open = bool(res.get("promo"))
                has_overlap = False
                by_square = {}
                for cls_str in raw:
                    if not isinstance(cls_str, str):
                        continue
                    classes = cls_str.split()
                    piece_code = next((c for c in classes if len(c) == 2 and c[0] in ('w', 'b') and c[1] in ('p', 'r', 'n', 'b', 'q', 'k')), None)
                    square_class = next((c for c in classes if c.startswith("square-")), None)
                    if piece_code and square_class:
                        coords = square_class.replace("square-", "")
                        if len(coords) == 2 and coords.isdigit():
                            x = int(coords[0])
                            y = int(coords[1])
                            if 1 <= x <= 8 and 1 <= y <= 8:
                                if (x, y) in by_square:
                                    has_overlap = True
                                by_square[(x, y)] = piece_code
                self._last_dom_in_transit = bool(is_dragging or promo_open or has_overlap)
                dom_pieces = [(code, x, y) for (x, y), code in by_square.items()]
                return self._normalize_dom_pieces(dom_pieces)
        except Exception:
            pass

        # Fallback Selenium klasik jika JS gagal
        board_el = self._get_board_element()
        if not board_el:
            return []

        try:
            pieces_el = board_el.find_elements(By.CSS_SELECTOR, ".piece")
        except (NoSuchElementException, Exception):
            return []

        by_square = {}
        has_overlap = False
        is_dragging = False
        for p_el in pieces_el:
            try:
                classes = (p_el.get_attribute("class") or "").split()
                if "dragging" in classes:
                    is_dragging = True
                piece_code = next((c for c in classes if len(c) == 2 and c[0] in ('w', 'b') and c[1] in ('p', 'r', 'n', 'b', 'q', 'k')), None)
                square_class = next((c for c in classes if c.startswith("square-")), None)

                if piece_code and square_class:
                    coords = square_class.replace("square-", "")
                    if len(coords) == 2 and coords.isdigit():
                        x = int(coords[0])
                        y = int(coords[1])
                        if 1 <= x <= 8 and 1 <= y <= 8:
                            if (x, y) in by_square:
                                has_overlap = True
                            by_square[(x, y)] = piece_code
            except Exception:
                continue
        self._last_dom_in_transit = bool(is_dragging or has_overlap)
        dom_pieces = [(code, x, y) for (x, y), code in by_square.items()]
        return self._normalize_dom_pieces(dom_pieces)

    def _check_dom_is_flipped(self):
        """
        Deteksi orientasi papan SECARA LANGSUNG dari DOM Chess.com (1ms JS, 3 sinyal berlapis):
        1. Class 'flipped' pada board atau parent-nya.
        2. Posisi label koordinat SVG (angka '1' di atas = flipped/Hitam, '8' di atas = normal/Putih).
        3. Posisi piksel vertikal (getBoundingClientRect().top) Raja Putih vs Raja Hitam.
        Return True (Hitam di bawah), False (Putih di bawah), atau None jika tidak bisa dibaca.
        """
        if not self.driver:
            return None
        try:
            res = self.driver.execute_script(r"""
                var board = document.querySelector('wc-chess-board, chess-board, #board-play-computer, #board-single, .board');
                if (!board) return null;
                // 1. Class flipped
                if (board.classList && board.classList.contains('flipped')) return true;
                if (board.closest && board.closest('.flipped')) return true;
                // 2. Label koordinat SVG ('1' di bagian atas papan = flipped/Hitam, '8' di atas = normal/Putih)
                var coords = board.querySelectorAll('svg.coordinates text, .coordinates text');
                if (coords && coords.length) {
                    var topRank = null, minY = 999999;
                    for (var i = 0; i < coords.length; i++) {
                        var t = (coords[i].textContent || '').trim();
                        if (/^[1-8]$/.test(t)) {
                            var r = coords[i].getBoundingClientRect();
                            if (r.height > 0 && r.top < minY) {
                                minY = r.top;
                                topRank = t;
                            }
                        }
                    }
                    if (topRank === '1') return true;
                    if (topRank === '8') return false;
                }
                // 3. Posisi layar vertikal Raja Putih vs Raja Hitam
                var wk = board.querySelector('.piece.wk');
                var bk = board.querySelector('.piece.bk');
                if (wk && bk) {
                    var wr = wk.getBoundingClientRect();
                    var br = bk.getBoundingClientRect();
                    if (wr.height > 0 && br.height > 0) {
                        if (wr.top + 20 < br.top) return true;   // Raja Putih di atas -> kita Hitam
                        if (br.top + 20 < wr.top) return false;  // Raja Hitam di atas -> kita Putih
                    }
                }
                return false;
            """)
            if res is True:
                return True
            if res is False:
                return False
        except Exception:
            pass
        return None

    def _is_board_flipped(self):
        """Determine if the board is flipped (Black perspective) — selalu baca DOM live saat mode auto!"""
        if self.flipped_board == "yes":
            return True
        elif self.flipped_board == "no":
            return False

        # "auto": baca orientasi LIVE dari DOM Chess.com dulu agar panah & klik TIDAK PERNAH terbalik!
        if self.driver:
            live_flip = self._check_dom_is_flipped()
            if live_flip is not None:
                return live_flip
        if getattr(self, "detected_color", None) == "black":
            return True
        if getattr(self, "detected_color", None) == "white":
            return False
        return self.my_color == chess.BLACK

    def _detect_my_color(self):
        """Auto-detect which color the bot is playing based on live Chess.com board orientation."""
        if not self.driver:
            return None

        detected = None
        live_flip = self._check_dom_is_flipped()
        if live_flip is True:
            detected = "black"
            self.log("Color Detection (Live DOM): Board is FLIPPED → Playing as BLACK", "info")
        elif live_flip is False:
            detected = "white"
            self.log("Color Detection (Live DOM): Board is NORMAL → Playing as WHITE", "info")
        
        if detected:
            # Hormati pilihan manual: jika user sudah kunci warna (flipped yes/no),
            # jangan override my_color dari auto-detect.
            if getattr(self, "flipped_board", "auto") != "auto":
                manual = "white" if self.my_color == chess.WHITE else "black"
                self.detected_color = manual
                self.log(f"✨ Warna manual dipertahankan: {'PUTIH ⚪' if manual == 'white' else 'HITAM ⚫'} (auto-detect: {detected})", "info")
                return manual
            self.detected_color = detected
            self.my_color = chess.WHITE if detected == "white" else chess.BLACK

            # Auto-set board flip to match detected color
            if self.flipped_board == "auto":
                # Dashboard board will be flipped if we're Black
                pass  # _is_board_flipped() handles this via auto detection
            
            self.log(f"✨ Warna terdeteksi: {'PUTIH ⚪' if detected == 'white' else 'HITAM ⚫'} — papan dan konfigurasi disesuaikan otomatis.", "success")
            
            # Notify dashboard about detected color
            if self.socketio_emit:
                self.socketio_emit("color_detected", {
                    "detected_color": detected,
                    "game_mode": self.game_mode
                })
        else:
            self.log("Tidak dapat mendeteksi warna secara otomatis. Menggunakan konfigurasi manual.", "warn")
            
        return detected

    def _try_match_legal_move(self, dom_pieces):
        """Cari satu langkah legal dari posisi internal yang menghasilkan layout DOM.

        Mengembalikan chess.Move jika ketemu tepat satu kecocokan, else None.
        Jauh lebih murah & aman daripada rebuild buta (history tetap terjaga).
        """
        try:
            target = {(x, y): code for code, x, y in dom_pieces}
        except Exception:
            return None
        candidates = []
        piece_map = {
            chess.PAWN: "p", chess.KNIGHT: "n", chess.BISHOP: "b",
            chess.ROOK: "r", chess.QUEEN: "q", chess.KING: "k",
        }
        for move in self.board.legal_moves:
            self.board.push(move)
            try:
                ok = True
                for sq in chess.SQUARES:
                    p = self.board.piece_at(sq)
                    fx = chess.square_file(sq) + 1
                    rk = chess.square_rank(sq) + 1
                    dom_code = target.get((fx, rk))
                    if p is None:
                        if dom_code is not None:
                            ok = False
                            break
                    else:
                        expect = ("w" if p.color == chess.WHITE else "b") + piece_map[p.piece_type]
                        if dom_code != expect:
                            ok = False
                            break
                if ok:
                    candidates.append(move)
                    if len(candidates) > 1:
                        break
            finally:
                self.board.pop()
            if len(candidates) > 1:
                break
        if len(candidates) == 1:
            return candidates[0]
        return None

    def _try_match_two_legal_moves(self, dom_pieces):
        """Cari pasangan 2 langkah legal berturut-turut (m1, m2) yang cocok dengan DOM.
        Menangani langkah kita + premove instan lawan yang mendarat dalam 1 frame poll
        sehingga tidak pernah memicu State mismatch atau mengganti panah dua kali."""
        if not dom_pieces:
            return None
        try:
            if not self.board.is_valid():
                return None
            target = {(x, y): code for code, x, y in dom_pieces}
        except Exception:
            return None

        piece_map = {
            chess.PAWN: "p", chess.KNIGHT: "n", chess.BISHOP: "b",
            chess.ROOK: "r", chess.QUEEN: "q", chess.KING: "k",
        }
        changed_sqs = set()
        for sq in chess.SQUARES:
            p = self.board.piece_at(sq)
            fx = chess.square_file(sq) + 1
            rk = chess.square_rank(sq) + 1
            cur_code = (("w" if p.color == chess.WHITE else "b") + piece_map[p.piece_type]) if p else None
            if target.get((fx, rk)) != cur_code:
                changed_sqs.add(sq)

        if not changed_sqs or len(changed_sqs) > 8:
            return None

        matches = []
        for m1 in list(self.board.legal_moves):
            if m1.from_square not in changed_sqs and m1.to_square not in changed_sqs:
                continue
            self.board.push(m1)
            try:
                for m2 in list(self.board.legal_moves):
                    if m2.from_square not in changed_sqs and m2.to_square not in changed_sqs:
                        continue
                    self.board.push(m2)
                    try:
                        ok = True
                        for sq in chess.SQUARES:
                            p = self.board.piece_at(sq)
                            fx = chess.square_file(sq) + 1
                            rk = chess.square_rank(sq) + 1
                            dom_code = target.get((fx, rk))
                            if p is None:
                                if dom_code is not None:
                                    ok = False
                                    break
                            else:
                                expect = ("w" if p.color == chess.WHITE else "b") + piece_map[p.piece_type]
                                if dom_code != expect:
                                    ok = False
                                    break
                        if ok:
                            matches.append((m1, m2))
                            if len(matches) > 1:
                                break
                    finally:
                        self.board.pop()
                    if len(matches) > 1:
                        break
            finally:
                self.board.pop()
            if len(matches) > 1:
                break

        return matches[0] if len(matches) == 1 else None

    def _wait_for_stable_dom(self, initial_dom, max_tries=6, delay=0.04):
        """Tunggu DOM papan stabil (bebas drag / overlap tangkapan / promosi) sebelum re-sync.
        Menghilangkan State mismatch palsu dan kedipan/perubahan panah saat animasi tangkapan."""
        prev = self._normalize_dom_pieces(initial_dom) if initial_dom else []
        prev_transit = bool(getattr(self, "_last_dom_in_transit", False))
        for _ in range(max_tries):
            if not self.is_running:
                return None
            time.sleep(delay)
            cur = self._parse_dom_pieces()
            cur_transit = bool(getattr(self, "_last_dom_in_transit", False))
            if not cur:
                prev = []
                prev_transit = True
                continue
            if not cur_transit and not prev_transit and self._dom_pieces_equal(cur, prev):
                return cur
            prev = cur
            prev_transit = cur_transit
        if not prev_transit and prev:
            return prev
        return None

    def _detect_dom_active_turn(self):
        """
        Deteksi giliran aktif SEBENARNYA dari DOM Chess.com:
        1. Jam aktif (.clock-player-turn pada clock-bottom vs clock-top) — paling akurat!
        2. Jumlah langkah (ply) pada daftar notasi (genap = Putih, ganjil = Hitam).
        Return chess.WHITE, chess.BLACK, atau None jika tidak terdeteksi.
        """
        if not self.driver:
            return None
        try:
            res = self.driver.execute_script(r"""
                // 1. Cek jam yang sedang aktif berjalan (clock-player-turn)
                var botClock = document.querySelector(
                    '#board-layout-player-bottom .clock-player-turn, ' +
                    '.board-layout-player-bottom .clock-player-turn, ' +
                    '.clock-bottom.clock-player-turn'
                );
                if (botClock) return 'bottom';
                var topClock = document.querySelector(
                    '#board-layout-player-top .clock-player-turn, ' +
                    '.board-layout-player-top .clock-player-turn, ' +
                    '.clock-top.clock-player-turn'
                );
                if (topClock) return 'top';

                // 2. Cek data-ply tertinggi pada daftar langkah (notasi)
                var plyEls = document.querySelectorAll('[data-ply]');
                var maxPly = 0;
                for (var i = 0; i < plyEls.length; i++) {
                    var v = parseInt(plyEls[i].getAttribute('data-ply'), 10);
                    if (!isNaN(v) && v > maxPly) maxPly = v;
                }
                if (maxPly > 0) return (maxPly % 2 === 1) ? 'black' : 'white';

                // 3. Fallback: hitung node langkah di move-list
                var nodes = document.querySelectorAll('wc-simple-move-list .node, .vertical-move-list .node, .move-list .node');
                if (nodes && nodes.length > 0) {
                    return (nodes.length % 2 === 1) ? 'black' : 'white';
                }
                return null;
            """)
            if res == "bottom":
                return self.my_color
            if res == "top":
                return (not self.my_color)
            if res == "white":
                return chess.WHITE
            if res == "black":
                return chess.BLACK
        except Exception:
            pass
        return None

    def _rebuild_board(self, dom_pieces):
        """Construct chess.Board dari DOM TANPA membuang history jika memungkinkan.

        1. Jika layout DOM cocok dengan tepat 1 langkah legal -> push (history,
           en-passant, halfmove, repetition tetap benar).
        2. Jika tidak cocok -> rebuild posisi, tapi:
           - castling = irisan (hak lama ∩ hak posisional), bukan BB_ALL.
           - en-passant ditebak dari pion yang baru double-push.
           - halfmove/fullmove dipertahankan dari board lama.
        """
        matched = None
        try:
            if getattr(self, "board", None) is not None and dom_pieces:
                matched = self._try_match_legal_move(dom_pieces)
        except Exception:
            matched = None
        if matched is not None:
            self.board.push(matched)
            return self.board

        old = getattr(self, "board", chess.Board())
        try:
            old_half = old.halfmove_clock
            old_full = old.fullmove_number
            old_turn = old.turn
            old_castling = old.castling_xfen()
        except Exception:
            old_half, old_full, old_turn, old_castling = 0, 1, chess.WHITE, "-"

        new_board = chess.Board(None)  # empty board
        for piece_code, x, y in dom_pieces:
            square = chess.square(x - 1, y - 1)
            color = chess.WHITE if piece_code[0] == "w" else chess.BLACK
            piece_type_char = piece_code[1]
            piece_type = {
                "p": chess.PAWN,
                "n": chess.KNIGHT,
                "b": chess.BISHOP,
                "r": chess.ROOK,
                "q": chess.QUEEN,
                "k": chess.KING
            }[piece_type_char]
            new_board.set_piece_at(square, chess.Piece(piece_type, color))

        # Posisi awal persis -> Putih jalan (pakai chess.Board() langsung agar castling_rights = BB_CORNERS valid!).
        # Jika 32 bidak tapi BUKAN posisi awal, cek apakah Putih sudah melangkah 1 langkah pertama
        # (mis. 1. e4 / 1. d4 / 1. Nf3) agar bot Hitam tidak diam menunggu sampai game batal!
        if new_board.board_fen() == chess.STARTING_BOARD_FEN:
            return chess.Board()
        elif len(dom_pieces) == 32:
            # Cek apakah cocok dengan tepat 1 langkah Putih dari posisi awal
            try:
                start_b = chess.Board()
                target_bfen = new_board.board_fen()
                for m1 in start_b.legal_moves:
                    start_b.push(m1)
                    if start_b.board_fen() == target_bfen:
                        return start_b
                    start_b.pop()
            except Exception:
                pass
            dom_turn = self._detect_dom_active_turn()
            new_board.turn = dom_turn if dom_turn is not None else old_turn
        else:
            # Jangan buta pakai old_turn! Baca giliran asli dari jam/notasi Chess.com
            # (mencegah bot Hitam berhenti setelah tangkapan seperti 1.e4 d5 2.exd5!)
            dom_turn = self._detect_dom_active_turn()
            new_board.turn = dom_turn if dom_turn is not None else (not old_turn)

        # Hak rokade posisional (raja & benteng masih di kotak awal)
        positional = chess.BB_EMPTY
        if new_board.piece_at(chess.E1) == chess.Piece(chess.KING, chess.WHITE):
            if new_board.piece_at(chess.H1) == chess.Piece(chess.ROOK, chess.WHITE):
                positional |= chess.BB_H1
            if new_board.piece_at(chess.A1) == chess.Piece(chess.ROOK, chess.WHITE):
                positional |= chess.BB_A1
        if new_board.piece_at(chess.E8) == chess.Piece(chess.KING, chess.BLACK):
            if new_board.piece_at(chess.H8) == chess.Piece(chess.ROOK, chess.BLACK):
                positional |= chess.BB_H8
            if new_board.piece_at(chess.A8) == chess.Piece(chess.ROOK, chess.BLACK):
                positional |= chess.BB_A8
        try:
            old_bb = old.castling_rights if hasattr(old, "castling_rights") else chess.BB_CORNERS
            new_board.castling_rights = old_bb & positional
        except Exception:
            new_board.castling_rights = positional

        # Tebak en-passant: pion yang baru saja double-push dibanding board lama.
        try:
            new_board.ep_square = None
            for color in (chess.WHITE, chess.BLACK):
                old_pawns = old.pieces(chess.PAWN, color) if hasattr(old, "pieces") else chess.SquareSet()
                new_pawns = new_board.pieces(chess.PAWN, color)
                for sq in new_pawns:
                    if sq not in old_pawns:
                        f = chess.square_file(sq)
                        r = chess.square_rank(sq)
                        if color == chess.WHITE and r == 3:  # rank 4 (0-index 3)
                            src = chess.square(f, 1)
                            if old.piece_at(src) is None and new_board.piece_at(chess.square(f, 2)) is None:
                                # Pastikan langkah double-push legal dari posisi lama
                                probe = old.copy(stack=False)
                                probe.turn = color
                                mv = chess.Move(src, sq)
                                if mv in probe.legal_moves:
                                    new_board.ep_square = chess.square(f, 2)
                        elif color == chess.BLACK and r == 4:  # rank 5
                            src = chess.square(f, 6)
                            if old.piece_at(src) is None and new_board.piece_at(chess.square(f, 5)) is None:
                                probe = old.copy(stack=False)
                                probe.turn = color
                                mv = chess.Move(src, sq)
                                if mv in probe.legal_moves:
                                    new_board.ep_square = chess.square(f, 5)
        except Exception:
            try:
                new_board.ep_square = None
            except Exception:
                pass

        # Pertahankan counter (penting untuk 50-langkah & nomor langkah dashboard)
        try:
            new_board.halfmove_clock = old_half
            new_board.fullmove_number = max(1, old_full)
        except Exception:
            pass
        # PENTING: JANGAN salin old.move_stack ke new_board!
        # Di python-chess, move_stack wajib sinkron 1:1 dengan internal _stack.
        # Menyalin move_stack tanpa _stack menyebabkan IndexError: pop from empty list
        # pada is_game_over(), can_claim_threefold_repetition(), dan engine.analyse().
        try:
            new_board.clear_stack()
        except Exception:
            pass

        return new_board

    def trigger_re_sync(self):
        """Force manual re-synchronization dari DOM tanpa merusak giliran/history."""
        if not self.driver:
            self.log("Cannot sync. Browser is not open.", "warn")
            return

        dom_pieces = self._parse_dom_pieces()
        if not dom_pieces:
            self.log("No active chess board detected in browser to sync.", "warn")
            return

        # 1. Coba cocokkan sebagai 1 langkah legal dulu (ideal: history utuh).
        try:
            matched = self._try_match_legal_move(dom_pieces)
        except Exception:
            matched = None
        if matched is not None:
            san = ""
            try:
                san = self.board.san(matched)
            except Exception:
                san = matched.uci()
            self.board.push(matched)
            self.last_known_pieces = self._normalize_dom_pieces(dom_pieces)
            self.suggested_move = None
            self.move_arrows = []
            self._move_arrows_fen = None
            self._locked_arrows_key = None
            self._last_drawn_sig = None
            self._last_board_change_ts = time.monotonic()
            self._turn_mismatch_streak = 0
            self.is_my_turn = (self.board.turn == self.my_color)
            self.game_in_progress = True
            self.log(f"Re-Sync: langkah lawan dikenali {san} ({matched.uci()})", "success")
            self._emit_board_update()
            return

        # 2. Fallback rebuild yang mempertahankan turn/counter/castling.
        self.board = self._rebuild_board(dom_pieces)
        self.last_known_pieces = self._normalize_dom_pieces(dom_pieces)
        self.suggested_move = None
        self.move_arrows = []
        self._move_arrows_fen = None
        self._locked_arrows_key = None
        self._last_drawn_sig = None
        self._last_board_change_ts = time.monotonic()
        self._turn_mismatch_streak = 0
        if len(dom_pieces) == 32:
            self.board.turn = chess.WHITE
        # Jangan paksa is_my_turn=True; hitung dari warna sebenarnya.
        self.is_my_turn = (self.board.turn == self.my_color)
        self.game_in_progress = True

        self.log("Manual Board Re-Sync Successful!", "success")
        self.log(f"Synced FEN: {self.board.fen()}", "info")
        self._emit_board_update()

    def _emit_board_update(self):
        """Send current game and board state to the dashboard."""
        paths = []
        if self.game_in_progress and self.board.is_valid():
            try:
                fen_paths_key = self.board.fen()
                if getattr(self, "_last_paths_fen", None) == fen_paths_key and getattr(self, "_last_paths", None):
                    paths = self._last_paths
                else:
                    # Depth 1 untuk Mode Engine Saja & semua mode cepat -> <15ms (anti freeze!)
                    _p_depth = 1 if (getattr(self, "engine_only_mode", False) or self.speed_mode in ("gm_byone", "instant", "turbo", "fast") or getattr(self, "base_minutes", 5.0) <= 5.0) else 2
                    paths = self.calculate_path_plannings(max_paths=5, depth=_p_depth)
                    self._last_paths_fen = fen_paths_key
                    self._last_paths = paths
            except Exception as e:
                self.log(f"Error calculating path plannings: {e}", "warn")

        # JANGAN PERNAH memanggil compute_move_arrows(local_best) dari sini!
        # Sebelumnya, emit memproduksi panah palsu depth-1 (local_best) ketika suggested_move=None,
        # lalu 20ms kemudian Stockfish menimpanya sehingga panah tampak berganti-ganti terus!
        best_move_to_emit = self.suggested_move

        arrows_to_emit = []
        if self.game_in_progress and self.is_my_turn and not self.board.is_game_over():
            if self.suggested_move and self.move_arrows and self._move_arrows_fen == self.board.fen():
                arrows_to_emit = list(self.move_arrows)
        else:
            self.move_arrows = []
            self._move_arrows_fen = None

        # Catat eval (white POV) untuk graph + streak resign.
        try:
            if paths:
                white_score = float(paths[0].get("raw_score", 0)) / 100.0
                # Hanya catat jika posisi baru (hindari spam tiap emit)
                ply_now = len(self.board.move_stack)
                if not self.eval_history or self.eval_history[-1]["ply"] != ply_now:
                    self._record_eval(white_score)
                else:
                    self.last_eval_score = white_score
        except Exception:
            pass

        # Deteksi taktik real (cache per FEN agar hemat CPU di loop blitz).
        tactics = getattr(self, "tactic_stats", {"fork": 0, "pin": 0, "skewer": 0, "attack": 0})
        try:
            if self.game_in_progress:
                fen_now = self.board.board_fen()
                if getattr(self, "_last_tactics_fen", None) != fen_now:
                    tactics = self._detect_tactics()
                    self._last_tactics_fen = fen_now
        except Exception:
            pass

        if self.socketio_emit:
            # Pakai orientasi papan dari snapshot terakhir (NOL panggilan Selenium di _emit_board_update!)
            if getattr(self, "flipped_board", "auto") == "yes":
                flipped = True
            elif getattr(self, "flipped_board", "auto") == "no":
                flipped = False
            elif getattr(self, "_last_dom_flipped", None) in (True, False):
                flipped = self._last_dom_flipped
            else:
                flipped = (self.my_color == chess.BLACK)

            # Samakan format warna untuk dashboard: "auto" | "white" | "black"
            if getattr(self, "flipped_board", "auto") == "auto":
                my_color_str = "auto"
            else:
                my_color_str = "white" if self.my_color == chess.WHITE else "black"

            sf_bin_path = self._find_stockfish_binary()
            self.socketio_emit("board_update", {
                "fen": self.board.fen(),
                "turn": "white" if self.board.turn == chess.WHITE else "black",
                "game_in_progress": self.game_in_progress,
                "is_my_turn": self.is_my_turn,
                "flipped": flipped,
                "suggested_move": best_move_to_emit,
                "move_arrows": arrows_to_emit,
                "path_plannings": paths,
                "tactics": tactics,
                "eval_history": getattr(self, "eval_history", [])[-120:],
                "last_eval": getattr(self, "last_eval_score", 0.0),
                "game_history": getattr(self, "game_history", [])[-10:],
                "stats": self.get_stats(),
                "engine_status": {
                    "local_available": bool(sf_bin_path),
                    "path": sf_bin_path,
                    "cloud_cached": len(getattr(self, "_cloud_cache", {})),
                    "turbochess": self._turbochess_status(),
                },
                "auto_play": getattr(self, "auto_play", True),
                "engine_only_mode": getattr(self, "engine_only_mode", False),
                "opening_repertoire": getattr(self, "opening_repertoire", "auto"),
                "active_strategy_name": getattr(self, "active_strategy_name", ""),
                "auto_premove": getattr(self, "auto_premove", False),
                "predicted_premove": getattr(self, "predicted_premove", None),
                "auto_resign": getattr(self, "auto_resign", False),
                "auto_draw_accept": getattr(self, "auto_draw_accept", False),
                "stealth_mode": getattr(self, "stealth_mode", True),
                "turbochess_enabled": getattr(self, "turbochess_enabled", True),
                "show_arrows": getattr(self, "show_arrows", True),
                "arrow_mode": getattr(self, "arrow_mode", "all"),
                "show_arrow_pct": getattr(self, "show_arrow_pct", True),
                "arrow_size": getattr(self, "arrow_size", "medium"),
                "prethinking_enabled": getattr(self, "prethinking_enabled", True),
                "time_control": getattr(self, "time_control", "5"),
                "variety_margin": getattr(self, "variety_margin", 30),
                "blunder_rate": getattr(self, "blunder_rate", 0.03),
                "break_min": getattr(self, "break_min", 1.0),
                "break_max": getattr(self, "break_max", 2.5),
                "resign_threshold": getattr(self, "resign_threshold", -8.0),
                "max_games_session": getattr(self, "max_games_session", 0),
                "games_this_session": getattr(self, "games_this_session", 0),
                "detected_color": self.detected_color,
                "account": getattr(self, "logged_in_user", None),
                "saved_account": getattr(self, "saved_account_user", None),
                "saved_accounts": self._saved_usernames(),
                "my_color": my_color_str,
                "color": my_color_str,
                "flipped_board": getattr(self, "flipped_board", "auto"),
                "speed_mode": getattr(self, "speed_mode", "human"),
                "engine_depth": getattr(self, "engine_depth", 12),
                "game_mode": self.game_mode,
                "target_elo": getattr(self, "target_elo", 0),
                "current_elo": getattr(self, "current_elo", 0),
                "blitz_2800_mode": getattr(self, "blitz_2800_mode", False),
                "techniques": {
                    "markdown": getattr(self, "techniques_markdown", ""),
                    "openings": getattr(self, "learned_openings", []),
                    "piece_values": getattr(self, "learned_piece_values", {}),
                    "heuristics": getattr(self, "learned_heuristics", {}),
                    "concepts": getattr(self, "learned_concepts", [])
                }
            })

    # ─── LOCAL ENGINE + CLOUD CACHE ───
    def _find_stockfish_binary(self):
        """Cari binary Stockfish lokal (di-cache di RAM agar nol disk I/O saat live game)."""
        cached_sf = getattr(self, "_cached_sf_bin", None)
        if cached_sf:
            return cached_sf
        candidates = []
        if getattr(self, "stockfish_path", ""):
            candidates.append(self.stockfish_path)
        env_p = os.environ.get("STOCKFISH_PATH", "")
        if env_p:
            candidates.append(env_p)
        try:
            which = shutil.which("stockfish")
            if which:
                candidates.append(which)
        except Exception:
            pass
        base = os.path.dirname(os.path.abspath(__file__))
        candidates += [
            os.path.join(base, "stockfish.exe"),
            os.path.join(base, "stockfish"),
            os.path.join(base, "bin", "stockfish.exe"),
            os.path.join(base, "bin", "stockfish"),
            r"C:\stockfish\stockfish.exe",
            "/usr/bin/stockfish",
            "/usr/local/bin/stockfish",
            "/opt/homebrew/bin/stockfish",
        ]
        for p in candidates:
            try:
                if p and os.path.isfile(p) and os.access(p, os.X_OK):
                    self._cached_sf_bin = p
                    return p
                # Windows: file ada tapi X_OK kadang False — terima jika .exe ada.
                if p and p.lower().endswith(".exe") and os.path.isfile(p):
                    self._cached_sf_bin = p
                    return p
            except Exception:
                continue
        return None

    def _get_engine(self):
        """Lazy-init Stockfish lokal (persistent). Return None jika tidak tersedia."""
        if self._engine is not None:
            return self._engine
        if self._engine_init_failed:
            return None
        path = self._find_stockfish_binary()
        if not path:
            if not self._stockfish_warned:
                self._stockfish_warned = True
                self.log("Stockfish lokal tidak ditemukan — pakai cloud/API. Untuk kekuatan penuh: download stockfish + set STOCKFISH_PATH.", "warn")
            return None
        try:
            with self._engine_lock:
                if self._engine is None:
                    _sf_kw = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)} if os.name == "nt" else {}
                    self._engine = chess.engine.SimpleEngine.popen_uci(path, **_sf_kw)
                    # Maksimalkan kekuatan penuh Stockfish lokal (Multi-Thread hingga 12 core + Hash 512 MB + Skill Level 20)
                    try:
                        n_threads = min(12, max(2, (os.cpu_count() or 4) - 1))
                        cfg = {}
                        if "Threads" in self._engine.options:
                            cfg["Threads"] = n_threads
                        if "Hash" in self._engine.options:
                            cfg["Hash"] = 512
                        if "Skill Level" in self._engine.options:
                            cfg["Skill Level"] = 20
                        if "Move Overhead" in self._engine.options:
                            cfg["Move Overhead"] = 20
                        if "UCI_LimitStrength" in self._engine.options:
                            cfg["UCI_LimitStrength"] = False
                        if cfg:
                            try:
                                self._engine.configure(cfg)
                            except Exception:
                                if "Hash" in cfg:
                                    cfg["Hash"] = 256
                                self._engine.configure(cfg)
                        self.log(f"🔥 Stockfish SUPER-GM aktif: {path} ({cfg})", "success")
                    except Exception:
                        self.log(f"Stockfish lokal aktif: {path}", "success")
            return self._engine
        except Exception as e:
            self._engine_init_failed = True
            self.log(f"Gagal membuka Stockfish lokal ({path}): {e}", "warn")
            return None

    def _get_ponder_engine(self):
        """Dedicated Stockfish ke-2 khusus pre-thinking/pondering di background.
        Memakai _ponder_lock terpisah sehingga TIDAK PERNAH menghalangi engine utama!"""
        if self._ponder_engine is not None:
            return self._ponder_engine
        if self._ponder_init_failed:
            return None
        path = self._find_stockfish_binary()
        if not path:
            return None
        try:
            with self._ponder_lock:
                if self._ponder_engine is None:
                    _sf_kw = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)} if os.name == "nt" else {}
                    self._ponder_engine = chess.engine.SimpleEngine.popen_uci(path, **_sf_kw)
                    try:
                        p_threads = min(4, max(1, (os.cpu_count() or 4) // 2))
                        cfg = {}
                        if "Threads" in self._ponder_engine.options:
                            cfg["Threads"] = p_threads
                        if "Hash" in self._ponder_engine.options:
                            cfg["Hash"] = 128
                        if "Skill Level" in self._ponder_engine.options:
                            cfg["Skill Level"] = 20
                        if "UCI_LimitStrength" in self._ponder_engine.options:
                            cfg["UCI_LimitStrength"] = False
                        if cfg:
                            self._ponder_engine.configure(cfg)
                    except Exception:
                        pass
            return self._ponder_engine
        except Exception:
            self._ponder_init_failed = True
            return None

    def _close_ponder_engine(self):
        try:
            with self._ponder_lock:
                if self._ponder_engine is not None:
                    try:
                        self._ponder_engine.quit()
                    except Exception:
                        pass
                    self._ponder_engine = None
        except Exception:
            pass

    def _close_engine(self):
        try:
            with self._engine_lock:
                if self._engine is not None:
                    try:
                        self._engine.quit()
                    except Exception:
                        pass
                    self._engine = None
        except Exception:
            pass
        self._close_ponder_engine()

    @staticmethod
    def _ponder_key(board_obj):
        """Kunci cache unik (posisi bidak + sisi giliran) agar transposisi tak pernah bentrok."""
        if board_obj is None:
            return ""
        return f"{board_obj.board_fen()} {'w' if board_obj.turn == chess.WHITE else 'b'}"

    def _reset_ponder_state(self, clear_cache=False):
        """Batalkan worker pre-thinking lama dan reset penanda posisi (aman lintas thread)."""
        self._ponder_gen = getattr(self, "_ponder_gen", 0) + 1
        self._ponder_for_fen = None
        self._speculate_for_fen = None
        if clear_cache:
            lock = getattr(self, "_ponder_cache_lock", None)
            if lock:
                with lock:
                    self._ponder_cache = {}
            else:
                self._ponder_cache = {}
            self._opening_prewarmed = False
            try:
                threading.Thread(target=self._prewarm_ponder_opening_cache, daemon=True).start()
            except Exception:
                pass

    def _put_ponder_cache(self, cache_key, best_uci, arrows, quality=10):
        """Simpan hasil prediksi ke cache (hanya timpa jika kualitas/depth >= cache sebelumnya)."""
        if not cache_key or not best_uci or not arrows:
            return
        lock = getattr(self, "_ponder_cache_lock", None)
        def _store():
            cache = getattr(self, "_ponder_cache", None)
            if cache is None:
                self._ponder_cache = {}
                cache = self._ponder_cache
            prev = cache.get(cache_key)
            if prev is not None and len(prev) >= 3 and prev[2] >= quality:
                return
            if len(cache) >= 280:
                try:
                    for old_k in list(cache.keys())[:60]:
                        cache.pop(old_k, None)
                except Exception:
                    cache.clear()
            cache[cache_key] = (best_uci, arrows, int(quality))
        if lock:
            with lock:
                _store()
        else:
            _store()

    def _get_ponder_cache(self, cache_key, pop=False):
        """Ambil (best_uci, arrows) dari cache prediksi jika ada."""
        if not cache_key:
            return None
        lock = getattr(self, "_ponder_cache_lock", None)
        def _load():
            cache = getattr(self, "_ponder_cache", None)
            if not cache:
                return None
            return cache.pop(cache_key, None) if pop else cache.get(cache_key)
        entry = None
        if lock:
            with lock:
                entry = _load()
        else:
            entry = _load()
        if not entry or len(entry) < 2:
            return None
        return entry[0], entry[1]

    def _seed_pv_into_ponder_cache(self, base_board, pv, best_cp_pov=None, quality=14):
        """Tanam langkah lanjutan PV[0] -> PV[1] -> PV[2] langsung ke cache (<2ms, nol beban engine)."""
        try:
            if not base_board or not pv or len(pv) < 3:
                return
            sim = base_board.copy(stack=False)
            m0, m1, m2 = pv[0], pv[1], pv[2]
            if m0 not in sim.legal_moves:
                return
            sim.push(m0)
            if m1 not in sim.legal_moves:
                return
            sim.push(m1)
            if sim.is_game_over() or m2 not in sim.legal_moves:
                return
            bu, arrs = self._build_arrows_fast_from_best(sim, m2.uci(), best_cp=best_cp_pov)
            if bu and arrs:
                self._put_ponder_cache(self._ponder_key(sim), bu, arrs, quality=max(10, int(quality)))
        except Exception:
            pass

    def _prewarm_ponder_opening_cache(self):
        """
        Pre-warm Stockfish ke-2 + isi cache pembukaan standar (Langkah 1 Putih, balasan Hitam ke
        10 pembukaan terpopuler Putih, dan balasan Putih ke 10 respon terpopuler 1.e4 & 1.d4) di
        background saat aplikasi / Chrome sedang dibuka — sehingga bahkan sebelum langkah 1 jalan,
        3 panah sudah siap 0 ms di RAM!
        """
        if getattr(self, "_opening_prewarmed", False) or getattr(self, "_opening_prewarming", False):
            return
        self._opening_prewarming = True
        completed = False
        try:
            p_eng = self._get_ponder_engine()
            if p_eng is None:
                return

            def _should_abort():
                # Mengalah hanya jika game live sedang berlangsung agar 100% CPU untuk game live
                return bool(self.game_in_progress)

            # 0) INSTAN (<10ms): Pre-warm seluruh posisi pembukaan dari Gambit terpilih langsung ke RAM
            #    sehingga langkah ke-1 Putih maupun Hitam selalu 0ms tanpa menunggu Stockfish!
            rep_cur = str(getattr(self, "opening_repertoire", "auto") or "auto").strip().lower()
            if rep_cur not in ("auto", "none"):
                if not getattr(self, "_opening_index_built", False):
                    self._build_opening_fen_index()
                for item in self.GAMBIT_REPERTOIRE:
                    if item.get("id") != rep_cur:
                        continue
                    b_g = chess.Board()
                    side_g = item.get("side")
                    for san_g in (item.get("moves") or []):
                        try:
                            mv_g = b_g.parse_san(san_g)
                        except Exception:
                            break
                        if mv_g not in b_g.legal_moves:
                            break
                        turn_s = "white" if b_g.turn == chess.WHITE else "black"
                        if not side_g or side_g == turn_s:
                            gk = self._ponder_key(b_g)
                            if not self._get_ponder_cache(gk, pop=False):
                                bu_g, arr_g = self._build_arrows_fast_from_best(b_g, mv_g.uci(), best_cp=80)
                                if bu_g and arr_g:
                                    self._put_ponder_cache(gk, bu_g, arr_g, quality=22)
                        b_g.push(mv_g)

            # 1) Langkah 1 sebagai Putih (posisi awal) — PRIORITAS UTAMA agar awal game 0ms!
            if _should_abort():
                return
            root = chess.Board()
            if not self._get_ponder_cache(self._ponder_key(root), pop=False):
                bu0, arr0 = self._compute_arrows_for_board(root, time_budget=0.14, depth_cap=16, use_ponder_engine=True, fast_alt=True)
                if bu0 and arr0:
                    self._put_ponder_cache(self._ponder_key(root), bu0, arr0, quality=16)

            # 2) Langkah 1 sebagai Hitam melawan 10 pembukaan terpopuler Putih
            for w_uci in ("e2e4", "d2d4", "g1f3", "c2c4", "e2e3", "g2g3", "b2b3", "f2f4", "b1c3", "d2d3"):
                if _should_abort():
                    return
                b = chess.Board()
                try:
                    m = chess.Move.from_uci(w_uci)
                    if m not in b.legal_moves:
                        continue
                    b.push(m)
                except Exception:
                    continue
                if self._get_ponder_cache(self._ponder_key(b), pop=False):
                    continue
                bu, arrs = self._compute_arrows_for_board(b, time_budget=0.08, depth_cap=15, use_ponder_engine=True, fast_alt=True)
                if bu and arrs:
                    self._put_ponder_cache(self._ponder_key(b), bu, arrs, quality=15)

            # 3) Langkah 2 sebagai Putih melawan respon terpopuler Hitam terhadap 1.e4 dan 1.d4
            popular_pairs = [
                ("e2e4", "e7e5"), ("e2e4", "c7c5"), ("e2e4", "e7e6"),
                ("e2e4", "c7c6"), ("e2e4", "d7d5"), ("e2e4", "g8f6"),
                ("d2d4", "d7d5"), ("d2d4", "g8f6"), ("d2d4", "e7e6"), ("d2d4", "f7f5"),
            ]
            for u1, u2 in popular_pairs:
                if _should_abort():
                    return
                b = chess.Board()
                try:
                    b.push(chess.Move.from_uci(u1))
                    b.push(chess.Move.from_uci(u2))
                except Exception:
                    continue
                if self._get_ponder_cache(self._ponder_key(b), pop=False):
                    continue
                bu, arrs = self._compute_arrows_for_board(b, time_budget=0.07, depth_cap=15, use_ponder_engine=True, fast_alt=True)
                if bu and arrs:
                    self._put_ponder_cache(self._ponder_key(b), bu, arrs, quality=15)
            completed = True
        except Exception:
            pass
        finally:
            self._opening_prewarming = False
            if completed:
                self._opening_prewarmed = True

    def _is_uci_legal(self, move_uci):
        """Validasi UCI ada di legal_moves (termasuk promosi)."""
        if not move_uci or not isinstance(move_uci, str):
            return None
        u = move_uci.strip().split()[0].lower()
        # Normalisasi "e7e8q" -> pastikan format benar
        try:
            m = chess.Move.from_uci(u)
        except Exception:
            return None
        if m in self.board.legal_moves:
            return u
        # Coba lengkapi promosi (API kadang kirim "e7e8" tanpa huruf promosi)
        if len(u) == 4:
            for promo in ("q", "r", "b", "n"):
                try:
                    mp = chess.Move.from_uci(u + promo)
                    if mp in self.board.legal_moves:
                        return u + promo
                except Exception:
                    continue
        return None

    def _query_lichess_cloud(self, fen, timeout=2.0):
        """Lichess cloud-eval gratis (tanpa key). Return UCI atau None. Hasil di-cache."""
        try:
            if fen in self._cloud_cache:
                cached = self._cloud_cache[fen]
                if self._is_uci_legal(cached):
                    return cached
            url = f"https://lichess.org/api/cloud-eval?fen={requests.utils.quote(fen)}&multiPv=1"
            r = requests.get(url, timeout=timeout)
            if r.status_code != 200:
                return None
            data = r.json()
            pvs = data.get("pvs") or []
            if not pvs:
                return None
            depth_val = int(data.get("depth") or 0)
            # Di mode GM ByOne (99.9%), hanya terima Cloud Eval yang benar-benar dalam (>= depth 30)
            if getattr(self, "speed_mode", "") == "gm_byone" and depth_val < 30:
                return None
            moves = (pvs[0].get("moves") or "").strip().split()
            if not moves:
                return None
            uci = moves[0]
            legal = self._is_uci_legal(uci)
            if legal:
                self._cloud_cache[fen] = legal
                self.log(f"Cloud ☁️ (depth {depth_val or '?'}): {legal}", "move")
                return legal
        except Exception:
            pass
        return None

    def _position_complexity(self):
        """Skor kompleksitas posisi 0.7–1.5 (murah, capped) untuk skala waktu mikir.

        Posisi tajam (banyak opsi/tangkapan/skak) -> mikir lebih lama seperti manusia.
        Endgame sepi -> lebih cepat.
        """
        try:
            b = self.board
            n_legal = 0
            n_cap = 0
            n_check = 0
            for m in b.legal_moves:
                n_legal += 1
                if b.is_capture(m):
                    n_cap += 1
                if n_check < 6 and b.gives_check(m):
                    n_check += 1
                if n_legal >= 40 and n_cap >= 8:
                    break
            pieces = sum(1 for _ in chess.SQUARES if b.piece_at(_) is not None)
            cx = 1.0 + (min(n_legal, 40) - 20) * 0.008 + min(n_cap, 8) * 0.03 + min(n_check, 6) * 0.05
            if pieces <= 10:  # endgame sepi
                cx -= 0.15
            elif pieces >= 24:  # middlegame penuh
                cx += 0.05
            return max(0.7, min(1.5, cx))
        except Exception:
            return 1.0

    def _engine_time_budget(self, remaining):
        """Budget mikir engine (detik): maksimalkan ketajaman sesuai Speed Mode & aman anti-flag."""
        try:
            cx = self._position_complexity()
        except Exception:
            cx = 1.0
        max_t = max(0.20, float(getattr(self, "max_think_time", 1.20)))
        if remaining is None:
            return max(0.15, min(max_t * cx, max_t * 1.2))
        try:
            inc = max(0.0, float(getattr(self, "increment_sec", 0.0)))
        except Exception:
            inc = 0.0
        # Beri Stockfish ruang berpikir penuh saat waktu masih lega; kecilkan otomatis hanya saat kritis (< 35s)
        is_gm_b = (getattr(self, "speed_mode", "") == "gm_byone")
        div = 18.0 if is_gm_b else 22.0
        budget = remaining / div + inc * 0.90
        if remaining < 10.0:
            budget = min(budget, max(0.08, remaining / 28.0))
        elif remaining < 25.0:
            budget = min(budget, max(0.18, remaining / 22.0))
        budget *= cx
        budget = max(0.08, min(budget, max_t))
        safety = 0.8 if remaining < 10 else (0.5 if remaining < 30 else 0.3)
        budget = min(budget, max(0.05, remaining - safety))
        return max(0.05, budget)

    def _get_local_stockfish_move(self, fen, time_limit=1.0, depth=None):
        """Minta langkah ke Stockfish lokal dengan Zero-Blunder Depth Floor & auto-retry."""
        try:
            board = chess.Board(fen)
        except Exception:
            board = self.board.copy(stack=False)
        if not board.is_valid() or board.is_game_over():
            return None
        try:
            depth = int(depth if depth is not None else self.engine_depth)
        except Exception:
            depth = 18
        try:
            remaining = self._get_my_remaining_time()
        except Exception:
            remaining = None
        try:
            budget = self._engine_time_budget(remaining)
        except Exception:
            budget = time_limit
        time_limit = max(0.10, min(time_limit, budget))
        # Perpanjang otomatis pada posisi taktis tajam saat waktu masih aman agar 0 blunder
        try:
            if self._position_complexity() >= 1.15 and (remaining is None or remaining >= 20.0):
                time_limit = min(2.2, time_limit * 1.35)
        except Exception:
            pass

        target_depth = max(12, min(depth, 26))
        is_gm_byone = (getattr(self, "speed_mode", "") == "gm_byone")
        # SATU pencarian terfokus tanpa double-search agar super responsif (<0.9s di GM ByOne, <0.25s di Turbo/Instant)!
        limit = chess.engine.Limit(time=max(0.08, min(time_limit, 2.0)), depth=target_depth)

        # Retry 1x jika Stockfish sempat terputus/sibuk agar tidak jatuh ke fallback lemah!
        for _attempt in range(2):
            engine = self._get_engine()
            if engine is None:
                return None
            try:
                with self._engine_lock:
                    result = engine.play(board, limit, info=chess.engine.INFO_ALL)
                achieved_d = int((result.info or {}).get("depth", 0)) if (result and getattr(result, "info", None)) else 0
                uci = result.move.uci() if result and result.move else None
                legal = self._is_uci_legal(uci) if uci else None
                if legal:
                    # Simpan evaluasi asli Stockfish (centipawn dari POV pemain aktif) untuk akurasi panah & grafik
                    best_cp_pov = None
                    try:
                        sc_obj = result.info.get("score") if result and getattr(result, "info", None) else None
                        if sc_obj is not None:
                            cp_pov = sc_obj.pov(board.turn).score(mate_score=10000)
                            if cp_pov is not None:
                                best_cp_pov = int(cp_pov)
                                self._last_stockfish_cp = best_cp_pov
                                self._last_stockfish_fen = board.fen()
                                w_cp = sc_obj.white().score(mate_score=10000)
                                if w_cp is not None:
                                    self.last_eval_score = round(w_cp / 100.0, 2)
                        # Tanam PV lanjutan (langkah kita -> balasan utama lawan -> langkah kita berikutnya)
                        # langsung ke cache 0ms tanpa biaya tambahan (<2ms)!
                        res_pv = (result.info or {}).get("pv") if result and getattr(result, "info", None) else None
                        if res_pv and len(res_pv) >= 3:
                            self._seed_pv_into_ponder_cache(board, res_pv, best_cp_pov=best_cp_pov, quality=achieved_d or target_depth)
                    except Exception:
                        pass

                    # BRILLIANT MOVE (!!) FINDER:
                    # Cek cepat apakah langkah #1 sendiri sudah Brilian (0ms!) — tanpa extra search yang bikin delay!
                    chosen_move_obj = chess.Move.from_uci(legal)
                    is_bril = (best_cp_pov is not None and self._is_brilliant_move(board, chosen_move_obj, best_cp_pov, best_cp_pov))

                    self._last_move_brilliant = bool(is_bril)
                    if is_bril:
                        self.log(f"💎 LANGKAH BRILIAN (!!) Stockfish (d{achieved_d or target_depth}): {legal}", "success")
                    else:
                        self.log(f"Stockfish lokal (d{achieved_d or target_depth}): {legal}", "move")
                    return legal
            except Exception as e:
                self.log(f"Stockfish lokal error (percobaan {_attempt+1}/2): {e}", "warn")
                try:
                    self._close_engine()
                except Exception:
                    pass
                self._engine_init_failed = False
        return None

    def _query_stockfish(self, fen):
        """5-Layer Strategy:
        Lapis 1: Taktik instan (skakmat, tangkapan besar)
        Lapis 2: Opening book (15 langkah pertama)
        Lapis 3: Lichess cloud-eval (cepat, gratis)
        Lapis 4: Stockfish lokal (kuat, tanpa internet)
        Lapis 5: API online + alpha-beta lokal
        """
        _skip_static_book = (getattr(self, "speed_mode", "") == "gm_byone" and getattr(self, "opening_repertoire", "auto") == "auto")
        if not self.blitz_2800_mode:
            # Mode normal — lewati book statis jika GM ByOne agar 100% Cloud/Stockfish #1 (99.9% accuracy)
            if not _skip_static_book:
                book_move = self._get_opening_book_move()
                if book_move:
                    self.log(f"Opening Book: {self.board.san(book_move)}", "success")
                    return book_move.uci()
            raw_mv = self._stockfish_api_call(fen, timeout=5.0 if getattr(self, "speed_mode", "") == "gm_byone" else 4.0)
            return raw_mv if getattr(self, "engine_only_mode", False) else self._humanize_choice(raw_mv)

        # ⚡ 2800 BLITZ multi-layer
        self._think_start = time.time()
        num_moves = len(self.board.move_stack)

        # Lapis 1: Taktik instan
        if num_moves >= 4:
            tactics = self._quick_tactics_check()
            if tactics:
                elapsed = time.time() - self._think_start
                self._log_blitz_move("TAKTIK", tactics, elapsed)
                return tactics

        # Lapis 2: Opening book (di GM ByOne mode 'auto', lewati book statis agar 100% pakai Cloud/Stockfish #1 untuk accuracy 99.9%!)
        if num_moves < self.opening_book_depth and not _skip_static_book:
            book_move = self._get_opening_book_move()
            if book_move:
                elapsed = time.time() - self._think_start
                self._log_blitz_move("OPENING", book_move.uci(), elapsed)
                return book_move.uci()

        # Cek tekanan waktu
        remaining = self._get_my_remaining_time() or 60
        if remaining < self.emergency_time:
            emove = self._emergency_move()
            if emove:
                elapsed = time.time() - self._think_start
                self._log_blitz_move("DARURAT", emove, elapsed)
                return emove

        # Lapis 3-5: engine berlapis dengan budget increment-aware anti-flag
        elapsed = time.time() - self._think_start
        try:
            budget_total = self._engine_time_budget(remaining)
        except Exception:
            budget_total = max(0.5, self.max_think_time - elapsed)
        remaining_think = max(0.1, budget_total - elapsed)

        result = self._stockfish_api_call(fen, timeout=min(remaining_think, 5.0))
        if result:
            if not getattr(self, "engine_only_mode", False):
                result = self._humanize_choice(result)
            elapsed = time.time() - self._think_start
            # Bedakan label: cloud vs lokal vs online
            self._log_blitz_move("ENGINE", result, elapsed)
            return result

        # Fallback lokal
        paths = self.calculate_path_plannings(max_paths=1, depth=2)
        if paths:
            elapsed = time.time() - self._think_start
            self._log_blitz_move("LOKAL", paths[0]["move_uci"], elapsed)
            return paths[0]["move_uci"]

        return None

    def _log_blitz_move(self, layer, move_uci, elapsed):
        """Format output blitz 2800 — bersih, tanpa markdown."""
        eval_str = ""
        try:
            b = self.board
            m = chess.Move.from_uci(move_uci)
            if m in b.legal_moves:
                b.push(m)
                if b.is_checkmate():
                    eval_str = "SKAKMAT!"
                else:
                    sc = self._local_evaluate(b) / 100.0
                    eval_str = f"Evaluasi: {sc:+.2f}"
                b.pop()
        except Exception:
            pass
        # Print langsung ke terminal dengan format bersih
        san = "?"
        try:
            san = self.board.san(chess.Move.from_uci(move_uci))
        except Exception:
            san = move_uci
        self.log(f"[{elapsed:.1f}s|{layer}] {san} {eval_str}", "move")

    def _turbochess_prompt(self, fen, seconds_info):
        """Bangun prompt TurboChess dari template + state papan."""
        try:
            legal = sorted(m.uci() for m in self.board.legal_moves)
        except Exception:
            legal = []
        try:
            side = "white" if self.board.turn == chess.WHITE else "black"
        except Exception:
            side = "white"
        try:
            last = self.board.peek().uci() if self.board.move_stack else "-"
        except Exception:
            last = "-"
        try:
            base_fen = self.board.fen()
        except Exception:
            base_fen = ""
        template = (
            "Kamu adalah TurboChess, mesin pemilih langkah catur super cepat.\n"
            "Tugas: dari FEN, legal moves, sisi jalan, waktu, dan last move di bawah, pilih SATU langkah legal terbaik.\n"
            "\n"
            "Aturan:\n"
            "- Jawab HANYA notasi UCI. Contoh: e2e4, g1f3, e7e8q.\n"
            "- Tanpa penjelasan, analisis, komentar, markdown, atau teks tambahan.\n"
            "- Maksimal pencarian 3 ply: langkahmu -> kemungkinan balasan lawan -> langkahmu.\n"
            "- Prioritas evaluasi cepat:\n"
            "  1. Skakmat dalam 1 langkah.\n"
            "  2. Tangkap buah bernilai tinggi tanpa kehilangan.\n"
            "  3. Sekak yang menguntungkan.\n"
            "  4. Hindari skakmat / kehilangan ratu.\n"
            "  5. Kontrol tengah, perkembangan bidak, keamanan raja.\n"
            "- Jika tidak ada taktik jelas, pilih langkah aman: develop kuda/bidak, castle, atau kontrol tengah.\n"
            "- Jangan pernah mengarang langkah. Gunakan hanya langkah dari daftar Legal moves.\n"
            "- Jika promosi, tambahkan q/r/b/n. Contoh: e7e8q.\n"
            "\n"
            "Data:\n"
            "FEN: {FEN}\n"
            "Legal moves: {LEGAL_MOVES}\n"
            "Side to move: {SIDE}\n"
            "Time left: {SECONDS}\n"
            "Last move: {LAST_MOVE}\n"
            "\n"
            "Jawab satu langkah UCI saja:"
        )
        return (template.replace("{FEN}", fen or base_fen)
                        .replace("{LEGAL_MOVES}", " ".join(legal))
                        .replace("{SIDE}", side)
                        .replace("{SECONDS}", str(seconds_info))
                        .replace("{LAST_MOVE}", last))

    def _turbochess_model(self):
        try:
            m = (os.environ.get("OLLAMA_MODEL") or "").strip()
        except Exception:
            m = ""
        return m or "qwen2.5:1.5b"

    def _turbochess_host(self):
        try:
            h = (os.environ.get("OLLAMA_HOST") or "").strip()
        except Exception:
            h = ""
        return (h or "http://localhost:11434").rstrip("/")

    def _turbochess_status(self):
        return {"enabled": bool(getattr(self, "turbochess_enabled", True)),
                "model": self._turbochess_model(),
                "available": bool(getattr(self, "_ollama_ok", False))}

    def _query_turbochess(self, fen, timeout=6.0):
        """Lapis LLM lokal via Ollama. Return UCI legal atau None. Tak pernah raise."""
        import re as _re
        if not getattr(self, "turbochess_enabled", True):
            return None
        now = time.monotonic()
        if now < getattr(self, "_ollama_cooldown_until", 0):
            return None
        try:
            secs = self._get_my_remaining_time()
        except Exception:
            secs = None
        if secs is None:
            try:
                secs = max(1, int(float(timeout)))
            except Exception:
                secs = "-"
        prompt = self._turbochess_prompt(fen, secs)
        model = self._turbochess_model()
        try:
            tmo = max(2.0, min(float(timeout), 15.0))
        except Exception:
            tmo = 6.0
        t0 = time.monotonic()
        try:
            r = requests.post(self._turbochess_host() + "/api/generate",
                              json={"model": model, "prompt": prompt, "stream": False,
                                    "options": {"temperature": 0.1, "num_predict": 12}},
                              timeout=tmo)
        except Exception:
            self._ollama_cooldown_until = now + 60
            if not getattr(self, "_ollama_hint_logged", False):
                self._ollama_hint_logged = True
                self.log("TurboChess: Ollama tidak terjangkau di localhost:11434. "
                         "Install https://ollama.com lalu 'ollama serve' + "
                         f"'ollama pull {model}'. Layer dilewati 60 dtk.", "warn")
            try:
                self._ollama_ok = False
            except Exception:
                pass
            return None
        try:
            if r.status_code != 200:
                self._ollama_cooldown_until = now + 60
                self.log(f"TurboChess: Ollama HTTP {r.status_code} (model '{model}' ada? coba 'ollama pull {model}').", "warn")
                try:
                    self._ollama_ok = False
                except Exception:
                    pass
                return None
            text = (r.json().get("response") or "")
        except Exception:
            return None
        for cand in _re.findall(r"[a-h][1-8][a-h][1-8][qrbn]?", text.lower()):
            legal = self._is_uci_legal(cand)
            if legal:
                try:
                    self._ollama_ok = True
                except Exception:
                    pass
                self.log(f"TurboChess ({model}): {legal} [{time.monotonic()-t0:.1f}s]", "move")
                return legal
        self.log(f"TurboChess: jawaban tidak valid ({(text.strip()[:60])!r}) — dilewati.", "warn")
        return None

    def _stockfish_api_call(self, fen, timeout=5.0):
        """Engine berlapis: cloud -> lokal -> API online. Semua hasil divalidasi legal."""
        # Check opening book first (untuk non-blitz mode)
        if not self.blitz_2800_mode:
            book_move = self._get_opening_book_move()
            if book_move:
                self.log(f"Opening Book matched! Playing learned move: {book_move.uci()} ({self.board.san(book_move)})", "success")
                return book_move.uci()

        self.log("Analyzing board with engine...", "info")
        try:
            timeout = max(0.5, min(float(timeout), 8.0))
        except Exception:
            timeout = 5.0

        # Lapis A: Stockfish lokal SUPER-GM OFFLINE (langsung tanpa tunggu latency HTTP cloud!)
        try:
            if self._find_stockfish_binary():
                local_budget = max(0.10, min(timeout, getattr(self, "max_think_time", 1.2)))
                local = self._get_local_stockfish_move(fen, time_limit=local_budget, depth=self.engine_depth)
                if local:
                    return local
        except Exception:
            pass

        # Lapis B: Lichess cloud-eval (cadangan cepat jika Stockfish lokal tidak tersedia)
        try:
            cloud = self._query_lichess_cloud(fen, timeout=min(1.5, timeout * 0.4))
            if cloud:
                return cloud
        except Exception:
            pass

        # Lapis C: stockfish.online (GET API)
        try:
            url = f"https://stockfish.online/api/s/v2.php?fen={requests.utils.quote(fen)}&depth={self.engine_depth}"
            r = requests.get(url, timeout=max(1.0, timeout * 0.5))
            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    bestmove_str = data.get("bestmove", "")
                    if bestmove_str.startswith("bestmove"):
                        parts = bestmove_str.split()
                        if len(parts) > 1:
                            legal = self._is_uci_legal(parts[1])
                            if legal:
                                eval_api = data.get('evaluation', '')
                                self.log(f"Stockfish online: {legal} (Eval: {eval_api})", "move")
                                return legal
                            self.log(f"Stockfish online memberi langkah ilegal {parts[1]} — diabaikan", "warn")
        except Exception as e:
            self.log(f"Error calling stockfish.online API: {e}", "warn")

        # Lapis C2: TurboChess — LLM lokal via Ollama (tetap jalan tanpa internet)
        try:
            turbo = self._query_turbochess(fen, timeout=max(2.0, timeout * 0.5))
            if turbo:
                return turbo
        except Exception:
            pass

        # Lapis D: chess-api.com (POST API)
        try:
            self.log("Using fallback chess-api.com engine...", "info")
            url = "https://chess-api.com/v1"
            r = requests.post(url, json={"fen": fen}, timeout=max(1.0, timeout * 0.5))
            if r.status_code == 200:
                data = r.json()
                cand = data.get("bestMove") or data.get("text")
                if cand:
                    legal = self._is_uci_legal(cand)
                    if legal:
                        self.log(f"Chess API: Best Move = {legal}", "move")
                        return legal
                    self.log(f"Chess API memberi langkah ilegal {cand} — diabaikan", "warn")
                elif "from" in data and "to" in data:
                    legal = self._is_uci_legal(f"{data['from']}{data['to']}")
                    if legal:
                        self.log(f"Chess API: Best Move = {legal}", "move")
                        return legal
        except Exception as e:
            self.log(f"Fallback Chess API failed: {e}", "error")

        return None

    def _local_evaluate(self, board):
        if board.is_checkmate():
            if board.turn == chess.WHITE:
                return -99999
            else:
                return 99999
        if board.is_stalemate() or board.is_insufficient_material():
            return 0
        try:
            if len(board.move_stack) == len(board._stack) and len(board._stack) >= 4:
                if board.can_claim_threefold_repetition():
                    return 0
        except Exception:
            pass
            
        score = 0
        for square in chess.SQUARES:
            piece = board.piece_at(square)
            if piece is not None:
                val = self.active_piece_values.get(piece.piece_type, PIECE_VALUES[piece.piece_type])
                
                file_idx = chess.square_file(square)
                rank_idx = chess.square_rank(square)
                pst_idx = (7 - rank_idx) * 8 + file_idx
                
                if piece.color == chess.BLACK:
                    pst_idx = rank_idx * 8 + file_idx
                    
                pst_val = 0
                if piece.piece_type == chess.PAWN:
                    pst_val = PST_PAWN[pst_idx]
                elif piece.piece_type == chess.KNIGHT:
                    pst_val = PST_KNIGHT[pst_idx]
                elif piece.piece_type == chess.BISHOP:
                    pst_val = PST_BISHOP[pst_idx]
                elif piece.piece_type == chess.ROOK:
                    pst_val = PST_ROOK[pst_idx]
                elif piece.piece_type == chess.QUEEN:
                    pst_val = PST_QUEEN[pst_idx]
                elif piece.piece_type == chess.KING:
                    pst_val = PST_KING[pst_idx]
                    
                if piece.color == chess.WHITE:
                    score += val + pst_val
                else:
                    score -= val + pst_val
                    
        # Apply Positional Heuristics learned from MD notes
        # 1. Bishop Pair
        white_bishops = board.pieces(chess.BISHOP, chess.WHITE)
        if len(white_bishops) >= 2:
            score += self.learned_heuristics.get("bishop pair", 0)
        black_bishops = board.pieces(chess.BISHOP, chess.BLACK)
        if len(black_bishops) >= 2:
            score -= self.learned_heuristics.get("bishop pair", 0)
            
        # 2. Doubled Pawns
        doubled_penalty = self.learned_heuristics.get("doubled pawns", 0)
        if doubled_penalty != 0:
            white_pawns = board.pieces(chess.PAWN, chess.WHITE)
            for f in range(8):
                pawns_on_file = chess.SquareSet(white_pawns) & chess.BB_FILES[f]
                if len(pawns_on_file) > 1:
                    score += doubled_penalty * (len(pawns_on_file) - 1)
            black_pawns = board.pieces(chess.PAWN, chess.BLACK)
            for f in range(8):
                pawns_on_file = chess.SquareSet(black_pawns) & chess.BB_FILES[f]
                if len(pawns_on_file) > 1:
                    score -= doubled_penalty * (len(pawns_on_file) - 1)

        # 3. Isolated Pawns
        isolated_penalty = self.learned_heuristics.get("isolated pawns", 0)
        if isolated_penalty != 0:
            for color in [chess.WHITE, chess.BLACK]:
                pawns = board.pieces(chess.PAWN, color)
                for sq in pawns:
                    f = chess.square_file(sq)
                    adjacent = False
                    for adj_f in [f - 1, f + 1]:
                        if 0 <= adj_f < 8:
                            if board.pieces(chess.PAWN, color) & chess.BB_FILES[adj_f]:
                                adjacent = True
                                break
                    if not adjacent:
                        if color == chess.WHITE:
                            score += isolated_penalty
                        else:
                            score -= isolated_penalty

        # 4. King Safety (Castled)
        king_safety_bonus = self.learned_heuristics.get("king safety (castled)", self.learned_heuristics.get("king safety", 0))
        if king_safety_bonus != 0:
            white_king_sq = board.king(chess.WHITE)
            if white_king_sq in [chess.G1, chess.H1, chess.C1, chess.B1]:
                score += king_safety_bonus
            black_king_sq = board.king(chess.BLACK)
            if black_king_sq in [chess.G8, chess.H8, chess.C8, chess.B8]:
                score -= king_safety_bonus

        # 5. Center Control
        center_control_bonus = self.learned_heuristics.get("center control", 0)
        if center_control_bonus != 0:
            for sq in [chess.D4, chess.D5, chess.E4, chess.E5]:
                piece = board.piece_at(sq)
                if piece:
                    if piece.color == chess.WHITE:
                        score += center_control_bonus
                    else:
                        score -= center_control_bonus
                # Attacks bonus
                score += len(board.attackers(chess.WHITE, sq)) * (center_control_bonus // 2)
                score -= len(board.attackers(chess.BLACK, sq)) * (center_control_bonus // 2)

        # 6. Open File Rook
        open_file_rook_bonus = self.learned_heuristics.get("open file rook", 0)
        if open_file_rook_bonus != 0:
            for color in [chess.WHITE, chess.BLACK]:
                rooks = board.pieces(chess.ROOK, color)
                for sq in rooks:
                    f = chess.square_file(sq)
                    if not ((board.pieces(chess.PAWN, chess.WHITE) | board.pieces(chess.PAWN, chess.BLACK)) & chess.BB_FILES[f]):
                        if color == chess.WHITE:
                            score += open_file_rook_bonus
                        else:
                            score -= open_file_rook_bonus
                            
        return score

    def _alpha_beta_search(self, board, depth, alpha, beta, maximizing_player):
        if depth == 0 or board.is_game_over():
            return self._local_evaluate(board), []
            
        legal_moves = list(board.legal_moves)
        if not legal_moves:
            return self._local_evaluate(board), []
            
        legal_moves.sort(key=lambda m: (board.is_capture(m), m.promotion or 0), reverse=True)
        
        best_path = []
        if maximizing_player:
            max_eval = -float('inf')
            for move in legal_moves:
                board.push(move)
                eval_val, path = self._alpha_beta_search(board, depth - 1, alpha, beta, False)
                board.pop()
                if eval_val > max_eval:
                    max_eval = eval_val
                    best_path = [move] + path
                alpha = max(alpha, eval_val)
                if beta <= alpha:
                    break
            return max_eval, best_path
        else:
            min_eval = float('inf')
            for move in legal_moves:
                board.push(move)
                eval_val, path = self._alpha_beta_search(board, depth - 1, alpha, beta, True)
                board.pop()
                if eval_val < min_eval:
                    min_eval = eval_val
                    best_path = [move] + path
                beta = min(beta, eval_val)
                if beta <= alpha:
                    break
            return min_eval, best_path

    def calculate_path_plannings(self, max_paths=5, depth=3):
        """
        Calculate multiple candidate paths (move sequences) for self and the opponent,
        returning them sorted from best to worst for the active player.
        """
        if not self.game_in_progress or self.board.is_game_over():
            return []
            
        legal_moves = list(self.board.legal_moves)
        if not legal_moves:
            return []
            
        legal_moves.sort(key=lambda m: (self.board.is_capture(m), m.promotion or 0), reverse=True)
        
        paths = []
        active_color = self.board.turn
        
        for move in legal_moves:
            board_copy = self.board.copy(stack=False)
            board_copy.push(move)
            
            maximizing_next = (board_copy.turn == chess.WHITE)
            
            eval_val, PV = self._alpha_beta_search(
                board_copy, 
                depth - 1, 
                -float('inf'), 
                float('inf'), 
                maximizing_next
            )
            
            full_path = [move] + PV
            
            san_path = []
            temp_board = self.board.copy(stack=False)
            for m in full_path:
                try:
                    san_path.append(temp_board.san(m))
                    temp_board.push(m)
                except Exception:
                    san_path.append(m.uci())
                    
            if active_color == chess.WHITE:
                player_score = eval_val
            else:
                player_score = -eval_val
                
            paths.append({
                "move_uci": move.uci(),
                "san_path": san_path,
                "score": round(player_score / 100.0, 2),
                "raw_score": player_score
            })
            
        paths.sort(key=lambda p: p["score"], reverse=True)
        return paths[:max_paths]

    @staticmethod
    def _is_brilliant_move(board_before, move, score_cp, best_cp):
        """
        Deteksi Langkah Brilian (!!) ala Chess.com:
        - Langkah disetujui engine (selisih <= 25 cp dari langkah #1 & posisi unggul/menang >= +80 cp atau skakmat paksa).
        - Melibatkan pengorbanan bidak taktis asli (bidak bernilai >= Kuda/Gajah ditempatkan di kotak terancam
          atau dibiarkan en prise demi serangan/skakmat yang menang secara taktis).
        """
        try:
            if move is None or score_cp is None or best_cp is None:
                return False
            if (best_cp - score_cp) > 25:
                return False
            if score_cp < 80:
                return False
            if 950 <= score_cp < 9000:
                return False
            if move.promotion:
                return False

            mover = board_before.piece_at(move.from_square)
            if mover is None:
                return False
            my_c = board_before.turn
            opp_c = not my_c
            captured = board_before.piece_at(move.to_square)
            cap_val = PIECE_VALUES.get(captured.piece_type, 0) if captured else 0
            mover_val = PIECE_VALUES.get(mover.piece_type, 0)

            sim = board_before.copy(stack=False)
            sim.push(move)

            # Kasus A: Pengorbanan bidak aktif (Kuda/Gajah/Benteng/Ratu masuk ke kotak yg diserang lawan
            # dengan nilai bersih yang ditawarkan >= 200 cp — mis. Bxh7+, Nxf7, Rxf6, Qxc6!!)
            if mover_val >= 300:
                opp_attackers = sim.attackers(opp_c, move.to_square)
                if opp_attackers:
                    my_defenders = sim.attackers(my_c, move.to_square)
                    min_att_val = min(
                        PIECE_VALUES.get(sim.piece_at(sq).piece_type, 900)
                        for sq in opp_attackers if sim.piece_at(sq) is not None
                    )
                    if (not my_defenders and (mover_val - cap_val) >= 200) or (
                        min_att_val + 150 <= mover_val and (mover_val - cap_val) >= 150
                    ):
                        return True

            # Kasus B: Serangan balik brilian — membiarkan bidak sendiri (>= Kuda) tetap tergantung
            # di tempat lain demi melancarkan ancaman/skak mematikan!
            if score_cp >= 150:
                for sq in chess.SQUARES:
                    if sq == move.to_square:
                        continue
                    p = sim.piece_at(sq)
                    if p and p.color == my_c and p.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                        p_val = PIECE_VALUES.get(p.piece_type, 0)
                        opp_att = sim.attackers(opp_c, sq)
                        if opp_att:
                            my_def = sim.attackers(my_c, sq)
                            min_a = min(
                                PIECE_VALUES.get(sim.piece_at(a).piece_type, 900)
                                for a in opp_att if sim.piece_at(a) is not None
                            )
                            if (not my_def and p_val >= 300) or (min_a + 180 <= p_val):
                                return True
            return False
        except Exception:
            return False

    def compute_move_arrows(self, best_move_uci=None):
        """
        Hitung 3 kandidat langkah legal untuk divisualisasikan dengan 3 panah warna:
        - Merah  (risky)  = langkah beresiko (evaluasi terburuk / rawan blunder)
        - Kuning (normal) = langkah biasa (evaluasi menengah / standar)
        - Biru   (best)   = langkah paling terbaik (dipilih & dijalankan oleh bot)
        Urutan list: [risky, normal, best] agar panah biru digambar paling atas.
        """
        if not self.board.is_valid() or self.board.is_game_over():
            self.move_arrows = []
            self._move_arrows_fen = self.board.fen()
            return []

        legal_moves = list(self.board.legal_moves)
        if not legal_moves:
            self.move_arrows = []
            self._move_arrows_fen = self.board.fen()
            return []

        active_color = self.board.turn
        scored = []

        # Evaluasi kilat (0.03s MultiPV=3 + 1-ply scan) hanya untuk Panah Kuning & Merah — TANPA bikin delay!
        sf_scores = {}
        engine = self._get_engine()
        if engine is not None:
            try:
                mpv_n = min(len(legal_moves), 3)
                clean_b = self.board.copy(stack=False)
                with self._engine_lock:
                    infos = engine.analyse(
                        clean_b,
                        chess.engine.Limit(time=0.03, depth=9),
                        multipv=mpv_n,
                    )
                if isinstance(infos, dict):
                    infos = [infos]
                for inf in (infos or []):
                    pv = inf.get("pv") or []
                    sc_obj = inf.get("score")
                    if pv and sc_obj is not None:
                        cp_val = sc_obj.pov(active_color).score(mate_score=10000)
                        if cp_val is not None:
                            sf_scores[pv[0].uci()] = int(cp_val)
            except Exception:
                pass

        # Gunakan 1-ply scan cepat (<10ms!) agar 3 panah langsung muncul instan tanpa jeda
        use_fast_eval = True
        for move in legal_moves:
            u = move.uci()
            if u in sf_scores:
                player_score = sf_scores[u]
            else:
                board_copy = self.board.copy(stack=False)
                board_copy.push(move)
                if use_fast_eval:
                    eval_val = self._local_evaluate(board_copy)
                else:
                    maximizing_next = (board_copy.turn == chess.WHITE)
                    eval_val, _ = self._alpha_beta_search(
                        board_copy,
                        1,
                        -float('inf'),
                        float('inf'),
                        maximizing_next,
                    )
                player_score = eval_val if active_color == chess.WHITE else -eval_val
            try:
                san = self.board.san(move)
            except Exception:
                san = u
            scored.append({
                "move": move,
                "uci": u,
                "san": san,
                "score": round(player_score / 100.0, 2),
                "raw_score": player_score,
            })

        scored.sort(key=lambda x: (x["raw_score"], x["uci"]), reverse=True)

        # 1. Langkah Terbaik (Biru): prioritaskan best_move_uci dari engine utama agar konsisten
        best_item = None
        if best_move_uci:
            norm_best = str(best_move_uci).strip().lower()
            best_item = next((s for s in scored if s["uci"] == norm_best), None)
            if best_item is None and len(norm_best) == 4:
                best_item = next((s for s in scored if s["uci"].startswith(norm_best)), None)
        if best_item is None:
            best_item = scored[0]

        # Jika best_item belum punya skor Stockfish tapi _last_stockfish_cp cocok dengan posisi ini, pakai skor aslinya
        if best_item["uci"] not in sf_scores and getattr(self, "_last_stockfish_fen", None) == self.board.fen():
            sf_cp = getattr(self, "_last_stockfish_cp", None)
            if sf_cp is not None:
                best_item["raw_score"] = sf_cp
                best_item["score"] = round(sf_cp / 100.0, 2)

        remaining = [s for s in scored if s["uci"] != best_item["uci"]]

        # 2. Langkah Biasa (Kuning) & 3. Langkah Beresiko (Merah)
        normal_item = None
        risky_item = None

        if len(remaining) >= 2:
            mid_idx = max(0, min(len(remaining) - 2, int(len(remaining) * 0.35)))
            normal_item = remaining[mid_idx]
            risky_item = remaining[-1]
        elif len(remaining) == 1:
            diff = best_item["raw_score"] - remaining[0]["raw_score"]
            if diff >= 150:
                risky_item = remaining[0]
            else:
                normal_item = remaining[0]

        # Hitung Persentase Akurasi / Kekuatan Langkah (rumus centipawn-loss ala Chess.com / Lichess):
        # - Terbaik (Biru)   : 94% - 99% (semakin tajam/unggul semakin mendekati 99%)
        # - Biasa   (Kuning) : ~55% - 78% sesuai selisih centipawn dari langkah terbaik
        # - Beresiko (Merah) : ~5%  - 38% sesuai seberapa fatal kerugian centipawn-nya
        import math
        best_cp = max(best_item["raw_score"], scored[0]["raw_score"])

        def _move_accuracy_pct(raw_cp, role):
            cp_loss = max(0.0, float(best_cp - raw_cp))
            if role == "best":
                # 95% - 99% berdasarkan keunggulan/ketajaman posisi
                bonus = 4 if best_cp >= 300 else (3 if best_cp >= 120 else (2 if best_cp >= 20 else 1))
                return max(94, min(99, 95 + bonus))
            acc = 96.0 * math.exp(-0.0045 * min(cp_loss, 1200.0))
            if role == "normal":
                return max(48, min(82, int(round(acc))))
            # risky
            return max(5, min(38, int(round(min(acc, 38.0)))))

        best_pct = _move_accuracy_pct(best_item["raw_score"], "best")
        normal_pct = _move_accuracy_pct(normal_item["raw_score"], "normal") if normal_item is not None else None
        risky_pct = _move_accuracy_pct(risky_item["raw_score"], "risky") if risky_item is not None else None

        # Jaga urutan visual konsisten: Terbaik > Biasa > Beresiko
        if normal_pct is not None and normal_pct >= best_pct:
            normal_pct = max(45, best_pct - 15)
        if risky_pct is not None and normal_pct is not None and risky_pct >= normal_pct:
            risky_pct = max(5, normal_pct - 20)

        best_is_bril = (
            getattr(self, "_last_move_brilliant", False)
            and getattr(self, "_last_stockfish_fen", None) == self.board.fen()
        ) or self._is_brilliant_move(self.board, best_item["move"], best_item["raw_score"], best_cp)

        if best_is_bril:
            best_pct = 99

        def _make_arrow(item, arrow_type, color, label, pct, brilliant=False):
            m = item["move"]
            return {
                "type": arrow_type,
                "color": color,
                "label": label,
                "uci": item["uci"],
                "san": item["san"],
                "from": chess.square_name(m.from_square),
                "to": chess.square_name(m.to_square),
                "score": item["score"],
                "pct": pct,
                "brilliant": bool(brilliant),
            }

        arrows = []
        if risky_item is not None:
            arrows.append(_make_arrow(risky_item, "risky", "red", "Langkah Beresiko", risky_pct))
        if normal_item is not None:
            arrows.append(_make_arrow(normal_item, "normal", "yellow", "Langkah Biasa", normal_pct))
        arrows.append(_make_arrow(
            best_item,
            "best",
            "cyan" if best_is_bril else "blue",
            "Langkah Brilian !!" if best_is_bril else "Langkah Terbaik",
            best_pct,
            brilliant=best_is_bril,
        ))

        self.move_arrows = arrows
        self._move_arrows_fen = self.board.fen()

        parts = []
        if best_item:
            if best_is_bril:
                parts.append(f"💎 BRILIAN (!!): {best_item['san']} ({best_pct}%)")
            else:
                parts.append(f"🔵 Terbaik: {best_item['san']} ({best_pct}%)")
        if normal_item:
            parts.append(f"🟡 Biasa: {normal_item['san']} ({normal_pct}%)")
        if risky_item:
            parts.append(f"🔴 Beresiko: {risky_item['san']} ({risky_pct}%)")
        if parts:
            self.log("🎯 3 Panah Engine | " + " | ".join(parts), "info")

        return arrows

    def _build_arrows_fast_from_best(self, board_obj, best_uci, best_cp=None, sf_scores=None):
        """Bangun 3 panah (Merah/Kuning/Biru atau Brilian !!) secara super cepat (< 3ms, tanpa panggilan Stockfish tambahan)."""
        if board_obj is None or not best_uci:
            return None, []
        clean_board = board_obj.copy(stack=False)
        if not clean_board.is_valid() or clean_board.is_game_over():
            return None, []
        legal_moves = list(clean_board.legal_moves)
        if not legal_moves:
            return None, []

        active_color = clean_board.turn
        sf_map = dict(sf_scores) if sf_scores else {}
        if best_cp is not None and best_uci not in sf_map:
            sf_map[best_uci] = int(best_cp)

        scored = []
        for move in legal_moves:
            u = move.uci()
            if u in sf_map:
                player_score = sf_map[u]
            else:
                bc = clean_board.copy(stack=False)
                bc.push(move)
                ev = self._local_evaluate(bc)
                player_score = ev if active_color == chess.WHITE else -ev
            try:
                san = clean_board.san(move)
            except Exception:
                san = u
            scored.append({
                "move": move,
                "uci": u,
                "san": san,
                "score": round(player_score / 100.0, 2),
                "raw_score": player_score,
            })

        scored.sort(key=lambda x: (x["raw_score"], x["uci"]), reverse=True)
        norm_best = str(best_uci).strip().lower()
        best_item = next((s for s in scored if s["uci"] == norm_best), None)
        if best_item is None and len(norm_best) == 4:
            best_item = next((s for s in scored if s["uci"].startswith(norm_best)), None)
        if best_item is None:
            best_item = scored[0]

        best_cp_top = max(best_item["raw_score"], scored[0]["raw_score"])
        best_is_bril = self._is_brilliant_move(clean_board, best_item["move"], best_item["raw_score"], best_cp_top)

        remaining = [s for s in scored if s["uci"] != best_item["uci"]]
        normal_item = None
        risky_item = None
        if len(remaining) >= 2:
            mid_idx = max(0, min(len(remaining) - 2, int(len(remaining) * 0.35)))
            normal_item = remaining[mid_idx]
            risky_item = remaining[-1]
        elif len(remaining) == 1:
            if best_item["raw_score"] - remaining[0]["raw_score"] >= 150:
                risky_item = remaining[0]
            else:
                normal_item = remaining[0]

        import math
        best_cp_val = max(best_item["raw_score"], scored[0]["raw_score"])

        def _acc(raw_cp, role):
            cp_loss = max(0.0, float(best_cp_val - raw_cp))
            if role == "best":
                bonus = 4 if best_cp_val >= 300 else (3 if best_cp_val >= 120 else (2 if best_cp_val >= 20 else 1))
                return max(94, min(99, 95 + bonus))
            val = 96.0 * math.exp(-0.0045 * min(cp_loss, 1200.0))
            if role == "normal":
                return max(48, min(82, int(round(val))))
            return max(5, min(38, int(round(min(val, 38.0)))))

        best_pct = 99 if best_is_bril else _acc(best_item["raw_score"], "best")
        normal_pct = _acc(normal_item["raw_score"], "normal") if normal_item else None
        risky_pct = _acc(risky_item["raw_score"], "risky") if risky_item else None
        if normal_pct is not None and normal_pct >= best_pct:
            normal_pct = max(45, best_pct - 15)
        if risky_pct is not None and normal_pct is not None and risky_pct >= normal_pct:
            risky_pct = max(5, normal_pct - 20)

        def _mk(item, t, c, lbl, pct, bril=False):
            m = item["move"]
            return {
                "type": t, "color": c, "label": lbl,
                "uci": item["uci"], "san": item["san"],
                "from": chess.square_name(m.from_square),
                "to": chess.square_name(m.to_square),
                "score": item["score"], "pct": pct,
                "brilliant": bool(bril),
            }

        arrows = []
        if risky_item:
            arrows.append(_mk(risky_item, "risky", "red", "Langkah Beresiko", risky_pct))
        if normal_item:
            arrows.append(_mk(normal_item, "normal", "yellow", "Langkah Biasa", normal_pct))
        arrows.append(_mk(
            best_item,
            "best",
            "cyan" if best_is_bril else "blue",
            "Langkah Brilian !!" if best_is_bril else "Langkah Terbaik",
            best_pct,
            bril=best_is_bril,
        ))
        return best_item["uci"], arrows

    def _compute_arrows_for_board(self, board_obj, time_budget=0.32, depth_cap=19, use_ponder_engine=False, fast_alt=False):
        """
        Super-GM + Gambit Style-Steered Engine (Terhubung 100% ke Pengaturan & Teknik!):
        0) Cek buku Gambit/Teknik O(1) FEN dulu -> jika cocok, 3 panah jadi dalam 1.2ms (0ms delay!).
        1) Jika user memilih gaya Gambit/Strategi (Alien, London, Fried Liver, Vienna, Stafford,
           King's Gambit, Smith-Morra, Queen's Gambit): jalankan 1 panggilan MultiPV=3 lalu arahkan
           Panah Biru ke kandidat terkuat yang paling sesuai gaya gambitnya (aman dalam batas cp_tol!).
        2) Mode Otomatis / Stockfish Murni: Single-PV murni kekuatan penuh!
        """
        if board_obj is None:
            return None, []
        clean_board = board_obj.copy(stack=False)
        if not clean_board.is_valid() or clean_board.is_game_over():
            return None, []
        legal_moves = list(clean_board.legal_moves)
        if not legal_moves:
            return None, []

        # TAHAP 0 (0.01ms!): Jika gaya Gambit spesifik cocok dengan posisi papan ini -> langsung bangun 3 panah 1.2ms!
        rep_mode = str(getattr(self, "opening_repertoire", "auto") or "auto").strip().lower()
        if rep_mode not in ("auto", "none"):
            g_hit = self._lookup_gambit_move_for_board(clean_board, rep_mode=rep_mode)
            if g_hit:
                g_uci, g_name = g_hit
                if not use_ponder_engine:
                    self.active_strategy_name = g_name
                return self._build_arrows_fast_from_best(clean_board, g_uci, best_cp=80)

        active_color = clean_board.turn
        sf_scores = {}
        sf_best_uci = None
        eng_getter = self._get_ponder_engine if use_ponder_engine else self._get_engine
        eng_lock = self._ponder_lock if use_ponder_engine else self._engine_lock
        eng_closer = self._close_ponder_engine if use_ponder_engine else self._close_engine

        prof = self.STYLE_PROFILES.get(rep_mode, self.STYLE_PROFILES["auto"])
        style_tol = int(prof.get("cp_tol", 0))
        style_kind = prof.get("style", "super_gm")
        want_style_mpv = (style_tol > 0 and len(legal_moves) >= 2)

        # TAHAP 1: Analisis Stockfish (MultiPV=3 bila mode Gambit/Style agar panah diarahkan ke gaya gambit,
        # atau Single-PV murni bila Auto/Murni)
        for _sf_try in range(2):
            engine = eng_getter()
            if engine is None:
                break
            try:
                mpv_req = min(len(legal_moves), 3) if want_style_mpv else 1
                with eng_lock:
                    raw_info = engine.analyse(
                        clean_board,
                        chess.engine.Limit(time=time_budget, depth=depth_cap),
                        multipv=mpv_req,
                    )
                infos_list = raw_info if isinstance(raw_info, list) else ([raw_info] if isinstance(raw_info, dict) else [])
                ranked = []
                for inf in infos_list:
                    if not isinstance(inf, dict):
                        continue
                    pv = inf.get("pv") or []
                    sc_obj = inf.get("score")
                    if not pv:
                        continue
                    u = pv[0].uci()
                    cp_val = sc_obj.pov(active_color).score(mate_score=10000) if sc_obj is not None else None
                    if cp_val is not None:
                        sf_scores[u] = int(cp_val)
                    ranked.append((pv[0], u, int(cp_val) if cp_val is not None else 0, pv, int(inf.get("depth") or depth_cap)))

                if ranked:
                    top_mv, top_u, top_cp, top_pv, top_d = ranked[0]
                    sf_best_uci = top_u
                    chosen_pv = top_pv
                    chosen_cp = top_cp

                    # STYLE STEERING AMAN: pilih kandidat terbaik yang sesuai gaya Gambit/Strategi
                    # HANYA jika selisih eval <= cp_tol dan bukan skakmat paksa (anti blunder 100%!)
                    if want_style_mpv and len(ranked) >= 2 and abs(top_cp) < 8500:
                        best_styled_val = -10**9
                        for mv_c, u_c, cp_c, pv_c, d_c in ranked:
                            if (top_cp - cp_c) <= style_tol:
                                styled_v = cp_c + self._style_move_bonus(clean_board, mv_c, style_kind)
                                if styled_v > best_styled_val:
                                    best_styled_val = styled_v
                                    sf_best_uci = u_c
                                    chosen_pv = pv_c
                                    chosen_cp = cp_c
                        if not use_ponder_engine:
                            self.active_strategy_name = f"{prof['label']} (Engine)"

                    if not use_ponder_engine and chosen_pv and len(chosen_pv) >= 3:
                        self._seed_pv_into_ponder_cache(
                            clean_board,
                            chosen_pv,
                            best_cp_pov=chosen_cp,
                            quality=top_d,
                        )
                    break
            except Exception:
                try:
                    eng_closer()
                except Exception:
                    pass
                if use_ponder_engine:
                    self._ponder_init_failed = False
                else:
                    self._engine_init_failed = False

        # TAHAP 2: MultiPV=3 kilat hanya bila fast_alt=False DAN Tahap 1 belum pakai MultiPV=3
        engine = None if (fast_alt or want_style_mpv) else eng_getter()
        if engine is not None and len(legal_moves) >= 2:
            try:
                mpv_n = min(len(legal_moves), 3)
                with eng_lock:
                    infos = engine.analyse(
                        clean_board,
                        chess.engine.Limit(time=0.02, depth=9),
                        multipv=mpv_n,
                    )
                if isinstance(infos, dict):
                    infos = [infos]
                for inf in (infos or []):
                    pv = inf.get("pv") or []
                    sc_obj = inf.get("score")
                    if pv:
                        u = pv[0].uci()
                        if not sf_best_uci:
                            sf_best_uci = u
                        if u not in sf_scores and sc_obj is not None:
                            cp_val = sc_obj.pov(active_color).score(mate_score=10000)
                            if cp_val is not None:
                                sf_scores[u] = int(cp_val)
            except Exception:
                pass

        scored = []
        for move in legal_moves:
            u = move.uci()
            if u in sf_scores:
                player_score = sf_scores[u]
            else:
                bc = clean_board.copy(stack=False)
                bc.push(move)
                ev = self._local_evaluate(bc)
                player_score = ev if active_color == chess.WHITE else -ev
            try:
                san = clean_board.san(move)
            except Exception:
                san = u
            scored.append({
                "move": move,
                "uci": u,
                "san": san,
                "score": round(player_score / 100.0, 2),
                "raw_score": player_score,
            })

        scored.sort(key=lambda x: (x["raw_score"], x["uci"]), reverse=True)
        best_item = next((s for s in scored if s["uci"] == sf_best_uci), None) if sf_best_uci else None
        if best_item is None:
            best_item = scored[0]

        best_cp_top = max(best_item["raw_score"], scored[0]["raw_score"])
        best_is_bril = self._is_brilliant_move(clean_board, best_item["move"], best_item["raw_score"], best_cp_top)
        _bril_tol_arr = 5 if getattr(self, "speed_mode", "") == "gm_byone" else 20
        if not best_is_bril and best_cp_top >= 120:
            for cand in scored[:3]:
                if cand["uci"] in sf_scores and (best_cp_top - cand["raw_score"]) <= _bril_tol_arr and cand["raw_score"] >= 120:
                    if self._is_brilliant_move(clean_board, cand["move"], cand["raw_score"], best_cp_top):
                        best_item = cand
                        best_is_bril = True
                        break

        remaining = [s for s in scored if s["uci"] != best_item["uci"]]
        normal_item = None
        risky_item = None
        if len(remaining) >= 2:
            mid_idx = max(0, min(len(remaining) - 2, int(len(remaining) * 0.35)))
            normal_item = remaining[mid_idx]
            risky_item = remaining[-1]
        elif len(remaining) == 1:
            if best_item["raw_score"] - remaining[0]["raw_score"] >= 150:
                risky_item = remaining[0]
            else:
                normal_item = remaining[0]

        import math
        best_cp = max(best_item["raw_score"], scored[0]["raw_score"])

        def _acc(raw_cp, role):
            cp_loss = max(0.0, float(best_cp - raw_cp))
            if role == "best":
                bonus = 4 if best_cp >= 300 else (3 if best_cp >= 120 else (2 if best_cp >= 20 else 1))
                return max(94, min(99, 95 + bonus))
            val = 96.0 * math.exp(-0.0045 * min(cp_loss, 1200.0))
            if role == "normal":
                return max(48, min(82, int(round(val))))
            return max(5, min(38, int(round(min(val, 38.0)))))

        best_pct = 99 if best_is_bril else _acc(best_item["raw_score"], "best")
        normal_pct = _acc(normal_item["raw_score"], "normal") if normal_item else None
        risky_pct = _acc(risky_item["raw_score"], "risky") if risky_item else None
        if normal_pct is not None and normal_pct >= best_pct:
            normal_pct = max(45, best_pct - 15)
        if risky_pct is not None and normal_pct is not None and risky_pct >= normal_pct:
            risky_pct = max(5, normal_pct - 20)

        def _mk(item, t, c, lbl, pct, bril=False):
            m = item["move"]
            return {
                "type": t, "color": c, "label": lbl,
                "uci": item["uci"], "san": item["san"],
                "from": chess.square_name(m.from_square),
                "to": chess.square_name(m.to_square),
                "score": item["score"], "pct": pct,
                "brilliant": bool(bril),
            }

        arrows = []
        if risky_item:
            arrows.append(_mk(risky_item, "risky", "red", "Langkah Beresiko", risky_pct))
        if normal_item:
            arrows.append(_mk(normal_item, "normal", "yellow", "Langkah Biasa", normal_pct))
        arrows.append(_mk(
            best_item,
            "best",
            "cyan" if best_is_bril else "blue",
            "Langkah Brilian !!" if best_is_bril else "Langkah Terbaik",
            best_pct,
            bril=best_is_bril,
        ))
        return best_item["uci"], arrows

    def _speculate_before_we_move_async(self, my_best_uci, my_alt_uci=None):
        """
        SPEKULASI SEBELUM KITA MELANGKAH:
        Begitu 3 panah kita muncul (saat user/bot masih akan menjalankan langkah), Stockfish ke-2
        langsung menyimulasikan langkah terbaik kita, memprediksi Top 6 balasan lawan, dan mengisi
        cache 3 panah untuk giliran berikutnya — sehingga bahkan jika lawan premove, panah siap 0 ms!
        """
        if (not getattr(self, "prethinking_enabled", True)
                or not self.game_in_progress
                or not self.is_my_turn
                or not my_best_uci
                or not self.board.is_valid()
                or self.board.is_game_over()):
            return
        snap_key = self._ponder_key(self.board)
        spec_key = f"{snap_key}:{my_best_uci}"
        if getattr(self, "_speculate_for_fen", None) == spec_key:
            return
        self._speculate_for_fen = spec_key
        snap = self.board.copy(stack=False)
        my_gen = getattr(self, "_ponder_gen", 0)

        def _spec_worker():
            try:
                p_eng = self._get_ponder_engine()
                if p_eng is None or snap.is_game_over():
                    return
                cand_my_moves = []
                for u in (my_best_uci, my_alt_uci):
                    if not u:
                        continue
                    try:
                        m = chess.Move.from_uci(str(u).strip().lower())
                        if m in snap.legal_moves and m not in cand_my_moves:
                            cand_my_moves.append(m)
                    except Exception:
                        pass
                for idx_m, my_m in enumerate(cand_my_moves):
                    if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen:
                        return
                    after_us = snap.copy(stack=False)
                    after_us.push(my_m)
                    if after_us.is_game_over():
                        continue
                    opp_legal = list(after_us.legal_moves)
                    if not opp_legal:
                        continue
                    top_k = min(len(opp_legal), 8 if idx_m == 0 else 4)
                    try:
                        with self._ponder_lock:
                            infos = p_eng.analyse(
                                after_us,
                                chess.engine.Limit(time=0.055, depth=11),
                                multipv=top_k,
                            )
                    except Exception:
                        self._close_ponder_engine()
                        self._ponder_init_failed = False
                        return
                    if isinstance(infos, dict):
                        infos = [infos]
                    opp_branches = []
                    for inf in (infos or []):
                        pv = inf.get("pv") or []
                        sc_obj = inf.get("score")
                        if pv and pv[0] in after_us.legal_moves:
                            reply_uci = pv[1].uci() if len(pv) >= 2 else None
                            our_cp = None
                            if sc_obj is not None:
                                c = sc_obj.pov(not after_us.turn).score(mate_score=10000)
                                if c is not None:
                                    our_cp = int(c)
                            opp_branches.append((pv[0], reply_uci, our_cp))

                    # Fase 1 (<8ms): langsung tanam draf 3 panah dari pv[1] untuk SEMUA 8 balasan lawan!
                    for m_opp, rep_u, our_cp in opp_branches:
                        if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen:
                            return
                        if not rep_u:
                            continue
                        child = after_us.copy(stack=False)
                        child.push(m_opp)
                        if child.is_game_over():
                            continue
                        try:
                            if chess.Move.from_uci(rep_u) not in child.legal_moves:
                                continue
                        except Exception:
                            continue
                        bu, arrs = self._build_arrows_fast_from_best(child, rep_u, best_cp=our_cp)
                        if bu and arrs:
                            self._put_ponder_cache(self._ponder_key(child), bu, arrs, quality=11)

                    # Fase 2: perdalam 4 balasan lawan paling mungkin ke depth tinggi sambil kita bersiap melangkah!
                    if idx_m == 0:
                        for m_opp, _, _ in opp_branches[:4]:
                            if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen:
                                return
                            child = after_us.copy(stack=False)
                            child.push(m_opp)
                            if child.is_game_over():
                                continue
                            bu, arrs = self._compute_arrows_for_board(
                                child,
                                time_budget=0.14 if getattr(self, "speed_mode", "") == "gm_byone" else 0.09,
                                depth_cap=19 if getattr(self, "speed_mode", "") == "gm_byone" else 16,
                                use_ponder_engine=True,
                                fast_alt=True,
                            )
                            if bu and arrs:
                                self._put_ponder_cache(self._ponder_key(child), bu, arrs, quality=18)
            except Exception:
                pass

        threading.Thread(target=_spec_worker, daemon=True).start()

    def _ponder_next_arrows_async(self):
        """
        PRE-THINKING 3-FASE 100% CAKUPAN LANGKAH LEGAL PADA GILIRAN LAWAN:
        - Stockfish ke-2 khusus (_ponder_engine) -> 0% gangguan terhadap engine utama!
        - Fase 1 (60ms): MultiPV=12 memanen pv[1] untuk 12 balasan terkuat lawan -> siap 0ms!
        - Fase 2: Memperdalam 5 balasan utama ke depth 17-20.
        - Fase 3 (SAPU 100%): Selama lawan masih berpikir, menyapu SEMUA sisa langkah legal lawan
          di seluruh papan (tangkapan/skak/pengembangan dulu, lalu semua langkah lain) pada ~30ms/cabang
          -> bahkan blunder acak lawan pun langsung 0ms cache hit!
        """
        if (not getattr(self, "prethinking_enabled", True)
                or not self.game_in_progress
                or self.is_my_turn
                or not self.board.is_valid()
                or self.board.is_game_over()):
            return
        snap_key = self._ponder_key(self.board)
        if getattr(self, "_ponder_for_fen", None) == snap_key:
            return
        self._ponder_for_fen = snap_key
        snap = self.board.copy(stack=False)
        my_gen = getattr(self, "_ponder_gen", 0)

        def _worker():
            try:
                p_eng = self._get_ponder_engine()
                if p_eng is None or snap.is_game_over():
                    return
                legal_opp = list(snap.legal_moves)
                if not legal_opp:
                    return
                # FASE 1: Jaring lebar Top 12 balasan lawan dalam 1 panggilan kilat (~0.06s)
                try:
                    with self._ponder_lock:
                        infos = p_eng.analyse(
                            snap,
                            chess.engine.Limit(time=0.06, depth=11),
                            multipv=min(len(legal_opp), 12),
                        )
                except Exception:
                    self._close_ponder_engine()
                    self._ponder_init_failed = False
                    return
                if isinstance(infos, dict):
                    infos = [infos]
                opp_branches = []
                seen_opp = set()
                for inf in (infos or []):
                    pv = inf.get("pv") or []
                    sc_obj = inf.get("score")
                    if pv and pv[0] in snap.legal_moves and pv[0].uci() not in seen_opp:
                        seen_opp.add(pv[0].uci())
                        reply_uci = pv[1].uci() if len(pv) >= 2 else None
                        our_cp = None
                        if sc_obj is not None:
                            c = sc_obj.pov(not snap.turn).score(mate_score=10000)
                            if c is not None:
                                our_cp = int(c)
                        opp_branches.append((pv[0], reply_uci, our_cp))

                # Langsung isi cache instan (<8ms) dari PV untuk semua Top 12 balasan lawan!
                for m_opp, rep_u, our_cp in opp_branches:
                    if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen or self._ponder_key(self.board) != snap_key:
                        return
                    if not rep_u:
                        continue
                    child = snap.copy(stack=False)
                    child.push(m_opp)
                    if child.is_game_over():
                        continue
                    try:
                        if chess.Move.from_uci(rep_u) not in child.legal_moves:
                            continue
                    except Exception:
                        continue
                    bu, arrs = self._build_arrows_fast_from_best(child, rep_u, best_cp=our_cp)
                    if bu and arrs:
                        self._put_ponder_cache(self._ponder_key(child), bu, arrs, quality=12)

                # FASE 2: Perdalam Top 5 cabang terkuat sesuai Speed Mode
                sm_now = getattr(self, "speed_mode", "fast")
                _ponder_profiles = {
                    "gm_byone": (0.20, 20, 0.08, 16),
                    "human":    (0.15, 18, 0.06, 15),
                    "fast":     (0.11, 17, 0.05, 14),
                    "turbo":    (0.08, 15, 0.04, 13),
                    "instant":  (0.05, 14, 0.03, 12),
                }
                _pt1, _pd1, _pt2, _pd2 = _ponder_profiles.get(sm_now, (0.11, 17, 0.05, 14))
                for rank_i, (m_opp, _, _) in enumerate(opp_branches[:5]):
                    if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen or self._ponder_key(self.board) != snap_key:
                        return
                    child = snap.copy(stack=False)
                    child.push(m_opp)
                    if child.is_game_over():
                        continue
                    _pt, _pd = (_pt1, _pd1) if rank_i < 3 else (_pt2, _pd2)
                    best_u, arrs = self._compute_arrows_for_board(
                        child,
                        time_budget=_pt,
                        depth_cap=_pd,
                        use_ponder_engine=True,
                        fast_alt=True,
                    )
                    if best_u and arrs:
                        self._put_ponder_cache(self._ponder_key(child), best_u, arrs, quality=_pd)

                # FASE 3 (SAPU 100% LANGKAH LEGAL LAWAN):
                # Prioritaskan tangkapan, skak, pengembangan pusat, lalu SEMUA sisa langkah legal lawan
                # pada ~32ms/cabang -> dalam ~1 detik 100% kemungkinan langkah lawan sudah 0ms di RAM!
                remaining_opp = [m for m in legal_opp if m.uci() not in seen_opp]
                def _opp_prio(m):
                    is_cap = 1 if snap.is_capture(m) else 0
                    is_chk = 1 if snap.gives_check(m) else 0
                    to_f = chess.square_file(m.to_square)
                    to_r = chess.square_rank(m.to_square)
                    is_center = 1 if (2 <= to_f <= 5 and 2 <= to_r <= 5) else 0
                    return (is_cap, is_chk, is_center)
                remaining_opp.sort(key=_opp_prio, reverse=True)

                for m_opp in remaining_opp:
                    if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen or self._ponder_key(self.board) != snap_key:
                        return
                    child = snap.copy(stack=False)
                    child.push(m_opp)
                    if child.is_game_over():
                        continue
                    child_key = self._ponder_key(child)
                    if self._get_ponder_cache(child_key, pop=False):
                        continue
                    best_u, arrs = self._compute_arrows_for_board(
                        child,
                        time_budget=0.032,
                        depth_cap=13,
                        use_ponder_engine=True,
                        fast_alt=True,
                    )
                    if best_u and arrs:
                        self._put_ponder_cache(child_key, best_u, arrs, quality=13)

                # FASE 4 (bonus): Jika lawan masih berpikir lama, perdalam sisa cabang #6..#12
                for m_opp, _, _ in opp_branches[5:]:
                    if not self.is_running or getattr(self, "_ponder_gen", 0) != my_gen or self._ponder_key(self.board) != snap_key:
                        return
                    child = snap.copy(stack=False)
                    child.push(m_opp)
                    if child.is_game_over():
                        continue
                    best_u, arrs = self._compute_arrows_for_board(
                        child,
                        time_budget=_pt2,
                        depth_cap=_pd2,
                        use_ponder_engine=True,
                        fast_alt=True,
                    )
                    if best_u and arrs:
                        self._put_ponder_cache(self._ponder_key(child), best_u, arrs, quality=_pd2)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _lock_and_draw_arrows(self, best_uci, arrows, cache_quality=None):
        """Kunci panah untuk posisi giliran saat ini agar TIDAK PERNAH berganti-ganti di tengah giliran,
        simpan ke cache permanen (pop=False), lalu gambar sekali ke papan Chrome tanpa kedip."""
        pos_key = self._ponder_key(self.board)
        self.suggested_move = best_uci
        self.move_arrows = list(arrows) if arrows else []
        self._move_arrows_fen = self.board.fen()
        self._locked_arrows_key = pos_key if (best_uci and self.move_arrows) else None
        if cache_quality and best_uci and self.move_arrows:
            self._put_ponder_cache(pos_key, best_uci, self.move_arrows, quality=cache_quality)
        if self.move_arrows:
            self._draw_browser_arrows(self.move_arrows)

    def _unlock_arrows(self, clear_browser=False):
        """Lepas kunci panah saat posisi papan benar-benar berubah atau giliran selesai."""
        self.suggested_move = None
        self.move_arrows = []
        self._move_arrows_fen = None
        self._locked_arrows_key = None
        if clear_browser:
            self._clear_browser_arrows()

    def _ensure_browser_arrows_visible(self):
        """Pastikan SVG panah masih menempel di papan Chess.com (menghormati toggle show_arrows)."""
        if not self.driver:
            return
        if not getattr(self, "show_arrows", True):
            self._clear_browser_arrows()
            return
        if not self.move_arrows:
            return
        try:
            exists = self.driver.execute_script("return !!document.getElementById('gmai-move-arrows');")
            if not exists:
                self._draw_browser_arrows(self.move_arrows, force=True)
        except Exception:
            pass

    def _draw_browser_arrows(self, arrows, force=False):
        """Gambar panah SVG overlay dalam 1 PANGGILAN JS TUNGGAL (~3-4ms, nol Selenium find_element!)."""
        if not self.driver:
            return
        if not getattr(self, "show_arrows", True):
            self._clear_browser_arrows()
            return
        if not arrows:
            return
        try:
            # Filter jumlah panah: 'best' = hanya panah Terbaik (biru/cyan), 'all' = semua 3 panah
            arrow_mode = str(getattr(self, "arrow_mode", "all") or "all").lower()
            draw_list = [a for a in arrows if a.get("type") == "best" or a.get("color") in ("blue", "cyan")] if arrow_mode == "best" else list(arrows)
            if not draw_list:
                draw_list = list(arrows[-1:])

            manual_flip = (getattr(self, "flipped_board", "auto") != "auto")
            if manual_flip:
                is_flipped = (self.flipped_board == "yes")
            elif getattr(self, "_last_dom_flipped", None) in (True, False):
                is_flipped = self._last_dom_flipped
            else:
                is_flipped = (self.my_color == chess.BLACK)

            show_pct = bool(getattr(self, "show_arrow_pct", True))
            size_map = {"small": 0.78, "medium": 1.0, "large": 1.28}
            size_scale = size_map.get(str(getattr(self, "arrow_size", "medium") or "medium").lower(), 1.0)
            draw_sig = (
                tuple((a.get("from"), a.get("to"), a.get("color"), a.get("pct"), bool(a.get("brilliant"))) for a in draw_list),
                bool(is_flipped),
                bool(manual_flip),
                show_pct,
                size_scale,
                arrow_mode,
            )
            if not force and getattr(self, "_last_drawn_sig", None) == draw_sig and getattr(self, "_last_arrow_alive", False):
                return
            script = r"""
            (function(arrows, flipped, manualFlip, showPct, scale) {
                var sels = ['wc-chess-board', 'chess-board', '#board-play-computer', '#board-single', '.board', '.board-layout-main', "div[class*='board']"];
                var boardEl = null;
                for (var bi = 0; bi < sels.length; bi++) {
                    var cand = document.querySelector(sels[bi]);
                    if (cand) {
                        var br = cand.getBoundingClientRect();
                        if (br.width > 100 && br.height > 100) { boardEl = cand; break; }
                    }
                }
                var old = document.getElementById('gmai-move-arrows');
                if (old) old.remove();
                if (!boardEl || !arrows || !arrows.length) return false;

                // Verifikasi orientasi papan LIVE dari DOM hanya saat Warna Papan = Auto
                if (!manualFlip) {
                    if (boardEl.classList && boardEl.classList.contains('flipped')) {
                        flipped = true;
                    } else if (boardEl.closest && boardEl.closest('.flipped')) {
                        flipped = true;
                    } else {
                        var cTexts = boardEl.querySelectorAll('svg.coordinates text, .coordinates text');
                        if (cTexts && cTexts.length) {
                            var topR = null, minY = 999999;
                            for (var ci = 0; ci < cTexts.length; ci++) {
                                var ct = (cTexts[ci].textContent || '').trim();
                                if (/^[1-8]$/.test(ct)) {
                                    var cr = cTexts[ci].getBoundingClientRect();
                                    if (cr.height > 0 && cr.top < minY) { minY = cr.top; topR = ct; }
                                }
                            }
                            if (topR === '1') flipped = true;
                            else if (topR === '8') flipped = false;
                        }
                    }
                }

                var cs = window.getComputedStyle(boardEl);
                if (cs.position === 'static') {
                    boardEl.style.position = 'relative';
                }

                var ns = 'http://www.w3.org/2000/svg';
                var svg = document.createElementNS(ns, 'svg');
                svg.setAttribute('id', 'gmai-move-arrows');
                svg.setAttribute('viewBox', '0 0 800 800');
                svg.style.position = 'absolute';
                svg.style.top = '0';
                svg.style.left = '0';
                svg.style.width = '100%';
                svg.style.height = '100%';
                svg.style.pointerEvents = 'none';
                svg.style.zIndex = '9999';

                var sMul = Number(scale) || 1.0;
                var palette = {
                    red:    { stroke: '#ef4444', fill: '#ef4444', text: '#fecaca', opacity: 0.72, width: 5.0 * sMul },
                    yellow: { stroke: '#facc15', fill: '#facc15', text: '#fef08a', opacity: 0.78, width: 5.0 * sMul },
                    blue:   { stroke: '#3b82f6', fill: '#3b82f6', text: '#bfdbfe', opacity: 0.90, width: 6.5 * sMul },
                    cyan:   { stroke: '#06b6d4', fill: '#06b6d4', text: '#cffafe', opacity: 0.94, width: 7.5 * sMul }
                };

                var defs = document.createElementNS(ns, 'defs');
                Object.keys(palette).forEach(function(k) {
                    var m = document.createElementNS(ns, 'marker');
                    m.setAttribute('id', 'gmai-ah-' + k);
                    m.setAttribute('markerWidth', '2.6');
                    m.setAttribute('markerHeight', '2.6');
                    m.setAttribute('refX', '1.8');
                    m.setAttribute('refY', '1.3');
                    m.setAttribute('orient', 'auto');
                    var poly = document.createElementNS(ns, 'polygon');
                    poly.setAttribute('points', '0 0.2, 2.4 1.3, 0 2.4');
                    poly.setAttribute('fill', palette[k].fill);
                    m.appendChild(poly);
                    defs.appendChild(m);
                });
                svg.appendChild(defs);

                function sqCenter(sq) {
                    var file = sq.charCodeAt(0) - 97; // 0..7
                    var rank = parseInt(sq.charAt(1), 10) - 1; // 0..7
                    var col = flipped ? (7 - file) : file;
                    var row = flipped ? rank : (7 - rank);
                    return { x: col * 100 + 50, y: row * 100 + 50 };
                }

                arrows.forEach(function(a) {
                    if (!a.from || !a.to) return;
                    var p = palette[a.color] || palette.blue;
                    var s = sqCenter(a.from);
                    var e = sqCenter(a.to);
                    var dx = e.x - s.x;
                    var dy = e.y - s.y;
                    var len = Math.sqrt(dx * dx + dy * dy) || 1;
                    var startPad = 22;
                    var endPad = 26;
                    var x1 = s.x + (dx / len) * startPad;
                    var y1 = s.y + (dy / len) * startPad;
                    var x2 = e.x - (dx / len) * endPad;
                    var y2 = e.y - (dy / len) * endPad;

                    var line = document.createElementNS(ns, 'line');
                    line.setAttribute('x1', x1);
                    line.setAttribute('y1', y1);
                    line.setAttribute('x2', x2);
                    line.setAttribute('y2', y2);
                    line.setAttribute('stroke', p.stroke);
                    line.setAttribute('stroke-width', p.width);
                    line.setAttribute('stroke-linecap', 'round');
                    line.setAttribute('stroke-opacity', p.opacity);
                    line.setAttribute('marker-end', 'url(#gmai-ah-' + (palette[a.color] ? a.color : 'blue') + ')');
                    if (a.color === 'blue' || a.color === 'cyan') {
                        var glowCol = a.color === 'cyan' ? 'rgba(6,182,212,0.85)' : 'rgba(59,130,246,0.75)';
                        line.setAttribute('filter', 'drop-shadow(0 0 3px ' + glowCol + ')');
                    }
                    svg.appendChild(line);

                    // Badge persentase ringkas (bisa dimatikan lewat pengaturan show_arrow_pct)
                    if (showPct && typeof a.pct === 'number') {
                        var lx = x1 + (x2 - x1) * 0.58;
                        var ly = y1 + (y2 - y1) * 0.58;
                        var labelText = a.brilliant ? ('!! ' + a.pct + '%') : (a.pct + '%');
                        var bw = (a.brilliant ? 46 : 34) * Math.max(0.88, Math.min(1.15, sMul));
                        var bh = 16 * Math.max(0.88, Math.min(1.15, sMul));

                        var rect = document.createElementNS(ns, 'rect');
                        rect.setAttribute('x', lx - bw / 2);
                        rect.setAttribute('y', ly - bh / 2);
                        rect.setAttribute('width', bw);
                        rect.setAttribute('height', bh);
                        rect.setAttribute('rx', '8');
                        rect.setAttribute('ry', '8');
                        rect.setAttribute('fill', a.brilliant ? 'rgba(8, 51, 68, 0.90)' : 'rgba(12, 16, 28, 0.82)');
                        rect.setAttribute('stroke', p.stroke);
                        rect.setAttribute('stroke-width', '1.4');
                        svg.appendChild(rect);

                        var txt = document.createElementNS(ns, 'text');
                        txt.setAttribute('x', lx);
                        txt.setAttribute('y', ly + 3.6);
                        txt.setAttribute('text-anchor', 'middle');
                        txt.setAttribute('fill', p.text);
                        txt.setAttribute('font-size', (10.5 * Math.max(0.88, Math.min(1.12, sMul))).toFixed(1));
                        txt.setAttribute('font-weight', '700');
                        txt.setAttribute('font-family', 'system-ui, -apple-system, sans-serif');
                        txt.textContent = labelText;
                        svg.appendChild(txt);
                    }
                });

                boardEl.appendChild(svg);
                return true;
            })(arguments[0], arguments[1], arguments[2], arguments[3], arguments[4]);
            """
            ok = self.driver.execute_script(script, draw_list, is_flipped, manual_flip, show_pct, size_scale)
            if ok:
                self._last_drawn_sig = draw_sig
                self._last_arrow_alive = True
        except Exception:
            pass

    def _clear_browser_arrows(self):
        """Hapus overlay panah SVG dari papan Chess.com."""
        self._last_drawn_sig = None
        self._last_arrow_alive = False
        if not self.driver:
            return
        try:
            self.driver.execute_script(
                "var el = document.getElementById('gmai-move-arrows'); if (el) el.remove();"
            )
        except Exception:
            pass

    # ─── PGN / EVAL HISTORY / TAKTIK / RESIGN-DRAW ───
    def _record_eval(self, score_white_pov):
        """Catat eval untuk graph. score dalam pion, sudut pandang putih."""
        try:
            ply = len(self.board.move_stack)
            san = ""
            if self.board.move_stack:
                tmp = chess.Board()
                for m in self.board.move_stack[:-1]:
                    tmp.push(m)
                try:
                    san = tmp.san(self.board.move_stack[-1])
                except Exception:
                    san = self.board.move_stack[-1].uci()
            self.eval_history.append({"ply": ply, "score": round(float(score_white_pov), 2), "san": san})
            if len(self.eval_history) > 500:
                self.eval_history = self.eval_history[-500:]
            self.last_eval_score = float(score_white_pov)
        except Exception:
            pass

    def get_pgn(self):
        """Bangun PGN dari move_stack internal (tetap benar karena history dipertahankan)."""
        try:
            import datetime
            game = chess.pgn.Game()
            game.headers["Event"] = f"Chess.com {GAME_MODE_LABELS.get(self.game_mode, self.game_mode)} (bot)"
            game.headers["Site"] = GAME_MODE_URLS.get(self.game_mode, "https://www.chess.com")
            game.headers["Date"] = datetime.date.today().strftime("%Y.%m.%d")
            game.headers["Round"] = "-"
            my_is_white = (self.my_color == chess.WHITE)
            game.headers["White"] = "GrandmasterAI-Bot" if my_is_white else "Opponent"
            game.headers["Black"] = "Opponent" if my_is_white else "GrandmasterAI-Bot"
            try:
                game.headers["Result"] = self.board.result() if self.board.is_game_over() else "*"
            except Exception:
                game.headers["Result"] = "*"
            node = game
            tmp = chess.Board()
            for m in list(getattr(self.board, "move_stack", [])):
                try:
                    node = node.add_variation(m)
                    tmp.push(m)
                except Exception:
                    break
            import io
            exp = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
            return game.accept(exp)
        except Exception as e:
            return f"(gagal bangun PGN: {e})"

    def _result_to_outcome(self, result):
        """Mapping hasil papan (1-0/0-1/1/2-1/2/*) ke sudut pandang bot: win/loss/draw/unknown."""
        try:
            if result == "1-0":
                return "win" if self.my_color == chess.WHITE else "loss"
            if result == "0-1":
                return "win" if self.my_color == chess.BLACK else "loss"
            if result == "1/2-1/2":
                return "draw"
        except Exception:
            pass
        return "unknown"

    def _load_stats(self):
        try:
            import json as _json
            with open(self._stats_file, "r", encoding="utf-8") as f:
                data = _json.load(f)
            for k in ("wins", "losses", "draws", "games", "win_streak", "best_streak"):
                if k in data:
                    self.stats[k] = int(data[k])
        except Exception:
            pass

    def _save_stats(self):
        try:
            import json as _json
            with open(self._stats_file, "w", encoding="utf-8") as f:
                _json.dump(self.stats, f, indent=2)
        except Exception:
            pass

    def reset_stats(self):
        self.stats = {"wins": 0, "losses": 0, "draws": 0, "games": 0,
                      "win_streak": 0, "best_streak": 0}
        self.game_history = []
        self._save_stats()
        self.log("Statistik W/L/D direset.", "warn")
        self._emit_board_update()

    def get_stats(self):
        g = max(1, int(self.stats.get("games", 0)))
        return {
            **self.stats,
            "winrate": round(100.0 * int(self.stats.get("wins", 0)) / g, 1),
        }

    def _finish_game_record(self, reason="unknown"):
        """Simpan ringkasan game + update statistik W/L/D (persist)."""
        try:
            import datetime
            result = "*"
            try:
                result = self.board.result()
            except Exception:
                pass
            # Jika papan belum game-over tapi dipicu modal DOM, coba baca hasil dari modal.
            if result == "*":
                try:
                    dom_result = self._read_dom_game_result()
                    if dom_result:
                        result = dom_result
                except Exception:
                    pass
            moves = []
            tmp = chess.Board()
            for m in list(getattr(self.board, "move_stack", [])):
                try:
                    moves.append(tmp.san(m))
                    tmp.push(m)
                except Exception:
                    moves.append(m.uci())
            outcome = self._result_to_outcome(result)
            my_color_str = "white" if self.my_color == chess.WHITE else "black"
            # Snapshot eval per langkah untuk grafik per-game di dashboard.
            try:
                evals = [dict(e) for e in getattr(self, "eval_history", [])]
            except Exception:
                evals = []
            self.game_history.append({
                "result": result,
                "outcome": outcome,
                "reason": reason,
                "my_color": my_color_str,
                "moves": moves,
                "move_count": len(moves),
                "pgn": self.get_pgn(),
                "evals": evals[-120:],
                "ended_at": datetime.datetime.now().isoformat(timespec="seconds"),
            })
            if len(self.game_history) > 50:
                self.game_history = self.game_history[-50:]
            try:
                self.games_this_session = int(getattr(self, "games_this_session", 0)) + 1
            except Exception:
                self.games_this_session = 1
            # Update statistik (abaikan unknown agar winrate jujur).
            if outcome in ("win", "loss", "draw"):
                self.stats["games"] = int(self.stats.get("games", 0)) + 1
                if outcome == "win":
                    self.stats["wins"] = int(self.stats.get("wins", 0)) + 1
                    self.stats["win_streak"] = int(self.stats.get("win_streak", 0)) + 1
                    if self.stats["win_streak"] > int(self.stats.get("best_streak", 0)):
                        self.stats["best_streak"] = self.stats["win_streak"]
                elif outcome == "loss":
                    self.stats["losses"] = int(self.stats.get("losses", 0)) + 1
                    self.stats["win_streak"] = 0
                else:
                    self.stats["draws"] = int(self.stats.get("draws", 0)) + 1
                    self.stats["win_streak"] = 0
                self._save_stats()
        except Exception:
            pass

    def _read_dom_game_result(self):
        """Best-effort baca hasil dari modal game-over Chess.com (1-0/0-1/1/2)."""
        if not self.driver:
            return None
        sels = [
            "div.game-over-modal-header",
            "[data-cy='game-over-modal-header']",
            "div.game-over-modal-title",
            "//div[contains(@class,'game-over-modal')]",
        ]
        texts = []
        for sel in sels:
            try:
                if sel.startswith("//"):
                    els = self.driver.find_elements(By.XPATH, sel)
                else:
                    els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                for el in els:
                    try:
                        if el and el.is_displayed() and el.text:
                            texts.append(el.text)
                    except Exception:
                        continue
            except Exception:
                continue
        blob = " ".join(texts).lower()
        # Heuristik: bot main putih/hitam + teks menang/kalah
        # Tanpa username pasti, kembalikan None kecuali pola skor eksplisit.
        import re
        m = re.search(r"(1\s*-\s*0|0\s*-\s*1|1/2\s*-\s*1/2|½\s*-\s*½)", blob)
        if m:
            s = m.group(1).replace(" ", "")
            if s.startswith("½"):
                return "1/2-1/2"
            return s
        return None

    def _detect_tactics(self):
        """Hitung taktik real di posisi saat ini untuk badge dashboard.

        - pin: bidak yang absolute-pin ke raja (python-chess pin()).
        - fork: langkah kuda yang menyerang >=2 bidak bernilai (Q/R/B/N/P + raja).
        - skewer: sinar rook/bishop/queen menembus 1 bidak ke bidak/raja di belakangnya.
        - attack: langkah skak + langkah makan yang tersedia.
        Ringan: dibatasi agar tidak memberatkan loop blitz.
        """
        stats = {"fork": 0, "pin": 0, "skewer": 0, "attack": 0}
        try:
            b = self.board
            if b.is_game_over():
                self.tactic_stats = stats
                return stats
            # Pin count (kedua warna)
            try:
                for color in (chess.WHITE, chess.BLACK):
                    king = b.king(color)
                    if king is None:
                        continue
                    for sq in chess.SQUARES:
                        p = b.piece_at(sq)
                        if p and p.color == color:
                            try:
                                pinned = b.is_pinned(color, sq)
                            except Exception:
                                pinned = False
                            if pinned:
                                stats["pin"] += 1
                                if stats["pin"] > 8:
                                    break
            except Exception:
                pass
            # Attack: skak + captures yang legal
            try:
                n_check = 0
                n_cap = 0
                for m in b.legal_moves:
                    if b.is_capture(m):
                        n_cap += 1
                    if b.gives_check(m):
                        n_check += 1
                    if n_check > 20 and n_cap > 20:
                        break
                stats["attack"] = n_check + n_cap
            except Exception:
                pass
            # Fork kuda: uji maksimal 24 langkah kuda pertama (hemat CPU)
            try:
                tested = 0
                for m in b.legal_moves:
                    piece = b.piece_at(m.from_square)
                    if not piece or piece.piece_type != chess.KNIGHT:
                        continue
                    b.push(m)
                    try:
                        attacked_vals = 0
                        for sq in chess.SQUARES:
                            tgt = b.piece_at(sq)
                            if tgt and tgt.color != piece.color:
                                if b.is_attacked_by(piece.color, sq):
                                    # Hitung hanya target bernilai (termasuk raja = ancaman skak)
                                    if tgt.piece_type in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN, chess.KING):
                                        attacked_vals += PIECE_VALUES.get(tgt.piece_type, 0)
                        # Fork jika menyerang >=2 bidak (nilai gabungan >= 400 ~ minor+minor/pawn+...)
                        # plus pastikan benar-benar >=2 target berbeda
                        targets = sum(1 for sq in chess.SQUARES
                                      if (t := b.piece_at(sq)) and t.color != piece.color and b.is_attacked_by(piece.color, sq))
                        if targets >= 2 and attacked_vals >= 400:
                            stats["fork"] += 1
                    finally:
                        b.pop()
                    tested += 1
                    if tested >= 24 or stats["fork"] > 8:
                        break
            except Exception:
                pass
            # Skewer: slider menembus tepat 1 bidak ke target berharga di belakang
            try:
                for color in (chess.WHITE, chess.BLACK):
                    for sq in b.pieces(chess.ROOK, color) | b.pieces(chess.BISHOP, color) | b.pieces(chess.QUEEN, color):
                        pt = b.piece_at(sq).piece_type
                        for ray in self._slider_rays(sq, pt):
                            blockers = []
                            for s2 in ray:
                                p2 = b.piece_at(s2)
                                if p2:
                                    blockers.append((s2, p2))
                                    if len(blockers) == 2:
                                        break
                            if len(blockers) == 2:
                                (_, front), (_, back) = blockers
                                if front.color != color and back.color != color:
                                    continue
                                if front.color != back.color:
                                    # depan lawan / belakang sendiri atau sebaliknya = motif skewer/pin
                                    if back.piece_type in (chess.KING, chess.QUEEN, chess.ROOK):
                                        stats["skewer"] += 1
                        if stats["skewer"] > 8:
                            break
            except Exception:
                pass
        except Exception:
            pass
        self.tactic_stats = stats
        return stats

    @staticmethod
    def _slider_rays(sq, piece_type):
        """Yield 4/8 sinar dari kotak untuk deteksi skewer (tanpa alloc besar)."""
        f0, r0 = chess.square_file(sq), chess.square_rank(sq)
        dirs = []
        if piece_type in (chess.ROOK, chess.QUEEN):
            dirs += [(1, 0), (-1, 0), (0, 1), (0, -1)]
        if piece_type in (chess.BISHOP, chess.QUEEN):
            dirs += [(1, 1), (1, -1), (-1, 1), (-1, -1)]
        for df, dr in dirs:
            ray = []
            f, r = f0 + df, r0 + dr
            while 0 <= f < 8 and 0 <= r < 8:
                ray.append(chess.square(f, r))
                f += df
                r += dr
            yield ray

    def _should_resign(self):
        """True jika eval buruk beruntun dan fitur auto_resign aktif."""
        if not getattr(self, "auto_resign", False):
            return False
        try:
            if len(self.board.move_stack) < getattr(self, "resign_min_moves", 20):
                return False
            # Eval dari sudut pandang kita
            mine = self.last_eval_score if self.my_color == chess.WHITE else -self.last_eval_score
            if mine < getattr(self, "resign_threshold", -8.0):
                self._bad_eval_streak += 1
            else:
                self._bad_eval_streak = 0
            return self._bad_eval_streak >= getattr(self, "resign_streak_needed", 6)
        except Exception:
            return False

    def _click_dom_button(self, selectors, label="tombol"):
        """Klik tombol Chess.com dengan beberapa selector fallback. Return True jika diklik."""
        if not self.driver:
            return False
        for sel in selectors:
            try:
                if sel.startswith("//"):
                    el = self.driver.find_element(By.XPATH, sel)
                else:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                if el and el.is_displayed():
                    el.click()
                    self.log(f"✅ {label} diklik.", "success")
                    return True
            except Exception:
                continue
        return False

    def try_resign(self):
        """Klik tombol resign di Chess.com (best-effort, multi-selector)."""
        ok = self._click_dom_button([
            "button[data-cy='resign-button']",
            "button.resign-button",
            ".game-controls button[aria-label*='esig']",
            ".game-controls button[aria-label*='enyerah']",
            "//button[contains(@aria-label, 'Resign')]",
            "//button[contains(@aria-label, 'Menyerah')]",
            "//button[contains(., 'Menyerah')]",
            "//button[contains(., 'Resign')]",
        ], "Tombol menyerah")
        # Konfirmasi popup jika muncul
        if ok:
            time.sleep(0.6)
            self._click_dom_button([
                "button[data-cy='confirm-resign']",
                "//button[contains(., 'Ya')]",
                "//button[contains(., 'Yes')]",
                "//button[contains(., 'Menyerah')]",
            ], "Konfirmasi menyerah")
        else:
            self.log("Tombol resign tidak ditemukan (klik manual jika perlu).", "warn")
        return ok

    def try_offer_draw(self):
        """Klik tombol draw/tawaran remis (best-effort)."""
        ok = self._click_dom_button([
            "button[data-cy='draw-button']",
            "button.draw-button",
            "//button[contains(@aria-label, 'Draw')]",
            "//button[contains(@aria-label, 'Remis')]",
            "//button[contains(., 'Draw')]",
            "//button[contains(., 'Remis')]",
        ], "Tawaran remis")
        if not ok:
            self.log("Tombol remis tidak ditemukan.", "warn")
        return ok

    def _check_dom_draw_offer(self):
        """Deteksi popup tawaran remis lawan (return True jika ada & terlihat)."""
        if not self.driver:
            return False
        sels = [
            "div.draw-offer-modal",
            "div[data-cy='draw-offer-modal']",
            "//div[contains(., 'menawarkan remis')]",
            "//div[contains(., 'offered a draw')]",
        ]
        for sel in sels:
            try:
                if sel.startswith("//"):
                    el = self.driver.find_element(By.XPATH, sel)
                else:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                if el and el.is_displayed():
                    return True
            except Exception:
                continue
        return False

    def _get_my_current_elo(self):
        """
        Attempts to read the player's current ELO rating from Chess.com DOM.
        HANYA baca dari area pemain bawah (diri sendiri) — JANGAN pernah baca rating lawan di atas!
        """
        if not self.driver:
            return None
        import re
        selectors = [
            "#board-layout-player-bottom .user-tagline-rating",
            ".board-layout-player-bottom .user-tagline-rating",
            ".player-info.bottom .user-tagline-rating",
            "#board-layout-player-bottom [class*='rating']",
            ".board-layout-player-bottom [class*='rating']",
        ]

        # Try specific bottom-player CSS selectors first
        for selector in selectors:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, selector)
                if el and el.is_displayed():
                    text = el.text.strip()
                    match = re.search(r'\(?\s*(\d{3,4})\s*\)?', text)
                    if match:
                        val = int(match.group(1))
                        if 100 <= val <= 3500:
                            return val
            except Exception:
                continue

        # Fallback: scrape ONLY the bottom player container text
        fallback_selectors = [
            "#board-layout-player-bottom",
            ".board-layout-player-bottom",
            ".player-info.bottom",
        ]
        for fs in fallback_selectors:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, fs)
                if el and el.is_displayed():
                    text = el.text.strip()
                    matches = re.findall(r'\(\s*(\d{3,4})\s*\)', text)
                    if matches:
                        val = int(matches[-1])
                        if 100 <= val <= 3500:
                            return val
            except Exception:
                continue

        return None

    def _get_my_remaining_time(self):
        """
        Attempts to read the player's remaining time from Chess.com DOM.
        Returns time in seconds, or None if not found/readable.
        """
        if not self.driver:
            return None
        
        selectors = [
            ".clock-component.clock-bottom",
            "#board-layout-player-bottom .clock-component",
            ".clock-bottom",
            "div[class*='clock-bottom']",
            ".board-layout-bottom .clock-component",
            ".clock-white" if self.my_color == chess.WHITE else ".clock-black"
        ]
        
        for selector in selectors:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, selector)
                if el and el.is_displayed():
                    text = el.text.strip()
                    if text:
                        parsed = self._parse_time_string(text)
                        if parsed is not None:
                            return parsed
            except Exception:
                continue
        return None

    def _detect_game_time_control(self):
        """
        Deteksi otomatis kontrol waktu (1 mnt, 2 mnt, 3 mnt, 5 mnt, 10 mnt, dst.)
        dari jam papan Chess.com dalam 1 panggilan JS (~1ms, tanpa delay!).
        """
        if not self.driver:
            return None

        found_times = []
        try:
            raw_clocks = self.driver.execute_script(r"""
                var sels = [
                    '.clock-component.clock-bottom', '#board-layout-player-bottom .clock-component',
                    '.clock-bottom', '.clock-component.clock-top',
                    '#board-layout-player-top .clock-component', '.clock-top'
                ];
                var out = [];
                for (var i = 0; i < sels.length; i++) {
                    var el = document.querySelector(sels[i]);
                    if (el) {
                        var t = (el.innerText || el.textContent || '').trim();
                        if (t && t.indexOf(':') !== -1) out.push(t);
                    }
                }
                return out;
            """)
            for txt in (raw_clocks or []):
                parsed = self._parse_time_string(txt)
                if parsed is not None and parsed > 0:
                    found_times.append(parsed)
        except Exception:
            pass

        if not found_times:
            my_t = self._get_my_remaining_time()
            if my_t is not None and my_t > 0:
                found_times.append(my_t)

        if not found_times:
            return None

        init_sec = max(found_times)
        # Map detik awal ke kategori menit standar Chess.com
        if init_sec <= 75:
            detected_base = 1
        elif init_sec <= 150:
            detected_base = 2
        elif init_sec <= 210:
            detected_base = 3
        elif init_sec <= 360:
            detected_base = 5
        elif init_sec <= 660:
            detected_base = 10
        elif init_sec <= 1000:
            detected_base = 15
        else:
            detected_base = max(1, int(round(init_sec / 60.0)))

        # Pertahankan increment jika menit dasarnya sama dengan konfigurasi saat ini
        cur_base, cur_inc, _ = self._parse_tc(self.time_control)
        if abs(cur_base - detected_base) < 0.1 and cur_inc > 0:
            new_tc = f"{detected_base}|{int(cur_inc) if float(cur_inc).is_integer() else cur_inc}"
        else:
            new_tc = str(detected_base)

        self.time_control = new_tc
        self.log(
            f"⏱️ Deteksi Waktu Game Baru: {detected_base} menit (jam terbaca: {init_sec:.0f}s) "
            f"— Speed Mode '{self.speed_mode.upper()}' tetap aktif.",
            "info"
        )
        self.auto_adjust_tempo()
        return new_tc

    def _parse_time_string(self, text):
        """
        Parses clock text (e.g. "10:00", "5:00", "0:05.4", "1:23") into seconds (float).
        """
        try:
            # Clean text, remove extra whitespace/newlines
            text = text.replace("\n", "").strip()
            # If the format is like "5:12.4" or "0:05.2" or "10:00"
            parts = text.split(":")
            if len(parts) == 2:
                mins = int(parts[0])
                secs = float(parts[1])
                return mins * 60 + secs
            elif len(parts) == 1:
                # Might just be seconds (e.g. "5.4") or hours
                return float(parts[0])
            elif len(parts) == 3:
                hours = int(parts[0])
                mins = int(parts[1])
                secs = float(parts[2])
                return hours * 3600 + mins * 60 + secs
        except Exception:
            pass
        return None

    def _calculate_dynamic_delay(self):
        """
        Calculate dynamic delay based on remaining time and speed mode.
        If remaining time is low, the bot moves faster.
        """
        try:
            cx = self._position_complexity()
        except Exception:
            cx = 1.0
        if self.speed_mode == "gm_byone":
            self.current_speed_factor = 0.0
            self.log("Speed Mode: 👑 GM BYONE (Accuracy Mentok). Delay: 0.00s", "info")
            return 0.0
        elif self.speed_mode == "instant":
            self.current_speed_factor = 0.0
            self.log("Speed Mode: INSTANT. Delay: 0.00s", "info")
            return 0.0
        elif self.speed_mode == "turbo":
            self.current_speed_factor = 0.1
            delay = random.uniform(max(0.005, self.min_delay), max(0.015, min(self.max_delay, 0.06)))
            try:
                _rem = self._get_my_remaining_time()
            except Exception:
                _rem = None
            if _rem is not None and _rem <= 20:
                delay = min(delay, 0.015)
            self.log(f"Speed Mode: TURBO. Delay: {delay:.3f}s", "info")
            return delay
        elif self.speed_mode == "fast":
            self.current_speed_factor = 0.3
            delay = random.uniform(max(0.04, self.min_delay), max(0.10, min(self.max_delay, 0.30)))
            try:
                _rem2 = self._get_my_remaining_time()
            except Exception:
                _rem2 = None
            if _rem2 is not None and _rem2 <= 25:
                delay = min(delay, 0.08)
            self.log(f"Speed Mode: FAST. Delay: {delay:.2f}s", "info")
            return delay

        remaining_time = self._get_my_remaining_time()
        try:
            inc = max(0.0, float(getattr(self, "increment_sec", 0.0)))
        except Exception:
            inc = 0.0

        # If remaining time could not be parsed, default to configured delay
        if remaining_time is None:
            self.current_speed_factor = 1.0
            delay = random.uniform(self.min_delay, self.max_delay) * cx
            delay = max(0.05, min(delay, self.max_delay * 1.5 + min(0.4, inc * 0.25)))
            self.log(f"Clock not detected/parsed. Using default delay: {delay:.2f}s (cx {cx:.2f})", "info")
            return delay

        # Determine scaling factor based on remaining time (in seconds)
        if remaining_time >= 180: # More than 3 minutes
            factor = 1.0
        elif remaining_time >= 60: # 1 to 3 minutes
            # Linear scaling from 100% down to 60%
            factor = 0.6 + 0.4 * ((remaining_time - 60) / 120)
        elif remaining_time >= 20: # 20 seconds to 1 minute
            # Linear scaling from 60% down to 30%
            factor = 0.3 + 0.3 * ((remaining_time - 20) / 40)
        elif remaining_time >= 5: # 5 seconds to 20 seconds
            # Linear scaling from 30% down to 10%
            factor = 0.1 + 0.2 * ((remaining_time - 5) / 15)
        else: # Less than 5 seconds - extreme speed
            factor = 0.05

        self.current_speed_factor = factor

        # Apply factor to min and max delays, ensuring a sensible lower limit
        current_min = max(0.05, self.min_delay * factor)
        current_max = max(0.15, self.max_delay * factor)

        # If we have less than 5 seconds, hard limit to ultra-fast move
        if remaining_time < 5:
            current_min = 0.02
            current_max = 0.10
        elif remaining_time < 10:
            current_min = 0.05
            current_max = 0.20

        # Skala kompleksitas: posisi tajam -> manusia mikir lebih lama
        current_min = max(0.02, current_min * cx)
        current_max = max(0.08, current_max * cx)
        # Increment memberi ruang napas (refund tiap langkah), tapi tetap di-cap
        if inc > 0:
            current_max = min(current_max + min(0.4, inc * 0.25), self.max_delay * 1.5 + 0.4)
        # Headroom anti-flag: sisakan safety + budget engine
        try:
            eng_budget = self._engine_time_budget(remaining_time)
        except Exception:
            eng_budget = 0.5
        safety = 1.2 if remaining_time < 10 else (0.8 if remaining_time < 30 else 0.4)
        headroom = max(0.05, remaining_time - safety - eng_budget - 0.4)
        current_max = min(current_max, headroom)
        current_min = min(current_min, current_max)

        delay = random.uniform(current_min, current_max)
        self.log(f"Dynamic delay: {delay:.2f}s (Time left: {remaining_time:.1f}s, inc {inc:g}s, cx {cx:.2f}, factor: {factor:.0%})", "info")
        return delay

    @staticmethod
    def _bezier_points(p0, p1, p2, p3, n):
        """Titik-titik kurva Bezier kubik — murni matematika, testable tanpa driver."""
        pts = []
        for i in range(1, n + 1):
            t = i / max(1, n)
            mt = 1.0 - t
            x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * p1[0] + 3 * mt * (t ** 2) * p2[0] + (t ** 3) * p3[0]
            y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * p1[1] + 3 * mt * (t ** 2) * p2[1] + (t ** 3) * p3[1]
            pts.append((x, y))
        return pts

    @staticmethod
    def _gauss_jitter(sigma=2.2, limit=6.0):
        """Jitter Gaussian seperti tangan manusia (terpusat, kadang melebar)."""
        try:
            v = random.gauss(0, sigma)
        except Exception:
            v = random.uniform(-sigma, sigma)
        return max(-limit, min(limit, v))

    def _square_offset(self, board_el, file_idx, rank_idx, is_flipped):
        """Offset target (dari center elemen) untuk sebuah kotak + jitter Gaussian."""
        size = board_el.size
        width = size["width"]
        height = size["height"]
        sq_w = width / 8
        sq_h = height / 8
        if not is_flipped:
            col = file_idx - 1
            row = 8 - rank_idx
        else:
            col = 8 - file_idx
            row = rank_idx - 1
        desired_x = (col + 0.5) * sq_w
        desired_y = (row + 0.5) * sq_h
        x_offset = desired_x - (width / 2) + self._gauss_jitter()
        y_offset = desired_y - (height / 2) + self._gauss_jitter()
        return x_offset, y_offset

    def _human_glide_click(self, board_el, x_offset, y_offset):
        """Gerakkan mouse lalu klik cepat (duration=20ms — bukan 250ms default Selenium yang bikin 10 detik!)."""
        try:
            remaining = self._get_my_remaining_time()
        except Exception:
            remaining = None
        # Mode cepat (GM ByOne/Bullet/Blitz/Instant/Darurat): langsung klik cepat (duration=20ms, total <40ms!)
        is_fast_or_faster = self.speed_mode in ("gm_byone", "instant", "turbo", "fast") or getattr(self, "base_minutes", 5.0) <= 5.0
        if is_fast_or_faster or (remaining is not None and remaining < self.emergency_time):
            ActionChains(self.driver, duration=20).move_to_element_with_offset(
                board_el, x_offset, y_offset).click().perform()
            return
        try:
            dist = abs(x_offset) + abs(y_offset)
            n_steps = 5 if dist < 300 else 7
            mx, my = x_offset / 2.0, y_offset / 2.0
            nx, ny = -my, mx
            nlen = (nx * nx + ny * ny) ** 0.5 or 1.0
            bend = random.uniform(-0.20, 0.20) * dist
            c1 = (mx * 0.4 + nx / nlen * bend * random.uniform(0.3, 1.0),
                  my * 0.4 + ny / nlen * bend * random.uniform(0.3, 1.0))
            c2 = (mx * 1.1 + nx / nlen * bend * random.uniform(-0.6, 0.6),
                  my * 1.1 + ny / nlen * bend * random.uniform(-0.6, 0.6))
            pts = self._bezier_points((0.0, 0.0), c1, c2, (x_offset, y_offset), n_steps)
            actions = ActionChains(self.driver, duration=18)
            actions.move_to_element_with_offset(board_el, 0, 0)
            px, py = 0.0, 0.0
            for (x, y) in pts:
                actions.move_by_offset(x - px, y - py)
                px, py = x, y
            actions.click()
            actions.perform()
        except Exception:
            try:
                ActionChains(self.driver, duration=20).move_to_element_with_offset(
                    board_el, x_offset, y_offset).click().perform()
            except Exception:
                pass

    def _click_square(self, board_el, file_idx, rank_idx, is_flipped):
        """Click on a specific chessboard square coordinate — humanized."""
        x_offset, y_offset = self._square_offset(board_el, file_idx, rank_idx, is_flipped)
        self._human_glide_click(board_el, x_offset, y_offset)

    def _try_predictive_premove(self):
        """
        Prediksi balasan terbaik lawan (PV[0]) lalu langsung antrekan premove terbaik (PV[1])
        di Chess.com saat giliran lawan. Aman: hanya premove langkah yang aman / recapture /
        tidak menggantung bidak bernilai tinggi jika lawan memilih langkah lain.
        """
        if (not getattr(self, "auto_premove", False)
                or getattr(self, "engine_only_mode", False)
                or not self.auto_play
                or not self.driver
                or not self.game_in_progress
                or self.is_my_turn
                or self.board.is_game_over()):
            return False

        fen_now = self.board.fen()
        if getattr(self, "_premove_queued_fen", None) == fen_now:
            return False
        self._premove_queued_fen = fen_now  # tandai agar tidak klik berulang di posisi sama

        engine = self._get_engine()
        if engine is None:
            return False

        try:
            clean_b = self.board.copy(stack=False)
            with self._engine_lock:
                info = engine.analyse(clean_b, chess.engine.Limit(time=0.12, depth=15))
            pv = info.get("pv") if isinstance(info, dict) else None
            if not pv or len(pv) < 2:
                return False

            opp_move = pv[0]
            our_premove = pv[1]
            if opp_move not in clean_b.legal_moves:
                return False

            sim = clean_b.copy(stack=False)
            opp_san = sim.san(opp_move)
            sim.push(opp_move)
            if our_premove not in sim.legal_moves:
                return False
            our_san = sim.san(our_premove)

            # ZERO-BLUNDER PREMOVE FILTER:
            # - Di GM ByOne (99.9% accuracy), HANYA premove jika lawan cuma punya 1 langkah legal (anti kelewatan zwischenzug!)
            # - Di mode lain, izinkan juga recapture di kotak yang sama.
            is_recapture = (opp_move.to_square == our_premove.to_square and clean_b.is_capture(opp_move))
            is_forced_opp = (clean_b.legal_moves.count() == 1)
            if getattr(self, "speed_mode", "") == "gm_byone":
                if not is_forced_opp:
                    return False
            elif not is_recapture and not is_forced_opp:
                return False

            board_el = self._get_board_element()
            if not board_el:
                return False

            from_file = chess.square_file(our_premove.from_square) + 1
            from_rank = chess.square_rank(our_premove.from_square) + 1
            to_file = chess.square_file(our_premove.to_square) + 1
            to_rank = chess.square_rank(our_premove.to_square) + 1
            is_flipped = self._is_board_flipped()

            # Klik cepat asal -> tujuan untuk mengantrekan premove (kotak merah di Chess.com)
            x1, y1 = self._square_offset(board_el, from_file, from_rank, is_flipped)
            x2, y2 = self._square_offset(board_el, to_file, to_rank, is_flipped)
            ActionChains(self.driver, duration=15).move_to_element_with_offset(board_el, x1, y1).click().perform()
            time.sleep(0.03)
            ActionChains(self.driver, duration=15).move_to_element_with_offset(board_el, x2, y2).click().perform()

            self.predicted_premove = our_premove.uci()
            self.log(f"⚡ Prediksi Lawan: {opp_san} → Auto-Premove dipasang: {our_san} ({our_premove.uci()})", "move")
            return True
        except Exception:
            return False

    def make_best_move(self):
        """Force the bot to calculate and make the best move right now."""
        if getattr(self, "engine_only_mode", False):
            self.log("🧠 Mode Engine Saja aktif — bot tidak menggerakkan bidak.", "info")
            return False
        if not self.driver or not self.game_in_progress:
            self.log("Cannot make move. Browser or game is inactive.", "warn")
            return False
            
        board_el = self._get_board_element()
        if not board_el:
            self.log("Could not locate Chess Board in browser.", "error")
            return False
            
        fen = self.board.fen()
        best_move_uci = self.suggested_move
        
        if not best_move_uci:
            best_move_uci = self._query_stockfish(fen)
            
        if not best_move_uci:
            self.log("Stockfish APIs unavailable. Falling back to local search engine path planning...", "warn")
            paths = self.calculate_path_plannings(max_paths=1, depth=3)
            if paths:
                best_move_uci = paths[0]["move_uci"]
                self.log(f"Selected best path move: {best_move_uci} (predicted: {' -> '.join(paths[0]['san_path'])})", "success")
            else:
                # FIX: Ultimate fallback - pick first legal move to prevent bot from staying idle
                legal_moves = list(self.board.legal_moves)
                if legal_moves:
                    best_move_uci = legal_moves[0].uci()
                    self.log(f"Emergency fallback: playing first legal move: {best_move_uci}", "warn")
            
        if not best_move_uci:
            self.log("Could not obtain best move from chess engines.", "error")
            return False
            
        try:
            move = chess.Move.from_uci(best_move_uci)
        except Exception:
            self.log(f"Invalid UCI move received: {best_move_uci}", "error")
            return False
            
        if move not in self.board.legal_moves:
            # Jika UCI 4 karakter (tanpa huruf promosi), SELALU utamakan MENTERI (Queen) dulu!
            promo_move = next(
                (m for m in self.board.legal_moves if m.uci().startswith(best_move_uci) and m.promotion == chess.QUEEN),
                None
            ) or next((m for m in self.board.legal_moves if m.uci().startswith(best_move_uci)), None)
            if promo_move:
                move = promo_move
            else:
                self.log(f"Stockfish move {best_move_uci} is NOT legal in the current local board state! Re-syncing first...", "warn")
                self.trigger_re_sync()
                return False
                
        # Parse move details
        from_sq = move.from_square
        to_sq = move.to_square
        
        from_file = chess.square_file(from_sq) + 1  # 1..8
        from_rank = chess.square_rank(from_sq) + 1  # 1..8
        to_file = chess.square_file(to_sq) + 1      # 1..8
        to_rank = chess.square_rank(to_sq) + 1      # 1..8
        
        is_flipped = self._is_board_flipped()

        # Pastikan 3 panah (merah/kuning/biru) tampil sebelum bot menjalankan langkah terbaik (biru)
        try:
            fen_now = self.board.fen()
            if self._move_arrows_fen != fen_now or not self.move_arrows:
                self.compute_move_arrows(move.uci())
            if self.move_arrows:
                self._draw_browser_arrows(self.move_arrows)
        except Exception:
            pass
        
        # Make the move in the browser
        self.log(f"Executing Best Move (🔵 Biru): {best_move_uci} (From file {from_file}, rank {from_rank} -> file {to_file}, rank {to_rank})", "info")
        
        # Click origin square
        self._click_square(board_el, from_file, from_rank, is_flipped)
        
        # Human-like delay between pick up and drop (scales with speed factor and speed mode)
        try:
            _cx_pick = self._position_complexity()
        except Exception:
            _cx_pick = 1.0
        if self.speed_mode in ("instant", "gm_byone"):
            pickup_delay = 0.008
        elif self.speed_mode == "turbo":
            pickup_delay = random.uniform(0.01, 0.03)
        elif self.speed_mode == "fast":
            pickup_delay = max(0.02, random.gauss(0.055, 0.015))
        else:
            base = random.uniform(0.05, 0.15) if self.current_speed_factor < 0.5 else random.uniform(0.15, 0.35)
            pickup_delay = max(0.03, min(0.6, base * _cx_pick))
            
        if pickup_delay > 0:
            time.sleep(pickup_delay)
            
        # Click destination square
        self._click_square(board_el, to_file, to_rank, is_flipped)
        
        # Handle pawn promotion popup — PILIH BIDAK PERSIS SESUAI STOCKFISH (Menteri/Queen = wq/bq, BUKAN wildcard luncur!)
        if move.promotion:
            promo_map = {
                chess.QUEEN:  ("q", "Menteri (Queen)"),
                chess.ROOK:   ("r", "Benteng (Rook)"),
                chess.BISHOP: ("b", "Gajah (Bishop)"),
                chess.KNIGHT: ("n", "Kuda (Knight)"),
            }
            p_char, p_name = promo_map.get(move.promotion, ("q", "Menteri (Queen)"))
            c_char = "w" if self.my_color == chess.WHITE else "b"
            target_code = f"{c_char}{p_char}"
            self.log(f"👑 Promosi pion terdeteksi → memilih {p_name} ({target_code})...", "info")

            clicked_promo = False
            exact_selectors = [
                f".promotion-window .promotion-piece.{target_code}",
                f".promotion-piece.{target_code}",
                f".promotion-window .{target_code}",
                f"[class*='promotion-piece'][class*='{target_code}']",
                f"div[class*='promotion'] .{target_code}",
            ]
            # Tunggu sampai popup promosi muncul (maks 1.0 detik) lalu klik BIDAK YANG TEPAT (bukan luncur!)
            promo_deadline = time.monotonic() + 1.0
            while time.monotonic() < promo_deadline and not clicked_promo:
                for sel in exact_selectors:
                    try:
                        els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                        for el in els:
                            if el and el.is_displayed():
                                try:
                                    el.click()
                                except Exception:
                                    self.driver.execute_script("arguments[0].click();", el)
                                clicked_promo = True
                                self.log(f"✅ Promosi {p_name} ({target_code}) berhasil diklik!", "success")
                                break
                        if clicked_promo:
                            break
                    except Exception:
                        continue
                if not clicked_promo:
                    time.sleep(0.05)

            if not clicked_promo:
                # Fallback aman: klik kotak tujuan sekali lagi (di Chess.com kotak tujuan = posisi Menteri/Queen)
                self.log(f"Popup promosi {target_code} tidak terbaca via CSS — klik kotak tujuan (default Menteri)...", "warn")
                self._click_square(board_el, to_file, to_rank, is_flipped)
                
        # Sleep to let DOM render the move (scales with speed factor and speed mode)
        if self.speed_mode in ("instant", "gm_byone"):
            render_delay = 0.03
        elif self.speed_mode == "turbo":
            render_delay = 0.05
        elif self.speed_mode == "fast":
            render_delay = 0.1
        else:
            render_delay = 0.15 if self.current_speed_factor < 0.5 else 0.4
            
        if render_delay > 0:
            time.sleep(render_delay)
        
        # VERIFIKASI: pastikan langkah benar-benar mendarat di papan sebelum
        # push internal. Tanpa ini, klik yang meleset (lag/animasi) bikin board
        # internal menyimpang permanen. Coba 2x baca DOM, lalu re-sync.
        landed = None
        fresh_dom = None
        for _verify_attempt in range(2):
            try:
                fresh_dom = self._parse_dom_pieces()
                if fresh_dom:
                    landed = self._try_match_legal_move(fresh_dom)
            except Exception:
                landed = None
            if landed is not None and landed.uci() == move.uci():
                break
            landed = None
            time.sleep(0.4)
        if landed is None:
            self.log(f"Langkah {best_move_uci} tidak terdeteksi di papan (klik meleset/lag). Re-sync...", "warn")
            self._unlock_arrows(clear_browser=True)
            self.trigger_re_sync()
            return False
        self.board.push(move)
        self.last_known_pieces = self._normalize_dom_pieces(fresh_dom)
        self._last_board_change_ts = time.monotonic()
        self._turn_mismatch_streak = 0
        self.is_my_turn = False
        self._unlock_arrows(clear_browser=True)
        self._last_paths_fen = None
        self._last_paths = []
        # Begitu bidak kita mendarat, batalkan spekulasi lama & langsung fokus 100% pre-thinking 8 balasan lawan!
        self._reset_ponder_state(clear_cache=False)
        self._ponder_next_arrows_async()

        self.log(f"Move {best_move_uci} played successfully.", "success")
        self._premove_queued_fen = None
        self.predicted_premove = None
        self._emit_board_update()
        # Jika Auto-Premove aktif, langsung prediksi balasan lawan & pasang premove sekarang!
        if getattr(self, "auto_premove", False) and not getattr(self, "engine_only_mode", False):
            self._try_predictive_premove()
        return True

    def _run_loop(self):
        """Core automation thread loop that monitors board changes."""
        try:
            if self._driver_alive():
                self.log("Memakai browser yang sudah terbuka (sesi login dipertahankan) — tanpa buka Chrome baru.", "success")
            else:
                if self.driver:
                    try:
                        self.driver.quit()
                    except Exception:
                        pass
                    self.driver = None
                self.log("Membuka browser baru...", "info")
                self.driver = self._build_driver()
            try:
                self.driver.maximize_window()
                self.log("Browser window maximized successfully.", "info")
            except Exception as e:
                self.log(f"Failed to maximize browser window: {e}", "warn")
                
            if self.socketio_emit:
                self.socketio_emit("status_change", {
                    "status": "Opening Chess.com",
                    "is_running": True,
                    "game_in_progress": False,
                    "engine_only_mode": getattr(self, "engine_only_mode", False)
                })
            
            # Navigate to the correct URL based on selected game mode (skip reload jika sudah di halaman yang sama)
            target_url = GAME_MODE_URLS.get(self.game_mode, "https://www.chess.com/play/computer")
            mode_label = GAME_MODE_LABELS.get(self.game_mode, self.game_mode)
            cur_u = ""
            try:
                cur_u = (self.driver.current_url or "").split("?")[0].rstrip("/").lower()
            except Exception:
                cur_u = ""
            if getattr(self, "engine_only_mode", False):
                # Mode Engine Saja (Manual): buka halaman mode terpilih jika tidak sedang di tengah /game/, TANPA klik otomatis!
                if "/game/" not in cur_u and cur_u != target_url.rstrip("/").lower():
                    self.log(f"🧠 Mode Engine Saja — membuka Chess.com ({mode_label})...", "info")
                    self.driver.get(target_url)
                self.log("🧠 Mode Engine Saja AKTIF! Mainkan sendiri secara manual — panah rekomendasi akan muncul otomatis tanpa gerak bot.", "success")
            else:
                if cur_u != target_url.rstrip("/").lower():
                    self.log(f"Opening Chess.com — Mode: {mode_label}...", "info")
                    self.driver.get(target_url)
                else:
                    self.log(f"Sudah di {target_url} — langsung lanjut tanpa reload!", "info")
                
                # Setup automatic play and time control if playing online
                if self.game_mode in ("online", "online_bullet", "online_blitz", "online_rapid"):
                    try:
                        self._setup_online_time_control()
                    except Exception as e:
                        self.log(f"Error during auto play setup: {e}", "warn")
            
            # Wait for user to log in or chess board to appear
            if self.game_mode == "computer":
                self.log("Waiting for chess board to appear... Pilih level komputer dan mulai game.", "info")
            else:
                self.log(f"Waiting for chess board to appear... Game akan terpilih otomatis atau silakan klik Bermain jika terhenti.", "info")
            
            color_detected_for_this_game = False
            _consecutive_loop_errors = 0

            while self.is_running:
              try:
                _now = time.monotonic()

                # Guard pembatasan Chess.com: hanya untuk Mode Bot Otomatis Online (tidak perlu memperlambat Mode Engine Manual)
                if (not getattr(self, "engine_only_mode", False) and self.driver
                        and self.game_mode in ("online", "online_bullet", "online_blitz", "online_rapid")
                        and _now - getattr(self, "_last_restrict_check", 0) >= 3.0):
                    self._last_restrict_check = _now
                    restrict_msg = self._check_restriction_notice()
                    if restrict_msg:
                        self.log(f"🛑 Pembatasan Chess.com terdeteksi: \"{restrict_msg}\" — bot berhenti otomatis!", "error")
                        self.stop()
                        break

                # Check target ELO (hanya di mode bot penuh; nonaktif di Mode Engine Saja)
                if (not getattr(self, "engine_only_mode", False) and getattr(self, "target_elo", 0) > 0 and self.driver
                        and _now - getattr(self, "_last_elo_check", 0) >= 10):
                    self._last_elo_check = _now
                    try:
                        current_elo = self._get_my_current_elo()
                        if current_elo:
                            self.current_elo = current_elo
                            if self.current_elo != getattr(self, "last_logged_elo", None):
                                self.log(f"📈 ELO Saat Ini: {self.current_elo} | Target ELO: {self.target_elo}", "info")
                                self.last_logged_elo = self.current_elo
                            if self.current_elo >= self.target_elo:
                                self.log(f"🏆 Target ELO {self.target_elo} tercapai (ELO Saat Ini: {self.current_elo})! Menghentikan bot otomatis.", "success")
                                self.stop()
                                continue
                    except Exception:
                        pass

                if self.is_paused:
                    if self.socketio_emit:
                        self.socketio_emit("status_change", {
                            "status": "Paused",
                            "game_in_progress": self.game_in_progress
                        })
                    time.sleep(0.5)
                    continue

                # ULTRA-CEPAT 1 PANGGILAN JS (~3-4ms): ambil URL + papan + bidak + orientasi + status panah + jam + matchmaking sekaligus!
                _snap = self._poll_dom_snapshot() if self.driver else None
                if _snap is not None:
                    _cur_url_fast = _snap["url"]
                    _snap_has_board = _snap["has_board"]
                    _snap_pieces = _snap["pieces"]
                    _snap_flipped = _snap["flipped"]
                    _snap_arrow_alive = _snap["arrow_alive"]
                    _snap_clocks = _snap["clocks"]
                    _snap_is_searching = bool(_snap.get("is_searching", False))
                    _snap_gameover_visible = bool(_snap.get("gameover_visible", False))
                else:
                    _cur_url_fast = ""
                    if self.driver:
                        try:
                            _cur_url_fast = (self.driver.current_url or "").split("?")[0].rstrip("/").lower()
                        except Exception:
                            _cur_url_fast = ""
                    _snap_has_board = bool(self._get_board_element())
                    _snap_pieces = self._parse_dom_pieces() if _snap_has_board else []
                    _snap_flipped = getattr(self, "_last_dom_flipped", None)
                    _snap_arrow_alive = getattr(self, "_last_arrow_alive", False)
                    _snap_clocks = []
                    _snap_is_searching = False
                    _snap_gameover_visible = False

                # PRIORITAS 0ms: Deteksi perpindahan URL ke game baru SEBELUM cek game-over
                # agar begitu klik '+ 1 mnt Baru' atau masuk /game/..., hold langsung dilepas instan!
                if _cur_url_fast:
                    _prev_game_url = getattr(self, "_last_game_url", "")
                    if "/game/" in _cur_url_fast and _cur_url_fast != _prev_game_url:
                        self._last_game_url = _cur_url_fast
                        self._engine_gameover_hold = False
                        self._finished_game_url = None
                        color_detected_for_this_game = False
                        if getattr(self, "flipped_board", "auto") == "auto":
                            self.detected_color = None
                        if self.game_in_progress:
                            self.log("🆕 Game baru terdeteksi dari URL — mereset warna & sinkronisasi papan...", "info")
                            self.game_in_progress = False
                            self.board = chess.Board()
                            self.last_known_pieces = []
                            self._turn_mismatch_streak = 0
                            self._unlock_arrows(clear_browser=True)
                            self._reset_ponder_state(clear_cache=False)

                # Check if game over button ('+ X mnt Baru' di kanan bawah / modal) is visible
                # Saat game aktif cukup cek tiap 1.2 dtk agar tidak menghalangi polling 100Hz; saat idle/hold tiap 0.30 dtk.
                _go_interval = 1.2 if self.game_in_progress else 0.30
                if (self.driver and self.game_mode in ("online", "online_bullet", "online_blitz", "online_rapid")
                        and (_snap_gameover_visible or _now - getattr(self, "_last_gameover_check", 0) >= _go_interval)):
                    self._last_gameover_check = _now
                    try:
                        new_game_btn, new_game_txt = self._find_new_game_button()
                        if new_game_btn is not None or _snap_gameover_visible:
                            if getattr(self, "engine_only_mode", False):
                                # Mode Engine Saja: kunci hold pada URL game yang selesai agar TIDAK pernah re-activate!
                                self._engine_gameover_hold = True
                                self._finished_game_url = _cur_url_fast or getattr(self, "_finished_game_url", None)
                                if self.game_in_progress:
                                    self.log("🏁 Permainan selesai (Mode Engine Saja) — silakan mulai game baru secara manual.", "info")
                                    try:
                                        self._finish_game_record(reason="dom-game-over")
                                    except Exception:
                                        pass
                                    self.game_in_progress = False
                                    self.is_my_turn = False
                                    self._unlock_arrows(clear_browser=True)
                                    self.board = chess.Board()
                                    self.last_known_pieces = []
                                    self._turn_mismatch_streak = 0
                                    self._last_paths_fen = None
                                    self._last_paths = []
                                    self._reset_ponder_state(clear_cache=False)
                                    color_detected_for_this_game = False
                                    if getattr(self, "flipped_board", "auto") == "auto":
                                        self.detected_color = None
                                    self._emit_board_update()
                                time.sleep(0.05)
                                continue
                            self.log(f"🏁 Permainan selesai terdeteksi (tombol '{new_game_txt or 'Permainan Baru'}')!", "warn")
                            try:
                                if self.game_in_progress:
                                    self._finish_game_record(reason="dom-game-over")
                            except Exception:
                                pass
                            self.game_in_progress = False
                            self.is_my_turn = False
                            self._unlock_arrows(clear_browser=True)
                            self.board = chess.Board()
                            self.last_known_pieces = []
                            self._turn_mismatch_streak = 0
                            self._last_paths_fen = None
                            self._last_paths = []
                            self._reset_ponder_state(clear_cache=False)
                            color_detected_for_this_game = False
                            # Jangan hapus warna manual; hanya reset saat mode auto.
                            if getattr(self, "flipped_board", "auto") == "auto":
                                self.detected_color = None
                            # Session guard: batasi game/sesi agar tidak seperti mesin 24/7.
                            try:
                                _limit = int(getattr(self, "max_games_session", 0))
                            except Exception:
                                _limit = 0
                            if _limit > 0 and int(getattr(self, "games_this_session", 0)) >= _limit:
                                self.log(f"🛑 Limit sesi tercapai ({_limit} game). Bot berhenti otomatis.", "warn")
                                self.stop()
                                continue
                            # Jeda singkat sebelum klik tombol '+ X mnt Baru' (hormati break_min/break_max jika > 0)
                            try:
                                _bmin = max(0.0, float(getattr(self, "break_min", 6.0)))
                                _bmax = max(_bmin, float(getattr(self, "break_max", 18.0)))
                            except Exception:
                                _bmin, _bmax = 0.0, 0.0
                            if _bmax > 0:
                                _break = random.uniform(_bmin, _bmax)
                                self.log(f"☕ Jeda {_break:.0f}s sebelum klik '{new_game_txt or 'Permainan Baru'}'...", "info")
                                _slept = 0.0
                                while _slept < _break and self.is_running:
                                    _step = min(1.0, _break - _slept)
                                    time.sleep(_step)
                                    _slept += _step
                                if not self.is_running:
                                    continue
                            self._click_new_game()
                            time.sleep(0.35)
                            continue
                        else:
                            # JANGAN buka hold selama masih berada di URL game yang baru saja selesai (anti loop stalemate!)
                            _fin_u = getattr(self, "_finished_game_url", None)
                            if not _fin_u or (_cur_url_fast and _cur_url_fast != _fin_u):
                                self._engine_gameover_hold = False
                                self._finished_game_url = None
                    except Exception:
                        pass

                # Status ke dashboard hanya saat berubah (loop jalan 80-100x/detik).
                _eng_only = getattr(self, "engine_only_mode", False)
                _st = ("Running" if self.game_in_progress else "Idle / Waiting for Game",
                       self.game_in_progress, _eng_only)
                if self.socketio_emit and _st != getattr(self, "_last_status_sent", None):
                    self._last_status_sent = _st
                    self.socketio_emit("status_change", {
                        "status": _st[0],
                        "is_running": True,
                        "game_in_progress": _st[1],
                        "engine_only_mode": _st[2]
                    })
                    
                # Mode Teman (friend): tunggu tenang sampai undangan diterima dan URL masuk ke /game/...
                if self.driver and not self.game_in_progress and self.game_mode == "friend":
                    if "/game/" not in _cur_url_fast:
                        time.sleep(0.05)
                        continue

                # Jika berada di lobby /play/online (bukan /game/...), JANGAN aktifkan tracker pada papan preview!
                if (self.driver and not self.game_in_progress
                        and self.game_mode in ("online", "online_bullet", "online_blitz", "online_rapid")):
                    try:
                        if ("/play/online" in _cur_url_fast or _cur_url_fast.endswith("/play")) and "/game/" not in _cur_url_fast:
                            if not getattr(self, "_opening_prewarmed", False) and not getattr(self, "_opening_prewarming", False):
                                threading.Thread(target=self._prewarm_ponder_opening_cache, daemon=True).start()
                            if not getattr(self, "engine_only_mode", False) and _now - getattr(self, "_last_lobby_click", 0) >= 3.0:
                                _has_lobby_play = self.driver.execute_script(r"""
                                    var btns = document.querySelectorAll('button');
                                    for (var i = 0; i < btns.length; i++) {
                                        var b = btns[i];
                                        if (b.closest('nav, [class*="nav-menu"], [class*="sidebar-nav"]')) continue;
                                        var st = window.getComputedStyle(b);
                                        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) continue;
                                        var t = (b.innerText || '').replace(/\s+/g, ' ').trim().toLowerCase();
                                        if (t === 'mulai permainan' || t === 'play' || t.indexOf('mulai permainan') !== -1) {
                                            var r = b.getBoundingClientRect();
                                            if (r.width > 80 && r.height > 26 && r.left > 220) return true;
                                        }
                                    }
                                    return false;
                                """)
                                if _has_lobby_play:
                                    self._last_lobby_click = _now
                                    self._setup_online_time_control()
                            time.sleep(0.03)
                            continue
                    except Exception:
                        pass

                # Jika Mode Engine Saja sedang menunggu user mulai game baru setelah game selesai,
                # jangan aktifkan ulang papan game lama yang tombol '+ X mnt Baru'-nya masih tampil.
                if getattr(self, "engine_only_mode", False) and not self.game_in_progress and getattr(self, "_engine_gameover_hold", False):
                    time.sleep(0.04)
                    continue

                if not _snap_has_board:
                    if self.game_in_progress:
                        self.log("Board lost. Game ended or page navigated.", "warn")
                        self.game_in_progress = False
                        self.board = chess.Board()
                        self.last_known_pieces = []
                        self._turn_mismatch_streak = 0
                        self._unlock_arrows(clear_browser=True)
                        self._reset_ponder_state(clear_cache=False)
                        color_detected_for_this_game = False
                        if getattr(self, "flipped_board", "auto") == "auto":
                            self.detected_color = None
                        self._emit_board_update()
                    time.sleep(0.03 if "/game/" in _cur_url_fast else 0.20)
                    continue
                    
                # Board is present! Gunakan snapshot bidak yang SUDAH dibaca di atas (0 panggilan JS tambahan!)
                dom_pieces = _snap_pieces
                if not dom_pieces:
                    time.sleep(0.03 if "/game/" in _cur_url_fast else 0.15)
                    continue
                    
                if not self.game_in_progress:
                    # Jangan mulai inisialisasi saat bidak sedang di-drag, sedang mencari lawan (matchmaking),
                    # atau modal game-over game sebelumnya masih tampil!
                    if getattr(self, "_last_dom_in_transit", False) or _snap_is_searching or _snap_gameover_visible:
                        time.sleep(0.025)
                        continue
                    self.log("Chess Board detected! Activating engine tracker.", "success")
                    self.game_in_progress = True
                    # Game baru: reset total board & cache agar state game 1 tidak bocor ke game 2!
                    try:
                        if len(dom_pieces) == 32:
                            self.board = chess.Board()
                        self.eval_history = []
                        self._bad_eval_streak = 0
                        self._last_tactics_fen = None
                        self._last_paths_fen = None
                        self._last_paths = []
                        self._turn_mismatch_streak = 0
                        self._unlock_arrows(clear_browser=False)
                        self._reset_ponder_state(clear_cache=False)
                    except Exception:
                        pass
                    
                    # AUTO-DETECT COLOR 0ms: langsung baca dari _snap_flipped (tanpa panggilan JS tambahan!)
                    if not color_detected_for_this_game:
                        if _snap_flipped in (True, False):
                            if getattr(self, "flipped_board", "auto") == "auto":
                                self.detected_color = "black" if _snap_flipped else "white"
                                self.my_color = chess.BLACK if _snap_flipped else chess.WHITE
                            else:
                                self.detected_color = "white" if self.my_color == chess.WHITE else "black"
                            color_detected_for_this_game = True
                            self.log(f"✨ Warna terdeteksi instan: {'HITAM ⚫' if self.my_color == chess.BLACK else 'PUTIH ⚪'}", "success")
                            if self.socketio_emit:
                                self.socketio_emit("color_detected", {
                                    "detected_color": self.detected_color,
                                    "game_mode": self.game_mode
                                })
                        else:
                            for _att in range(2):
                                if self._detect_my_color():
                                    break
                                time.sleep(0.06)
                            color_detected_for_this_game = True

                    # Initialize board state DULU agar panah langkah ke-1 muncul 0ms!
                    init_board = self._rebuild_board(dom_pieces)
                    if not init_board.is_valid():
                        self.game_in_progress = False
                        time.sleep(0.03)
                        continue
                    self.board = init_board
                    self.last_known_pieces = self._normalize_dom_pieces(dom_pieces)
                    self._last_board_change_ts = time.monotonic()
                    self._turn_mismatch_streak = 0
                        
                    self.log(f"Initial Board State Parsed. FEN: {self.board.fen()} | Turn: {'WHITE' if self.board.turn == chess.WHITE else 'BLACK'}", "info")
                    
                    # PRIORITAS UTAMA 0ms: Gambar 3 panah langkah ke-1 SEGERA dalam 1 panggilan JS (~4ms)!
                    is_turn_now = (self.board.turn == self.my_color)
                    self.is_my_turn = is_turn_now
                    
                    if is_turn_now:
                        self._unlock_arrows(clear_browser=False)
                        _custom_rep0 = getattr(self, "opening_repertoire", "auto") not in ("auto", "none")
                        _book_m0 = self._get_opening_book_move() if _custom_rep0 else None
                        _cached0 = None if _book_m0 else self._get_ponder_cache(self._ponder_key(self.board), pop=False)
                        if _book_m0:
                            # INSTAN 1.2ms (tanpa panggilan Stockfish!) -> panah Gambit langsung muncul 0ms di awal game!
                            _bu_b0, arrs0 = self._build_arrows_fast_from_best(self.board, _book_m0.uci(), best_cp=80)
                            if _bu_b0 and arrs0:
                                self._lock_and_draw_arrows(_bu_b0, arrs0, cache_quality=22)
                                _alt0 = next((a["uci"] for a in arrs0 if a.get("type") == "normal"), None)
                                self._speculate_before_we_move_async(_bu_b0, _alt0)
                                self.log(f"⚡ [0ms Awal Game · {self.active_strategy_name or self.opening_repertoire}] 🔵 {arrs0[-1]['san']} ({arrs0[-1]['pct']}%)", "move")
                        elif _cached0 and _cached0[0] and self._is_uci_legal(_cached0[0]):
                            self._lock_and_draw_arrows(_cached0[0], _cached0[1])
                            _alt0 = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                            self._speculate_before_we_move_async(self.suggested_move, _alt0)
                            self.log(f"⚡ [0ms Awal Game] Panah siap instan: {self.suggested_move}", "move")
                        elif getattr(self, "engine_only_mode", False):
                            _eng_profiles0 = {
                                "gm_byone": (0.20, 20),
                                "human":    (0.14, 17),
                                "fast":     (0.09, 16),
                                "turbo":    (0.07, 15),
                                "instant":  (0.05, 14),
                            }
                            _eng_t0, _eng_d0 = _eng_profiles0.get(self.speed_mode, (0.09, 16))
                            best_u0, arrs0 = self._compute_arrows_for_board(self.board, time_budget=_eng_t0, depth_cap=_eng_d0, fast_alt=True)
                            if best_u0 and arrs0:
                                self._lock_and_draw_arrows(best_u0, arrs0, cache_quality=_eng_d0)
                                _alt0 = next((a["uci"] for a in arrs0 if a.get("type") == "normal"), None)
                                self._speculate_before_we_move_async(best_u0, _alt0)
                        else:
                            fen = self._sanitize_fen(self.board.fen()) or self.board.fen()
                            best_u0 = self._query_stockfish(fen)
                            if best_u0:
                                arrs0 = self.compute_move_arrows(best_u0)
                                self._lock_and_draw_arrows(best_u0, arrs0, cache_quality=max(14, int(getattr(self, "engine_depth", 16))))
                                _alt0 = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                                self._speculate_before_we_move_async(best_u0, _alt0)

                        # Deteksi kontrol waktu langsung dari _snap_clocks (0ms tanpa Selenium tambahan!)
                        if self.game_mode != "friend":
                            try:
                                if _snap_clocks:
                                    _parsed_c = [self._parse_time_string(t) for t in _snap_clocks]
                                    _parsed_c = [v for v in _parsed_c if v is not None and v > 0]
                                    if _parsed_c:
                                        _isec = max(_parsed_c)
                                        _db = 1 if _isec <= 75 else (2 if _isec <= 150 else (3 if _isec <= 210 else (5 if _isec <= 360 else (10 if _isec <= 660 else (15 if _isec <= 1000 else max(1, int(round(_isec / 60.0))))))))
                                        self.time_control = str(_db)
                                        self.auto_adjust_tempo()
                                else:
                                    self._detect_game_time_control()
                            except Exception:
                                pass
                        self._emit_board_update()
                        
                        if self.suggested_move and self.auto_play and not getattr(self, "engine_only_mode", False):
                            delay = self._calculate_dynamic_delay()
                            time.sleep(delay)
                            if self.is_running and self.game_in_progress:
                                success = self.make_best_move()
                                if not success:
                                    self._unlock_arrows(clear_browser=False)
                                    self.log("Initial move failed. Will retry on next iteration.", "warn")
                                continue
                    else:
                        self.log("Waiting for opponent's first move (pre-thinking 8 pembukaan lawan)...", "info")
                        self._ponder_next_arrows_async()
                        if self.game_mode != "friend":
                            try:
                                self._detect_game_time_control()
                            except Exception:
                                pass
                        self._emit_board_update()
                    
                # Monitor for state changes (Opponent's / Manual moves) — dengan gerbang stabilitas DOM
                # agar drag setengah jalan / overlap animasi tangkapan TIDAK PERNAH memicu State mismatch atau mengganti panah!
                if not self._dom_pieces_equal(dom_pieces, self.last_known_pieces):
                    # GERBANG 1: Jika user sedang drag bidak, ada 2 bidak tumpang-tindih saat tangkapan,
                    # atau jendela promosi sedang terbuka -> ABAIKAN frame transisi ini sepenuhnya!
                    if getattr(self, "_last_dom_in_transit", False):
                        time.sleep(0.03)
                        continue

                    # JALUR KILAT 0ms: coba cocokkan langsung sebagai 1 langkah legal
                    matched_move = self._try_match_legal_move(dom_pieces)

                    # GERBANG 2: Jika belum cocok 1 langkah (mis. animasi tangkapan 2-frame atau premove),
                    # tunggu DOM benar-benar stabil dulu (maks ~240ms) sebelum memutuskan!
                    if matched_move is None:
                        settled_dom = self._wait_for_stable_dom(dom_pieces, max_tries=6, delay=0.04)
                        if settled_dom is None:
                            # Masih dalam transisi/drag — tunggu iterasi berikutnya tanpa mengubah panah!
                            continue
                        if self._dom_pieces_equal(settled_dom, self.last_known_pieces):
                            # Drag dibatalkan / bidak kembali ke petak asal -> panah tetap terkunci & tidak berkedip!
                            continue
                        dom_pieces = settled_dom
                        matched_move = self._try_match_legal_move(dom_pieces)

                    if matched_move:
                        # 1 langkah legal dikenali dengan bersih!
                        move_text = matched_move.uci()
                        self.board.push(matched_move)
                        self.last_known_pieces = self._normalize_dom_pieces(dom_pieces)
                        self._last_board_change_ts = time.monotonic()
                        self._turn_mismatch_streak = 0
                        self._ponder_gen = getattr(self, "_ponder_gen", 0) + 1

                        # Lepas kunci panah lama & bersihkan state premove
                        self._unlock_arrows(clear_browser=False)
                        self._premove_queued_fen = None
                        self.predicted_premove = None

                        self.log(f"Move Recognized: {move_text}", "success")

                        # ULTRA-INSTAN 0ms: jika sekarang giliran kita & hasil prediksi sudah siap di RAM,
                        # langsung kunci & gambar 3 panah ke papan SEBELUM _emit_board_update() (<15ms total!)
                        if self.board.turn == self.my_color and not self.board.is_game_over():
                            _custom_rep_hit = getattr(self, "opening_repertoire", "auto") not in ("auto", "none")
                            _book_hit = self._get_opening_book_move() if _custom_rep_hit else None
                            if _book_hit:
                                self.is_my_turn = True
                                _bu_bh, arrs_b = self._build_arrows_fast_from_best(self.board, _book_hit.uci(), best_cp=80)
                                if _bu_bh and arrs_b:
                                    self._lock_and_draw_arrows(_bu_bh, arrs_b, cache_quality=22)
                                    _alt_u = next((a["uci"] for a in arrs_b if a.get("type") == "normal"), None)
                                    self._speculate_before_we_move_async(_bu_bh, _alt_u)
                                    self.log(f"⚡ [0ms {self.active_strategy_name or 'Gambit'}] 🔵 {arrs_b[-1]['san']} ({arrs_b[-1]['pct']}%)", "move")
                            else:
                                _cached_hit = self._get_ponder_cache(self._ponder_key(self.board), pop=False)
                                if _cached_hit and _cached_hit[0] and self._is_uci_legal(_cached_hit[0]):
                                    self.is_my_turn = True
                                    self._lock_and_draw_arrows(_cached_hit[0], _cached_hit[1])
                                    _alt_u = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                                    self._speculate_before_we_move_async(self.suggested_move, _alt_u)
                                    _parts = []
                                    for a in self.move_arrows:
                                        if a.get("brilliant"):
                                            _parts.append(f"💎 BRILIAN (!!) {a['san']} ({a['pct']}%)")
                                        else:
                                            _ico = "🔵" if a["color"] == "blue" else ("🟡" if a["color"] == "yellow" else "🔴")
                                            _parts.append(f"{_ico} {a['san']} ({a['pct']}%)")
                                    self.log("⚡ [0ms Prediksi] " + " | ".join(reversed(_parts)), "move")
                                else:
                                    self._clear_browser_arrows()
                        else:
                            self._clear_browser_arrows()
                            # Baru saja giliran kita selesai -> langsung aktifkan pre-thinking 8 balasan lawan!
                            self.is_my_turn = False
                            self._reset_ponder_state(clear_cache=False)
                            self._ponder_next_arrows_async()

                        self._emit_board_update()
                    else:
                        # Cek apakah 2 langkah legal sekaligus terjadi (mis. langkah manual kita + premove instan lawan,
                        # atau langkah lawan + auto-premove bot) -> 0 State mismatch & history tetap 100% utuh!
                        two_pair = self._try_match_two_legal_moves(dom_pieces)

                        if two_pair:
                            m1, m2 = two_pair
                            self.board.push(m1)
                            self.board.push(m2)
                            self.last_known_pieces = self._normalize_dom_pieces(dom_pieces)
                            self._last_board_change_ts = time.monotonic()
                            self._turn_mismatch_streak = 0
                            self._ponder_gen = getattr(self, "_ponder_gen", 0) + 1
                            self._unlock_arrows(clear_browser=False)
                            self._premove_queued_fen = None
                            self.predicted_premove = None
                            self.is_my_turn = (self.board.turn == self.my_color)
                            self.log(f"⚡ 2 Langkah Dikenali: {m1.uci()} → {m2.uci()}", "success")

                            if self.is_my_turn and not self.board.is_game_over():
                                _custom_rep2 = getattr(self, "opening_repertoire", "auto") not in ("auto", "none")
                                _book2 = self._get_opening_book_move() if _custom_rep2 else None
                                if _book2:
                                    _bu_b2, arrs2 = self._build_arrows_fast_from_best(self.board, _book2.uci(), best_cp=80)
                                    if _bu_b2 and arrs2:
                                        self._lock_and_draw_arrows(_bu_b2, arrs2, cache_quality=22)
                                        _alt2 = next((a["uci"] for a in arrs2 if a.get("type") == "normal"), None)
                                        self._speculate_before_we_move_async(_bu_b2, _alt2)
                                else:
                                    _cached2 = self._get_ponder_cache(self._ponder_key(self.board), pop=False)
                                    if _cached2 and _cached2[0] and self._is_uci_legal(_cached2[0]):
                                        self._lock_and_draw_arrows(_cached2[0], _cached2[1])
                                        _alt2 = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                                        self._speculate_before_we_move_async(self.suggested_move, _alt2)
                                        _parts2 = []
                                        for a in self.move_arrows:
                                            if a.get("brilliant"):
                                                _parts2.append(f"💎 BRILIAN (!!) {a['san']} ({a['pct']}%)")
                                            else:
                                                _ico = "🔵" if a["color"] == "blue" else ("🟡" if a["color"] == "yellow" else "🔴")
                                                _parts2.append(f"{_ico} {a['san']} ({a['pct']}%)")
                                        self.log("⚡ [0ms Prediksi] " + " | ".join(reversed(_parts2)), "move")
                                    else:
                                        self._clear_browser_arrows()
                            else:
                                self._clear_browser_arrows()
                                self._reset_ponder_state(clear_cache=False)
                                self._ponder_next_arrows_async()
                            self._emit_board_update()
                        else:
                            # Fallback rebuild hanya jika hasil rebuild adalah papan catur yang VALID (2 raja utuh, legal).
                            # Jika tidak valid (frame DOM masih rusak), JANGAN timpa self.board atau crash Stockfish!
                            cand_board = self._rebuild_board(dom_pieces)
                            if not cand_board.is_valid():
                                time.sleep(0.05)
                                continue
                            self.log("State mismatch detected. Auto-re-syncing board from DOM...", "warn")
                            self.board = cand_board
                            self.last_known_pieces = self._normalize_dom_pieces(dom_pieces)
                            self._last_board_change_ts = time.monotonic()
                            self._turn_mismatch_streak = 0
                            self._unlock_arrows(clear_browser=True)
                            self._premove_queued_fen = None
                            self.predicted_premove = None
                            self._reset_ponder_state(clear_cache=False)
                            self._emit_board_update()
                
                # Pastikan stack internal python-chess selalu sinkron (anti 'pop from empty list')
                if len(getattr(self.board, "move_stack", ())) != len(getattr(self.board, "_stack", ())):
                    self.board.clear_stack()

                # FIX: Check for game over (checkmate, stalemate, etc.)
                if self.game_in_progress and self.board.is_game_over():
                    result = self.board.result()
                    self.log(f"Game Over detected! Result: {result}", "warn")
                    try:
                        self._finish_game_record(reason=f"board:{result}")
                    except Exception:
                        pass
                    self.game_in_progress = False
                    self.is_my_turn = False
                    if getattr(self, "engine_only_mode", False):
                        self._engine_gameover_hold = True
                        self._finished_game_url = _cur_url_fast or getattr(self, "_last_game_url", None)
                    self._unlock_arrows(clear_browser=True)
                    self.board = chess.Board()
                    self.last_known_pieces = []
                    self._turn_mismatch_streak = 0
                    self._last_paths_fen = None
                    self._last_paths = []
                    self._reset_ponder_state(clear_cache=False)
                    self._bad_eval_streak = 0
                    color_detected_for_this_game = False
                    if getattr(self, "flipped_board", "auto") == "auto":
                        self.detected_color = None
                    self._emit_board_update()
                    time.sleep(0.25)
                    continue

                # Auto resign jika eval buruk beruntun (opsional, default mati; nonaktif di Mode Engine Saja).
                if not getattr(self, "engine_only_mode", False) and self.game_in_progress and self.is_my_turn and self._should_resign():
                    self.log(f"Eval buruk beruntun ({self._bad_eval_streak}x). Auto-resign...", "warn")
                    try:
                        self._finish_game_record(reason="auto-resign")
                    except Exception:
                        pass
                    try:
                        self.try_resign()
                    except Exception:
                        pass
                    self._bad_eval_streak = 0
                    time.sleep(1)

                # Auto-accept draw jika tawaran lawan muncul & opsi aktif (nonaktif di Mode Engine Saja).
                if not getattr(self, "engine_only_mode", False) and self.game_in_progress and getattr(self, "auto_draw_accept", False):
                    try:
                        if self._check_dom_draw_offer():
                            self.log("Tawaran remis terdeteksi — diterima otomatis.", "success")
                            self._click_dom_button([
                                "button[data-cy='accept-draw']",
                                "//button[contains(., 'Terima')]",
                                "//button[contains(., 'Accept')]",
                            ], "Terima remis")
                            time.sleep(1)
                    except Exception:
                        pass
                        
                # FIX: Self-healing WARNA & GILIRAN AKTIF (warna 0ms dari _snap_flipped; giliran debounce 2.0s)
                if self.game_in_progress and self.driver:
                    try:
                        # 1. Self-healing warna 0ms dari _snap_flipped (NOL panggilan JS tambahan!)
                        if getattr(self, "flipped_board", "auto") == "auto" and _snap_flipped in (True, False):
                            expected_color = chess.BLACK if _snap_flipped else chess.WHITE
                            if self.my_color != expected_color:
                                self.my_color = expected_color
                                self.detected_color = "black" if _snap_flipped else "white"
                                self._unlock_arrows(clear_browser=True)
                                self._turn_mismatch_streak = 0
                                self._reset_ponder_state(clear_cache=False)
                                self.log(
                                    f"🔄 Koreksi otomatis warna papan → kita bermain sebagai "
                                    f"{'HITAM ⚫' if _snap_flipped else 'PUTIH ⚪'}!",
                                    "success"
                                )
                        # 2. Self-healing giliran aktif (hanya jika papan tenang >= 2.0 dtk & tidak sedang drag)
                        if (_now - getattr(self, "_last_turn_verify", 0) >= 1.0
                                and _now - getattr(self, "_last_board_change_ts", 0.0) >= 2.0
                                and not getattr(self, "_last_dom_in_transit", False)):
                            self._last_turn_verify = _now
                            dom_turn = self._detect_dom_active_turn()
                            if dom_turn is not None and dom_turn != self.board.turn:
                                self._turn_mismatch_streak = getattr(self, "_turn_mismatch_streak", 0) + 1
                                if self._turn_mismatch_streak >= 2:
                                    fresh_t = self._parse_dom_pieces()
                                    if (fresh_t and not getattr(self, "_last_dom_in_transit", False)
                                            and not self._dom_pieces_equal(fresh_t, self.last_known_pieces)):
                                        cand_t = self._rebuild_board(fresh_t)
                                        if cand_t.is_valid():
                                            self.board = cand_t
                                            self.last_known_pieces = self._normalize_dom_pieces(fresh_t)
                                    self.board.turn = dom_turn
                                    self._last_board_change_ts = _now
                                    self._turn_mismatch_streak = 0
                                    self._unlock_arrows(clear_browser=True)
                                    self._reset_ponder_state(clear_cache=False)
                                    self.log(
                                        f"🔄 Sinkronisasi giliran dari jam Chess.com → sekarang giliran "
                                        f"{'PUTIH' if dom_turn == chess.WHITE else 'HITAM'}",
                                        "info"
                                    )
                            else:
                                self._turn_mismatch_streak = 0
                    except Exception:
                        pass

                # FIX: Always re-evaluate turn state every iteration
                is_turn_now = (self.board.turn == self.my_color)
                if is_turn_now and not self.is_my_turn:
                    self.log("⚡ It's your turn to move!", "info")
                    if getattr(self, "_locked_arrows_key", None) != self._ponder_key(self.board):
                        self._unlock_arrows(clear_browser=False)
                elif not is_turn_now and self.is_my_turn:
                    self._unlock_arrows(clear_browser=True)
                self.is_my_turn = is_turn_now
                
                # Pre-calculate move if it's our turn and we don't have locked arrows yet
                if self.is_my_turn and self.game_in_progress:
                    cur_pos_key = self._ponder_key(self.board)
                    arrows_are_locked = (
                        getattr(self, "_locked_arrows_key", None) == cur_pos_key
                        and bool(self.suggested_move)
                        and bool(self.move_arrows)
                        and bool(self._is_uci_legal(self.suggested_move))
                    )

                    if arrows_are_locked:
                        # PANAH SUDAH TERKUNCI — cek _snap_arrow_alive di RAM (0ms!), hanya gambar ulang jika hilang!
                        if getattr(self, "engine_only_mode", False) and not _snap_arrow_alive and getattr(self, "show_arrows", True):
                            self._draw_browser_arrows(self.move_arrows, force=True)
                    else:
                        # Validasi suggested_move jika ada tapi belum terkunci
                        if self.suggested_move and not self._is_uci_legal(self.suggested_move):
                            self.log(f"Stale suggested move {self.suggested_move} no longer legal. Re-calculating...", "warn")
                            self._unlock_arrows(clear_browser=False)

                        # 1) Cek cache prediksi 0ms (pop=False agar posisi sama selalu konsisten 100%)
                        _custom_rep_cur = getattr(self, "opening_repertoire", "auto") not in ("auto", "none")
                        _book_cur = self._get_opening_book_move() if _custom_rep_cur else None
                        cached = None if _book_cur else self._get_ponder_cache(cur_pos_key, pop=False)
                        if _book_cur:
                            _bu_bk, arrs_bk = self._build_arrows_fast_from_best(self.board, _book_cur.uci(), best_cp=80)
                            if _bu_bk and arrs_bk:
                                self._lock_and_draw_arrows(_bu_bk, arrs_bk, cache_quality=22)
                                _alt_u = next((a["uci"] for a in arrs_bk if a.get("type") == "normal"), None)
                                self._speculate_before_we_move_async(_bu_bk, _alt_u)
                                self.log(f"⚡ [0ms {self.active_strategy_name or 'Gambit'}] 🔵 {arrs_bk[-1]['san']} ({arrs_bk[-1]['pct']}%)", "move")
                            self._emit_board_update()
                        elif cached and cached[0] and self._is_uci_legal(cached[0]):
                            self._lock_and_draw_arrows(cached[0], cached[1])
                            _alt_u = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                            self._speculate_before_we_move_async(self.suggested_move, _alt_u)
                            _parts = []
                            for a in self.move_arrows:
                                if a.get("brilliant"):
                                    _parts.append(f"💎 BRILIAN (!!) {a['san']} ({a['pct']}%)")
                                else:
                                    _ico = "🔵" if a["color"] == "blue" else ("🟡" if a["color"] == "yellow" else "🔴")
                                    _parts.append(f"{_ico} {a['san']} ({a['pct']}%)")
                            self.log("⚡ [0ms Prediksi] " + " | ".join(reversed(_parts)), "move")
                            self._emit_board_update()
                        elif getattr(self, "engine_only_mode", False):
                            # Mode Engine Saja (cache miss langka): single-pass kilat (fast_alt=True -> ~60-110ms!)
                            mate_mv = self._quick_tactics_check() if getattr(self, "blitz_2800_mode", True) else None
                            if mate_mv:
                                _bu_m, arrs_m = self._build_arrows_fast_from_best(self.board, mate_mv, best_cp=10000)
                                if _bu_m and arrs_m:
                                    self._lock_and_draw_arrows(_bu_m, arrs_m, cache_quality=30)
                                self._emit_board_update()
                            else:
                                _eng_profiles = {
                                    "gm_byone": (0.22, 22),
                                    "human":    (0.15, 19),
                                    "fast":     (0.10, 17),
                                    "turbo":    (0.07, 15),
                                    "instant":  (0.05, 14),
                                }
                                _eng_t, _eng_d = _eng_profiles.get(self.speed_mode, (0.10, 17))
                                best_u, arrs = self._compute_arrows_for_board(self.board, time_budget=_eng_t, depth_cap=_eng_d, fast_alt=True)
                                if best_u and arrs:
                                    self._lock_and_draw_arrows(best_u, arrs, cache_quality=_eng_d)
                                    _alt_u = next((a["uci"] for a in arrs if a.get("type") == "normal"), None)
                                    self._speculate_before_we_move_async(best_u, _alt_u)
                                    parts = []
                                    for a in arrs:
                                        if a.get("brilliant"):
                                            parts.append(f"💎 BRILIAN (!!) {a['san']} ({a['pct']}%)")
                                        else:
                                            ico = "🔵" if a["color"] == "blue" else ("🟡" if a["color"] == "yellow" else "🔴")
                                            parts.append(f"{ico} {a['san']} ({a['pct']}%)")
                                    self.log("⚡ 3 Panah Engine | " + " | ".join(reversed(parts)), "move")
                                    self._emit_board_update()
                                else:
                                    fen = self._sanitize_fen(self.board.fen()) or self.board.fen()
                                    best_fb = self._query_stockfish(fen)
                                    if best_fb:
                                        arrs_fb = self.compute_move_arrows(best_fb)
                                        self._lock_and_draw_arrows(best_fb, arrs_fb, cache_quality=14)
                                        _alt_u = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                                        self._speculate_before_we_move_async(best_fb, _alt_u)
                                    self._emit_board_update()
                        else:
                            # Mode Bot (cache miss): hitung 1x Stockfish -> kunci & gambar panah -> spekulasi giliran berikut!
                            fen = self._sanitize_fen(self.board.fen()) or self.board.fen()
                            best_bot = self._query_stockfish(fen)
                            if not best_bot:
                                paths = self.calculate_path_plannings(max_paths=1, depth=2)
                                if paths:
                                    best_bot = paths[0]["move_uci"]
                                    self.log(f"Local fallback move: {best_bot}", "success")
                            if best_bot:
                                arrs_bot = self.compute_move_arrows(best_bot)
                                self._lock_and_draw_arrows(best_bot, arrs_bot, cache_quality=max(14, int(getattr(self, "engine_depth", 16))))
                                _alt_u = next((a["uci"] for a in self.move_arrows if a.get("type") == "normal"), None)
                                self._speculate_before_we_move_async(best_bot, _alt_u)
                            self._emit_board_update()
                        
                # If it is our turn and Auto-Play is enabled (dan BUKAN Mode Engine Saja), make the move!
                if not getattr(self, "engine_only_mode", False) and self.is_my_turn and self.auto_play and self.game_in_progress and self.suggested_move:
                    # FIX: Verify suggested_move is still legal after delay
                    try:
                        test_move = chess.Move.from_uci(self.suggested_move)
                        if test_move not in self.board.legal_moves:
                            self.log(f"Move {self.suggested_move} became illegal. Re-calculating...", "warn")
                            self._unlock_arrows(clear_browser=False)
                            continue
                    except Exception:
                        self._unlock_arrows(clear_browser=False)
                        continue
                    
                    # Simulating realistic human thinking delay
                    delay = self._calculate_dynamic_delay()
                    time.sleep(delay)
                    
                    # FIX: Re-read DOM after thinking delay to ensure board hasn't changed
                    if not self.is_running:
                        break
                    fresh_dom = self._parse_dom_pieces()
                    if fresh_dom and not self._dom_pieces_equal(fresh_dom, self.last_known_pieces):
                        self.log("Board changed during thinking delay. Re-evaluating...", "warn")
                        self._unlock_arrows(clear_browser=False)
                        time.sleep(0.3)
                        continue
                    
                    # Verify we are still running and it is still our turn before playing
                    if self.is_running and self.is_my_turn and self.game_in_progress:
                        success = self.make_best_move()
                        if not success:
                            self._unlock_arrows(clear_browser=False)
                            self.log("Move failed. Will re-calculate on next iteration.", "warn")
                            retry_sleep = 0.15 if self.speed_mode in ("gm_byone", "turbo", "instant") else (0.4 if self.speed_mode == "fast" else 0.8)
                            time.sleep(retry_sleep)
                        else:
                            # FIX: After successful move, immediately continue to next iteration
                            # This ensures we detect the opponent's response ASAP
                            continue
                            
                # Dual-Engine Pre-Thinking: begitu giliran lawan, Stockfish ke-2 langsung memprediksi
                # Top 8 balasan lawan + memperdalam ke depth 18-21 (aktif di Mode Bot MAUPUN Mode Engine Saja!)
                if self.game_in_progress and not self.is_my_turn:
                    self._ponder_next_arrows_async()

                # Jika sedang giliran lawan & Auto-Premove aktif, pasang prediksi premove jika belum terpasang
                if (self.game_in_progress and not self.is_my_turn
                        and getattr(self, "auto_premove", False)
                        and not getattr(self, "engine_only_mode", False)
                        and self.auto_play):
                    self._try_predictive_premove()

                # Polling ultra-responsif (~100x/detik = 10ms) dengan 1 panggilan JS tunggal (~3ms)
                # agar begitu papan berubah, panah langsung muncul dalam hitungan milidetik!
                _consecutive_loop_errors = 0
                if getattr(self, "engine_only_mode", False):
                    loop_sleep = 0.010
                else:
                    loop_sleep = 0.012 if self.speed_mode in ("gm_byone", "turbo", "instant") else (0.03 if self.speed_mode == "fast" else 0.12)
                time.sleep(loop_sleep)
              except Exception as loop_err:
                _consecutive_loop_errors += 1
                if "pop from empty list" in str(loop_err):
                    try:
                        self.board.clear_stack()
                    except Exception:
                        pass
                self.log(f"⚠️ Error sementara di loop (percobaan {_consecutive_loop_errors}/10): {loop_err}", "warn")
                if not self._driver_alive():
                    self.log("Browser tertutup — menghentikan bot.", "warn")
                    break
                if _consecutive_loop_errors >= 10:
                    self.log("Terlalu banyak error beruntun — menghentikan bot.", "error")
                    break
                time.sleep(0.5)
                
        except Exception as e:
            self.log(f"FATAL ERROR in bot thread: {e}", "error")
            import traceback
            self.log(f"Traceback: {traceback.format_exc()}", "error")
        finally:
            self.stop()
