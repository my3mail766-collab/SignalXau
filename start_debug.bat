@echo off
cd /d "%~dp0"
set SINYAL_LOG=1
set SINYAL_HOST=127.0.0.1
python mt5_server.py
pause
