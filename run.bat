@echo off
REM Windows launcher: installs everything on first run, then starts the bot
REM in polling mode (no Render, no public URL needed).
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (set PYCMD=py -3) else (set PYCMD=python)

if not exist ".venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo Could not create the environment. Install Python 3.10+ from python.org and tick "Add Python to PATH".
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

if not exist ".venv\.installed" (
    echo Installing requirements - this takes a few minutes the first time...
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    if errorlevel 1 goto :fail
    patchright install chromium
    if errorlevel 1 goto :fail
    echo done> ".venv\.installed"
)

if "%BOT_TOKEN%"=="" set /p BOT_TOKEN=Paste the BOT_TOKEN from BotFather and press Enter:

set POLLING=1
echo Bot is starting. Leave this window open while you use it. Press Ctrl+C to stop.
python bot.py
pause
exit /b 0

:fail
echo Installation failed - see the messages above.
pause
exit /b 1
