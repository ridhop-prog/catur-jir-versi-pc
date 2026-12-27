/// Layar log real-time dari backend.
library;

import 'package:flutter/material.dart';

import '../bot_client.dart';

class LogsScreen extends StatelessWidget {
  final BotClient client;

  const LogsScreen({super.key, required this.client});

  Color _color(String level) {
    switch (level) {
      case 'success':
        return const Color(0xFF34D399);
      case 'error':
        return const Color(0xFFF87171);
      case 'warn':
        return const Color(0xFFFBBF24);
      case 'move':
        return const Color(0xFF2DD4BF);
      default:
        return Colors.grey;
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: client,
      builder: (context, _) {
        final logs = client.logs.reversed.toList();
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
              child: Row(
                children: [
                  Text('${client.logs.length} entri',
                      style:
                          const TextStyle(fontSize: 12, color: Colors.grey)),
                  const Spacer(),
                  TextButton.icon(
                    onPressed: () {
                      client.clearLogs();
                      client.clearLogsLocal();
                    },
                    icon: const Text('🗑'),
                    label: const Text('Bersihkan'),
                  ),
                ],
              ),
            ),
            Expanded(
              child: logs.isEmpty
                  ? const Center(
                      child: Text('Belum ada log',
                          style: TextStyle(color: Colors.grey)))
                  : ListView.builder(
                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
                      itemCount: logs.length,
                      itemBuilder: (context, i) {
                        final l = logs[i];
                        return Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              SizedBox(
                                width: 56,
                                child: Text(
                                  l.timestamp.isEmpty ? '--:--' : l.timestamp,
                                  style: const TextStyle(
                                    fontSize: 10,
                                    fontFamily: 'monospace',
                                    color: Colors.grey,
                                  ),
                                ),
                              ),
                              Container(
                                width: 7,
                                height: 7,
                                margin: const EdgeInsets.only(top: 5, right: 8),
                                decoration: BoxDecoration(
                                  color: _color(l.level),
                                  shape: BoxShape.circle,
                                ),
                              ),
                              Expanded(
                                child: Text(
                                  l.message,
                                  style: const TextStyle(
                                    fontSize: 12,
                                    fontFamily: 'monospace',
                                    height: 1.4,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
            ),
          ],
        );
      },
    );
  }
}
