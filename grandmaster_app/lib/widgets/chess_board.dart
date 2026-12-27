/// Papan catur dari FEN: ringan, tanpa dependensi, mendukung flip +
/// highlight langkah best-move. Gaya disamakan dengan dashboard web.
library;

import 'package:flutter/material.dart';

import '../models.dart';

class ChessBoardWidget extends StatelessWidget {
  final String fen;
  final bool flipped;
  final String? highlightUci;

  const ChessBoardWidget({
    super.key,
    required this.fen,
    required this.flipped,
    this.highlightUci,
  });

  static const _light = Color(0xFFECDCB9);
  static const _dark = Color(0xFFA4744F);
  static const _accent = Color(0xFF2DD4BF);

  @override
  Widget build(BuildContext context) {
    final grid = FenBoard.parsePlacement(fen);
    final hl = FenBoard.parseUci(highlightUci);
    const files = FenBoard.files;

    Widget square(int displayRow, int displayCol) {
      // displayRow/Col 0..7 dari kiri-atas tampilan
      final file = flipped ? 7 - displayCol : displayCol;
      final rank = flipped ? displayRow + 1 : 8 - displayRow;
      final gridRow = 8 - rank;
      final code = grid[gridRow][file];
      final sqName = '${files[file]}$rank';
      final isLight = (displayRow + displayCol) % 2 == 0;
      final isHl = hl != null && (sqName == hl.from || sqName == hl.to);
      final glyph = FenBoard.glyph(code);
      final isWhitePiece = code != null && code.startsWith('w');
      return Container(
        decoration: BoxDecoration(
          color: isLight ? _light : _dark,
          border: isHl ? Border.all(color: _accent, width: 3) : null,
        ),
        child: Center(
          child: Text(
            glyph,
            style: TextStyle(
              fontSize: 26,
              color: isWhitePiece ? Colors.white : Colors.black87,
              shadows: const [
                Shadow(
                    offset: Offset(0, 1),
                    blurRadius: 2,
                    color: Colors.black45),
              ],
            ),
          ),
        ),
      );
    }

    return AspectRatio(
      aspectRatio: 1,
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: Colors.white10),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          children: [
            Expanded(
              flex: 1,
              child: Row(
                children: [
                  const _CoordBox(),
                  for (var c = 0; c < 8; c++)
                    Expanded(
                      child: _CoordBox(
                          text: files[flipped ? 7 - c : c], axis: true),
                    ),
                  const _CoordBox(),
                ],
              ),
            ),
            for (var r = 0; r < 8; r++)
              Expanded(
                flex: 8,
                child: Row(
                  children: [
                    _CoordBox(
                        text: '${flipped ? r + 1 : 8 - r}', axis: true),
                    for (var c = 0; c < 8; c++) Expanded(child: square(r, c)),
                    _CoordBox(
                        text: '${flipped ? r + 1 : 8 - r}', axis: true),
                  ],
                ),
              ),
            Expanded(
              flex: 1,
              child: Row(
                children: [
                  const _CoordBox(),
                  for (var c = 0; c < 8; c++)
                    Expanded(
                      child: _CoordBox(
                          text: files[flipped ? 7 - c : c], axis: true),
                    ),
                  const _CoordBox(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CoordBox extends StatelessWidget {
  final String? text;
  final bool axis;

  const _CoordBox({this.text, this.axis = false});

  @override
  Widget build(BuildContext context) {
    return Container(
      color: const Color(0xFF171C24),
      child: Center(
        child: Text(
          text ?? '',
          style: const TextStyle(
            fontSize: 9,
            fontFamily: 'monospace',
            color: Color(0xFF6B7684),
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
    );
  }
}
