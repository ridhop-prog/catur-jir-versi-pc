/// Grandmaster AI — remote dashboard Flutter.
///
/// Satu codebase untuk HP (Android/iOS) dan laptop (web/desktop).
/// Otomasi catur (Selenium + Stockfish) TETAP berjalan di backend Python
/// pada laptop; aplikasi ini adalah monitor + remote control via Socket.IO.
library;

import 'package:flutter/material.dart';

import 'bot_client.dart';
import 'screens/dashboard_screen.dart';
import 'screens/logs_screen.dart';
import 'screens/settings_screen.dart';

void main() {
  runApp(const GrandmasterApp());
}

class GrandmasterApp extends StatelessWidget {
  const GrandmasterApp({super.key});

  @override
  Widget build(BuildContext context) {
    const seed = Color(0xFF2DD4BF);
    return MaterialApp(
      title: 'Grandmaster AI',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        scaffoldBackgroundColor: const Color(0xFF0E1116),
        colorScheme: ColorScheme.fromSeed(
          seedColor: seed,
          brightness: Brightness.dark,
        ).copyWith(
          surface: const Color(0xFF171C24),
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xFF0E1116),
          elevation: 0,
          centerTitle: false,
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: const Color(0xFF1F2630),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(9),
            borderSide: BorderSide.none,
          ),
        ),
      ),
      home: const HomeShell(),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  late final BotClient _client;
  int _tab = 0;

  @override
  void initState() {
    super.initState();
    _client = BotClient();
    _client.init();
  }

  @override
  void dispose() {
    _client.disconnect();
    _client.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      DashboardScreen(client: _client),
      SettingsScreen(client: _client),
      LogsScreen(client: _client),
    ];
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            const Text('♚ Grandmaster AI',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 17)),
            const SizedBox(width: 10),
            ListenableBuilder(
              listenable: _client,
              builder: (context, _) => _connChip(),
            ),
          ],
        ),
      ),
      body: IndexedStack(index: _tab, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(
              icon: Icon(Icons.dashboard_outlined),
              selectedIcon: Icon(Icons.dashboard),
              label: 'Board'),
          NavigationDestination(
              icon: Icon(Icons.settings_outlined),
              selectedIcon: Icon(Icons.settings),
              label: 'Atur'),
          NavigationDestination(
              icon: Icon(Icons.receipt_long_outlined),
              selectedIcon: Icon(Icons.receipt_long),
              label: 'Log'),
        ],
      ),
    );
  }

  Widget _connChip() {
    final (text, color) = switch (_client.conn) {
      ConnState.connected => ('● Live', const Color(0xFF34D399)),
      ConnState.connecting => ('● …', const Color(0xFFFBBF24)),
      ConnState.disconnected => ('● Off', Colors.grey),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(99),
      ),
      child: Text(text,
          style: TextStyle(fontSize: 11, color: color, fontWeight: FontWeight.w600)),
    );
  }
}
