import 'package:flutter_test/flutter_test.dart';
import 'package:grandmaster_app/models.dart';

void main() {
  group('FenBoard.parsePlacement', () {
    test('posisi awal menghasilkan 32 bidak', () {
      final g = FenBoard.parsePlacement(
          'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1');
      final pieces = g.expand((r) => r).where((c) => c != null);
      expect(pieces.length, 32);
      expect(g[0][0], 'br'); // a8
      expect(g[7][4], 'wk'); // e1
      expect(g[4][4], isNull); // e4 kosong
    });

    test('FEN rusak fallback ke posisi awal', () {
      final g = FenBoard.parsePlacement('sampah');
      expect(g.expand((r) => r).where((c) => c != null).length, 32);
    });
  });

  group('FenBoard.parseUci', () {
    test('UCI valid', () {
      expect(FenBoard.parseUci('e2e4'), (from: 'e2', to: 'e4'));
      expect(FenBoard.parseUci('E7E8Q'), (from: 'e7', to: 'e8'));
    });

    test('UCI tak valid -> null', () {
      expect(FenBoard.parseUci(null), isNull);
      expect(FenBoard.parseUci('abc'), isNull);
      expect(FenBoard.parseUci('i9i9'), isNull);
    });
  });

  group('FenBoard.glyph', () {
    test('semua kode dikenal', () {
      for (final c in ['wk', 'wq', 'wr', 'wb', 'wn', 'wp',
          'bk', 'bq', 'br', 'bb', 'bn', 'bp']) {
        expect(FenBoard.glyph(c).isNotEmpty, true, reason: c);
      }
      expect(FenBoard.glyph(null), '');
      expect(FenBoard.glyph('xx'), '');
    });
  });

  group('PathLine.fromMap', () {
    test('tahan field hilang', () {
      final p = PathLine.fromMap({});
      expect(p.moveUci, '');
      expect(p.sanPath, isEmpty);
      expect(p.score, 0.0);
    });

    test('parse normal', () {
      final p = PathLine.fromMap({
        'move_uci': 'e2e4',
        'san_path': ['e4', 'e5'],
        'score': 0.35,
      });
      expect(p.moveUci, 'e2e4');
      expect(p.sanPath, ['e4', 'e5']);
      expect(p.score, 0.35);
    });
  });

  group('HistoryGame.fromMap', () {
    test('hitung move_count dari moves bila absen', () {
      final g = HistoryGame.fromMap({
        'result': '1-0',
        'moves': ['e4', 'e5'],
      });
      expect(g.moveCount, 2);
      expect(g.outcome, 'unknown');
      expect(g.evals, isEmpty);
    });
  });

  group('GameStats.fromMap', () {
    test('null -> nol', () {
      const s = GameStats();
      expect(s.wins, 0);
      expect(GameStats.fromMap(null).games, 0);
    });
  });
}
