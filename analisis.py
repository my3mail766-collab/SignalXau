# analisis.py - modul tambahan: konfigurasi, pivot, SNR/SND, breakout
import json, os, re, time, datetime as dt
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
    "show": {"snr": True, "snd": True, "pattern": True, "breakout": True, "chartpat": True},      # [REVISI 4]
    "tf": "M5",
    "fund": {"risk_off": False},   # [REVISI 1F] mode risk-off/geopolitik (manual)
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
        if isinstance(new.get("fund"), dict) and "risk_off" in new["fund"]: cfg["fund"]["risk_off"] = bool(new["fund"]["risk_off"])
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
    res = {"pivot": pv, "weekend": weekend, "breakout": {}, "snr": [], "snd": [], "candles": {}, "patterns": {}}  # [REVISI 6] candles = sinyal semua TF
    for name, code in tfmap.items():
        r = mt5.copy_rates_from_pos(sym, code, 1, 200)  # posisi 1 = hanya candle tertutup
        if r is None or len(r) < 30:
            res["breakout"][name] = {"status": "Belum Ada"}; continue
        res["candles"][name] = [[int(x["time"]), float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"])] for x in r]
        atr = atr14(r); s = snr(r, atr)
        res["breakout"][name] = breakout(r, [("SNR %.2f" % x["price"], x["price"]) for x in s] + lv, atr)
        res["patterns"][name] = chart_patterns(r, atr)  # [REVISI 2]
        if name == tf: res["snr"], res["snd"] = s, snd(r, atr)
    return res


# ===================== [REVISI 2] POLA TREN (chart pattern) =====================
# Titik pola = swing high/low (fractal 3 candle, bergantian H/L). Status ditentukan judge():
# Terbentuk (belum breakout) / Terkonfirmasi (close di luar level + 1 candle bertahan) / Gagal (fake breakout atau berlawanan arah)
def swings(r, k=3):
    h, l, n, sw = r["high"], r["low"], len(r), []
    for i in range(k, n - k):
        if h[i] == max(h[i - k:i + k + 1]): sw.append((i, float(h[i]), "H"))
        elif l[i] == min(l[i - k:i + k + 1]): sw.append((i, float(l[i]), "L"))
    out = []
    for s in sw:
        if out and out[-1][2] == s[2]:
            if (s[2] == "H") == (s[1] > out[-1][1]): out[-1] = s
        else: out.append(s)
    return out

def judge(r, i0, up, lo, atr, exp):
    c, n, buf, brk, bd = r["close"], len(r), .1 * atr, None, 0
    for j in range(i0 + 1, n):
        if brk is None:
            if c[j] > up(j) + buf: brk, bd = j, 1
            elif c[j] < lo(j) - buf: brk, bd = j, -1
        elif (bd > 0 and c[j] <= up(j)) or (bd < 0 and c[j] >= lo(j)):
            return "Gagal", bd, "Fake breakout: harga kembali masuk ke dalam pola", brk
    if brk is None: return "Terbentuk", 0, "Menunggu breakout", None
    if exp and bd != exp: return "Gagal", bd, "Breakout berlawanan arah pola", brk
    if brk >= n - 1: return "Terbentuk", bd, "Breakout baru terjadi, menunggu candle konfirmasi", brk
    return "Terkonfirmasi", bd, "Breakout dikonfirmasi close candle", brk

def chart_patterns(r, atr):
    S, n, T, out = swings(r), len(r), r["time"], []
    if len(S) < 3: return out
    tol, mv = .6 * atr, float(r["tick_volume"][-20:].mean())
    flat_ = lambda v: (lambda j: v)
    def line(a, b): return lambda j: a[1] + (b[1] - a[1]) * (j - a[0]) / max(1, b[0] - a[0])
    def wins(m): return [S[len(S) - m - s:len(S) - s] for s in (0, 1) if len(S) - m - s >= 0]
    def add(name, code, pts, up, lo, exp, target, notes, base, show):
        st, bd, why, brk = judge(r, pts[-1][0], up, lo, atr, exp)
        d = exp or bd
        conf = 15 if st == "Gagal" else min(95, base + (25 if st == "Terkonfirmasi" else 0))
        if st == "Terkonfirmasi":
            hi_v = brk is not None and r["tick_volume"][brk] >= mv
            conf = min(95, conf + (8 if hi_v else 0)); notes = notes + ["Tick volume saat breakout " + ("tinggi" if hi_v else "biasa")]
        out.append({"name": name, "code": code, "dir": "bullish" if d > 0 else "bearish" if d < 0 else "netral", "status": st, "why": why,
                    "points": [[int(T[s[0]]), s[1]] for s in pts],
                    "lines": [[[int(T[pts[0][0]]), float(f(pts[0][0]))], [int(T[n - 1]), float(f(n - 1))]] for f in show],
                    "level": float(up(n - 1)) if exp > 0 else float(lo(n - 1)) if exp < 0 else None,
                    "range": None if exp else [float(lo(n - 1)), float(up(n - 1))],
                    "target": None if target is None else float(target), "conf": int(conf), "notes": notes, "t_end": int(T[pts[-1][0]])})
    # Double Top (M) / Double Bottom (W)
    for w in wins(3):
        a, b, c = w; df = abs(a[1] - c[1]); sp = c[0] - a[0]
        if a[2] == "H" and df <= tol and min(a[1], c[1]) - b[1] >= atr and sp >= 5:
            pk, nk = max(a[1], c[1]), b[1]
            add("Double Top (M)", "M", w, flat_(pk + .3 * atr), flat_(nk), -1, nk - (pk - nk),
                ["Simetri puncak: selisih %.2f ATR" % (df / atr), "Jarak antar puncak: %d candle" % sp, "Kedalaman neckline: %.1f ATR" % ((pk - nk) / atr)],
                45 + (10 if df <= .3 * atr else 0) + (10 if pk - nk >= 1.5 * atr else 0), [flat_(nk)])
        elif a[2] == "L" and df <= tol and b[1] - max(a[1], c[1]) >= atr and sp >= 5:
            bt, nk = min(a[1], c[1]), b[1]
            add("Double Bottom (W)", "W", w, flat_(nk), flat_(bt - .3 * atr), 1, nk + (nk - bt),
                ["Simetri lembah: selisih %.2f ATR" % (df / atr), "Jarak antar lembah: %d candle" % sp, "Kedalaman neckline: %.1f ATR" % ((nk - bt) / atr)],
                45 + (10 if df <= .3 * atr else 0) + (10 if nk - bt >= 1.5 * atr else 0), [flat_(nk)])
    # Triple Top / Triple Bottom dan Head & Shoulders / Inverse H&S
    for w in wins(5):
        ex, md = [w[0], w[2], w[4]], [w[1], w[3]]; spread = max(x[1] for x in ex) - min(x[1] for x in ex)
        if w[0][2] == "H":
            pk, nk = sum(x[1] for x in ex) / 3, min(x[1] for x in md)
            if spread <= tol * 1.2 and min(x[1] for x in ex) - max(x[1] for x in md) >= atr:
                add("Triple Top", "3T", w, flat_(max(x[1] for x in ex) + .3 * atr), flat_(nk), -1, nk - (pk - nk),
                    ["3 puncak sejajar (selisih %.2f ATR)" % (spread / atr)], 50 + (10 if spread <= .6 * atr else 0), [flat_(nk)])
            elif w[2][1] - max(w[0][1], w[4][1]) >= .5 * atr and abs(w[0][1] - w[4][1]) <= 1.5 * tol and abs(md[0][1] - md[1][1]) <= 1.5 * atr:
                nk = (md[0][1] + md[1][1]) / 2
                add("Head & Shoulders", "HS", w, flat_(w[2][1] + .3 * atr), flat_(nk), -1, nk - (w[2][1] - nk),
                    ["Head lebih tinggi %.1f ATR dari bahu" % ((w[2][1] - max(w[0][1], w[4][1])) / atr), "Simetri bahu: selisih %.2f ATR" % (abs(w[0][1] - w[4][1]) / atr)],
                    50 + (10 if abs(w[0][1] - w[4][1]) <= tol else 0) + (10 if w[2][1] - nk >= 1.5 * atr else 0), [flat_(nk)])
        else:
            tr, nk = sum(x[1] for x in ex) / 3, max(x[1] for x in md)
            if spread <= tol * 1.2 and min(x[1] for x in md) - max(x[1] for x in ex) >= atr:
                add("Triple Bottom", "3B", w, flat_(nk), flat_(min(x[1] for x in ex) - .3 * atr), 1, nk + (nk - tr),
                    ["3 lembah sejajar (selisih %.2f ATR)" % (spread / atr)], 50 + (10 if spread <= .6 * atr else 0), [flat_(nk)])
            elif min(w[0][1], w[4][1]) - w[2][1] >= .5 * atr and abs(w[0][1] - w[4][1]) <= 1.5 * tol and abs(md[0][1] - md[1][1]) <= 1.5 * atr:
                nk = (md[0][1] + md[1][1]) / 2
                add("Inverse H&S", "iHS", w, flat_(nk), flat_(w[2][1] - .3 * atr), 1, nk + (nk - w[2][1]),
                    ["Head lebih rendah %.1f ATR dari bahu" % ((min(w[0][1], w[4][1]) - w[2][1]) / atr), "Simetri bahu: selisih %.2f ATR" % (abs(w[0][1] - w[4][1]) / atr)],
                    50 + (10 if abs(w[0][1] - w[4][1]) <= tol else 0) + (10 if nk - w[2][1] >= 1.5 * atr else 0), [flat_(nk)])
    # Pola N: impuls - koreksi 30-70% - lanjutan
    for w in wins(3):
        a, b, c = w; imp = abs(b[1] - a[1]); ret = abs(b[1] - c[1]) / imp if imp else 9
        if imp >= 2 * atr and .3 <= ret <= .7:
            nt = ["Impuls %.1f ATR" % (imp / atr), "Koreksi %.0f%% dari impuls" % (ret * 100)]; bs = 50 + (10 if .38 <= ret <= .62 else 0)
            if a[2] == "L" and c[1] > a[1] + .2 * atr:
                add("Pola N (bullish)", "N", w, flat_(b[1]), flat_(a[1]), 1, c[1] + imp, nt, bs, [flat_(b[1])])
            elif a[2] == "H" and c[1] < a[1] - .2 * atr:
                add("Pola N (bearish)", "N", w, flat_(a[1]), flat_(b[1]), -1, c[1] - imp, nt, bs, [flat_(b[1])])
    # Triangle, Wedge, Rectangle dari 3 puncak + 3 lembah terakhir
    for w in wins(6):
        Hs, Ls = [s for s in w if s[2] == "H"], [s for s in w if s[2] == "L"]
        if len(Hs) < 3 or len(Ls) < 3 or w[-1][0] - w[0][0] < 12: continue
        ch, cl_, w0, w1, T5 = Hs[-1][1] - Hs[0][1], Ls[-1][1] - Ls[0][1], Hs[0][1] - Ls[0][1], Hs[-1][1] - Ls[-1][1], .5 * atr
        if w0 <= 0 or w1 <= 0: continue
        conv, par, up, lo = w1 < .75 * w0, abs(w1 - w0) <= .25 * w0, line(Hs[0], Hs[-1]), line(Ls[0], Ls[-1])
        fl, ri, fa = (lambda x: abs(x) <= T5), (lambda x: x > T5), (lambda x: x < -T5)
        nt = ["Lebar pola: %.1f ATR -> %.1f ATR" % (w0 / atr, w1 / atr), "Panjang pola: %d candle" % (w[-1][0] - w[0][0])]
        if fl(ch) and ri(cl_) and conv: add("Ascending Triangle", "AT", w, up, lo, 1, Hs[-1][1] + w0, nt, 55, [up, lo])
        elif fa(ch) and fl(cl_) and conv: add("Descending Triangle", "DT", w, up, lo, -1, Ls[-1][1] - w0, nt, 55, [up, lo])
        elif fa(ch) and ri(cl_) and conv: add("Symmetrical Triangle", "ST", w, up, lo, 0, None, nt, 50, [up, lo])
        elif ri(ch) and ri(cl_) and conv: add("Rising Wedge", "RW", w, up, lo, -1, Ls[0][1], nt, 50, [up, lo])
        elif fa(ch) and fa(cl_) and conv: add("Falling Wedge", "FW", w, up, lo, 1, Hs[0][1], nt, 50, [up, lo])
        elif fl(ch) and fl(cl_) and par and w0 >= 1.5 * atr: add("Rectangle", "RC", w, up, lo, 0, None, nt, 50, [up, lo])
    # Flag / Pennant: tiang (>= 3 ATR dalam <= 12 candle) lalu konsolidasi <= 50% tiang
    for k in range(len(S) - 4, max(len(S) - 7, 0), -1):
        P0, P1, C = S[k - 1], S[k], S[k + 1:]; pole = abs(P1[1] - P0[1])
        if len(C) < 3 or pole < 3 * atr or P1[0] - P0[0] > 12: continue
        hi, lw, d = max(x[1] for x in C), min(x[1] for x in C), (1 if P1[1] > P0[1] else -1)
        if not ((d > 0 and lw >= P1[1] - .5 * pole and hi <= P1[1] + .2 * atr) or (d < 0 and hi <= P1[1] + .5 * pole and lw >= P1[1] - .2 * atr)): continue
        Hc, Lc = [x for x in C if x[2] == "H"], [x for x in C if x[2] == "L"]
        pen = len(Hc) >= 2 and len(Lc) >= 2 and (Hc[-1][1] - Lc[-1][1]) < .75 * (Hc[0][1] - Lc[0][1])
        nt = ["Tiang %.1f ATR dalam %d candle" % (pole / atr, P1[0] - P0[0]), "Konsolidasi %.0f%% dari tiang" % ((hi - lw) / pole * 100)]
        add("Pennant" if pen else "Flag", "PN" if pen else "FL", [P0, P1] + C, flat_(hi), flat_(lw), d, (hi + pole) if d > 0 else (lw - pole), nt, 55, [flat_(hi), flat_(lw)])
        break
    out.sort(key=lambda p: -p["conf"])
    return out[:4]


# ===================== [REVISI 1F] FUNDAMENTAL EMAS =====================
WIB = dt.timezone(dt.timedelta(hours=7))
KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apikey.txt")

# Aturan berita yang memengaruhi emas: (regex judul, kategori, polaritas)
# polaritas +1: angka LEBIH TINGGI dari forecast = USD menguat; -1: lebih tinggi = USD melemah; 0: tanpa angka (pidato/notulen)
FUND_RULES = [
    (r"unemployment|jobless|claims", "Pengangguran/klaim", -1),
    (r"powell|fed chair|speaks|speech|testimony|minutes", "Pidato/notulen Fed", 0),
    (r"non.?farm|nfp|payroll|employment change|employment situation", "Tenaga kerja (NFP)", +1),
    (r"\bcpi\b|consumer price|\bpce\b|core pce|personal income and outlays|personal consumption", "Inflasi (CPI/PCE)", +1),
    (r"\bgdp\b|gross domestic", "GDP AS", +1),
    (r"\bism\b|pmi", "ISM/PMI", +1),
    (r"fomc|fed funds|federal funds|federal open market|monetary policy|interest rate|rate decision", "Suku bunga Fed", +1),
    (r"treasury|auction|yield|bond", "Yield obligasi AS", +1),
]

def fund_rule(title):
    t = (title or "").lower()
    for rx, kind, pol in FUND_RULES:
        if re.search(rx, t): return kind, pol
    return None, None

# Logika inti: USD menguat -> emas turun; USD melemah -> emas naik. Pengecualian: mode risk-off (safe haven) menetralkan bias bearish.
def fund_bias(ev, risk_off):
    kind, pol = fund_rule(ev.get("pol_text") or ev["title"]); f, p, a = ev["forecast"], ev["previous"], ev["actual"]
    hi, gold, conf, why = ev["impact"] == "high", 0, 0, ""
    if pol is None: return {"bias": "Netral", "conf": 0, "reason": "Berita tidak termasuk daftar yang memengaruhi emas."}
    if pol == 0:
        return {"bias": "Netral", "conf": 40, "reason": "Tanpa angka. Nada hawkish = emas cenderung turun, dovish = emas cenderung naik."}
    base = f if f is not None else p
    if a is not None and base is not None:                                   # sudah rilis: actual vs forecast (atau previous)
        s = a - base; rel = abs(s) / max(abs(base), abs(p or 0), .1)
        if rel < .02: why = "Hasil mendekati %s, reaksi pasar cenderung kecil." % ("forecast" if f is not None else "previous")
        else:
            gold = -(1 if s > 0 else -1) * pol
            conf = 50 + 40 * min(rel / .15, 1); conf = 50 + (conf - 50) * (1 if hi else .75)
            if f is None: conf = min(conf, 60)
            why = "Actual %s %s %s -> USD %s -> emas %s." % (a, "di atas" if s > 0 else "di bawah", "forecast" if f is not None else "previous",
                                                          "menguat" if gold < 0 else "melemah", "turun" if gold < 0 else "naik")
    elif f is not None and p is not None and abs(f - p) / max(abs(p), .1) >= .02:   # belum rilis: forecast vs previous
        gold = -(1 if f > p else -1) * pol; conf = min(60, 45 + 100 * abs(f - p) / max(abs(p), .1))
        why = "Forecast %s %s previous -> ekspektasi USD %s. Sebagian sudah priced-in; arah final ditentukan actual vs forecast." % (
            f, "di atas" if f > p else "di bawah", "menguat" if gold < 0 else "melemah")
    else:
        why = "Data belum tersedia." if (a is None and f is None and p is None) else "Forecast mendekati previous: arah ditentukan saat rilis."
    if risk_off and gold < 0:                                                # pengecualian safe haven
        gold, conf = 0, conf * .6; why += " Mode risk-off: emas bisa naik bersama USD (safe haven), bias dinetralkan."
    return {"bias": "Bullish" if gold > 0 else "Bearish" if gold < 0 else "Netral", "conf": int(round(conf)) if gold else 40, "reason": why}

def fund_day(evs):
    sc = den = 0
    for e in evs:
        w = (1.0 if e["impact"] == "high" else .6) * (1.0 if e["actual"] is not None else .5)
        den += w; sc += w * (e["conf"] / 100) * (1 if e["bias"] == "Bullish" else -1 if e["bias"] == "Bearish" else 0)
    if not den: return {"bias": "Netral", "conf": 0, "note": "Tidak ada news berpengaruh pada tanggal ini."}
    n = sc / den; b = "Bullish" if n > .15 else "Bearish" if n < -.15 else "Netral"
    return {"bias": b, "conf": int(40 + min(abs(n), 1) * 45) if b != "Netral" else 40,
            "note": "Skor %.2f dari %d news (sudah rilis dibobot penuh, belum rilis setengah). Analisis probabilitas, bukan kepastian." % (n, len(evs))}

_FUND = {}
def _f(x):
    try: return None if x is None else float(x)
    except Exception: return None

# Sumber data: Narwhal API (narwhalapi.com), SDK resmi `pip install narwhalapi`, kalender ekonomi USA (economics.list_releases).
# Field yang dipakai: name, importance (high/medium), at, status, values[].measure/actual/consensus(=forecast)/previous.
def fundamental(date_str, cfg, debug=False):
    try: day = dt.date.fromisoformat(date_str)
    except Exception: day = dt.datetime.now(WIB).date()
    key = os.environ.get("NARWHAL_API_KEY", "")
    if not key and os.path.exists(KEY_FILE): key = open(KEY_FILE, encoding="utf-8").read().strip()
    if not key: return {"status": "belum_tersedia", "msg": "API key belum diisi. Daftar di narwhalapi.com, lalu buat file apikey.txt di folder proyek berisi API key (diawali nw_)."}
    try: from narwhalapi import Narwhal
    except ImportError: return {"status": "belum_tersedia", "msg": "Library belum terpasang. Jalankan: pip install narwhalapi (butuh Python 3.10 atau lebih baru)."}
    hit = _FUND.get(day)
    if not hit or time.time() - hit[0] > 300 or debug:                      # cache 5 menit agar hemat kuota
        try:
            with Narwhal(api_key=key, timeout=8, max_retries=1) as nw:      # rentang +-1 hari lalu disaring ke tanggal WIB
                rows = list(nw.economics.list_releases(countries=["USA"], importance=["high", "medium"], limit=200,
                            start_date=(day - dt.timedelta(days=1)).isoformat(), end_date=(day + dt.timedelta(days=1)).isoformat()).releases)
        except Exception as ex:
            return {"status": "belum_tersedia", "msg": "Gagal mengambil data (%s). Cek API key, kuota, dan koneksi." % type(ex).__name__}
        raw, unmatched = [], []
        for r in rows:
            if r.status == "cancelled": continue
            try:
                t = dt.datetime.fromisoformat(r.at.replace("Z", "+00:00")) if r.at else None
                if t is not None and t.tzinfo is None: t = t.replace(tzinfo=dt.timezone.utc)
                d = t.astimezone(WIB).date() if t else dt.date.fromisoformat(r.date)
            except Exception: continue
            if d != day: continue
            vals = [{"measure": v.measure, "period": v.period, "unit": v.unit, "forecast": _f(v.consensus), "previous": _f(v.previous), "actual": _f(v.actual)} for v in r.values]
            kind = fund_rule(r.name)[0] or next((k for k in (fund_rule(r.name + " " + v["measure"])[0] for v in vals) if k), None)
            if not kind: unmatched.append(r.name); continue            # bukan news yang memengaruhi emas
            cand = [v for v in vals if fund_rule(r.name + " " + v["measure"])[1] is not None and any(v[k] is not None for k in ("forecast", "previous", "actual"))]
            prim = next((v for v in cand if fund_rule(r.name + " " + v["measure"])[0] == kind), cand[0] if cand else (vals[0] if vals else {"measure": "", "forecast": None, "previous": None, "actual": None}))
            raw.append({"title": r.name, "kind": kind, "impact": r.importance, "t": (t.astimezone(dt.timezone.utc).isoformat() if t else d.isoformat()),
                        "wib": t.astimezone(WIB).strftime("%H:%M") if t else "-", "vals": vals, "pol_text": r.name + " " + prim["measure"],
                        "forecast": prim["forecast"], "previous": prim["previous"], "actual": prim["actual"]})
        raw.sort(key=lambda x: x["t"]); hit = _FUND[day] = (time.time(), raw, unmatched, len(rows))
    evs = [dict(e, **fund_bias(e, cfg["fund"]["risk_off"])) for e in hit[1]]
    out = {"status": "ok", "date": day.isoformat(), "events": evs, "bias": fund_day(evs), "risk_off": cfg["fund"]["risk_off"]}
    if debug: out["debug"] = {"total_rilis_dari_api": hit[3], "nama_tidak_cocok_aturan": hit[2]}
    return out
