# Sinyal XAUUSD Realtime (MetaTrader 5)

Dasbor sinyal emas: candle live dari MT5, pola candle, EMA, RSI, pivot, SND/SNR, breakout dan fake breakout, sinyal per timeframe.
Bukan saran keuangan. Sinyal tidak menjamin profit. Uji di akun demo dan gunakan stop loss.

## File
- `mt5_server.py` - server penghubung MT5 (API + menyajikan halaman)
- `analisis.py` - config, pivot, SNR/SND, breakout
- `index.html` - tampilan (butuh internet untuk memuat library chart dan GSAP)
- `start_server.bat` - menjalankan server dan menyalakan ulang otomatis bila berhenti
- `config.json` - dibuat otomatis (pengaturan EMA, pivot, tampilan)
- `password.txt` - dibuat sendiri (opsional tapi wajib bila dibuka ke internet)

## Menjalankan di PC Windows
1. Pasang Python 64-bit (centang "Add Python to PATH"), lalu `pip install MetaTrader5`
2. Buka MetaTrader 5 dan login (demo boleh)
3. Jalankan `python mt5_server.py` (atau klik dua kali `start_server.bat`)
4. Buka `http://localhost:8000`

Jika nama simbol broker berbeda: `http://localhost:8000/?symbol=XAUUSDm`

## Berjalan 24 jam di VPS Windows
1. Sewa VPS **Windows** (MT5 dan library Python hanya jalan di Windows). Saran awal: 2 vCPU, 4 GB RAM, lokasi dekat server broker
2. Pasang MT5, login akun, biarkan terbuka. Pasang Python dan `pip install MetaTrader5`
3. Salin semua file ke satu folder, buat `password.txt` berisi password kamu
4. Masukkan `start_server.bat` ke folder Startup Windows (Win+R, ketik `shell:startup`) agar jalan otomatis saat VPS menyala
5. Akses dari HP: paling aman lewat **Tailscale** (pasang di VPS dan HP, buka `http://100.x.x.x:8000`). Jangan membuka port 8000 ke seluruh internet tanpa HTTPS
6. Saat tutup Remote Desktop, pilih disconnect (bukan sign out) agar MT5 dan server tetap berjalan

## Keamanan
- Password memakai HTTP Basic: aman bila lewat Tailscale atau HTTPS, tidak aman lewat HTTP polos di internet
- Jangan upload `password.txt` dan `config.json` (sudah ada di `.gitignore`)
