@echo off
cd /d "%~dp0"
:loop
python mt5_server.py
echo Server berhenti, mencoba lagi dalam 5 detik...
timeout /t 5 >nul
goto loop
