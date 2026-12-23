@echo off
setlocal
cd /d "%~dp0"

call setup_web_windows.bat
if errorlevel 1 exit /b 1
set "PATH=%ProgramFiles%\nodejs;%LOCALAPPDATA%\Programs\nodejs;%PATH%"

start "Bitcoin On-Chain API" /D "%~dp0" cmd /k ".venv\Scripts\python.exe -m uvicorn bitcoin_onchain_api.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000"
start "Bitcoin On-Chain Web" /D "%~dp0frontend" cmd /k "npm run dev"
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:5173
