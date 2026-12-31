"""Mesin forecast level air Cluster PPS-15 (tanpa UI, siap di-import Streamlit).

Rumus (neraca air per jam):
    dh/dt = c * (Q_tebo/1000 - Q0) - k*h + (r_obs - r_model) * exp(-t/PHI)
h       level PPS-15 (cm), minimum 0
Q_tebo  debit harian GloFAS Batanghari di Tebo (m3/s), via Open-Meteo Flood API
c, Q0   disetel ulang otomatis dari semua kejadian tercatat
k       laju surut alami (1/hari); PHI = lama pengaruh laju lapangan terakhir (jam)

Pakai:  python pps15_forecast.py              -> pakai cache debit
        python pps15_forecast.py --live       -> tarik debit terbaru
        python pps15_forecast.py --wa isi.txt -> tambah laporan format WhatsApp
"""
import argparse, json, re, urllib.parse, urllib.request
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import least_squares

DIR = Path(__file__).parent
OBS_CSV, Q_CSV = DIR / "data" / "level_pps15.csv", DIR / "data" / "debit_terbaru.csv"
LAT, LON = -1.475, 102.425      # sel sungai yang sudah dicek; jangan diganti tanpa cek debit
K, PHI = 0.10, 12.0
JAM = (6, 12, 24, 48, 72, 96, 120, 168)
QCOLS = ["min", "p25", "median", "p75", "max"]

# ---------- data ----------
def parse_wa(teks):
    """Laporan WhatsApp -> DataFrame. Memperbaiki salah tanggal yang jelas dan mencatatnya."""
    tgl, rows, catatan = None, [], []
    rt = re.compile(r"(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})")
    for raw in teks.splitlines():
        s = raw.strip().strip("*")
        m = rt.search(s)
        if m:
            tgl = pd.Timestamp(int(m[3]), int(m[2]), int(m[1])); s = s[m.end():].lstrip(" /")
        if tgl is None or not s: continue
        a = re.match(r"(\d{1,2})[.:](\d{2})\s*/\s*(\d+(?:[.,]\d+)?)\s*cm", s, re.I)
        b = re.match(r"(\d+(?:[.,]\d+)?)\s*cm", s, re.I)
        if a: rows.append([tgl, int(a[1]) * 60 + int(a[2]), float(a[3].replace(",", "."))])
        elif b:
            rows.append([tgl, 17 * 60, float(b[1].replace(",", "."))])
            catatan.append(f"{tgl:%d-%m-%Y}: jam kosong, dianggap 17.00")
    waktu = []
    for i, (d, mnt, _) in enumerate(rows):
        t = d + pd.Timedelta(minutes=mnt)
        if i + 1 < len(rows) and rows[i + 1][0] == d and rows[i + 1][1] < mnt:
            t -= pd.Timedelta(days=1); catatan.append(f"{d:%d-%m-%Y} jam {mnt//60:02d}.{mnt%60:02d}: urutan jam mundur, dianggap hari sebelumnya")
        if waktu:
            alt = t - pd.DateOffset(months=1)
            nxt = [r[0] for r in rows[i + 1:] if r[0] != d][:1]
            if nxt and t > nxt[0] + pd.Timedelta(days=5) and pd.Timedelta(0) < alt - waktu[-1] < pd.Timedelta(days=3):
                catatan.append(f"{d:%d-%m-%Y}: salah bulan, dianggap {alt:%d-%m-%Y}"); t = alt
        waktu.append(t)
    df = pd.DataFrame({"waktu_wib": waktu, "level_cm": [r[2] for r in rows]})
    return df, list(dict.fromkeys(catatan))

def load_obs(path=OBS_CSV): return pd.read_csv(path, parse_dates=["waktu_wib"])

def merge_obs(lama, baru):
    return pd.concat([lama, baru]).drop_duplicates("waktu_wib", keep="last").sort_values("waktu_wib").reset_index(drop=True)

def split_events(obs, gap_hari=5):
    obs = obs.sort_values("waktu_wib").reset_index(drop=True)
    return [g.reset_index(drop=True) for _, g in obs.groupby((obs.waktu_wib.diff() > pd.Timedelta(days=gap_hari)).cumsum())]

