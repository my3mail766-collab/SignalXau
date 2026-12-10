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

## Mode publik dengan domain dan HTTPS (Caddy)
1. Arahkan domain/subdomain (mis. lewat DuckDNS atau A record di registrar) ke IP publik VPS
2. Unduh `caddy.exe` (Windows amd64) dari caddyserver.com/download, simpan di folder proyek
3. Edit `Caddyfile`, ganti `sinyal.domainkamu.com` dengan domainmu
4. Buka port **80 dan 443** (firewall Windows dan panel VPS). Port 8000 JANGAN dibuka ke luar.
   PowerShell (Administrator): `New-NetFirewallRule -DisplayName "Web 80 443" -Direction Inbound -Protocol TCP -LocalPort 80,443 -Action Allow`
5. Buat `password.txt` (wajib), buka MT5
6. Jalankan `start_publik.bat`, lalu `start_caddy.bat` (dua jendela terpisah)
7. Buka `https://domainkamu`

Setelah 5 kali salah password, alamat tersebut diblokir 10 menit.

## Online lewat Cloudflare Tunnel (tanpa buka port, tanpa IP publik)
**A. Coba cepat (tanpa akun dan domain)**
1. Buka MT5, buat `password.txt`, jalankan `start_publik.bat`
2. Unduh `cloudflared` untuk Windows (amd64) dari halaman unduhan Cloudflare, ganti nama jadi `cloudflared.exe`, simpan di folder proyek
3. Klik `start_cloudflare.bat`, cari alamat `https://xxxx.trycloudflare.com` di jendela, buka dari HP
4. Alamat acak dan berubah tiap dijalankan; hanya untuk percobaan

**B. Alamat tetap 24 jam (butuh domain yang dikelola Cloudflare)**
1. Tambahkan domain ke akun Cloudflare (gratis), ganti nameserver di registrar
2. Dashboard Cloudflare: Zero Trust > Networks > Tunnels > Create a tunnel > Cloudflared > pilih Windows
3. Di VPS (Command Prompt sebagai Administrator): `cloudflared.exe service install <TOKEN>`
4. Tambahkan Public Hostname: sinyal.domainkamu.com, Service: HTTP, localhost:8000
5. Buka `https://sinyal.domainkamu.com`

## Memperbarui aplikasi (tunnel Cloudflare tidak perlu diubah)
- Hanya `index.html` yang berubah: ganti file di VPS lalu refresh browser (tidak perlu restart)
- File `.py` berubah: ganti file lalu restart server (tutup jendela server, buka lagi `start_publik.bat`)
- Otomatis lewat GitHub: di VPS pasang Git, `git clone` repositori ke folder proyek, lalu klik `update.bat` setiap ada pembaruan (git pull + restart server). `password.txt` dan `config.json` tidak tertimpa karena ada di `.gitignore`

## Revisi 2.0
- **Chart** tidak bisa disentuh (halaman tetap bisa di-scroll), tombol + / - untuk zoom, candle terkini selalu di tengah
- **Fundamental** (tombol di samping D1): bias emas dari berita USD berpengaruh. Sumber data: Narwhal API (narwhalapi.com). Butuh `pip install narwhalapi` (Python 3.10+) dan file `apikey.txt` berisi API key Narwhal (daftar di narwhalapi.com; cek paket, kuota, dan syarat pemakaiannya di halaman pricing dan terms mereka). Tanpa key, panel menampilkan "Data belum tersedia"
- **Pola tren**: Double Top/Bottom, Triple Top/Bottom, Head & Shoulders (dan Inverse), Pola N, Triangle, Wedge, Rectangle, Flag/Pennant. Digambar di chart dan ada panel per timeframe
- **Harami** (Bullish, Bearish, Cross) ditambahkan ke pola candle dengan filter tren sebelumnya dan konfirmasi candle berikutnya atau dekat level SNR/pivot
