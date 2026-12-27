/// Layar utama: status, papan, analisis, kontrol, statistik.
library;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../bot_client.dart';
import '../models.dart';
import '../widgets/chess_board.dart';
import '../widgets/eval_widgets.dart';

class DashboardScreen extends StatelessWidget {
  final BotClient client;

  const DashboardScreen({super.key, required this.client});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: client,
      builder: (context, _) {
        final theme = Theme.of(context);
        return RefreshIndicator(
          onRefresh: () async {
            client.resync();
            await Future<void>.delayed(const Duration(milliseconds: 600));
          },
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
            children: [
              _hero(context, theme),
              const SizedBox(height: 12),
              _card(
                child: Column(
                  children: [
                    ChessBoardWidget(
                      fen: client.fen,
                      flipped: client.flipped,
                      highlightUci: client.suggestedMove,
                    ),
                    const SizedBox(height: 8),
                    SelectableText(
                      'FEN: ${client.fen.split(' ').first}',
                      style: theme.textTheme.bodySmall?.copyWith(
                        fontFamily: 'monospace',
                        color: Colors.grey,
                        fontSize: 11,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              _card(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _sectionTitle(context, 'Analisis  ·  Depth ${client.engineDepth}'),
                    const SizedBox(height: 10),
                    EvalBar(score: _topScore),
                    const SizedBox(height: 10),
                    EvalSparkline(history: client.evalHistory),
                    const SizedBox(height: 10),
                    const Text('Line terbaik',
                        style: TextStyle(fontSize: 12, color: Colors.grey)),
                    const SizedBox(height: 6),
                    ...client.paths.take(5).toList().asMap().entries.map(
                          (e) => _lineRow(context, e.key + 1, e.value),
                        ),
                    if (client.paths.isEmpty)
                      const Text('—',
                          style: TextStyle(color: Colors.grey, fontSize: 13)),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        _tacticChip('⚡ Fork ${client.tactics.fork}'),
                        _tacticChip('📌 Pin ${client.tactics.pin}'),
                        _tacticChip('🎯 Skewer ${client.tactics.skewer}'),
                        _tacticChip('🔥 Attack ${client.tactics.attack}'),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              _card(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _sectionTitle(context, 'Kontrol Bot'),
                    const SizedBox(height: 10),
                    SizedBox(
                      height: 48,
                      child: FilledButton(
                        onPressed: () => _toggleBot(context),
                        style: FilledButton.styleFrom(
                          backgroundColor: client.botRunning
                              ? const Color(0xFFF87171)
                              : const Color(0xFF2DD4BF),
                          foregroundColor: client.botRunning
                              ? Colors.white
                              : const Color(0xFF06231F),
                        ),
                        child: Text(
                          client.botRunning ? '⏹ Hentikan Bot' : '▶ Mulai Bot',
                          style: const TextStyle(
                              fontWeight: FontWeight.w700, fontSize: 15),
                        ),
                      ),
                    ),
                    const SizedBox(height: 10),
                    GridView.count(
                      crossAxisCount: 4,
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      mainAxisSpacing: 8,
                      crossAxisSpacing: 8,
                      childAspectRatio: 1.6,
                      children: [
                        _miniBtn(context, client.isPaused ? '▶' : '⏸',
                            () => _togglePause(context)),
                        _miniBtn(context, '🔄', () => client.resync()),
                        _miniBtn(context, '♟', () => _ack(context, client.forceMove(), 'Langkah dihitung', 'Gagal')),
                        _miniBtn(context, '🏳️', () => _confirm(context, 'Yakin menyerah?',
                            () => _ack(context, client.resign(), 'Resign dikirim', 'Gagal'))),
                        _miniBtn(context, '🤝', () => _ack(context, client.offerDraw(), 'Tawaran dikirim', 'Gagal')),
                        _miniBtn(context, '📄', () => _showPgn(context)),
                        _miniBtn(context, '🧹', () => client.clearLogsLocal()),
                        _miniBtn(context, '📊', () => _ack(context, client.resetStats(), 'Statistik direset', 'Gagal')),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        _statBox(context, 'ELO',
                            client.currentElo == 0 ? '—' : '${client.currentElo}',
                            'Target ${client.targetElo}'),
                        const SizedBox(width: 8),
                        _statBox(
                            context,
                            'W / D / L',
                            '${client.stats.wins}/${client.stats.draws}/${client.stats.losses}',
                            'Winrate ${client.stats.winrate}% · 🔥${client.stats.winStreak}'),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(
                          vertical: 8, horizontal: 12),
                      decoration: BoxDecoration(
                        color: const Color(0xFF1F2630),
                        borderRadius: BorderRadius.circular(9),
                      ),
                      child: Text(
                        client.engineLocal
                            ? '⚡ Stockfish lokal OK'
                            : '☁️ Engine: cloud/API',
                        textAlign: TextAlign.center,
                        style:
                            const TextStyle(fontSize: 12, color: Colors.grey),
                      ),
                    ),
                    if (client.history.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      const Text('Riwayat game',
                          style: TextStyle(fontSize: 12, color: Colors.grey)),
                      const SizedBox(height: 6),
                      ...client.history.reversed.take(5).map(
                            (g) => _historyRow(context, g),
                          ),
                    ],
                  ],
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Gunakan akun cadangan — bot melanggar ToS Chess.com',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 11, color: Colors.grey),
              ),
            ],
          ),
        );
      },
    );
  }

  double get _topScore =>
      client.paths.isEmpty ? client.lastEval : client.paths.first.score;

  Widget _hero(BuildContext context, ThemeData theme) {
    final turnText =
        client.turn == 'white' ? '⚪ Putih melangkah' : '⚫ Hitam melangkah';
    final status = !client.connected
        ? 'Terputus'
        : (client.botRunning
            ? (client.gameInProgress ? 'Bermain' : 'Siap')
            : 'Terhubung');
    final dot = !client.connected
        ? Colors.grey
        : (client.botRunning
            ? const Color(0xFF2DD4BF)
            : const Color(0xFF34D399));
    return Column(
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
                width: 9,
                height: 9,
                decoration:
                    BoxDecoration(color: dot, shape: BoxShape.circle)),
            const SizedBox(width: 8),
            Text(status,
                style: const TextStyle(
                    fontSize: 12, fontWeight: FontWeight.w600)),
            if (client.isMyTurn && client.gameInProgress) ...[
              const SizedBox(width: 8),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                decoration: BoxDecoration(
                  color: const Color(0xFF2DD4BF).withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(99),
                ),
                child: const Text('Giliran bot',
                    style: TextStyle(
                        fontSize: 11,
                        color: Color(0xFF2DD4BF),
                        fontWeight: FontWeight.w600)),
              ),
            ],
          ],
        ),
        const SizedBox(height: 6),
        Text(turnText,
            style: theme.textTheme.headlineSmall?.copyWith(
              fontWeight: FontWeight.w700,
              letterSpacing: -0.3,
            )),
        const SizedBox(height: 2),
        Text('Langkah: ${client.moveNumber}',
            style: const TextStyle(
                fontSize: 12, fontFamily: 'monospace', color: Colors.grey)),
      ],
    );
  }

  Widget _card({required Widget child}) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFF171C24),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.white10),
      ),
      child: child,
    );
  }

  Widget _sectionTitle(BuildContext context, String text) {
    return Text(
      text.toUpperCase(),
      style: const TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          letterSpacing: 0.8,
          color: Colors.grey),
    );
  }

  Widget _lineRow(BuildContext context, int rank, PathLine p) {
    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
      decoration: BoxDecoration(
        color: const Color(0xFF1F2630),
        borderRadius: BorderRadius.circular(9),
      ),
      child: Row(
        children: [
          Text('$rank',
              style: const TextStyle(fontSize: 11, color: Colors.grey)),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              p.sanPath.take(6).join(' ').isEmpty
                  ? p.moveUci
                  : p.sanPath.take(6).join(' '),
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontFamily: 'monospace', fontSize: 13),
            ),
          ),
          Text(
            '${p.score >= 0 ? '+' : ''}${p.score.toStringAsFixed(2)}',
            style: const TextStyle(
              fontFamily: 'monospace',
              fontWeight: FontWeight.w600,
              color: Color(0xFF2DD4BF),
            ),
          ),
        ],
      ),
    );
  }

  Widget _tacticChip(String text) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFF1F2630),
        borderRadius: BorderRadius.circular(99),
      ),
      child: Text(text,
          style: const TextStyle(fontSize: 12, color: Colors.grey)),
    );
  }

  Widget _miniBtn(BuildContext context, String label, VoidCallback onTap) {
    return OutlinedButton(
      onPressed: onTap,
      style: OutlinedButton.styleFrom(
        padding: EdgeInsets.zero,
        side: const BorderSide(color: Colors.white10),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(9)),
      ),
      child: Text(label, style: const TextStyle(fontSize: 17)),
    );
  }

  Widget _statBox(
      BuildContext context, String label, String value, String sub) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
        decoration: BoxDecoration(
          color: const Color(0xFF1F2630),
          borderRadius: BorderRadius.circular(9),
        ),
        child: Column(
          children: [
            Text(value,
                style: const TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                    fontFamily: 'monospace')),
            const SizedBox(height: 2),
            Text('$label · $sub',
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 10, color: Colors.grey)),
          ],
        ),
      ),
    );
  }

  Widget _historyRow(BuildContext context, HistoryGame g) {
    final icon = g.outcome == 'win'
        ? '✅'
        : (g.outcome == 'loss'
            ? '❌'
            : (g.outcome == 'draw' ? '🤝' : '•'));
    var ev = '';
    if (g.evals.isNotEmpty) {
      final sc = g.evals.last.score;
      ev = ' [${sc >= 0 ? '+' : ''}${sc.toStringAsFixed(1)}]';
    }
    return InkWell(
      onTap: () => _showPgnText(context, g.pgn),
      child: Container(
        margin: const EdgeInsets.only(bottom: 4),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
        decoration: BoxDecoration(
          color: const Color(0xFF1F2630),
          borderRadius: BorderRadius.circular(7),
        ),
        child: Text('$icon ${g.result} (${g.reason}) — ${g.moveCount} langkah$ev',
            style: const TextStyle(fontSize: 12, color: Colors.grey)),
      ),
    );
  }

  Future<void> _toggleBot(BuildContext context) async {
    if (client.botRunning) {
      final r = await client.stopBot();
      if (r['success'] != true && context.mounted) {
        _toast(context, 'Gagal menghentikan bot');
      }
    } else {
      final r = await client.startBot(
        gameMode: client.gameMode,
        timeControl: client.timeControl,
        targetElo: client.targetElo,
      );
      if (r['success'] != true && context.mounted) {
        _toast(context, 'Gagal menjalankan bot');
      }
    }
  }

  void _togglePause(BuildContext context) {
    if (client.isPaused) {
      client.resumeBot();
      client.setPaused(false);
    } else {
      client.pauseBot();
      client.setPaused(true);
    }
  }

  Future<void> _ack(BuildContext context, Future<Map<String, dynamic>> fut,
      String ok, String fail) async {
    final r = await fut;
    if (context.mounted && r['success'] != true) _toast(context, fail);
    if (context.mounted && r['success'] == true && ok.isNotEmpty) {
      _toast(context, ok);
    }
  }

  void _confirm(BuildContext context, String msg, VoidCallback onYes) {
    showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Konfirmasi'),
        content: Text(msg),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(c), child: const Text('Batal')),
          FilledButton(
            onPressed: () {
              Navigator.pop(c);
              onYes();
            },
            child: const Text('Ya'),
          ),
        ],
      ),
    );
  }

  Future<void> _showPgn(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    final r = await client.getPgn();
    if (!context.mounted) return;
    if (r['success'] == true) {
      await Clipboard.setData(ClipboardData(text: '${r['pgn'] ?? ''}'));
      if (!context.mounted) return;
      _showPgnText(context, '${r['pgn'] ?? ''}');
    } else {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(const SnackBar(content: Text('Gagal ambil PGN')));
    }
  }

  void _showPgnText(BuildContext context, String pgn) {
    showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('PGN'),
        content: SingleChildScrollView(child: SelectableText(pgn)),
        actions: [
          TextButton(
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: pgn));
              if (c.mounted) Navigator.pop(c);
            },
            child: const Text('Salin'),
          ),
          TextButton(
              onPressed: () => Navigator.pop(c),
              child: const Text('Tutup')),
        ],
      ),
    );
  }

  void _toast(BuildContext context, String msg) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(msg)));
  }
}