def load_q(path=Q_CSV): return pd.read_csv(path, parse_dates=["tanggal"], index_col="tanggal")

def parse_openmeteo(js):
    d = js["daily"]; out = pd.DataFrame({"debit": d["river_discharge"]}, index=pd.to_datetime(d["time"])); out.index.name = "tanggal"
    for q in QCOLS: out[q] = d.get(f"river_discharge_{q}", [None] * len(out))
    return out.astype(float)

def fetch_q(start, end, timeout=30):
    v = "river_discharge," + ",".join(f"river_discharge_{q}" for q in QCOLS)
    p = dict(latitude=LAT, longitude=LON, daily=v, start_date=str(start)[:10], end_date=str(end)[:10], cell_selection="nearest")
    with urllib.request.urlopen("https://flood-api.open-meteo.com/v1/flood?" + urllib.parse.urlencode(p), timeout=timeout) as r:
        return parse_openmeteo(json.load(r))

def refresh_q(obs, hari_depan=14):
    """Tarik debit untuk semua kejadian + forecast, simpan ke cache."""
    parts = [fetch_q(e.waktu_wib.min() - pd.Timedelta(days=3), e.waktu_wib.max() + pd.Timedelta(days=hari_depan if i == n - 1 else 3))
             for n in [len(split_events(obs))] for i, e in enumerate(split_events(obs))]
    q = pd.concat(parts); q = q[~q.index.duplicated(keep="last")].sort_index(); q.to_csv(Q_CSV); return q

# ---------- model ----------
def _jam(t): return pd.DatetimeIndex(np.atleast_1d(t)).values.astype("datetime64[s]").astype(float) / 3600

def simulate(par, q, t0, h0, waktu, r_obs=None):
    """q: Series debit harian (nilai mewakili pukul 19.00 WIB = tengah hari UTC). r_obs: cm/hari."""
    c, q0 = par; T0 = _jam(t0)[0]; tt = _jam(waktu); q = (q.debit if isinstance(q, pd.DataFrame) else q).dropna()
    if tt.max() > _jam(q.index[-1])[0] + 43: raise ValueError("Data debit tidak menutup horizon forecast")
    g = T0 + np.arange(int(np.ceil(max(tt.max() - T0, 1))) + 2)
    R = c * (np.interp(g, _jam(q.index) + 19, q.values) / 1000 - q0) / 24
    h = np.empty(len(g)); h[0] = h0; d = 0 if r_obs is None else r_obs / 24 - (R[0] - K / 24 * h0)
    for i in range(len(g) - 1): h[i + 1] = max(h[i] + R[i] - K / 24 * h[i] + d * np.exp(-i / PHI), 0)
    return np.interp(tt, g, h)

def laju(ev, jendela=24):
    """Laju lapangan 24 jam terakhir (cm/hari)."""
    x = _jam(ev.waktu_wib); y = ev.level_cm.values; m = x >= x[-1] - jendela - 1
    if m.sum() < 2: m[-2:] = True
    return 24 * np.polyfit(x[m] - x[-1], y[m], 1)[0]

def fit(events, q):
    def r(p): return np.concatenate([simulate(p, q, e.waktu_wib[0], e.level_cm[0], e.waktu_wib) - e.level_cm.values for e in events])
    s = [least_squares(r, [20, m], bounds=([0, 0], [800, 20]), x_scale=[10, 1]) for m in (1.4, 1.8, 2.2)]
    return min(s, key=lambda f: f.cost).x

