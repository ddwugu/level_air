"""Prediksi otomatis level PPS-15. Dua model:
  cepat   : neraca air harian, dipakai sampai 7 hari setelah bacaan lapangan terakhir
  otomatis: neraca air + gerbang kejenuhan rawa (akumulasi debit +-2 bulan); jalan tanpa data lapangan
"""
import json, time, urllib.request
from pathlib import Path
import numpy as np, pandas as pd
from scipy.signal import lfilter
import model_cepat as mc

DATA = Path(__file__).parent / "data"
ARSIP, TERBARU, TMA_LOG = DATA / "arsip_debit.csv", DATA / "debit_terbaru.csv", DATA / "riwayat_tma.csv"
BATAS = dict(banjir=10, sedang=40, tinggi=80)       # cm, ubah sesuai batas kritis lapangan
PELUANG = dict(banjir=60, waspada=30)               # % peluang banjir per bulan
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
HARI_DEPAN, U = 14, np.linspace(0.05, 0.95, 19)
QC = mc.QCOLS

def kelas(cm):
    if cm < BATAS["banjir"]: return "TIDAK BANJIR"
    return "BANJIR TINGGI" if cm >= BATAS["tinggi"] else "BANJIR SEDANG" if cm >= BATAS["sedang"] else "BANJIR RINGAN"

def putusan(p): return "BANJIR" if p >= PELUANG["banjir"] else "WASPADA" if p >= PELUANG["waspada"] else "TIDAK BANJIR"

# ---------- data debit ----------
def _csv(p): return pd.read_csv(p, parse_dates=["tanggal"], index_col="tanggal")

def ambil_debit(hari_ini):
    """-> (terbaru, arsip, status). Gagal internet = pakai simpanan terakhir."""
    hari_ini = pd.Timestamp(hari_ini).normalize(); st = dict(live=True, pesan="")
    try:
        q = mc.fetch_q(hari_ini - pd.Timedelta(days=480), hari_ini + pd.Timedelta(days=HARI_DEPAN + 1))
        if q.debit.notna().sum() < 400: raise ValueError("data debit tidak lengkap")
        q.to_csv(TERBARU)
    except Exception as e:
        q = _csv(TERBARU); st = dict(live=False, pesan=f"{type(e).__name__}: {e}")
    a = _csv(ARSIP); tua = time.time() - ARSIP.stat().st_mtime > 7 * 86400
    if st["live"] and (len(a) < 10000 or tua):
        try:
            b = mc.fetch_q("1984-01-01", hari_ini - pd.Timedelta(days=1), timeout=90)[["debit"]].dropna()
            if len(b) > 10000: a = b; a.to_csv(ARSIP)
        except Exception as e: st["pesan"] = f"arsip: {type(e).__name__}"
    st["sampai"] = q.debit.dropna().index[-1]; return q, a, st

# ---------- model otomatis (tanpa data lapangan) ----------
# (c, Q0, K, gerbang, k): set terbaik dari kalibrasi 3 kejadian, Sep 2025 - Des 2026
SET = np.array([(15, 1.4, .1, 1.05, .018), (23, 1.4, .3, 1.05, .018), (20, 1.4, .2, 1.05, .018), (20, 1.5, .2, 1.05, .018),
                (15, 1.2, .2, 1.05, .018), (20, 1.4, .3, 1.05, .018), (15, 1.5, .1, 1.05, .018), (20, 1.2, .3, 1.05, .018)])

def _ema(v, k):
    a = np.exp(-k); v = np.atleast_2d(v); z = a * v[:, :30].mean(1, keepdims=True); return lfilter([1 - a], [1, -a], v, zi=z)[0]

