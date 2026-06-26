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
import requests
import chess

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import NoSuchElementException, TimeoutException

try:
    import undetected_chromedriver as uc
    UC_AVAILABLE = True
except ImportError:
    UC_AVAILABLE = False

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
        self.min_delay = 1.0  # seconds
        self.max_delay = 3.0  # seconds
        self.engine_depth = 12
        self.flipped_board = "auto"  # "auto", "yes", "no"
        self.game_mode = "online"  # Default mode is now online play
        self.time_control = "5"  # Default online time control: 5 minutes
        self.detected_color = None  # Will be set after auto-detection: "white" or "black"
        self.speed_mode = "human"  # "human", "fast", "turbo", "instant"
        self.target_elo = 0
        self.current_elo = 0
        self.last_logged_elo = None
        
        self.board = chess.Board()
        self.last_known_pieces = []
        self.is_my_turn = False
        self.game_in_progress = False
        self.suggested_move = None
        self.is_paused = False
        self.logs = []
        self.current_speed_factor = 1.0

        # Technique-related states
        self.techniques_markdown = ""
        self.learned_openings = []
        self.learned_piece_values = {}
        self.learned_heuristics = {}
        self.learned_concepts = []  # List of recognized strategy concepts from the MD
        self.active_piece_values = PIECE_VALUES.copy()
        
        # Try to load existing techniques.md if present
        if os.path.exists("techniques.md"):
            try:
                with open("techniques.md", "r", encoding="utf-8") as f:
                    self.load_techniques_from_markdown(f.read())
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

    def _get_opening_book_move(self):
        """Match current game position against learned openings and return the next book move."""
        if not hasattr(self, 'learned_openings') or not self.learned_openings:
            return None
            
        # Get the history of moves in the current game as SAN
        game_history_san = []
        temp_board = chess.Board()
        for m in self.board.move_stack:
            game_history_san.append(temp_board.san(m))
            temp_board.push(m)
            
        num_past_moves = len(game_history_san)
        import re
        
        # Find the longest matching opening (prefer deeper book lines)
        best_match = None
        best_depth = 0
        
        for opening in self.learned_openings:
            moves = opening["moves"]
            if len(moves) > num_past_moves:
                match = True
                for i in range(num_past_moves):
                    m1 = re.sub(r'[+#?!]', '', game_history_san[i])
                    m2 = re.sub(r'[+#?!]', '', moves[i])
                    if m1 != m2:
                        match = False
                        break
                if match and len(moves) > best_depth:
                    next_move_san = moves[num_past_moves]
                    try:
                        move = self.board.parse_san(next_move_san)
                        if move in self.board.legal_moves:
                            best_match = (move, opening["name"])
                            best_depth = len(moves)
                    except Exception:
                        pass
        
        if best_match:
            move, name = best_match
            self.log(f"📖 Opening Book [{name}]: langkah selanjutnya = {self.board.san(move)}", "info")
            return move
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

    def auto_adjust_tempo(self):
        """
        Automatically adjusts playing tempo (speed_mode, min_delay, max_delay, engine_depth)
        based on the selected time_control.
        """
        tc = self.time_control.strip().lower()
        
        # Check daily game (e.g. "1d", "3d")
        if "d" in tc:
            self.speed_mode = "human"
            self.min_delay = 3.0
            self.max_delay = 10.0
            self.engine_depth = 18
            self.log("Tempo Otomatis: Harian (Daily) -> Mode=Human, Delay=3.0-10.0s, Depth=18", "success")
            return

        base_minutes = 5.0  # Default fallback to 5 minutes Blitz
        try:
            if "|" in tc:
                parts = tc.split("|")
                base_minutes = float(parts[0])
            else:
                base_minutes = float(tc)
        except Exception:
            base_minutes = 5.0

        if base_minutes <= 2.0:
            # Bullet
            self.speed_mode = "turbo"
            self.min_delay = 0.05
            self.max_delay = 0.20
            self.engine_depth = 10
            self.log(f"Tempo Otomatis: Peluru (Bullet) -> Mode=Turbo, Delay={self.min_delay}-{self.max_delay}s, Depth={self.engine_depth}", "success")
        elif base_minutes <= 5.0:
            # Blitz
            self.speed_mode = "fast"
            self.min_delay = 0.2
            self.max_delay = 0.8
            self.engine_depth = 12
            self.log(f"Tempo Otomatis: Kilat (Blitz) -> Mode=Fast, Delay={self.min_delay}-{self.max_delay}s, Depth={self.engine_depth}", "success")
        else:
            # Rapid or classic
            self.speed_mode = "human"
            self.min_delay = 1.0
            self.max_delay = 3.0
            self.engine_depth = 14
            self.log(f"Tempo Otomatis: Cepat (Rapid) -> Mode=Human, Delay={self.min_delay}-{self.max_delay}s, Depth={self.engine_depth}", "success")

    def set_config(self, config):
        """Update configurations dynamically from Flask app."""
        if "my_color" in config:
            self.my_color = chess.WHITE if config["my_color"] == "white" else chess.BLACK
        if "auto_play" in config:
            self.auto_play = bool(config["auto_play"])
        if "min_delay" in config:
            self.min_delay = float(config["min_delay"])
        if "max_delay" in config:
            self.max_delay = float(config["max_delay"])
        if "engine_depth" in config:
            self.engine_depth = int(config["engine_depth"])
        if "flipped_board" in config:
            self.flipped_board = config["flipped_board"]
        if "game_mode" in config:
            self.game_mode = config["game_mode"]
        if "time_control" in config:
            self.time_control = str(config["time_control"])
            self.auto_adjust_tempo()
        if "speed_mode" in config:
            self.speed_mode = str(config["speed_mode"])
        if "target_elo" in config:
            try:
                self.target_elo = int(config["target_elo"])
            except (ValueError, TypeError):
                self.target_elo = 0
            
        self.log(f"Configuration updated: Mode={GAME_MODE_LABELS.get(self.game_mode, self.game_mode)}, TimeControl={self.time_control}, Auto={self.auto_play}, Target ELO={self.target_elo}, Delay={self.min_delay}-{self.max_delay}s, Depth={self.engine_depth}, SpeedMode={self.speed_mode}", "info")
        if self.game_in_progress or self.driver:
            self._emit_board_update()

    def start(self):
        """Launch the automation bot in a background thread."""
        if self.is_running:
            self.log("Bot is already running.", "warn")
            return
        
        self.auto_adjust_tempo() # Apply dynamic settings on start
        self.is_running = True
        self.is_paused = False
        self.logs = []
        self.board = chess.Board()
        self.last_known_pieces = []
        self.is_my_turn = False
        self.game_in_progress = False
        self.detected_color = None
        self.current_elo = 0
        self.last_logged_elo = None
        
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        mode_label = GAME_MODE_LABELS.get(self.game_mode, self.game_mode)
        self.log(f"Chess Bot engine started in mode: {mode_label}", "success")

    def stop(self):
        """Stop the bot and close the browser."""
        self.is_running = False
        if self.driver:
            self.log("Closing browser...", "info")
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        self.log("Chess Bot engine stopped.", "warn")
        if self.socketio_emit:
            self.socketio_emit("status_change", {"status": "Stopped", "game_in_progress": False})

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
                    import subprocess
                    cmd = f'powershell -Command "(Get-Item \'{path}\').VersionInfo.ProductVersion"'
                    res = subprocess.check_output(cmd, shell=True).decode().strip()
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

    def _build_driver(self):
        """Build Chrome WebDriver with anti-bot bypass options."""
        self.log("Initializing WebDriver...", "info")
        profile_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chrome_profile")
        if not os.path.exists(profile_path):
            try:
                os.makedirs(profile_path)
            except Exception:
                pass
                
        if UC_AVAILABLE:
            self.log("Using undetected-chromedriver to bypass Chess.com anti-bot...", "info")
            options = uc.ChromeOptions()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_argument("--window-size=1280,800")
            options.add_argument("--start-maximized")
            options.add_argument(f"--user-data-dir={profile_path}")
            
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
            self.log("undetected-chromedriver not installed. Falling back to standard Selenium...", "warn")
            from selenium.webdriver.chrome.service import Service
            from selenium.webdriver.chrome.options import Options
            options = Options()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_argument("--window-size=1280,800")
            options.add_argument("--start-maximized")
            options.add_argument(f"--user-data-dir={profile_path}")
            driver = webdriver.Chrome(service=Service(), options=options)
            
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        return driver

    def _click_new_game(self):
        """Clicks the 'New Game' button in the game-over modal on Chess.com."""
        if not self.driver:
            return False
            
        self.log("Mencoba klik tombol Mulai Permainan Baru...", "info")
        selectors = [
            "button[data-cy='game-over-modal-new-game-button']",
            ".game-over-modal-new-game-button",
            "button.cc-button-secondary.cc-bg-secondary",
            "//button[contains(@data-cy, 'new-game')]",
            "//button[contains(., 'Baru')]",
            "//button[contains(., 'New Game')]"
        ]
        
        for sel in selectors:
            try:
                if sel.startswith("//"):
                    btn = self.driver.find_element(By.XPATH, sel)
                else:
                    btn = self.driver.find_element(By.CSS_SELECTOR, sel)
                    
                if btn and btn.is_displayed():
                    btn.click()
                    self.log("✅ Tombol Permainan Baru berhasil diklik!", "success")
                    return True
            except Exception:
                continue
        return False

    def _setup_online_time_control(self):
        """Automates time control selection and starts play queue on Chess.com."""
        self.log(f"Starting automatic play setup for time control: {self.time_control}...", "info")
        
        # 1. Wait for page elements to load
        time.sleep(4)
        
        # 2. Try to find the time control selector button
        selector_btn = None
        selectors = [
            "button.selector-button-button",
            "[data-cc-button='time-selector']",
            ".time-selector-button",
            ".time-control-selector",
            "div.selector-button-component",
            "//button[contains(@class, 'selector-button')]"
        ]
        
        for sel in selectors:
            try:
                if sel.startswith("//"):
                    selector_btn = self.driver.find_element(By.XPATH, sel)
                else:
                    selector_btn = self.driver.find_element(By.CSS_SELECTOR, sel)
                if selector_btn and selector_btn.is_displayed():
                    self.log(f"Found time control selector using: {sel}", "info")
                    break
            except Exception:
                continue
                
        # Fallback search by looking at all buttons containing time patterns
        if not selector_btn:
            try:
                buttons = self.driver.find_elements(By.TAG_NAME, "button")
                for btn in buttons:
                    txt = btn.text.lower()
                    if "min" in txt or "mnt" in txt or "day" in txt or "hari" in txt or "|" in txt:
                        selector_btn = btn
                        self.log("Found time control selector by text contents.", "info")
                        break
            except Exception as e:
                self.log(f"Error scanning for time selector buttons: {e}", "warn")
                
        if not selector_btn:
            self.log("Time control selector button not found. You might need to select time control manually.", "warn")
        else:
            try:
                # Click to open dropdown
                selector_btn.click()
                self.log("Clicked time control selector. Waiting for dropdown...", "info")
                time.sleep(1.5)
                
                # Clean up target time control string
                target = self.time_control.strip().lower() # e.g. "5", "3|2", "1d"
                
                # Now scan for the dropdown option
                dropdown_buttons = self.driver.find_elements(By.CSS_SELECTOR, "button.selector-menu-button, .time-selector-menu button, button")
                option_clicked = False
                
                for btn in dropdown_buttons:
                    try:
                        if not btn.is_displayed():
                            continue
                        txt = btn.text.strip().lower().replace(" ", "")
                        
                        # Match logic based on self.time_control
                        matched = False
                        if target == "1":
                            matched = ("1min" in txt or "1mnt" in txt) and "|" not in txt and "d" not in txt and "h" not in txt
                        elif target == "1|1":
                            matched = "1|1" in txt
                        elif target == "2|1":
                            matched = "2|1" in txt
                        elif target == "3":
                            matched = ("3min" in txt or "3mnt" in txt) and "|" not in txt and "d" not in txt and "h" not in txt
                        elif target == "3|2":
                            matched = "3|2" in txt
                        elif target == "5":
                            matched = ("5min" in txt or "5mnt" in txt) and "|" not in txt and "d" not in txt and "h" not in txt
                        elif target == "10":
                            matched = ("10min" in txt or "10mnt" in txt or "10..." in txt or txt == "10") and "|" not in txt
                        elif target == "15|10":
                            matched = "15|10" in txt or "15|10" in txt.replace(" ", "")
                        elif target == "30":
                            matched = ("30min" in txt or "30mnt" in txt or "30..." in txt or txt == "30") and "|" not in txt
                        elif target == "1d":
                            matched = "1hari" in txt or "1day" in txt or txt == "1d"
                        elif target == "3d":
                            matched = "3hari" in txt or "3day" in txt or txt == "3d"
                        elif target == "7d":
                            matched = "7hari" in txt or "7day" in txt or txt == "7d"
                            
                        if matched:
                            btn.click()
                            self.log(f"Successfully clicked time control option: {self.time_control}", "success")
                            option_clicked = True
                            break
                    except Exception:
                        continue
                        
                if not option_clicked:
                    self.log(f"Could not find matching dropdown button for {self.time_control} automatically.", "warn")
                    # Close dropdown if it is still open by clicking selector again
                    try:
                        selector_btn.click()
                    except Exception:
                        pass
                        
            except Exception as e:
                self.log(f"Error selecting time control: {e}", "warn")
                
        # 3. Find and click the big PLAY button
        time.sleep(1)
        play_btn = None
        play_selectors = [
            "button[data-cy='new-game-index-play']",
            "button.ui_v5-button-primary.ui_v5-button-large",
            "button[data-cc-button='play']",
            ".cc-button-component.cc-button-primary.cc-button-large",
            "button.play-button",
            "//button[contains(text(), 'Play')]",
            "//button[contains(text(), 'Bermain')]",
            "//button[contains(text(), 'Main')]",
            "//button[contains(., 'Mulai Permainan')]"
        ]
        
        for sel in play_selectors:
            try:
                if sel.startswith("//"):
                    play_btn = self.driver.find_element(By.XPATH, sel)
                else:
                    play_btn = self.driver.find_element(By.CSS_SELECTOR, sel)
                if play_btn and play_btn.is_displayed():
                    self.log(f"Found Play button using: {sel}", "info")
                    break
            except Exception:
                continue
                
        if not play_btn:
            # Last fallback: scan all buttons for text
            try:
                buttons = self.driver.find_elements(By.TAG_NAME, "button")
                for btn in buttons:
                    txt = btn.text.lower().strip()
                    if txt in ["play", "bermain", "main", "new game", "game baru", "mulai permainan", "mulai"]:
                        play_btn = btn
                        self.log(f"Found Play button by text contents: '{btn.text}'", "info")
                        break
            except Exception as e:
                self.log(f"Error scanning for play button: {e}", "warn")
                
        if play_btn:
            try:
                play_btn.click()
                self.log("✅ Klik Bermain / Play berhasil! Mencari lawan...", "success")
            except Exception as e:
                self.log(f"Gagal mengklik tombol Play: {e}", "warn")
        else:
            self.log("Tombol Play tidak ditemukan. Silakan klik 'Bermain' secara manual.", "warn")

    def _get_board_element(self):
        """Find the chess board element in the DOM."""
        for selector in ["chess-board", "wc-chess-board", ".board", "#board-play-computer", ".board-layout-main", "div[class*='board']"]:
            try:
                board_el = self.driver.find_element(By.CSS_SELECTOR, selector)
                if board_el and board_el.is_displayed():
                    return board_el
            except NoSuchElementException:
                continue
        return None

    def _parse_dom_pieces(self):
        """Parse the active pieces from the DOM chessboard."""
        board_el = self._get_board_element()
        if not board_el:
            return []
        
        try:
            # Chess.com pieces have '.piece' class inside the board container
            pieces_el = board_el.find_elements(By.CSS_SELECTOR, ".piece")
        except NoSuchElementException:
            return []
            
        dom_pieces = []
        for p_el in pieces_el:
            try:
                classes = p_el.get_attribute("class").split()
                # Piece code is 2 characters: first letter is color ('w'/'b'), second is piece ('p','n','b','r','q','k')
                piece_code = next((c for c in classes if len(c) == 2 and c[0] in ('w', 'b') and c[1] in ('p', 'r', 'n', 'b', 'q', 'k')), None)
                # Square position class is 'square-XY' (e.g. 'square-52' for e2)
                square_class = next((c for c in classes if c.startswith("square-")), None)
                
                if piece_code and square_class:
                    coords = square_class.replace("square-", "")
                    if len(coords) == 2 and coords.isdigit():
                        x = int(coords[0])  # 1..8 (file a..h)
                        y = int(coords[1])  # 1..8 (rank 1..8)
                        dom_pieces.append((piece_code, x, y))
            except Exception:
                continue
        return dom_pieces

    def _is_board_flipped(self):
        """Determine if the board is flipped (Black perspective)."""
        if self.flipped_board == "yes":
            return True
        elif self.flipped_board == "no":
            return False
            
        # "auto" detection
        # White king is usually on e1 (x=5, y=1 in normal perspective)
        # If board is flipped, e1 is at the top-right quadrant (x=4, y=8)
        dom_pieces = self._parse_dom_pieces()
        white_king = next((p for p in dom_pieces if p[0] == "wk"), None)
        if white_king:
            _, x, y = white_king
            if y == 8:
                return True
        return False

    def _detect_my_color(self):
        """Auto-detect which color the bot is playing based on Chess.com board orientation.
        
        Chess.com places the player's pieces at the bottom of the board.
        If the board has class 'flipped', the player is Black.
        Fallback: check the White King position in DOM coordinates.
        """
        if not self.driver:
            return None
            
        detected = None
        
        # Method 1: Check board element for 'flipped' class attribute
        try:
            board_el = self._get_board_element()
            if board_el:
                board_classes = board_el.get_attribute("class") or ""
                # Chess.com adds 'flipped' class when playing as Black
                if "flipped" in board_classes.lower():
                    detected = "black"
                    self.log("Color Detection (DOM class): Board is FLIPPED → Playing as BLACK", "info")
                else:
                    detected = "white"
                    self.log("Color Detection (DOM class): Board is NORMAL → Playing as WHITE", "info")
        except Exception as e:
            self.log(f"Color detection via DOM class failed: {e}", "warn")
        
        # Method 2 (Fallback): Check White King position in DOM coordinates  
        if detected is None:
            try:
                dom_pieces = self._parse_dom_pieces()
                white_king = next((p for p in dom_pieces if p[0] == "wk"), None)
                if white_king:
                    _, x, y = white_king
                    if y <= 2:  # White king near bottom → we are White
                        detected = "white"
                        self.log(f"Color Detection (King pos): White King at rank {y} → Playing as WHITE", "info")
                    elif y >= 7:  # White king near top → board is flipped → we are Black  
                        detected = "black"
                        self.log(f"Color Detection (King pos): White King at rank {y} → Playing as BLACK", "info")
            except Exception as e:
                self.log(f"Color detection via King position failed: {e}", "warn")
        
        if detected:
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

    def _rebuild_board(self, dom_pieces):
        """Construct the chess.Board representation directly from parsed DOM pieces."""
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
            
        # Set turn based on who is playing and active pieces
        new_board.turn = self.board.turn
        
        # Estimate castling rights: enable standard castling if kings and rooks are on default squares
        new_board.castling_rights = chess.BB_ALL
        if new_board.piece_at(chess.E1) != chess.Piece(chess.KING, chess.WHITE):
            new_board.castling_rights &= ~chess.BB_WHITE
        else:
            if new_board.piece_at(chess.A1) != chess.Piece(chess.ROOK, chess.WHITE):
                new_board.castling_rights &= ~chess.BB_A1
            if new_board.piece_at(chess.H1) != chess.Piece(chess.ROOK, chess.WHITE):
                new_board.castling_rights &= ~chess.BB_H1
                
        if new_board.piece_at(chess.E8) != chess.Piece(chess.KING, chess.BLACK):
            new_board.castling_rights &= ~chess.BB_BLACK
        else:
            if new_board.piece_at(chess.A8) != chess.Piece(chess.ROOK, chess.BLACK):
                new_board.castling_rights &= ~chess.BB_A8
            if new_board.piece_at(chess.H8) != chess.Piece(chess.ROOK, chess.BLACK):
                new_board.castling_rights &= ~chess.BB_H8
                
        return new_board

    def trigger_re_sync(self):
        """Force manual re-synchronization of the board FEN from DOM."""
        if not self.driver:
            self.log("Cannot sync. Browser is not open.", "warn")
            return
            
        dom_pieces = self._parse_dom_pieces()
        if not dom_pieces:
            self.log("No active chess board detected in browser to sync.", "warn")
            return
            
        # Rebuild entirely
        self.board = self._rebuild_board(dom_pieces)
        # Set active turn to our color or opponent's color based on manual selection
        self.board.turn = self.my_color
        self.last_known_pieces = dom_pieces
        self.is_my_turn = True
        self.game_in_progress = True
        
        self.log("Manual Board Re-Sync Successful!", "success")
        self.log(f"Synced FEN: {self.board.fen()}", "info")
        self._emit_board_update()

    def _emit_board_update(self):
        """Send current game and board state to the dashboard."""
        paths = []
        if self.game_in_progress:
            try:
                paths = self.calculate_path_plannings(max_paths=5, depth=3)
            except Exception as e:
                self.log(f"Error calculating path plannings: {e}", "warn")
                
        local_best = paths[0]["move_uci"] if paths else None
        best_move_to_emit = self.suggested_move or local_best

        if self.socketio_emit:
            # Refresh current ELO if browser is open
            scraped_elo = self._get_my_current_elo()
            if scraped_elo:
                self.current_elo = scraped_elo
                
            self.socketio_emit("board_update", {
                "fen": self.board.fen(),
                "turn": "white" if self.board.turn == chess.WHITE else "black",
                "game_in_progress": self.game_in_progress,
                "is_my_turn": self.is_my_turn,
                "flipped": self._is_board_flipped(),
                "suggested_move": best_move_to_emit,
                "path_plannings": paths,
                "detected_color": self.detected_color,
                "game_mode": self.game_mode,
                "target_elo": getattr(self, "target_elo", 0),
                "current_elo": getattr(self, "current_elo", 0),
                "techniques": {
                    "markdown": getattr(self, "techniques_markdown", ""),
                    "openings": getattr(self, "learned_openings", []),
                    "piece_values": getattr(self, "learned_piece_values", {}),
                    "heuristics": getattr(self, "learned_heuristics", {}),
                    "concepts": getattr(self, "learned_concepts", [])
                }
            })

    def _query_stockfish(self, fen):
        """Query Stockfish online APIs with dynamic fallback."""
        # Check opening book first
        book_move = self._get_opening_book_move()
        if book_move:
            self.log(f"Opening Book matched! Playing learned move: {book_move.uci()} ({self.board.san(book_move)})", "success")
            return book_move.uci()

        self.log("Analyzing board with Stockfish...", "info")
        
        # 1. Query stockfish.online (GET API)
        try:
            url = f"https://stockfish.online/api/s/v2.php?fen={requests.utils.quote(fen)}&depth={self.engine_depth}"
            r = requests.get(url, timeout=5)
            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    bestmove_str = data.get("bestmove", "")
                    if bestmove_str.startswith("bestmove"):
                        parts = bestmove_str.split()
                        if len(parts) > 1:
                            move_uci = parts[1]
                            self.log(f"Stockfish API: Best Move = {move_uci} (Eval: {data.get('evaluation')})", "move")
                            return move_uci
        except Exception as e:
            self.log(f"Error calling stockfish.online API: {e}", "warn")
            
        # 2. Fallback to chess-api.com (POST API)
        try:
            self.log("Using fallback chess-api.com engine...", "info")
            url = "https://chess-api.com/v1"
            r = requests.post(url, json={"fen": fen}, timeout=5)
            if r.status_code == 200:
                data = r.json()
                best_move = data.get("bestMove") or data.get("text")
                if best_move:
                    self.log(f"Chess API Fallback: Best Move = {best_move}", "move")
                    return best_move
                elif "from" in data and "to" in data:
                    move_uci = f"{data['from']}{data['to']}"
                    self.log(f"Chess API Fallback: Best Move = {move_uci}", "move")
                    return move_uci
        except Exception as e:
            self.log(f"Fallback Chess API failed: {e}", "error")
            
        return None

    def _local_evaluate(self, board):
        if board.is_checkmate():
            if board.turn == chess.WHITE:
                return -99999
            else:
                return 99999
        if board.is_stalemate() or board.is_insufficient_material() or board.can_claim_threefold_repetition():
            return 0
            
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
            
        legal_moves.sort(key=lambda m: (board.is_capture(m), m.promotion), reverse=True)
        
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
            
        legal_moves.sort(key=lambda m: (self.board.is_capture(m), m.promotion), reverse=True)
        
        paths = []
        active_color = self.board.turn
        
        for move in legal_moves:
            board_copy = self.board.copy()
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
            temp_board = self.board.copy()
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

    def _get_my_current_elo(self):
        """
        Attempts to read the player's current ELO rating from Chess.com DOM.
        """
        if not self.driver:
            return None
        selectors = [
            "#board-layout-player-bottom .user-tagline-rating",
            ".board-layout-player-bottom .user-tagline-rating",
            ".player-info.bottom .user-tagline-rating",
            "#board-layout-player-bottom div[class*='rating']",
            ".board-layout-player-bottom div[class*='rating']",
            ".user-tagline-rating",
            ".player-tagline"
        ]
        
        # Try specific CSS selectors first
        for selector in selectors:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, selector)
                if el and el.is_displayed():
                    text = el.text.strip()
                    import re
                    match = re.search(r'\(?(\d{3,5})\)?', text)
                    if match:
                        return int(match.group(1))
            except Exception:
                continue
                
        # Fallback: scrape the entire bottom player area text
        fallback_selectors = [
            "#board-layout-player-bottom",
            ".board-layout-player-bottom",
            ".player-info.bottom"
        ]
        for fs in fallback_selectors:
            try:
                el = self.driver.find_element(By.CSS_SELECTOR, fs)
                if el and el.is_displayed():
                    text = el.text.strip()
                    import re
                    # Chess.com shows rating like (1200) next to username
                    matches = re.findall(r'\(\s*(\d{3,5})\s*\)', text)
                    if matches:
                        return int(matches[-1]) # Return the last one (usually bottom player)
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
        if self.speed_mode == "instant":
            self.current_speed_factor = 0.0
            self.log("Speed Mode: INSTANT. Delay: 0.00s", "info")
            return 0.0
        elif self.speed_mode == "turbo":
            self.current_speed_factor = 0.1
            delay = random.uniform(0.01, 0.05)
            self.log(f"Speed Mode: TURBO. Delay: {delay:.3f}s", "info")
            return delay
        elif self.speed_mode == "fast":
            self.current_speed_factor = 0.3
            delay = random.uniform(0.1, 0.3)
            self.log(f"Speed Mode: FAST. Delay: {delay:.2f}s", "info")
            return delay
            
        remaining_time = self._get_my_remaining_time()
        
        # If remaining time could not be parsed, default to configured delay
        if remaining_time is None:
            self.current_speed_factor = 1.0
            delay = random.uniform(self.min_delay, self.max_delay)
            self.log(f"Clock not detected/parsed. Using default delay: {delay:.2f}s", "info")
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
            
        delay = random.uniform(current_min, current_max)
        self.log(f"Dynamic delay: {delay:.2f}s (Time left: {remaining_time:.1f}s, Speed factor: {factor:.2%})", "info")
        return delay

    def _click_square(self, board_el, file_idx, rank_idx, is_flipped):
        """Click on a specific chessboard square coordinate using Selenium ActionChains."""
        size = board_el.size
        width = size["width"]
        height = size["height"]
        
        sq_w = width / 8
        sq_h = height / 8
        
        # Map file and rank based on perspective
        if not is_flipped:
            col = file_idx - 1
            row = 8 - rank_idx
        else:
            col = 8 - file_idx
            row = rank_idx - 1
            
        # Calculate target coordinate centers relative to top-left of the board element
        desired_x = (col + 0.5) * sq_w
        desired_y = (row + 0.5) * sq_h
        
        # Add realistic human click jitter (micro deviation of +/- 3 pixels)
        jitter_x = random.uniform(-3.5, 3.5)
        jitter_y = random.uniform(-3.5, 3.5)
        
        # Calculate offset from board element's IN-VIEW CENTER (modern W3C compliance)
        x_offset = desired_x - (width / 2) + jitter_x
        y_offset = desired_y - (height / 2) + jitter_y
        
        actions = ActionChains(self.driver)
        # Move cursor to offset and click
        actions.move_to_element_with_offset(board_el, x_offset, y_offset).click().perform()

    def make_best_move(self):
        """Force the bot to calculate and make the best move right now."""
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
            # It's possible that chess-api.com returned a normal move but python-chess has promotion or sync issues.
            # Let's see if we can find a matching promotion move
            promo_move = next((m for m in self.board.legal_moves if m.uci().startswith(best_move_uci)), None)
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
        
        # Make the move in the browser
        self.log(f"Executing Move: {best_move_uci} (From file {from_file}, rank {from_rank} -> file {to_file}, rank {to_rank})", "info")
        
        # Click origin square
        self._click_square(board_el, from_file, from_rank, is_flipped)
        
        # Human-like delay between pick up and drop (scales with speed factor and speed mode)
        if self.speed_mode == "instant":
            pickup_delay = 0.005
        elif self.speed_mode == "turbo":
            pickup_delay = random.uniform(0.01, 0.03)
        elif self.speed_mode == "fast":
            pickup_delay = random.uniform(0.03, 0.08)
        else:
            pickup_delay = random.uniform(0.05, 0.15) if self.current_speed_factor < 0.5 else random.uniform(0.15, 0.35)
            
        if pickup_delay > 0:
            time.sleep(pickup_delay)
            
        # Click destination square
        self._click_square(board_el, to_file, to_rank, is_flipped)
        
        # Handle pawn promotion popup if necessary
        if move.promotion:
            self.log("Pawn promotion detected. Selecting Queen...", "info")
            if self.speed_mode == "instant":
                promo_delay = 0.01
            elif self.speed_mode == "turbo":
                promo_delay = 0.03
            elif self.speed_mode == "fast":
                promo_delay = 0.08
            else:
                promo_delay = 0.1 if self.current_speed_factor < 0.5 else 0.3
                
            if promo_delay > 0:
                time.sleep(promo_delay)
                
            try:
                # Find the promotion queen element and click it
                promo_piece = self.driver.find_element(
                    By.CSS_SELECTOR, 
                    ".promotion-piece.wq, .promotion-piece.bq, [class*='promotion-piece']"
                )
                promo_piece.click()
            except Exception as pe:
                self.log(f"Could not click promotion queen. Trying coordinate fallback...", "warn")
                # Secondary fallback: click the target square again as chess.com often defaults to Queen
                self._click_square(board_el, to_file, to_rank, is_flipped)
                
        # Sleep to let DOM render the move (scales with speed factor and speed mode)
        if self.speed_mode == "instant":
            render_delay = 0.02
        elif self.speed_mode == "turbo":
            render_delay = 0.05
        elif self.speed_mode == "fast":
            render_delay = 0.1
        else:
            render_delay = 0.15 if self.current_speed_factor < 0.5 else 0.4
            
        if render_delay > 0:
            time.sleep(render_delay)
        
        # Parse the new DOM pieces and update internal board
        dom_pieces = self._parse_dom_pieces()
        self.board.push(move)
        self.last_known_pieces = dom_pieces
        self.is_my_turn = False
        
        self.log(f"Move {best_move_uci} played successfully.", "success")
        self._emit_board_update()
        return True

    def _run_loop(self):
        """Core automation thread loop that monitors board changes."""
        try:
            self.driver = self._build_driver()
            try:
                self.driver.maximize_window()
                self.log("Browser window maximized successfully.", "info")
            except Exception as e:
                self.log(f"Failed to maximize browser window: {e}", "warn")
                
            if self.socketio_emit:
                self.socketio_emit("status_change", {"status": "Opening Chess.com", "game_in_progress": False})
            
            # Navigate to the correct URL based on selected game mode
            target_url = GAME_MODE_URLS.get(self.game_mode, "https://www.chess.com/play/computer")
            mode_label = GAME_MODE_LABELS.get(self.game_mode, self.game_mode)
            self.log(f"Opening Chess.com — Mode: {mode_label}...", "info")
            self.driver.get(target_url)
            
            # Setup automatic play and time control if playing online
            if self.game_mode == "online":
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
            
            while self.is_running:
                # Check target ELO
                if getattr(self, "target_elo", 0) > 0 and self.driver:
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
                    time.sleep(1)
                    continue

                # Check if game over modal is visible to trigger new game queue
                if self.driver and self.game_mode == "online":
                    try:
                        new_game_btn = self.driver.find_element(By.CSS_SELECTOR, "button[data-cy='game-over-modal-new-game-button']")
                        if new_game_btn and new_game_btn.is_displayed():
                            self.log("Game Over modal detected in browser!", "warn")
                            self.game_in_progress = False
                            self.is_my_turn = False
                            self.suggested_move = None
                            color_detected_for_this_game = False
                            self.detected_color = None
                            self._click_new_game()
                            time.sleep(4)  # Wait for page/queue transition
                            continue
                    except Exception:
                        pass

                if self.socketio_emit:
                    self.socketio_emit("status_change", {
                        "status": "Running" if self.game_in_progress else "Idle / Waiting for Game",
                        "game_in_progress": self.game_in_progress
                    })
                    
                board_el = self._get_board_element()
                if not board_el:
                    if self.game_in_progress:
                        self.log("Board lost. Game ended or page navigated.", "warn")
                        self.game_in_progress = False
                        self.board = chess.Board()
                        self.last_known_pieces = []
                        color_detected_for_this_game = False
                        self.detected_color = None
                        self._emit_board_update()
                    time.sleep(2)
                    continue
                    
                # Board is present! Check if game just started
                dom_pieces = self._parse_dom_pieces()
                if not dom_pieces:
                    time.sleep(1)
                    continue
                    
                if not self.game_in_progress:
                    self.log("Chess Board detected! Activating engine tracker.", "success")
                    self.game_in_progress = True
                    
                    # AUTO-DETECT COLOR: Determine which color we are playing (with retries)
                    if not color_detected_for_this_game:
                        detected = None
                        for attempt in range(3):
                            self.log(f"Mendeteksi warna bidak (percobaan {attempt+1}/3)...", "info")
                            detected = self._detect_my_color()
                            if detected:
                                break
                            time.sleep(0.5)
                        color_detected_for_this_game = True
                        
                        if detected:
                            self.log(f"Bot bermain sebagai: {'PUTIH' if detected == 'white' else 'HITAM'}", "success")
                        else:
                            self.log("Gagal deteksi warna otomatis, menggunakan konfigurasi manual.", "warn")
                        
                    # Initialize board state
                    self.board = self._rebuild_board(dom_pieces)
                    self.last_known_pieces = dom_pieces
                    
                    # Determine turn accurately
                    if len(dom_pieces) == 32:
                        self.board.turn = chess.WHITE
                    else:
                        # Count piece differences to estimate whose turn it is
                        # In a real game, if it's not starting position, we need to figure out who moved last
                        self.board.turn = self.my_color
                        
                    self.log(f"Initial Board State Parsed. FEN: {self.board.fen()} | Turn: {'WHITE' if self.board.turn == chess.WHITE else 'BLACK'}", "info")
                    
                    # FIX: Immediately check if it's our turn and move right away
                    # Don't wait for next loop iteration - this prevents the bot from sitting idle at game start
                    is_turn_now = (self.board.turn == self.my_color)
                    self.is_my_turn = is_turn_now
                    
                    if is_turn_now:
                        self.log("⚡ It's our turn at game start! Calculating move immediately...", "success")
                        self.suggested_move = None
                        fen = self.board.fen()
                        self.suggested_move = self._query_stockfish(fen)
                        self._emit_board_update()
                        
                        if self.suggested_move and self.auto_play:
                            delay = self._calculate_dynamic_delay()
                            time.sleep(delay)
                            if self.is_running and self.game_in_progress:
                                success = self.make_best_move()
                                if not success:
                                    self.suggested_move = None
                                    self.log("Initial move failed. Will retry on next iteration.", "warn")
                                continue
                    else:
                        self.log("Waiting for opponent's first move...", "info")
                    
                    self._emit_board_update()
                    
                # Monitor for state changes (Opponent's moves)
                if dom_pieces != self.last_known_pieces:
                    # Piece placement has changed in the browser DOM! Let's check why
                    self.log("Board state changed in browser. Validating move...", "info")
                    
                    # 1. Check if the change corresponds to a legal move on our internal board
                    matched_move = None
                    temp_board = self.board.copy()
                    
                    # Look at all legal moves
                    for move in temp_board.legal_moves:
                        temp_board.push(move)
                        # Build a mock dom_pieces state for this pushed board
                        # If it matches the new DOM pieces layout, we found the played move!
                        is_match = True
                        
                        # Compare pieces on board
                        for sq in chess.SQUARES:
                            p = temp_board.piece_at(sq)
                            file_idx = chess.square_file(sq) + 1
                            rank_idx = chess.square_rank(sq) + 1
                            
                            # DOM piece matching
                            dom_p = next((dp for dp in dom_pieces if dp[1] == file_idx and dp[2] == rank_idx), None)
                            
                            if p is None:
                                if dom_p is not None:
                                    is_match = False
                                    break
                            else:
                                if dom_p is None:
                                    is_match = False
                                    break
                                # Match type and color
                                p_color = "w" if p.color == chess.WHITE else "b"
                                p_type = {
                                    chess.PAWN: "p",
                                    chess.KNIGHT: "n",
                                    chess.BISHOP: "b",
                                    chess.ROOK: "r",
                                    chess.QUEEN: "q",
                                    chess.KING: "k"
                                }[p.piece_type]
                                if dom_p[0] != f"{p_color}{p_type}":
                                    is_match = False
                                    break
                                    
                        temp_board.pop()  # restore
                        if is_match:
                            matched_move = move
                            break
                            
                    if matched_move:
                        # Opponent played this move! Push it onto our local board
                        move_text = matched_move.uci()
                        self.board.push(matched_move)
                        self.last_known_pieces = dom_pieces
                        
                        # FIX: Clear stale suggested move when board changes
                        self.suggested_move = None
                        
                        self.log(f"Move Recognized: {move_text}", "success")
                        self._emit_board_update()
                    else:
                        # The change doesn't match any legal move. The board might have been modified manually or gotten out of sync.
                        self.log("State mismatch detected. Auto-re-syncing board from DOM...", "warn")
                        self.board = self._rebuild_board(dom_pieces)
                        self.board.turn = self.my_color
                        self.last_known_pieces = dom_pieces
                        # FIX: Clear stale suggested move after re-sync to prevent illegal move loops
                        self.suggested_move = None
                        self._emit_board_update()
                
                # FIX: Check for game over (checkmate, stalemate, etc.)
                if self.game_in_progress and self.board.is_game_over():
                    result = self.board.result()
                    self.log(f"Game Over detected! Result: {result}", "warn")
                    self.game_in_progress = False
                    self.is_my_turn = False
                    self.suggested_move = None
                    self._emit_board_update()
                    time.sleep(2)
                    continue
                        
                # FIX: Always re-evaluate turn state every iteration
                is_turn_now = (self.board.turn == self.my_color)
                if is_turn_now and not self.is_my_turn:
                    self.log("⚡ It's your turn to move!", "info")
                    # FIX: Clear stale suggested_move when it becomes our turn fresh
                    self.suggested_move = None
                elif not is_turn_now and self.is_my_turn:
                    self.suggested_move = None
                self.is_my_turn = is_turn_now
                
                # Pre-calculate move if it's our turn and we don't have one yet
                if self.is_my_turn and self.game_in_progress:
                    # FIX: Validate existing suggested_move is still legal before using it
                    if self.suggested_move:
                        try:
                            test_move = chess.Move.from_uci(self.suggested_move)
                            if test_move not in self.board.legal_moves:
                                self.log(f"Stale suggested move {self.suggested_move} no longer legal. Re-calculating...", "warn")
                                self.suggested_move = None
                        except Exception:
                            self.suggested_move = None
                    
                    if not self.suggested_move:
                        fen = self.board.fen()
                        self.suggested_move = self._query_stockfish(fen)
                        self._emit_board_update()
                        
                        # FIX: If stockfish fails, try local fallback immediately
                        if not self.suggested_move:
                            paths = self.calculate_path_plannings(max_paths=1, depth=3)
                            if paths:
                                self.suggested_move = paths[0]["move_uci"]
                                self.log(f"Local fallback move: {self.suggested_move}", "success")
                                self._emit_board_update()
                        
                # If it is our turn and Auto-Play is enabled, make the move!
                if self.is_my_turn and self.auto_play and self.game_in_progress and self.suggested_move:
                    # FIX: Verify suggested_move is still legal after delay
                    try:
                        test_move = chess.Move.from_uci(self.suggested_move)
                        if test_move not in self.board.legal_moves:
                            self.log(f"Move {self.suggested_move} became illegal. Re-calculating...", "warn")
                            self.suggested_move = None
                            continue
                    except Exception:
                        self.suggested_move = None
                        continue
                    
                    # Simulating realistic human thinking delay
                    delay = self._calculate_dynamic_delay()
                    time.sleep(delay)
                    
                    # FIX: Re-read DOM after thinking delay to ensure board hasn't changed
                    if not self.is_running:
                        break
                    fresh_dom = self._parse_dom_pieces()
                    if fresh_dom and fresh_dom != self.last_known_pieces:
                        self.log("Board changed during thinking delay. Re-evaluating...", "warn")
                        self.suggested_move = None
                        time.sleep(0.3)
                        continue
                    
                    # Verify we are still running and it is still our turn before playing
                    if self.is_running and self.is_my_turn and self.game_in_progress:
                        success = self.make_best_move()
                        if not success:
                            self.suggested_move = None
                            self.log("Move failed. Will re-calculate on next iteration.", "warn")
                            retry_sleep = 0.2 if self.speed_mode in ("turbo", "instant") else (0.5 if self.speed_mode == "fast" else 1.0)
                            time.sleep(retry_sleep)
                        else:
                            # FIX: After successful move, immediately continue to next iteration
                            # This ensures we detect the opponent's response ASAP
                            continue
                            
                # Dynamic loop sleep for faster detection of opponent moves
                loop_sleep = 0.05 if self.speed_mode in ("turbo", "instant") else (0.1 if self.speed_mode == "fast" else 0.5)
                time.sleep(loop_sleep)
                
        except Exception as e:
            self.log(f"FATAL ERROR in bot thread: {e}", "error")
            import traceback
            self.log(f"Traceback: {traceback.format_exc()}", "error")
        finally:
            self.stop()
