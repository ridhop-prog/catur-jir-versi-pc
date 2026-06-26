import undetected_chromedriver as uc
import sys

print("Testing uc.Chrome with version_main=148")
try:
    options = uc.ChromeOptions()
    options.add_argument("--headless")  # run headless for fast test
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = uc.Chrome(options=options, version_main=148, use_subprocess=True)
    print("Success! Created uc.Chrome with version_main=148")
    print("Driver executable path used:", driver.patcher.executable_path)
    driver.quit()
except Exception as e:
    print("Failed with version_main=148:", e)

print("\nTesting uc.Chrome without version_main (default)")
try:
    options = uc.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = uc.Chrome(options=options, use_subprocess=True)
    print("Success! Created uc.Chrome without version_main")
    driver.quit()
except Exception as e:
    print("Failed default uc.Chrome:", e)
