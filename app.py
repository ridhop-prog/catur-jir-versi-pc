"""
Chess Bot Web Dashboard - app.py
Flask Web Dashboard to monitor and control the Chess Bot.
Provides high-fidelity real-time telemetry, configuration tuning, and interactive control.
"""

import sys
import os
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
from bot import ChessBot

app = Flask(__name__)
app.config['SECRET_KEY'] = 'chess_bot_secret_key_123!'
# Set cors_allowed_origins to '*' to allow all connections
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Create a callback to emit socketio events from within the ChessBot class
def socketio_emit_cb(event, data):
    socketio.emit(event, data)

# Instantiate the global chess bot
bot = ChessBot(socketio_emit_cb=socketio_emit_cb)

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('connect')
def handle_connect():
    # Send current state to newly connected client
    emit('status_change', {
        'status': 'Running' if bot.driver and bot.is_running else 'Stopped',
        'game_in_progress': bot.game_in_progress
    })
    emit('board_update', {
        'fen': bot.board.fen(),
        'turn': 'white' if bot.board.turn == 1 else 'black',
        'game_in_progress': bot.game_in_progress,
        'is_my_turn': bot.is_my_turn,
        'flipped': bot._is_board_flipped() if bot.driver else False,
        'target_elo': getattr(bot, "target_elo", 0),
        'current_elo': getattr(bot, "current_elo", 0),
        'techniques': {
            'markdown': getattr(bot, "techniques_markdown", ""),
            'openings': getattr(bot, "learned_openings", []),
            'piece_values': getattr(bot, "learned_piece_values", {}),
            'heuristics': getattr(bot, "learned_heuristics", {}),
            'concepts': getattr(bot, "learned_concepts", [])
        }
    })
    # Send all existing logs
    for log_entry in bot.logs:
        emit('log', log_entry)

@socketio.on('start_bot')
def handle_start_bot(data=None, *args):
    if not bot.is_running:
        # Apply game mode and time control from dashboard before starting
        if data and isinstance(data, dict):
            config_update = {}
            if 'game_mode' in data:
                config_update['game_mode'] = data['game_mode']
            if 'time_control' in data:
                config_update['time_control'] = data['time_control']
            if 'target_elo' in data:
                config_update['target_elo'] = data['target_elo']
            if config_update:
                bot.set_config(config_update)
        bot.start()
        return {'success': True, 'message': 'Bot launched successfully'}
    return {'success': False, 'message': 'Bot is already running'}

@socketio.on('stop_bot')
def handle_stop_bot(*args):
    if bot.is_running:
        bot.stop()
        return {'success': True, 'message': 'Bot stopped successfully'}
    return {'success': False, 'message': 'Bot is not running'}

@socketio.on('pause_bot')
def handle_pause_bot(*args):
    if bot.is_running:
        bot.is_paused = True
        bot.log("Bot paused by user.", "warn")
        return {'success': True}
    return {'success': False, 'message': 'Bot is not running'}

@socketio.on('resume_bot')
def handle_resume_bot(*args):
    if bot.is_running:
        bot.is_paused = False
        bot.log("Bot resumed by user.", "success")
        if bot.driver:
            bot.trigger_re_sync()
        return {'success': True}
    return {'success': False, 'message': 'Bot is not running'}

@socketio.on('update_settings')
def handle_update_settings(data):
    bot.set_config(data)
    return {'success': True, 'message': 'Settings updated successfully'}

@socketio.on('force_move')
def handle_force_move(*args):
    if not bot.driver:
        return {'success': False, 'message': 'Browser is not open. Start bot first.'}
    if not bot.game_in_progress:
        return {'success': False, 'message': 'No active game detected.'}
    
    # Run the move in a separate thread so we don't block the WebSocket connection
    def make_move_async():
        bot.make_best_move()
        
    import threading
    threading.Thread(target=make_move_async, daemon=True).start()
    return {'success': True, 'message': 'Move calculation initiated'}

@socketio.on('re_sync')
def handle_re_sync(*args):
    if not bot.driver:
        return {'success': False, 'message': 'Browser is not open. Start bot first.'}
        
    bot.trigger_re_sync()
    return {'success': True, 'message': 'Board re-sync initiated'}

@socketio.on('clear_logs')
def handle_clear_logs(*args):
    bot.logs = []
    return {'success': True}

@socketio.on('upload_techniques')
def handle_upload_techniques(data):
    if data and isinstance(data, dict) and 'markdown' in data:
        bot.load_techniques_from_markdown(data['markdown'])
        return {'success': True, 'message': 'Chess techniques learned successfully!'}
    return {'success': False, 'message': 'Invalid techniques format'}


if __name__ == '__main__':
    # Force output encoding to UTF-8 to support Emojis on Windows terminals if supported
    try:
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    except Exception:
        pass
        
    print("\n" + "="*60)
    print(" >>> AUTOMATED CHESS BOT DASHBOARD STARTED SUCCESSFULLY <<<")
    print("      Open http://127.0.0.1:5000 in your browser")
    print("="*60 + "\n")
    
    socketio.run(app, host='127.0.0.1', port=5000, debug=True, allow_unsafe_werkzeug=True)
