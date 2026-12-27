/// Bilah evaluasi + grafik garis riwayat evaluasi.
library;

import 'package:flutter/material.dart';

import '../models.dart';

class EvalBar extends StatelessWidget {
  final double score;

  const EvalBar({super.key, required this.score});

  @override
  Widget build(BuildContext context) {
    final pct = (0.5 + (score.clamp(-11.25, 11.25)) / 22.5).clamp(0.0, 1.0);
    final positive = score >= 0.3;
    final negative = score <= -0.3;
    final text = '${score >= 0 ? '+' : ''}${score.toStringAsFixed(2)}';
    return Row(
      children: [
        const Text('⚪', style: TextStyle(fontSize: 13)),
        const SizedBox(width: 8),
        Expanded(
          child: ClipRRect(
            borderRadius: BorderRadius.circular(99),
            child: Container(
              height: 7,
              color: const Color(0xFF1F2630),
              alignment: Alignment.centerLeft,
              child: FractionallySizedBox(
                widthFactor: pct,
                child: Container(
                    color: score >= 0
                        ? const Color(0xFFE8ECF1)
                        : const Color(0xFF4B5563)),
              ),
            ),
          ),
        ),
        const SizedBox(width: 8),
        const Text('⚫', style: TextStyle(fontSize: 13)),
        const SizedBox(width: 8),
        SizedBox(
          width: 62,
          child: Text(
            text,
            textAlign: TextAlign.right,
            style: TextStyle(
              fontFamily: 'monospace',
              fontWeight: FontWeight.w600,
              fontSize: 15,
              color: positive
                  ? const Color(0xFF34D399)
                  : (negative
                      ? const Color(0xFFF87171)
                      : const Color(0xFFE8ECF1)),
            ),
          ),
        ),
      ],
    );
  }
}

class EvalSparkline extends StatelessWidget {
  final List<EvalPoint> history;

  const EvalSparkline({super.key, required this.history});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 44,
      width: double.infinity,
      child: CustomPaint(painter: _SparkPainter(history)),
    );
  }
}

class _SparkPainter extends CustomPainter {
  final List<EvalPoint> history;

  _SparkPainter(this.history);

  @override
  void paint(Canvas canvas, Size size) {
    final midY = size.height / 2;
    final axisPaint = Paint()
      ..color = const Color(0x14FFFFFF)
      ..strokeWidth = 1;
    canvas.drawLine(Offset(0, midY), Offset(size.width, midY), axisPaint);

    if (history.isEmpty) {
      final tp = TextPainter(
        text: const TextSpan(
          text: 'Belum ada data eval',
          style: TextStyle(color: Color(0xFF6B7684), fontSize: 10, fontFamily: 'monospace'),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(8, midY - 7));
      return;
    }

    final vals = history
        .map((e) => e.score.clamp(-8.0, 8.0))
        .toList(growable: false);
    final linePaint = Paint()
      ..color = const Color(0xFF2DD4BF)
      ..strokeWidth = 1.5
      ..style = PaintingStyle.stroke
      ..strokeJoin = StrokeJoin.round;

    final path = Path();
    for (var i = 0; i < vals.length; i++) {
      final x = vals.length == 1
          ? size.width - 2
          : 2 + (i / (vals.length - 1)) * (size.width - 4);
      final y = midY - (vals[i] / 8) * (midY - 4);
      if (i == 0) {
        path.moveTo(x, y);
      } else {
        path.lineTo(x, y);
      }
    }
    canvas.drawPath(path, linePaint);
  }

  @override
  bool shouldRepaint(covariant _SparkPainter old) =>
      old.history != history;
}
