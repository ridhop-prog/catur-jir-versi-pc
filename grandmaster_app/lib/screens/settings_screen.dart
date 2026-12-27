/// Layar pengaturan: koneksi server + konfigurasi bot.
library;

import 'package:flutter/material.dart';

import '../bot_client.dart';

class SettingsScreen extends StatefulWidget {
  final BotClient client;

  const SettingsScreen({super.key, required this.client});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late final TextEditingController _urlCtrl;
  late final TextEditingController _tcCtrl;
  late final TextEditingController _eloCtrl;
  late final TextEditingController _maxGamesCtrl;
  bool _loaded = false;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(text: widget.client.serverUrl);
    _tcCtrl = TextEditingController(text: widget.client.timeControl);
    _eloCtrl = TextEditingController(text: '${widget.client.targetElo}');
    _maxGamesCtrl =
        TextEditingController(text: '${widget.client.maxGamesSession}');
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    _tcCtrl.dispose();
    _eloCtrl.dispose();
    _maxGamesCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.client,
      builder: (context, _) {
        final c = widget.client;
        if (!_loaded) {
          _loaded = true;
          _tcCtrl.text = c.timeControl;
          _eloCtrl.text = '${c.targetElo}';
          _maxGamesCtrl.text = '${c.maxGamesSession}';
        }
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
          children: [
            _card(child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _title('Server'),
                const SizedBox(height: 4),
                Text(
                  c.connected
                      ? 'Terhubung'
                      : (c.conn == ConnState.connecting
                          ? 'Menghubungkan…'
                          : 'Terputus'),
                  style: TextStyle(
                    fontSize: 12,
                    color: c.connected ? const Color(0xFF34D399) : Colors.grey,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _urlCtrl,
                  keyboardType: TextInputType.url,
                  decoration: const InputDecoration(
                    labelText: 'Server URL',
                    hintText: 'http://192.168.1.5:5000',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton(
                        onPressed: () {
                          FocusScope.of(context).unfocus();
                          c.connect(_urlCtrl.text);
                        },
                        child: const Text('Hubungkan'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton(
                        onPressed: c.disconnect,
                        child: const Text('Putus'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                const Text(
                  'Laptop: jalankan backend dengan HOST=0.0.0.0 lalu isi IP laptop di sini. Harus satu WiFi.',
                  style: TextStyle(fontSize: 11, color: Colors.grey),
                ),
              ],
            )),
            const SizedBox(height: 12),
            _card(child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _title('Bot'),
                const SizedBox(height: 10),
                const Text('Mode', style: TextStyle(fontSize: 12, color: Colors.grey)),
                const SizedBox(height: 6),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'online', label: Text('Online')),
                    ButtonSegment(value: 'computer', label: Text('Bot')),
                    ButtonSegment(value: 'coach', label: Text('Coach')),
                    ButtonSegment(value: 'friend', label: Text('Teman')),
                  ],
                  selected: {c.gameMode},
                  onSelectionChanged: (s) =>
                      c.updateSettings({'game_mode': s.first}),
                ),
                const SizedBox(height: 12),
                const Text('Warna', style: TextStyle(fontSize: 12, color: Colors.grey)),
                const SizedBox(height: 6),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'auto', label: Text('Auto')),
                    ButtonSegment(value: 'white', label: Text('Putih')),
                    ButtonSegment(value: 'black', label: Text('Hitam')),
                  ],
                  selected: {_normColor(c.myColor)},
                  onSelectionChanged: (s) {
                    final v = s.first;
                    c.updateSettings({
                      'color': v,
                      'my_color': v,
                      'flipped_board':
                          v == 'auto' ? 'auto' : (v == 'white' ? 'no' : 'yes'),
                    });
                  },
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _tcCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Time Control (cth: 5, 3|2, 10)',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  onSubmitted: (v) =>
                      c.updateSettings({'time_control': v.isEmpty ? '5' : v}),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  initialValue: _speedOr(c.speedMode),
                  decoration: const InputDecoration(
                    labelText: 'Speed Mode',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  items: const [
                    DropdownMenuItem(value: 'human', child: Text('Human')),
                    DropdownMenuItem(value: 'fast', child: Text('Fast')),
                    DropdownMenuItem(value: 'turbo', child: Text('Turbo')),
                    DropdownMenuItem(value: 'instant', child: Text('Instant')),
                  ],
                  onChanged: (v) {
                    if (v != null) c.updateSettings({'speed_mode': v});
                  },
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    const Text('Engine Depth'),
                    Expanded(
                      child: Slider(
                        value: c.engineDepth.clamp(1, 20).toDouble(),
                        min: 1,
                        max: 20,
                        divisions: 19,
                        label: '${c.engineDepth}',
                        onChanged: (v) => c.updateSettings(
                            {'engine_depth': v.round()}),
                      ),
                    ),
                    Text('${c.engineDepth}',
                        style: const TextStyle(fontFamily: 'monospace')),
                  ],
                ),
                TextField(
                  controller: _eloCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'Target ELO (0 = nonaktif)',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  onSubmitted: (v) => c.updateSettings(
                      {'target_elo': int.tryParse(v) ?? 0}),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _maxGamesCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'Max Game / Sesi (0 = bebas)',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  onSubmitted: (v) => c.updateSettings(
                      {'max_games_session': int.tryParse(v) ?? 0}),
                ),
                const SizedBox(height: 4),
                _switch('⚡ 2800 Blitz', c.blitz2800,
                    (v) => c.updateSettings({'blitz_2800_mode': v})),
                _switch('🤖 Auto Play', c.autoPlay,
                    (v) => c.updateSettings({'auto_play': v})),
                _switch('🏳️ Auto Resign', c.autoResign,
                    (v) => c.updateSettings({'auto_resign': v})),
                _switch('🤝 Auto Remis', c.autoDraw,
                    (v) => c.updateSettings({'auto_draw_accept': v})),
                _switch('🥷 Stealth', c.stealthMode,
                    (v) => c.updateSettings({'stealth_mode': v})),
              ],
            )),
            const SizedBox(height: 12),
            const Text(
              '⚠️ Pakai akun cadangan — bot melanggar ToS Chess.com',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 11, color: Colors.grey),
            ),
          ],
        );
      },
    );
  }

  static String _normColor(String v) {
    final c = v.toLowerCase();
    if (c == 'white' || c == 'no') return 'white';
    if (c == 'black' || c == 'yes') return 'black';
    return 'auto';
  }

  static String _speedOr(String v) {
    const allowed = {'human', 'fast', 'turbo', 'instant'};
    return allowed.contains(v) ? v : 'fast';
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

  Widget _title(String text) {
    return Text(
      text.toUpperCase(),
      style: const TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w600,
          letterSpacing: 0.8,
          color: Colors.grey),
    );
  }

  Widget _switch(String label, bool value, ValueChanged<bool> onChanged) {
    return Row(
      children: [
        Expanded(child: Text(label, style: const TextStyle(fontSize: 13))),
        Switch(value: value, onChanged: onChanged),
      ],
    );
  }
}
