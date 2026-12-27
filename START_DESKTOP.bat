@echo off
cd /d "%~dp0"
if exist "%~dp0GrandmasterAI.vbs" (
    start "" wscript //nologo "%~dp0GrandmasterAI.vbs"
    exit /b 0
)
where pyw >nul 2>nul && (start "" pyw "run_desktop.py" & exit /b 0)
where pythonw >nul 2>nul && (start "" pythonw "run_desktop.py" & exit /b 0)
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'python' -ArgumentList 'run_desktop.py' -WorkingDirectory '%CD%' -WindowStyle Hidden"
exit /b 0