def otomatis(v, i0=0, h0=0.0):
    """v: debit harian [skenario x hari] m3/s. Mulai dari h0 di hari i0. -> level [set x skenario x hari]"""
    v = np.atleast_2d(np.asarray(v, float)) / 1000; H = np.zeros((len(SET), *v.shape)); H[:, :, i0] = h0
    c, q0, K, G, k = (SET[:, j][:, None] for j in range(5)); e = {x: _ema(v, x) for x in set(SET[:, 4])}; e = np.stack([e[x] for x in SET[:, 4]])
    for i in range(i0 + 1, v.shape[1]):
        x = H[:, :, i - 1]
        for f in (.125, .375, .625, .875):
            q = v[:, i - 1] + (v[:, i] - v[:, i - 1]) * f; g = e[:, :, i - 1] + (e[:, :, i] - e[:, :, i - 1]) * f
            x = np.maximum(x + np.where((x <= 0) & (g < G), 0, c * (q[None] - q0) - K * x) / 4, 0)
        H[:, :, i] = x
    return H

def _jam(i): return mc._jam(i)

# ---------- gabungan ----------
def bobot(umur_hari): return np.where(umur_hari <= 7, 1.0, np.exp(-(np.maximum(umur_hari, 7) - 7) / 5))

def laju_dari(obs, t0, h0):
    """Laju lapangan (cm/hari) dari bacaan <=26 jam sebelum t0; None kalau tidak ada."""
    x = obs[(obs.waktu_wib < t0) & (obs.waktu_wib >= t0 - pd.Timedelta(hours=26))]
    if x.empty: return None
    return mc.laju(pd.concat([x[["waktu_wib", "level_cm"]], pd.DataFrame(dict(waktu_wib=[t0], level_cm=[float(h0)]))], ignore_index=True))

