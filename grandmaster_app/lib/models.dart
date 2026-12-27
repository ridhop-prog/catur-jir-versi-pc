/// Model data untuk payload Socket.IO dari backend Python (`app.py`).
///
/// Semua factory tahan terhadap field hilang / tipe tak terduga karena
/// payload datang sebagai JSON dinamis dari server.
library;

/// Satu garis varian engine: `path_plannings[i]`.
class PathLine {
  final String moveUci;
  final List<String> sanPath;
  final double score;

  const PathLine({
    required this.moveUci,
    required this.sanPath,
    required this.score,
  });

  factory PathLine.fromMap(Map<String, dynamic> m) {
    final rawPath = m['san_path'];
    return PathLine(
      moveUci: '${m['move_uci'] ?? ''}',
      sanPath: rawPath is List ? rawPath.map((e) => '$e').toList() : const [],
      score: _toDouble(m['score']),
    );
  }
}

/// Badge taktik real dari backend (`_detect_tactics`).
class Tactics {
  final int fork;
  final int pin;
  final int skewer;
  final int attack;

  const Tactics({this.fork = 0, this.pin = 0, this.skewer = 0, this.attack = 0});

  factory Tactics.fromMap(Map<String, dynamic>? m) {
    if (m == null) return const Tactics();
    return Tactics(
      fork: _toInt(m['fork']),
      pin: _toInt(m['pin']),
      skewer: _toInt(m['skewer']),
      attack: _toInt(m['attack']),
    );
  }
}

/// Satu titik grafik evaluasi (sudut pandang putih, satuan pion).
class EvalPoint {
  final int ply;
  final double score;
  final String san;

  const EvalPoint({required this.ply, required this.score, required this.san});

  factory EvalPoint.fromMap(Map<String, dynamic> m) {
    return EvalPoint(
      ply: _toInt(m['ply']),
      score: _toDouble(m['score']),
      san: '${m['san'] ?? ''}',
    );
  }
}

/// Statistik W/L/D dari sudut pandang bot.
class GameStats {
  final int wins;
  final int losses;
  final int draws;
  final int games;
  final int winStreak;
  final int bestStreak;
  final double winrate;

  const GameStats({
    this.wins = 0,
    this.losses = 0,
    this.draws = 0,
    this.games = 0,
    this.winStreak = 0,
    this.bestStreak = 0,
    this.winrate = 0,
  });

  factory GameStats.fromMap(Map<String, dynamic>? m) {
    if (m == null) return const GameStats();
    return GameStats(
      wins: _toInt(m['wins']),
      losses: _toInt(m['losses']),
      draws: _toInt(m['draws']),
      games: _toInt(m['games']),
      winStreak: _toInt(m['win_streak']),
      bestStreak: _toInt(m['best_streak']),
      winrate: _toDouble(m['winrate']),
    );
  }
}

/// Ringkasan satu game selesai.
class HistoryGame {
  final String result;
  final String outcome; // win | loss | draw | unknown
  final String reason;
  final int moveCount;
  final String pgn;
  final List<EvalPoint> evals;

  const HistoryGame({
    required this.result,
    required this.outcome,
    required this.reason,
    required this.moveCount,
    required this.pgn,
    required this.evals,
  });

  factory HistoryGame.fromMap(Map<String, dynamic> m) {
    final rawMoves = m['moves'];
    final rawEvals = m['evals'];
    return HistoryGame(
      result: '${m['result'] ?? '*'}',
      outcome: '${m['outcome'] ?? 'unknown'}',
      reason: '${m['reason'] ?? ''}',
      moveCount: _toInt(m['move_count'],
          fallback: rawMoves is List ? rawMoves.length : 0),
      pgn: '${m['pgn'] ?? ''}',
      evals: rawEvals is List
          ? rawEvals
              .whereType<Map>()
              .map((e) => EvalPoint.fromMap(e.cast<String, dynamic>()))
              .toList()
          : const [],
    );
  }
}

/// Satu baris log dari backend.
class BotLog {
  final String timestamp;
  final String level; // info | success | error | warn | move
  final String message;

  const BotLog({required this.timestamp, required this.level, required this.message});

  factory BotLog.fromMap(Map<String, dynamic> m) {
    return BotLog(
      timestamp: '${m['timestamp'] ?? '--:--:--'}',
      level: '${m['level'] ?? 'info'}',
      message: '${m['message'] ?? ''}',
    );
  }
}

/// Helper FEN: parsing posisi + highlight langkah UCI.
///
/// Grid 8x8 baris 0 = rank 8. Sel berisi kode 2-huruf ala backend
/// (`wk`, `bq`, ...) atau null untuk kotak kosong.
class FenBoard {
  static const files = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'];

  static List<List<String?>> parsePlacement(String fen) {
    const start =
        'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
    final grid = List.generate(8, (_) => List<String?>.filled(8, null));
    try {
      final placement = fen.split(' ').first;
      final rows = placement.split('/');
      if (rows.length != 8) return parsePlacement(start);
      for (var r = 0; r < 8 && r < rows.length; r++) {
        var file = 0;
        for (var i = 0; i < rows[r].length && file < 8; i++) {
          final ch = rows[r][i];
          final digit = int.tryParse(ch);
          if (digit != null) {
            file += digit;
          } else {
            final color = ch == ch.toUpperCase() ? 'w' : 'b';
            grid[r][file] = '$color${ch.toLowerCase()}';
            file++;
          }
        }
      }
    } catch (_) {
      // kembalikan papan awal bila FEN rusak
      if (fen == start) rethrow;
      return parsePlacement(start);
    }
    return grid;
  }

  /// 'e2e4' -> ('e2','e4'). Null bila format tidak valid.
  static ({String from, String to})? parseUci(String? uci) {
    if (uci == null || uci.length < 4) return null;
    final from = uci.substring(0, 2).toLowerCase();
    final to = uci.substring(2, 4).toLowerCase();
    if (!_isSquare(from) || !_isSquare(to)) return null;
    return (from: from, to: to);
  }

  static bool _isSquare(String s) {
    if (s.length != 2) return false;
    return files.contains(s[0]) && '12345678'.contains(s[1]);
  }

  /// Glyph bidak untuk kode 2-huruf.
  static String glyph(String? code) {
    const map = {
      'wk': '♔', 'wq': '♕', 'wr': '♖',
      'wb': '♗', 'wn': '♘', 'wp': '♙',
      'bk': '♚', 'bq': '♛', 'br': '♜',
      'bb': '♝', 'bn': '♞', 'bp': '♟',
    };
    return map[code] ?? '';
  }
}

int _toInt(dynamic v, {int fallback = 0}) {
  if (v is int) return v;
  if (v is double) return v.round();
  return int.tryParse('$v') ?? fallback;
}

double _toDouble(dynamic v) {
  if (v is double) return v;
  if (v is int) return v.toDouble();
  return double.tryParse('$v') ?? 0.0;
}
