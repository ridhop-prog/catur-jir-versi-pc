import time
from bot import ChessBot

modes = ['online', 'computer', 'coach', 'friend', 'tournament']

for mode in modes:
    print(f"\n--- Testing mode: {mode} ---")
    bot = ChessBot()
    bot.set_config({'game_mode': mode})
    bot.start()
    # Give it some time to launch and navigate
    time.sleep(10)
    if bot.driver:
        try:
            current_url = bot.driver.current_url
        except Exception as e:
            current_url = f"Error getting URL: {e}"
    else:
        current_url = 'No driver'
    print(f"Mode {mode} opened URL: {current_url}")
    # Stop bot and close browser
    bot.stop()
    time.sleep(2)
print("\nAll modes tested.")
