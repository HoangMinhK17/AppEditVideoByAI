@echo off
title Auto Video Editor AI
cd /d "%~dp0"
echo ===================================================
echo     KHOI DONG AUTO VIDEO EDITOR AI
echo ===================================================
python main.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [LOI] Khong the khoi chay ung dung!
    pause
)