class Prediksi:
    """awal=None -> mode otomatis. awal=(waktu, level_cm) -> mode input level."""
    def __init__(s, obs, q, arsip, sekarang, awal=None):
        s.obs, s.q, s.arsip, s.now = obs.sort_values("waktu_wib").reset_index(drop=True), q, arsip, pd.Timestamp(sekarang).floor("h")
        deb = pd.concat([arsip.debit[(arsip.index < q.index[0]) & (arsip.index >= q.index[0] - pd.Timedelta(days=400))], q.debit]).dropna(); s.deb = deb
        s.manual = awal is not None; s.sig = 12.0
        if not s.manual: s.t0, s.h0, s.laju = deb.index[0] + pd.Timedelta(hours=19), 0.0, None; return
        s.t0, s.h0 = pd.Timestamp(awal[0]), float(awal[1])
        if s.t0 > pd.Timestamp(sekarang) + pd.Timedelta(minutes=1): raise ValueError("Waktu level terakhir tidak boleh di masa depan.")
        if (s.now - s.t0).days > 30: raise ValueError("Level terakhir lebih dari 30 hari. Pakai mode otomatis.")
        s.now = max(s.now, s.t0); s.laju = laju_dari(s.obs, s.t0, s.h0)
        ev = [x for x in mc.split_events(s.obs) if x.waktu_wib[0] >= deb.index[0]]; s.pcs = [mc.fit(ev, deb)] + [mc.fit([x for j, x in enumerate(ev) if j != i], deb) for i in range(len(ev))]
        s.pc = s.pcs[0]; bt = mc.backtest(ev, deb); s.sig = float(np.sqrt(np.mean(((bt.model - bt.aktual) / np.sqrt(bt.jam.clip(6) / 24)) ** 2)))

    def _skenario(s, u):
        d = s.deb.copy(); a = s.q.dropna(subset=QC); a = a[a.index > s.now.normalize()]
        d.loc[a.index] = [np.interp(u, [0, .25, .5, .75, 1], v) for v in a[QC].values]; return d

    def level(s, waktu, deb, par=None, iset=None):
        """Level untuk satu skenario debit. iset None = median semua set model otomatis."""
        waktu = pd.DatetimeIndex(waktu); um = (waktu - s.t0).total_seconds().values / 86400; w = bobot(um) if s.manual else np.zeros(len(um)); m = w > .01
        i0 = max(deb.index.searchsorted(s.t0 - pd.Timedelta(hours=19), "right") - 1, 0); h = otomatis(deb.values, i0, s.h0)[:, 0]
        h = np.median(h, 0) if iset is None else h[iset]; oto = np.interp(_jam(waktu), _jam(deb.index) + 19, h); cep = np.zeros(len(waktu))
        if m.any(): cep[m] = mc.simulate(s.pc if par is None else par, deb, s.t0, s.h0, waktu[m], s.laju)
        return w * cep + (1 - w) * oto

    def pendek(s, langkah=6, n=2000):
        t = pd.date_range(s.now, s.now + pd.Timedelta(days=HARI_DEPAN - 1), freq=f"{langkah}h"); um = (t - s.t0).total_seconds().values / 86400; w = bobot(um) if s.manual else np.zeros(len(um))
        base = np.array([[s.level(t, s._skenario(u), s.pcs[j % len(s.pcs)] if s.manual else None, j) for j in range(len(SET))] for u in U]); med = s.level(t, s._skenario(.5)); r = np.random.default_rng(1)
        x = base[r.integers(len(U), size=n), r.integers(len(SET), size=n)]; sd = w * s.sig * np.sqrt(np.maximum(um, .25)) + (1 - w) * 12.0
        x = np.where(x > 0, np.maximum(x + r.standard_normal((n, 1)) * sd, 0), 0)
        return pd.DataFrame(dict(waktu=t, median=med, p10=np.quantile(x, .1, 0), p90=np.quantile(x, .9, 0), peluang=(x >= BATAS["banjir"]).mean(0) * 100))

    def tahunan(s):
        """12 bulan: tiap tahun arsip diputar ulang dari kondisi rawa hari ini."""
        d0 = s.now.normalize(); mulai = (d0 + pd.offsets.MonthBegin(1)) if d0.day >= 25 else d0; akhir = mulai.replace(day=1) + pd.DateOffset(months=12) - pd.Timedelta(days=1)
        hari = pd.date_range(d0, akhir); ar = s.arsip.debit.dropna(); bagian = []; th = []
        depan = s.q.debit.dropna().index[-1]
        for y in range(ar.index[0].year - 1, ar.index[-1].year + 1):
            g = lambda k: ar.reindex(hari + pd.DateOffset(years=y + k - d0.year)).values
            v = g(0); 
            if np.isnan(v).mean() > .5: continue
            for k in (-1, 1): v = np.where(np.isnan(v), g(k), v)
            v = pd.Series(v).interpolate(limit_direction="both").values; bagian.append(v); th.append(y)
        L = []; n = len(bagian)
        for i, v in enumerate(bagian):
            d = s._skenario((i + .5) / n); d = d[d.index <= depan]; ls = hari > depan
            d = pd.concat([d, pd.Series(v[ls], index=hari[ls])]); d.loc[d.index[-1] + pd.Timedelta(days=1)] = d.iloc[-1]
            L += [s.level(hari + pd.Timedelta(hours=19), d, iset=j) for j in range(len(SET))]
        L = np.array(L); out = []
        for b, ix in pd.Series(range(len(hari)), index=hari)[mulai:].groupby(lambda x: x.to_period("M")):
            pk = L[:, ix.values].max(1); p = (pk >= BATAS["banjir"]).mean() * 100
            out.append(dict(bulan=b.to_timestamp(), median=np.median(pk), p10=np.quantile(pk, .1), p90=np.quantile(pk, .9), peluang=p, hari_banjir=(L[:, ix.values] >= BATAS["banjir"]).sum(1).mean(), putusan=putusan(p)))
        return pd.DataFrame(out), n

