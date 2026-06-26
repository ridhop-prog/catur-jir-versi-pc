"""run_desktop.py — PyWebView launcher untuk Grandmaster AI Chess Bot"""
import sys
import time
import threading
import urllib.request


def start_flask():
    from app import app, socketio
    socketio.run(app, host="127.0.0.1", port=5000,
                 allow_unsafe_werkzeug=True, log_output=False)


def wait_for_server(url: str, timeout: float = 10.0) -> bool:
    """Poll server sampai siap atau timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.3):
                return True
        except Exception:
            time.sleep(0.2)
    return False


def main():
    try:
        import webview
    except ImportError as e:
        print(
            f"PyWebView initialization failed: {e}. Desktop mode unavailable.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Start Flask server di daemon thread
    flask_thread = threading.Thread(target=start_flask, daemon=True)
    flask_thread.start()

    url = "http://127.0.0.1:5000"
    if not wait_for_server(url):
        print(
            "PyWebView initialization failed: Flask server did not start. "
            "Desktop mode unavailable.",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        webview.create_window(
            title="Grandmaster AI",
            url=url,
            width=1280,
            height=800,
            resizable=True,
            min_size=(375, 600),
        )
        webview.start()
    except Exception as e:
        print(
            f"PyWebView initialization failed: {e}. Desktop mode unavailable.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
