@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Build GrandmasterAI.exe

where py >nul 2>nul
if %errorlevel%==0 (
  set PY=py
) else (
  set PY=python
)

echo [1/3] Install PyInstaller + deps...
%PY% -m pip install pyinstaller -r requirements.txt -r requirements-desktop.txt

echo [2/3] Building EXE (tunggu 2-5 menit)...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name GrandmasterAI --add-data "templates;templates" --add-data "techniques.md;." --add-data "stats.json;." --collect-all flask_socketio --collect-all socketio --collect-all engineio --collect-all bidict --hidden-import engineio.async_drivers.threading run_desktop.py

echo [3/3] Copy stockfish.exe ke dist...
if exist "stockfish.exe" copy /y "stockfish.exe" "dist\stockfish.exe" >nul

echo.
echo SELESAI! File ada di: dist\GrandmasterAI.exe
echo Copy stockfish.exe + chrome_profile sek folder dengan EXE kalau mau pindah PC.
pause
