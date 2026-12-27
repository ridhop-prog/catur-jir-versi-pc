@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Grandmaster AI - Chess Bot

echo ============================================
echo  Grandmaster AI - 1 KLIK LANGSUNG JALAN
echo ============================================

REM --- Cari Python ---
where py >nul 2>nul
if %errorlevel%==0 (
  set PY=py
) else (
  set PY=python
)
%PY% --version >nul 2>nul
if %errorlevel% neq 0 (
  echo [ERROR] Python tidak ditemukan! Install dulu dari python.org
  pause
  exit /b 1
)

REM --- Install requirements sekali aja (kalau belum) ---
if not exist ".deps_ok" (
  echo [1/2] Install requirements pertama kali...
  %PY% -m pip install -r requirements.txt
  if %errorlevel% neq 0 (
    echo [ERROR] Gagal install requirements.
    pause
    exit /b 1
  )
  echo ok > ".deps_ok"
)

echo [2/2] Menjalankan bot + buka browser otomatis...
echo Browser kebuka sendiri (sudah login otomatis).
echo Kalau buka manual: http://127.0.0.1:5000 + token dari file .gmai_token
echo Tutup window ini untuk stop bot.
echo.

REM NO_BROWSER=0 = browser dibuka otomatis dari app.py
set HOST=127.0.0.1
set PORT=5000
%PY% app.py
pause
