/// Klien Socket.IO ke backend Python (`app.py`).
///
/// Satu-satunya jembatan antara aplikasi Flutter dan mesin bot:
/// menerima `status_change` / `board_update` / `log` / `color_detected`,
/// mengirim perintah `start_bot`, `stop_bot`, `update_settings`, dll.
/// UI cukup `watch`/`listen` ke [BotClient] (ChangeNotifier).
library;

import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:socket_io_client/socket_io_client.dart' as io;

import 'models.dart';

enum ConnState { disconnected, connecting, connected }

class BotClient extends ChangeNotifier {
  static const _prefsKey = 'server_url';
  static const _prefsKeyToken = 'auth_token';
  static const defaultUrl = 'http://127.0.0.1:5000';
  static const _ackTimeout = Duration(seconds: 8);
  static const _maxLogs = 400;

  io.Socket? _socket;
  ConnState _conn = ConnState.disconnected;
  String _serverUrl = defaultUrl;
  String _token = '';

  // --- status bot ---
  bool botRunning = false;
  bool gameInProgress = false;
  bool isPaused = false;
  bool isMyTurn = false;
  String turn = 'white';

  // --- papan ---
  String fen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  bool flipped = false;
  String? suggestedMove;
  List<PathLine> paths = [];
  Tactics tactics = const Tactics();
  List<EvalPoint> evalHistory = [];
  double lastEval = 0;
  int engineDepth = 12;
  int moveNumber = 1;

  // --- konfigurasi (cermin dari server) ---
  String myColor = 'auto';
  String speedMode = 'fast';
  String timeControl = '5';
  int targetElo = 0;
  int currentElo = 0;
  bool blitz2800 = true;
  bool autoPlay = true;
  bool autoResign = false;
  bool autoDraw = false;
  bool stealthMode = true;
  int maxGamesSession = 0;
  int gamesThisSession = 0;
  String gameMode = 'online';
  String? detectedColor;
  String? savedAccount;
  List<String> savedAccounts = const [];

  // --- lain-lain ---
  GameStats stats = const GameStats();
  bool engineLocal = false;
  List<HistoryGame> history = [];
  int openingsCount = 0;
  int conceptsCount = 0;
  final List<BotLog> logs = [];

  ConnState get conn => _conn;
  String get serverUrl => _serverUrl;
  String get authToken => _token;
  bool get connected => _conn == ConnState.connected;

