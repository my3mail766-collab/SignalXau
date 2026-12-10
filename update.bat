@echo off
cd /d "%~dp0"
echo Mengambil pembaruan dari GitHub...
git pull
if errorlevel 1 (
  echo Gagal git pull. Cek koneksi atau login GitHub.
  pause
  exit /b 1
)
echo Menghentikan server lama...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*mt5_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Selesai. Jika start_publik.bat sedang berjalan, server menyala lagi otomatis dalam 5 detik.
pause