def backtest(events, q):
    """Leave-one-event-out: parameter dari kejadian lain, titik awal bergulir."""
    out = []
    for n, e in enumerate(events):
        lain = [x for i, x in enumerate(events) if i != n]
        if not lain: continue
        p = fit(lain, q)
        for i in range(2, len(e) - 1):
            if e.level_cm[i] == 0: break
            a = e.iloc[: i + 1]; s = laju(a); f = simulate(p, q, a.waktu_wib[i], a.level_cm[i], e.waktu_wib[i + 1:], s)
            for t, y, m in zip(e.waktu_wib[i + 1:], e.level_cm[i + 1:], f):
                H = (t - a.waktu_wib[i]).total_seconds() / 3600
                if H <= 100: out.append(dict(kejadian=f"{e.waktu_wib[0]:%b %Y}", jam=H, aktual=y, model=m, tren=max(a.level_cm[i] + s * H / 24, 0), tetap=a.level_cm[i]))
    return pd.DataFrame(out)

def ringkas_backtest(b):
    b = b.assign(horizon=pd.cut(b.jam, [0, 13, 26, 50, 74, 100], labels=["12 jam", "24 jam", "48 jam", "72 jam", "96 jam"]))
    for m in ("model", "tren", "tetap"): b[m] = (b[m] - b.aktual).abs()
    per = b.groupby(["horizon", "kejadian"], observed=True)[["model", "tren", "tetap"]].mean()
    return per.groupby("horizon", observed=True).mean().round(1), per.round(1)

def forecast(obs, q, jam=JAM, n=2000, ambang=(100,), seed=1):
    """Median + rentang 10-90% dari ketidakpastian debit, parameter, dan error model."""
    ev = split_events(obs); e = ev[-1]; t0, h0, s = e.waktu_wib.iloc[-1], e.level_cm.iloc[-1], laju(e)
    waktu = [t0 + pd.Timedelta(hours=float(j)) for j in jam]; rng = np.random.default_rng(seed)
    par = fit(ev, q); pars = [par] + [fit([x for i, x in enumerate(ev) if i != k], q) for k in range(len(ev))] if len(ev) > 2 else [par]
    b = backtest(ev, q); err = np.abs(b.model - b.aktual); a1 = np.sqrt(np.mean((err / np.sqrt(b.jam.clip(6) / 24)) ** 2)) if len(b) else 5
    ada = q[QCOLS].notna().all(axis=1) & (q.index > t0.normalize()); sims = []
    grid = np.linspace(0, 1, 21); base = {}
    for u in grid:
        qs = q.debit.copy(); qs[ada] = [np.interp(u, [0, .25, .5, .75, 1], v) for v in q.loc[ada, QCOLS].values]
        for ip, p in enumerate(pars): base[u, ip] = simulate(p, qs, t0, h0, waktu, s)
    for _ in range(n):
        x = base[grid[min(int(rng.random() * 21), 20)], rng.integers(len(pars))]
        sims.append(np.maximum(x + rng.standard_normal() * a1 * np.sqrt(np.array(jam) / 24), 0))
    S = np.array(sims); tab = pd.DataFrame({"jam_ke": jam, "waktu_wib": waktu, "median": base[.5, 0], "p10": np.quantile(S, .1, 0), "p90": np.quantile(S, .9, 0)})
    for a in ambang: tab[f"peluang>{a}cm_%"] = (S > a).mean(0) * 100
    return dict(tabel=tab, par=par, pars=pars, laju=s, t0=t0, h0=h0, sigma24=a1)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--live", action="store_true"); ap.add_argument("--wa"); ap.add_argument("--ambang", type=float, nargs="*", default=[100])
    a = ap.parse_args(); obs = load_obs()
    if a.wa:
        baru, cat = parse_wa(Path(a.wa).read_text()); obs = merge_obs(obs, baru); obs.to_csv(OBS_CSV, index=False); print(*cat, sep="\n")
    q = refresh_q(obs) if a.live else load_q(); f = forecast(obs, q, ambang=a.ambang)
    print(f"Posisi {f['t0']:%d-%m-%Y %H:%M} WIB: {f['h0']} cm, laju {f['laju']:+.1f} cm/hari | c={f['par'][0]:.1f} Q0={f['par'][1]*1000:.0f} m3/s")
    print(f["tabel"].to_string(index=False, float_format="{:.0f}".format)); print("\nMAE uji silang (cm):"); print(ringkas_backtest(backtest(split_events(obs), q))[0])

if __name__ == "__main__": main()
