@echo off
cd /d "%~dp0"
echo Cari alamat https://....trycloudflare.com di jendela ini, lalu buka dari HP.
cloudflared.exe tunnel --url http://localhost:8000
pause
