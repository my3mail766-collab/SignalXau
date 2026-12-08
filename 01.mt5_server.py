# mt5_server.py - penghubung MetaTrader 5 -> halaman sinyal XAUUSD
# Jalankan: python mt5_server.py   lalu buka http://localhost:8000
import json, os, socket, datetime
import MetaTrader5 as mt5
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import analisis  # [REVISI 1,3,4,5]

PORT = 8000
DEFAULT_SYMBOL = "XAUUSD"   # ganti jika broker memakai nama lain, mis. XAUUSDm / GOLD
# [REVISI 2] timeframe lengkap
TF = {"M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30,
      "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4, "D1": mt5.TIMEFRAME_D1}
HERE = os.path.dirname(os.path.abspath(__file__))
_cache = {}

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
    def reply(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f: return self.reply(200, f.read(), "text/html")
        if u.path == "/api/config": return self.reply(200, analisis.load_cfg())  # [REVISI 1]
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
        if urlparse(self.path).path != "/api/config": return self.reply(404, {"error": "tidak ditemukan"})
        try: body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except Exception: return self.reply(400, {"error": "JSON tidak valid"})
        self.reply(200, analisis.save_cfg(body))

    def log_message(self, *a): pass

if __name__ == "__main__":
    if not mt5.initialize():
        raise SystemExit("Gagal terhubung ke MT5: %s\nPastikan MetaTrader 5 sudah dibuka dan login." % (mt5.last_error(),))
    print("Terhubung ke MT5:", mt5.terminal_info().name)
    try: ip = socket.gethostbyname(socket.gethostname())
    except Exception: ip = "IP-PC"
    print("Buka di PC  : http://localhost:%d" % PORT)
    print("Buka di HP  : http://%s:%d (satu Wi-Fi)" % (ip, PORT))
    try: HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
    finally: mt5.shutdown()
