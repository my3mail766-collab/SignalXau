# analisis.py - modul tambahan: konfigurasi, pivot, SNR/SND, breakout
import json, os, re
import MetaTrader5 as mt5

CFG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
TF_NAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]
LEVELS = ["P", "R1", "R2", "R3", "S1", "S2", "S3"]

# [REVISI 1] konfigurasi pusat (dictionary), disimpan ke config.json
DEFAULT = {
    "ema": [{"period": 9, "on": True, "color": "#6366f1"}, {"period": 21, "on": True, "color": "#f59e0b"},
            {"period": 50, "on": False, "color": "#9ca3af"}, {"period": 100, "on": False, "color": "#06b6d4"},
            {"period": 200, "on": False, "color": "#ec4899"}],
    "pivot": {"mode": "daily", "levels": list(LEVELS), "weekend_next": False},  # [REVISI 5]
    "show": {"snr": True, "snd": True, "pattern": True, "breakout": True},      # [REVISI 4]
    "tf": "M5",
}

def load_cfg():
    cfg = json.loads(json.dumps(DEFAULT))
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        for k in cfg:
            if k in saved and type(saved[k]) == type(cfg[k]):
                cfg[k].update(saved[k]) if isinstance(cfg[k], dict) else cfg.__setitem__(k, saved[k])
    except Exception:
        pass
    return cfg

def save_cfg(new):
    cfg = load_cfg()
    try:
        cfg["ema"] = [{"period": max(2, min(1000, int(e["period"]))), "on": bool(e["on"]),
                       "color": e["color"] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(e["color"])) else "#888888"}
                      for e in new.get("ema", cfg["ema"])][:12]
        p = new.get("pivot", {})
        if p.get("mode") in ("daily", "weekly", "both"): cfg["pivot"]["mode"] = p["mode"]
        if isinstance(p.get("levels"), list): cfg["pivot"]["levels"] = [x for x in p["levels"] if x in LEVELS]
        if "weekend_next" in p: cfg["pivot"]["weekend_next"] = bool(p["weekend_next"])
        for k in cfg["show"]:
            if k in new.get("show", {}): cfg["show"][k] = bool(new["show"][k])
        if new.get("tf") in TF_NAMES: cfg["tf"] = new["tf"]
    except Exception:
        pass
    with open(CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return cfg

def atr14(r):
    h, l, c = r["high"], r["low"], r["close"]
    tr = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(len(r) - 14, len(r))]
    return float(sum(tr) / 14)

# [REVISI 5] pivot Classic dari H/L/C periode SEBELUMNYA (posisi 1 = bar yang sudah selesai)
def pivots(sym, weekend, cfg):
    out = {}
    pos = 0 if (weekend and cfg["pivot"]["weekend_next"]) else 1
    for key, tfc in (("daily", mt5.TIMEFRAME_D1), ("weekly", mt5.TIMEFRAME_W1)):
        r = mt5.copy_rates_from_pos(sym, tfc, pos, 1)
        if r is None or len(r) == 0: continue
        H, L, C = float(r[0]["high"]), float(r[0]["low"]), float(r[0]["close"])
        P = (H + L + C) / 3
        out[key] = {"P": P, "R1": 2 * P - L, "S1": 2 * P - H, "R2": P + (H - L), "S2": P - (H - L),
                    "R3": H + 2 * (P - L), "S3": L - 2 * (H - P), "src": int(r[0]["time"])}
    return out

# [REVISI 4] SNR: swing high/low (fractal 3 candle) yang dikelompokkan, kuat jika disentuh >= 3x
def snr(r, atr):
    h, l, n, pts = r["high"], r["low"], len(r), []
    for i in range(3, n - 3):
        if h[i] == max(h[i - 3:i + 4]): pts.append(float(h[i]))
        if l[i] == min(l[i - 3:i + 4]): pts.append(float(l[i]))
    pts.sort(); groups = []
    for p in pts:
        if groups and p - groups[-1][-1] <= atr * .5: groups[-1].append(p)
        else: groups.append([p])
    last = float(r["close"][-1])
    out = [{"price": sum(g) / len(g), "touches": len(g), "strength": "Kuat" if len(g) >= 3 else "Lemah",
            "kind": "R" if sum(g) / len(g) > last else "S"} for g in groups]
    up = sorted([x for x in out if x["kind"] == "R"], key=lambda x: x["price"])[:4]
    dn = sorted([x for x in out if x["kind"] == "S"], key=lambda x: -x["price"])[:4]
    return up + dn

