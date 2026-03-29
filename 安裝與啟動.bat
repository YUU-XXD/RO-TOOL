@echo off
title RO Sniper

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.10+
    pause
    exit /b
)

echo Installing packages...
pip install mss opencv-python pillow keyboard pyautogui
echo.
echo Done! Starting...
echo.
python "%~dp0sniper.py"
pause
