@echo off
setlocal EnableExtensions

set "APP_ROOT=%~dp0"
set "PYTHON_EXE=%APP_ROOT%.venv\Scripts\python.exe"

echo.
echo Bitcoin On-Chain web setup
echo =========================
echo.

where node >nul 2>nul
if errorlevel 1 goto install_node
goto check_npm

:install_node
where winget >nul 2>nul
if errorlevel 1 goto node_manual
echo Node.js is missing. Installing the Node.js LTS release with WinGet...
winget install --id OpenJS.NodeJS.LTS --exact --accept-source-agreements --accept-package-agreements
if errorlevel 1 goto node_install_failed
set "PATH=%ProgramFiles%\nodejs;%LOCALAPPDATA%\Programs\nodejs;%PATH%"
where node >nul 2>nul
if errorlevel 1 goto node_restart

:check_npm
where npm >nul 2>nul
if errorlevel 1 goto npm_missing
echo Node.js and npm are available.

if not exist "%PYTHON_EXE%" goto create_venv
goto install_python_packages

:create_venv
where py >nul 2>nul
if errorlevel 1 goto python_missing
echo Creating the project Python environment...
py -3 -m venv "%APP_ROOT%.venv"
if errorlevel 1 goto venv_failed

:install_python_packages
echo Installing Python dependencies...
call "%PYTHON_EXE%" -m pip install -r "%APP_ROOT%requirements.txt"
if errorlevel 1 goto pip_failed

echo Installing frontend dependencies...
pushd "%APP_ROOT%frontend"
call npm install
if errorlevel 1 (
  popd
  goto npm_install_failed
)
popd

echo.
echo Setup complete. Start the API and frontend in separate PowerShell windows:
echo.
echo   .\.venv\Scripts\python.exe -m uvicorn bitcoin_onchain_api.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
echo.
echo   Set-Location .\frontend; npm run dev
echo.
echo Then open http://127.0.0.1:5173
exit /b 0

:node_manual
echo WinGet is unavailable. Install Node.js LTS from https://nodejs.org/en/download, reopen this script, and run it again.
exit /b 1

:node_install_failed
echo Node.js installation failed. If WinGet requested confirmation or elevation, complete it and rerun this script.
exit /b 1

:node_restart
echo Node.js was installed, but this process cannot find it yet. Close this window and rerun setup_web_windows.bat.
exit /b 1

:npm_missing
echo Node.js is available but npm is not on PATH. Repair the Node.js LTS installation, reopen this script, and try again.
exit /b 1

:python_missing
echo Python was not found. Install Python 3 and the Python Launcher, then rerun this script.
exit /b 1

:venv_failed
echo Could not create the project's Python virtual environment.
exit /b 1

:pip_failed
echo Python dependency installation failed. Check the message above, then rerun this script.
exit /b 1

:npm_install_failed
echo Frontend dependency installation failed. Check the message above, then rerun this script.
exit /b 1
