# mt5_server.py - penghubung MetaTrader 5 -> halaman sinyal XAUUSD
# Jalankan: python mt5_server.py   lalu buka http://localhost:8000
import json, os, re, socket, datetime, base64, hmac, time
import MetaTrader5 as mt5
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import analisis  # [REVISI 1,3,4,5]

PORT = 8123
HOST = os.environ.get("SINYAL_HOST", "0.0.0.0")  # [REVISI 7] 127.0.0.1 = hanya lewat Caddy (mode publik)
DEFAULT_SYMBOL = "XAUUSD"   # ganti jika broker memakai nama lain, mis. XAUUSDm / GOLD
# [REVISI 2] timeframe lengkap
TF = {"M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30,
      "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4, "D1": mt5.TIMEFRAME_D1}
HERE = os.path.dirname(os.path.abspath(__file__))
_cache = {}

# [REVISI 7] password (opsional): isi file password.txt di folder ini; kosong/tidak ada = tanpa password
def load_password():
    p = os.path.join(HERE, "password.txt")
    return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else ""
PASSWORD = load_password()

def pick_symbol(want):
    if want in _cache: return _cache[want]
    result = want if mt5.symbol_select(want, True) else None
    if not result:
        names = [s.name for s in (mt5.symbols_get() or [])]
        for prefix in ("XAUUSD", "GOLD"):
            result = next((n for n in names if n.upper().startswith(prefix)), None)
            if result: mt5.symbol_select(result, True); break
    if result:
        print("Simbol dipakai:", result); _cache[want] = result
    return result

def ensure_mt5():  # [REVISI 2] cek koneksi, sambung ulang otomatis bila terputus
    ti = mt5.terminal_info()
    if ti is None or not ti.connected:
        mt5.shutdown()
        return mt5.initialize() and bool(mt5.terminal_info() and mt5.terminal_info().connected)
    return True

class Handler(BaseHTTPRequestHandler):
    def authed(self):  # [REVISI 7] HTTP Basic: nama pengguna bebas, password harus cocok
        if not PASSWORD: return True
        h = self.headers.get("Authorization", "")
        try: pw = base64.b64decode(h[6:]).decode().split(":", 1)[1] if h.startswith("Basic ") else None
        except Exception: pw = None
        ok = pw is not None and hmac.compare_digest(pw.encode(), PASSWORD.encode())
        ip = self.client_ip()
        if ok: Handler.FAILS.pop(ip, None)
        elif h:  # ada password dikirim tapi salah
            f = Handler.FAILS.get(ip)
            if not f or time.time() - f[1] > 600: f = Handler.FAILS[ip] = [0, time.time()]
            f[0] += 1
        return ok

    FAILS = {}  # ip -> [jumlah gagal, waktu mulai]

    def client_ip(self):  # di belakang Caddy, alamat asli ada di X-Forwarded-For
        ip = self.client_address[0]
        if ip == "127.0.0.1":  # koneksi dari proxy lokal (Cloudflare Tunnel / Caddy)
            ip = self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0].strip() or ip
        return ip

    def blocked(self):  # 5 password salah -> diblokir 10 menit
        f = Handler.FAILS.get(self.client_ip())
        return bool(f and f[0] >= 5 and time.time() - f[1] < 600)

    def gate(self):
        if self.blocked():
            self.reply(429, {"error": "Terlalu banyak percobaan password. Coba lagi 10 menit."}); return False
        if not self.authed(): self.deny(); return False
        return True

    def deny(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Sinyal XAUUSD"')
        self.send_header("Content-Length", "0"); self.end_headers()

    def reply(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        if not self.gate(): return  # [REVISI 7]
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f: return self.reply(200, f.read(), "text/html")
        if u.path == "/api/config": return self.reply(200, analisis.load_cfg())  # [REVISI 1]
        if u.path == "/api/fundamental": return self.reply(200, analisis.fundamental(q.get("date", [""])[0], analisis.load_cfg(), q.get("debug", ["0"])[0] == "1"))  # [REVISI 1F]
        if u.path not in ("/api/candles", "/api/analysis"): return self.reply(404, {"error": "tidak ditemukan"})
        tf = q.get("tf", ["M5"])[0]
        if tf not in TF: return self.reply(400, {"error": "timeframe tidak dikenal"})
        if not ensure_mt5():  # [REVISI 2]
            return self.reply(200, {"error": "MT5 terputus, mencoba menyambung ulang", "connected": False})
        sym = pick_symbol(q.get("symbol", [DEFAULT_SYMBOL])[0] or DEFAULT_SYMBOL)
        if not sym: return self.reply(200, {"error": "Simbol XAUUSD tidak ditemukan di MT5"})
        tick = mt5.symbol_info_tick(sym)
        if tick is None: return self.reply(200, {"error": "Tick belum tersedia"})
        if u.path == "/api/analysis":  # [REVISI 3,4,5]
            wk = datetime.datetime.fromtimestamp(tick.time, datetime.timezone.utc).weekday() >= 5
            return self.reply(200, analisis.analyse(sym, tf, TF, wk))
        rates = mt5.copy_rates_from_pos(sym, TF[tf], 0, 300)
        d1 = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_D1, 0, 1)
        if rates is None or len(rates) < 60 or d1 is None:
            return self.reply(200, {"error": "Data MT5 belum siap (pastikan MT5 terbuka dan login)"})
        row = lambda r: [int(r["time"]), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])]
        self.reply(200, {"symbol": sym, "connected": True,
                         "candles": [row(r) for r in rates[:-1]],   # candle tertutup
                         "live": row(rates[-1]),                    # [REVISI 2] candle yang sedang berjalan
                         "price": float(tick.bid), "bid": float(tick.bid), "ask": float(tick.ask),
                         "open_time": int(rates[-1]["time"]), "now": int(tick.time), "day_open": float(d1[0]["open"])})

    def do_POST(self):  # [REVISI 1] simpan pengaturan
        if not self.gate(): return  # [REVISI 7]
        if urlparse(self.path).path != "/api/config": return self.reply(404, {"error": "tidak ditemukan"})
        try: body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except Exception: return self.reply(400, {"error": "JSON tidak valid"})
        self.reply(200, analisis.save_cfg(body))

    def log_message(self, *a): pass

    # log diagnosa: kesalahan (kode >= 400 selain 401) selalu dicatat; semua permintaan dicatat jika SINYAL_LOG=1
    def log_request(self, code="-", size="-"):
        c = int(code) if str(code).isdigit() else 0
        if os.environ.get("SINYAL_LOG") or (c >= 400 and c != 401):
            h = getattr(self, "headers", None)
            ua = (h.get("User-Agent") if h else "") or ""
            # semua browser menulis "Mozilla/5.0" di depan; ambil nama browser sebenarnya
            m = re.search(r"(Edg|CriOS|Firefox|Chrome)/(\d+)", ua)
            nama = {"Edg": "Edge", "CriOS": "Chrome iOS"}.get(m.group(1), m.group(1)) + " " + m.group(2) if m else ua[:40]
            print(time.strftime("%H:%M:%S"), self.client_ip() if h else "?", getattr(self, "command", "?"),
                  getattr(self, "path", "?")[:60], c, "|", nama + (" (HP)" if "Mobile" in ua else ""))

    def log_error(self, fmt, *a):
        print(time.strftime("%H:%M:%S"), "ERROR", fmt % a)

if __name__ == "__main__":
    if not mt5.initialize():
        raise SystemExit("Gagal terhubung ke MT5: %s\nPastikan MetaTrader 5 sudah dibuka dan login." % (mt5.last_error(),))
    print("Terhubung ke MT5:", mt5.terminal_info().name)
    print("Password: AKTIF" if PASSWORD else "PERINGATAN: tanpa password (buat file password.txt sebelum dibuka ke internet)")
    try: ip = socket.gethostbyname(socket.gethostname())
    except Exception: ip = "IP-PC"
    print("Buka di PC  : http://localhost:%d" % PORT)
    print("Buka di HP  : http://%s:%d (satu Wi-Fi)" % (ip, PORT))
    try: HTTPServer((HOST, PORT), Handler).serve_forever()
    finally: mt5.shutdown()
