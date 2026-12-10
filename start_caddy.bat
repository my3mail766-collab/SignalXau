@echo off
cd /d "%~dp0"
caddy run --config Caddyfile
pause
