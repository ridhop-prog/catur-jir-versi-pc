import os
import re
import subprocess
import winreg

def get_chrome_version():
    try:
        # Try registry first
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon")
        version, _ = winreg.QueryValueEx(key, "version")
        return version
    except Exception:
        pass
        
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Google Chrome")
        version, _ = winreg.QueryValueEx(key, "DisplayVersion")
        return version
    except Exception:
        pass

    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Google Chrome")
        version, _ = winreg.QueryValueEx(key, "DisplayVersion")
        return version
    except Exception:
        pass
        
    # Try looking for chrome.exe and running it with --version or getting details
    paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")
    ]
    for path in paths:
        if os.path.exists(path):
            try:
                # On Windows, we can use wmic or powershell to get file version
                cmd = f'powershell -Command "(Get-Item \'{path}\').VersionInfo.ProductVersion"'
                res = subprocess.check_output(cmd, shell=True).decode().strip()
                if res:
                    return res
            except Exception:
                pass
    return None

print("Detected Chrome version:", get_chrome_version())

import undetected_chromedriver as uc
print("undetected_chromedriver version:", uc.__version__)