# [REVISI 4] SND: candle dasar kecil lalu dorongan besar (>= 1.5 ATR); fresh = belum disentuh lagi
def snd(r, atr):
    o, h, l, c, t, n, zs = r["open"], r["high"], r["low"], r["close"], r["time"], len(r), []
    for i in range(2, n):
        body, pb = abs(c[i] - o[i]), abs(c[i - 1] - o[i - 1])
        if body < 1.5 * atr or pb > .6 * atr: continue
        d = c[i] > o[i]; top, bot = float(h[i - 1]), float(l[i - 1])
        if any((c[j] < bot) if d else (c[j] > top) for j in range(i + 1, n)): continue  # zona sudah ditembus
        touched = any((l[j] <= top) if d else (h[j] >= bot) for j in range(i + 1, n))
        zs.append({"type": "demand" if d else "supply", "top": top, "bottom": bot, "t0": int(t[i - 1]),
                   "fresh": not touched, "strength": "Kuat" if body >= 2 * atr else "Lemah"})
    zs.sort(key=lambda z: -z["t0"])
    return [z for tp in ("demand", "supply") for z in [x for x in zs if x["type"] == tp][:3]]

# [REVISI 3] validasi breakout (8 candle tertutup terakhir):
#  1) close di luar level + buffer 0.1 ATR, candle sebelumnya masih di dalam
#  2) filter body >= 50% rentang candle (menolak candle ber-wick panjang)
#  3) konfirmasi: 2 candle berikutnya tetap close di luar level -> Valid; kembali masuk -> Fake
#  4) wick menembus tetapi close kembali di dalam -> Fake Breakout; tick volume tinggi hanya catatan
def breakout(r, levels, atr):
    o, h, l, c, t, v, n = r["open"], r["high"], r["low"], r["close"], r["time"], r["tick_volume"], len(r)
    buf, best = .1 * atr, None
    avgv = float(v[-20:].mean())
    for name, L in levels:
        evs = []
        for k in range(max(2, n - 8), n):
            rg, bd = float(h[k] - l[k]), abs(float(c[k] - o[k]))
            if rg <= 0: continue
            for d in (1, -1):
                if not ((c[k - 1] <= L + buf) if d > 0 else (c[k - 1] >= L - buf)): continue
                outc = (c[k] > L + buf) if d > 0 else (c[k] < L - buf)
                wick = (h[k] > L + buf and c[k] <= L) if d > 0 else (l[k] < L - buf and c[k] >= L)
                if outc and bd >= .5 * rg:
                    after = [float(c[j]) for j in range(k + 1, min(k + 3, n))]
                    back = any((x <= L) if d > 0 else (x >= L) for x in after)
                    st = "Fake Breakout" if back else ("Breakout Valid" if after else "Menunggu Konfirmasi")
                elif wick: st = "Fake Breakout"
                else: continue
                evs.append({"status": st, "level": float(L), "name": name, "dir": "naik" if d > 0 else "turun",
                            "t": int(t[k]), "vol": bool(avgv and v[k] >= avgv), "k": k, "d": d})
        # candle penutup balik arah setelah fake breakout adalah kegagalan itu sendiri, bukan breakout baru
        evs = [e for e in evs if not any(p["d"] == -e["d"] and 0 < e["k"] - p["k"] <= 2 and p["status"] == "Fake Breakout" for p in evs)]
        for e in evs:
            if best is None or e["k"] > best["k"]: best = e
    if best: best = {x: best[x] for x in best if x not in ("k", "d")}
    return best or {"status": "Belum Ada"}

def analyse(sym, tf, tfmap, weekend):
    cfg = load_cfg(); pv = pivots(sym, weekend, cfg); lv = []
    for key, pre in (("daily", "D"), ("weekly", "W")):
        if key in pv and cfg["pivot"]["mode"] in (key, "both"):
            lv += [(pre + "-" + k, pv[key][k]) for k in cfg["pivot"]["levels"] if k in pv[key]]
    res = {"pivot": pv, "weekend": weekend, "breakout": {}, "snr": [], "snd": [], "candles": {}}  # [REVISI 6] candles = sinyal semua TF
    for name, code in tfmap.items():
        r = mt5.copy_rates_from_pos(sym, code, 1, 200)  # posisi 1 = hanya candle tertutup
        if r is None or len(r) < 30:
            res["breakout"][name] = {"status": "Belum Ada"}; continue
        res["candles"][name] = [[int(x["time"]), float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"])] for x in r]
        atr = atr14(r); s = snr(r, atr)
        res["breakout"][name] = breakout(r, [("SNR %.2f" % x["price"], x["price"]) for x in s] + lv, atr)
        if name == tf: res["snr"], res["snd"] = s, snd(r, atr)
    return res