def uji_otomatis(obs, deb):
    """Uji jujur mode tanpa input: simulasi bebas dari awal data vs catatan lapangan."""
    h = np.median(otomatis(deb.values)[:, 0], 0); o = obs[obs.waktu_wib >= deb.index[0]]; m = np.interp(_jam(o.waktu_wib), _jam(deb.index) + 19, h)
    return pd.DataFrame([dict(kejadian=f"{BLN[e.waktu_wib[0].month - 1]} {e.waktu_wib[0].year}", puncak_asli=e.level_cm.max(), puncak_model=np.interp(np.arange(_jam(e.waktu_wib[0])[0] - 48, _jam(e.waktu_wib.iloc[-1])[0] + 1), _jam(deb.index) + 19, h).max()) for e in mc.split_events(o)]), float(np.abs(m - o.level_cm).mean())

def uji_input(obs, deb):
    """Uji silang mode input: MAE per horizon, dengan dan tanpa laju dari bacaan sebelumnya."""
    ev = [x for x in mc.split_events(obs) if x.waktu_wib[0] >= deb.index[0]]; d = []
    for n, e in enumerate(ev):
        p = mc.fit([x for i, x in enumerate(ev) if i != n], deb)
        for i in range(2, len(e) - 1):
            if e.level_cm[i] == 0: break
            t = e.waktu_wib[i + 1:]; f1 = mc.simulate(p, deb, e.waktu_wib[i], e.level_cm[i], t, mc.laju(e.iloc[:i + 1])); f0 = mc.simulate(p, deb, e.waktu_wib[i], e.level_cm[i], t)
            for tt, y, a, b in zip(t, e.level_cm[i + 1:], f1, f0): d.append(((tt - e.waktu_wib[i]).total_seconds() / 3600, abs(a - y), abs(b - y)))
    d = pd.DataFrame(d, columns=["jam", "dua_bacaan", "satu_bacaan"]); d = d[d.jam <= 100]
    d["Horizon"] = pd.cut(d.jam, [0, 26, 50, 74, 100], labels=["24 jam", "48 jam", "72 jam", "96 jam"])
    return d.groupby("Horizon", observed=True)[["dua_bacaan", "satu_bacaan"]].mean().round(1).reset_index()

# ---------- pos sungai BWS ----------
def ambil_tma(timeout=20):
    with urllib.request.urlopen("https://hka.psdasum6.com/api/getAllPosTMA", timeout=timeout) as r: return olah_tma(json.load(r))

def olah_tma(js):
    f = lambda v: pd.to_numeric(str(v).replace(",", ""), errors="coerce"); d = []
    for p in js["data"]:
        baru = [f(p[k]) for k in ("sore", "siang", "pagi")]; baru = next((x for x in baru if pd.notna(x)), np.nan); b = [f(p[k]) for k in ("normal", "waspada", "siaga", "awas")]
        sah = all(pd.notna(x) for x in b) and all(np.diff(b) >= 0); v = baru
        s = "Belum ada bacaan hari ini" if pd.isna(v) else "Ambang tidak valid" if not sah else "Normal" if v <= b[0] else "Waspada" if v <= b[1] else "Siaga" if v <= b[2] else "Awas"
        d.append(dict(pos=p["nama"], kabupaten=str(p["kabupaten"]).replace("KABUPATEN ", "").title(), lat=p["koordinaty"], lon=p["koordinatx"], level_cm=v, awas_cm=b[3], status=s))
    return pd.DataFrame(d)

def catat_tma(df, waktu):
    """Simpan sekali per jam supaya riwayat pos terbentuk sendiri."""
    j = pd.Timestamp(waktu).floor("h"); x = df.dropna(subset=["level_cm"])[["pos", "level_cm"]].assign(waktu_wib=j)
    if TMA_LOG.exists():
        l = pd.read_csv(TMA_LOG, parse_dates=["waktu_wib"])
        if (l.waktu_wib == j).any(): return l
        x = pd.concat([l, x])
    x.to_csv(TMA_LOG, index=False); return x