  /// Muat URL + token tersimpan lalu hubungkan otomatis.
  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    _serverUrl = prefs.getString(_prefsKey) ?? defaultUrl;
    _token = prefs.getString(_prefsKeyToken) ?? '';
    notifyListeners();
    connect(_serverUrl);
  }

  /// Simpan token akses (lihat console server / env GMAI_TOKEN) lalu reconnect.
  Future<void> setToken(String t) async {
    _token = t.trim();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefsKeyToken, _token);
    notifyListeners();
    if (_socket != null) connect(_serverUrl);
  }

  /// Normalisasi input user: tambah skema bila kosong, buang garis miring akhir.
  static String normalizeUrl(String raw) {
    var u = raw.trim();
    if (u.isEmpty) return defaultUrl;
    if (!u.startsWith('http://') && !u.startsWith('https://')) {
      u = 'http://$u';
    }
    while (u.endsWith('/')) {
      u = u.substring(0, u.length - 1);
    }
    return u;
  }

  Future<void> connect(String rawUrl, {String? token}) async {
    disconnect();
    _serverUrl = normalizeUrl(rawUrl);
    if (token != null) _token = token.trim();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefsKey, _serverUrl);
    await prefs.setString(_prefsKeyToken, _token);
    _conn = ConnState.connecting;
    notifyListeners();

    final socket = io.io(
      _serverUrl,
      io.OptionBuilder()
          .setTransports(['websocket'])
          .setAuth({'token': _token})
          .setQuery({'token': _token})
          .enableReconnection()
          .setReconnectionDelay(2000)
          .build(),
    );
    _socket = socket;

    socket.onConnect((_) {
      _conn = ConnState.connected;
      notifyListeners();
    });
    socket.onDisconnect((_) {
      if (_socket == socket) {
        _conn = ConnState.disconnected;
        notifyListeners();
      }
    });
    socket.onConnectError((_) {
      if (_socket == socket) {
        _conn = ConnState.disconnected;
        notifyListeners();
      }
    });
    socket.on('status_change', (data) {
      final m = _asMap(data);
      botRunning = m['status'] == 'Running';
      gameInProgress = m['game_in_progress'] == true;
      notifyListeners();
    });
    socket.on('board_update', (data) {
      _applyBoard(_asMap(data));
    });
    socket.on('log', (data) {
      addLog(BotLog.fromMap(_asMap(data)));
    });
    socket.on('color_detected', (data) {
      final m = _asMap(data);
      detectedColor = '${m['detected_color'] ?? '?'}';
      addLog(BotLog(
          timestamp: '', level: 'info', message: 'Warna terdeteksi: $detectedColor'));
    });
    socket.connect();
  }

  void disconnect() {
    try {
      _socket?.dispose();
    } catch (_) {}
    _socket = null;
    _conn = ConnState.disconnected;
    notifyListeners();
  }

  void addLog(BotLog log) {
    logs.add(log);
    while (logs.length > _maxLogs) {
      logs.removeAt(0);
    }
    notifyListeners();
  }

  void clearLogsLocal() {
    logs.clear();
    notifyListeners();
  }

  // ---------- perintah ke server (semua tahan gagal / timeout) ----------

  Future<Map<String, dynamic>> _emitAck(String event,
      [dynamic data]) async {
    final s = _socket;
    if (s == null || !connected) return {'success': false, 'message': 'Tidak terhubung'};
    try {
      final completer = Completer<Map<String, dynamic>>();
      s.emitWithAck(event, data ?? {}, ack: (dynamic res) {
        if (!completer.isCompleted) {
          completer.complete(_asMap(res));
        }
      });
      return completer.future.timeout(_ackTimeout, onTimeout: () => {'success': true});
    } catch (e) {
      return {'success': false, 'message': '$e'};
    }
  }

  void _emit(String event, [dynamic data]) {
    try {
      _socket?.emit(event, data ?? {});
    } catch (_) {}
  }

  Future<Map<String, dynamic>> startBot(
      {required String gameMode,
      required String timeControl,
      required int targetElo}) {
    return _emitAck('start_bot', {
      'game_mode': gameMode,
      'time_control': timeControl,
      'target_elo': targetElo,
    });
  }

  Future<Map<String, dynamic>> stopBot() => _emitAck('stop_bot', {});
  Future<Map<String, dynamic>> forceMove() => _emitAck('force_move', {});
  Future<Map<String, dynamic>> resign() => _emitAck('resign', {});
  Future<Map<String, dynamic>> offerDraw() => _emitAck('offer_draw', {});
  Future<Map<String, dynamic>> resetStats() => _emitAck('reset_stats', {});

  Future<Map<String, dynamic>> getPgn() => _emitAck('get_pgn', {});

  Future<Map<String, dynamic>> loginAccount(String username, String password,
          {bool remember = false}) =>
      _emitAck('login_account',
          {'username': username, 'password': password, 'remember': remember});

  Future<Map<String, dynamic>> loginSaved({String? username}) => _emitAck(
      'login_saved', username == null ? {} : {'username': username});

  Future<Map<String, dynamic>> forgetAccount({String? username}) => _emitAck(
      'forget_account', username == null ? {} : {'username': username});

  Future<Map<String, dynamic>> signupAccount(
          String username, String email, String password) =>
      _emitAck('signup_account',
          {'username': username, 'email': email, 'password': password});

  Future<Map<String, dynamic>> signupCheck() => _emitAck('signup_check', {});

  void pauseBot() => _emit('pause_bot', {});
  void resumeBot() => _emit('resume_bot', {});
  void resync() => _emit('re_sync', {});
  void clearLogs() => _emit('clear_logs', {});
  void updateSettings(Map<String, dynamic> cfg) => _emit('update_settings', cfg);
  void uploadTechniques(String markdown) =>
      _emit('upload_techniques', {'markdown': markdown});

  void setPaused(bool paused) {
    isPaused = paused;
    notifyListeners();
  }

  // ---------- parsing ----------

  static Map<String, dynamic> _asMap(dynamic data) {
    if (data is Map) return data.cast<String, dynamic>();
    return <String, dynamic>{};
  }

  void _applyBoard(Map<String, dynamic> m) {
    if (m.isEmpty) return;
    if (m['fen'] is String && (m['fen'] as String).isNotEmpty) {
      fen = m['fen'] as String;
      final parts = fen.split(' ');
      if (parts.length >= 6) moveNumber = int.tryParse(parts[5]) ?? 1;
    }
    if (m['turn'] is String) turn = m['turn'] as String;
    if (m['game_in_progress'] is bool) {
      gameInProgress = m['game_in_progress'] as bool;
    }
    if (m['is_my_turn'] is bool) isMyTurn = m['is_my_turn'] as bool;
    if (m['flipped'] is bool) flipped = m['flipped'] as bool;
    suggestedMove = m['suggested_move']?.toString();
    if (m['path_plannings'] is List) {
      paths = (m['path_plannings'] as List)
          .whereType<Map>()
          .map((e) => PathLine.fromMap(e.cast<String, dynamic>()))
          .toList();
    }
    if (m['tactics'] is Map) {
      tactics = Tactics.fromMap((m['tactics'] as Map).cast<String, dynamic>());
    }
    if (m['eval_history'] is List) {
      evalHistory = (m['eval_history'] as List)
          .whereType<Map>()
          .map((e) => EvalPoint.fromMap(e.cast<String, dynamic>()))
          .toList();
    }
    if (m['last_eval'] is num) lastEval = (m['last_eval'] as num).toDouble();
    if (m['engine_depth'] is num) {
      engineDepth = (m['engine_depth'] as num).toInt();
    }
    if (m['game_history'] is List) {
      history = (m['game_history'] as List)
          .whereType<Map>()
          .map((e) => HistoryGame.fromMap(e.cast<String, dynamic>()))
          .toList();
    }
    if (m['stats'] is Map) {
      stats = GameStats.fromMap((m['stats'] as Map).cast<String, dynamic>());
    }
    if (m['engine_status'] is Map) {
      final es = (m['engine_status'] as Map).cast<String, dynamic>();
      engineLocal = es['local_available'] == true;
    }
    if (m['techniques'] is Map) {
      final t = (m['techniques'] as Map).cast<String, dynamic>();
      final openings = t['openings'];
      final concepts = t['concepts'];
      openingsCount = openings is List ? openings.length : 0;
      conceptsCount = concepts is List ? concepts.length : 0;
    }
    // cermin konfigurasi (jangan timpa field teks saat user mengetik:
    // layar pengaturan hanya membaca nilai awal sekali)
    if (m['my_color'] is String) myColor = m['my_color'] as String;
    if (m['speed_mode'] is String) speedMode = m['speed_mode'] as String;
    if (m['time_control'] is String) timeControl = m['time_control'] as String;
    if (m['target_elo'] is num) targetElo = (m['target_elo'] as num).toInt();
    if (m['current_elo'] is num) {
      currentElo = (m['current_elo'] as num).toInt();
    }
    if (m['blitz_2800_mode'] is bool) blitz2800 = m['blitz_2800_mode'] as bool;
    if (m['auto_resign'] is bool) autoResign = m['auto_resign'] as bool;
    if (m['auto_draw_accept'] is bool) autoDraw = m['auto_draw_accept'] as bool;
    if (m['stealth_mode'] is bool) stealthMode = m['stealth_mode'] as bool;
    if (m['max_games_session'] is num) {
      maxGamesSession = (m['max_games_session'] as num).toInt();
    }
    if (m['games_this_session'] is num) {
      gamesThisSession = (m['games_this_session'] as num).toInt();
    }
    if (m['game_mode'] is String) gameMode = m['game_mode'] as String;
    if (m['detected_color'] != null) {
      detectedColor = '${m['detected_color']}';
    }
    if (m['saved_account'] is String) {
      savedAccount = m['saved_account'] as String;
    } else if (m.containsKey('saved_account')) {
      savedAccount = null;
    }
    if (m['saved_accounts'] is List) {
      savedAccounts = (m['saved_accounts'] as List)
          .whereType<String>()
          .toList(growable: false);
      if (savedAccount == null && savedAccounts.isNotEmpty) {
        savedAccount = savedAccounts.first;
      }
    }
    notifyListeners();
  }
}
