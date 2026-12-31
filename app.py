import hashlib, hmac, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd, plotly.graph_objects as go, streamlit as st
import engine as E, model_cepat as mc

st.set_page_config("Puspa Flood Watch", ":material/water:", layout="wide", initial_sidebar_state="collapsed")
WIB = ZoneInfo("Asia/Jakarta")
WARNA = {"TIDAK BANJIR": "#1f7a4d", "WASPADA": "#b97800", "BANJIR": "#c0392b", "BANJIR RINGAN": "#b97800", "BANJIR SEDANG": "#c4541a", "BANJIR TINGGI": "#b3261e"}
IKON = {"TIDAK BANJIR": "✓", "WASPADA": "!", "BANJIR": "▲", "BANJIR RINGAN": "!", "BANJIR SEDANG": "▲", "BANJIR TINGGI": "▲"}
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
AIR, TUA, GARIS = "#0b7fa5", "#14252e", "#e3e9ed"
CFG = {"displayModeBar": False}
st.markdown("""<style>
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none}
header[data-testid="stHeader"]{background:transparent}
.block-container{padding:1.6rem 2rem 3rem;max-width:1280px}
.kepala{display:flex;justify-content:space-between;align-items:end;gap:16px;flex-wrap:wrap}
.kepala h1{font-size:1.7rem;font-weight:700;margin:0;padding:0;letter-spacing:-.02em}
.sub{color:#5a6f7a;font-size:.9rem}
.kartu{background:#fff;border:1px solid #e3e9ed;border-radius:12px;padding:20px 22px;height:100%}
.kartu .mode{font-weight:600;font-size:.98rem}.kartu .ket{color:#5a6f7a;font-size:.84rem}
.angka{display:flex;align-items:baseline;gap:12px;margin:12px 0 4px;flex-wrap:wrap}
.angka b{font-size:3rem;line-height:1;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
.status{color:#fff;border-radius:6px;padding:4px 10px;font-weight:600;font-size:.82rem;white-space:nowrap}
.baris{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;border-top:1px solid #e3e9ed;margin-top:14px;padding-top:14px}
.baris div span{display:block;color:#5a6f7a;font-size:.8rem}.baris div b{font-size:1.25rem;font-variant-numeric:tabular-nums}
.bulan{display:grid;grid-template-columns:repeat(12,1fr);gap:8px;margin-top:4px}
.bulan>div{background:#fff;border:1px solid #e3e9ed;border-radius:8px;padding:10px 6px;text-align:center}
.bulan span{display:block;font-size:.8rem;color:#5a6f7a}.bulan b{display:block;font-size:1.1rem}.bulan i{font-style:normal;font-weight:600;font-size:.7rem}
@media(max-width:900px){.bulan{grid-template-columns:repeat(4,1fr)}.block-container{padding:1rem}.baris div b{font-size:1.05rem}}
.sub{margin-bottom:10px}.kartu{margin-bottom:12px}
</style>""", unsafe_allow_html=True)

def masuk():
    if st.session_state.get("ok"): return
    try: L = st.secrets["login"]
    except Exception: st.error("Berkas .streamlit/secrets.toml belum ada. Jalankan: python ganti_password.py"); st.stop()
    _, c, _ = st.columns([1, 1.1, 1])
    with c:
        st.markdown("<div style='height:12vh'></div><div class='kepala'><h1>Puspa Flood Watch</h1></div><p class='sub'>Prediksi banjir Cluster PPS-15, Puspa Asri</p>", unsafe_allow_html=True)
        with st.form("login"):
            u, p = st.text_input("User"), st.text_input("Password", type="password"); klik = st.form_submit_button("Masuk", type="primary", width="stretch")
        if klik:
            sisa = st.session_state.get("kunci", 0) - time.time()
            if sisa > 0: st.error(f"Terlalu banyak percobaan. Coba lagi {sisa:.0f} detik lagi.")
            else:
                h = hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(L["salt"]), 300000).hex()
                if hmac.compare_digest(u.encode(), L["user"].encode()) & hmac.compare_digest(h, L["hash"]): st.session_state.ok = True; st.rerun()
                n = st.session_state["gagal"] = st.session_state.get("gagal", 0) + 1
                if n % 5 == 0: st.session_state["kunci"] = time.time() + 60
                st.error("User atau password salah.")
    st.stop()

masuk()

@st.cache_data(ttl=3600, show_spinner="Mengambil data debit terbaru")
def data(hari): return E.ambil_debit(hari)
@st.cache_data(ttl=3600, show_spinner="Menghitung prediksi")
def hitung(jam, awal, versi):
    q, a, _ = data(jam[:10]); p = E.Prediksi(mc.load_obs(), q, a, jam, awal); y, n = p.tahunan(); return dict(pendek=p.pendek(), tahun=y, n=n, laju=p.laju)
@st.cache_data(ttl=3600, show_spinner=False)
def tma(jam):
    try: d = E.ambil_tma(); E.catat_tma(d, jam); return d, ""
    except Exception as e: return None, type(e).__name__
@st.cache_data(ttl=86400, show_spinner="Menguji akurasi")
def uji(versi, hari):
    q, a, _ = data(hari); d = E.Prediksi(mc.load_obs(), q, a, hari).deb; o = mc.load_obs(); return E.uji_input(o, d), *E.uji_otomatis(o, d[:hari])

def tgl(t, jam=True): t = pd.Timestamp(t); return f"{t.day} {BLN[t.month-1]} {t.year}" + (f", {t:%H.%M}" if jam else "")
def gaya(f, tinggi):
    f.update_layout(height=tinggi, margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="#fff", paper_bgcolor="#fff", font=dict(color="#5a6f7a", size=13), hovermode="x unified", legend=dict(orientation="h", y=1.1, x=0), hoverlabel=dict(bgcolor="#fff"))
    f.update_xaxes(showgrid=False, linecolor=GARIS); f.update_yaxes(gridcolor=GARIS, zeroline=False, rangemode="tozero"); return f

@st.fragment(run_every="1h")
def halaman():
    now = datetime.now(WIB).replace(tzinfo=None); jam = now.strftime("%Y-%m-%d %H:00"); hari = jam[:10]; q, a, stat = data(hari)
    if q.dropna(subset=mc.QCOLS).index[-1] < pd.Timestamp(hari) + timedelta(days=E.HARI_DEPAN):
        st.error("Data debit simpanan sudah kedaluwarsa dan pengambilan data baru gagal. Periksa koneksi internet server, lalu muat ulang."); st.caption(stat["pesan"]); return
    k1, k2 = st.columns([5, 1], vertical_alignment="bottom")
    k1.markdown(f"<div class='kepala'><h1>Prediksi banjir Cluster PPS-15</h1></div><div class='sub'>Puspa Asri, Kumpeh Ulu. Diperbarui {tgl(jam)} WIB. Debit: {'terbaru dari Open-Meteo' if stat['live'] else 'simpanan terakhir, koneksi gagal'}.</div>", unsafe_allow_html=True)
    if k2.button("Keluar", width="stretch"): st.session_state.clear(); st.rerun(scope="app")
    if not stat["live"]: st.warning("Data debit terbaru tidak bisa diambil. Hasil di bawah memakai data simpanan.")

    obs = mc.load_obs().sort_values("waktu_wib"); akhir = obs.iloc[-1]; versi = f"{len(obs)}|{akhir.waktu_wib}|{obs.level_cm.sum()}"
    if "awal" not in st.session_state: st.session_state.awal = (str(akhir.waktu_wib), float(akhir.level_cm))
    with st.expander("Input level terakhir (opsional, untuk hasil lebih akurat)", icon=":material/edit:", expanded=True):
        with st.form("lv", border=False):
            c = st.columns([1, 1, 1, 1], vertical_alignment="bottom"); t0 = pd.Timestamp(st.session_state.awal[0])
            d = c[0].date_input("Tanggal", t0.date(), max_value=now.date(), format="DD/MM/YYYY"); w = c[1].time_input("Jam (WIB)", t0.time(), step=300); v = c[2].number_input("Level air (cm)", 0.0, 500.0, st.session_state.awal[1], .5)
            if c[3].form_submit_button("Hitung dan simpan", type="primary", width="stretch"):
                x = pd.Timestamp(datetime.combine(d, w))
                if x > now: st.error("Waktu level tidak boleh di masa depan.")
                else:
                    mc.merge_obs(obs, pd.DataFrame(dict(waktu_wib=[x], level_cm=[v]))).to_csv(mc.OBS_CSV, index=False); st.session_state.awal = (str(x), v); st.rerun(scope="fragment")
        st.caption("Dua bacaan dalam 26 jam membuat model tahu laju naiknya. Level 0 berarti air belum mencapai titik ukur.")
    H = {"Otomatis": hitung(jam, None, versi)}
    try: H["Input level"] = hitung(jam, st.session_state.awal, versi)
    except ValueError as e: st.info(str(e))

    ket = {"Otomatis": "Tanpa input. Dihitung dari debit sungai saja.", "Input level": f"Dari level {st.session_state.awal[1]:g} cm, {tgl(st.session_state.awal[0])} WIB."}
    for c, (nm, h) in zip(st.columns(2), H.items()):
        p = h["pendek"]; r = p.iloc[0]; s = E.kelas(r["median"]); s3 = "".join(f"<div><span>{l}</span><b>{p.iloc[i]['median']:.0f} cm</b><span>{p.iloc[i].p10:.0f}–{p.iloc[i].p90:.0f} cm</span></div>" for l, i in (("24 jam lagi", 4), ("3 hari lagi", 12), ("7 hari lagi", 28)))
        c.markdown(f"<div class='kartu'><div class='mode'>{nm}</div><div class='ket'>{ket[nm]}</div><div class='angka'><b>{r['median']:.0f} cm</b><span class='status' style='background:{WARNA[s]}'>{IKON[s]} {s}</span></div><div class='ket'>Perkiraan level sekarang</div><div class='baris'>{s3}</div></div>", unsafe_allow_html=True)
    st.write("")
    t1, t2, t3, t4 = st.tabs(["14 hari", "12 bulan", "Pos sungai", "Akurasi dan metode"])

    with t1:
        pil = st.segmented_control("Tampilkan", list(H), default=list(H)[-1], key="m1") or list(H)[-1]; p = H[pil]["pendek"]; f = go.Figure()
        f.add_scatter(x=p.waktu, y=p.p90, line=dict(width=0), hoverinfo="skip", showlegend=False); f.add_scatter(x=p.waktu, y=p.p10, fill="tonexty", fillcolor="rgba(11,127,165,.14)", line=dict(width=0), name="Rentang 80%", hoverinfo="skip")
        o = obs[obs.waktu_wib >= now - timedelta(days=7)]; f.add_scatter(x=o.waktu_wib, y=o.level_cm, mode="markers", marker=dict(color=TUA, size=8), name="Level lapangan", hovertemplate="%{y:.0f} cm")
        for nm, h in H.items():
            if nm != pil: f.add_scatter(x=h["pendek"].waktu, y=h["pendek"]["median"], line=dict(color="#8a9aa3", width=1.8, dash="dot"), name=nm, hovertemplate="%{y:.0f} cm")
        f.add_scatter(x=p.waktu, y=p["median"], line=dict(color=AIR, width=3), name=pil, hovertemplate="%{y:.0f} cm"); f.add_hline(E.BATAS["banjir"], line=dict(color=WARNA["BANJIR"], width=1.2, dash="dash"), annotation_text=f"batas banjir {E.BATAS['banjir']} cm", annotation_position="top right", annotation_font_color=WARNA["BANJIR"])
        gaya(f, 400).update_yaxes(title="Level air (cm)"); f.update_xaxes(tickformat="%d/%m"); st.plotly_chart(f, width="stretch", config=CFG)
        g = p[p.index % 4 == 0]; st.dataframe(pd.DataFrame({"Waktu (WIB)": g.waktu.map(tgl), "Level (cm)": g["median"].round(), "Rendah": g.p10.round(), "Tinggi": g.p90.round(), "Peluang banjir": g.peluang.round(), "Status": g["median"].map(E.kelas)}), hide_index=True, width="stretch", column_config={"Peluang banjir": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100)})
        st.caption("Setelah hari ke-3, baca sebagai skenario. Rentangnya melebar karena ramalan hujan dan debit makin tidak pasti.")

    with t2:
        pil = st.segmented_control("Mulai dari", list(H), default=list(H)[-1], key="m2") or list(H)[-1]; y, n = H[pil]["tahun"], H[pil]["n"]; lb = [f"{BLN[b.month-1]} {b:%y}" for b in y.bulan]
        if n < 20: st.warning(f"Arsip debit baru {n} tahun, jadi peluang per bulan belum bisa dipakai. App akan mengunduh arsip sejak 1984 saat internet tersedia.")
        f = go.Figure()
        for s in ("BANJIR", "WASPADA", "TIDAK BANJIR"):
            m = y.putusan == s
            f.add_bar(x=[l for l, k in zip(lb, m) if k], y=y["median"][m], name=s.capitalize(), marker=dict(color=WARNA[s], cornerradius=4), error_y=dict(type="data", symmetric=False, array=(y.p90 - y["median"])[m], arrayminus=(y["median"] - y.p10)[m], color="#7d8f99", thickness=1.3, width=4), customdata=y[["peluang", "p10", "p90"]][m], hovertemplate="Puncak %{y:.0f} cm (%{customdata[1]:.0f}–%{customdata[2]:.0f})<br>Peluang banjir %{customdata[0]:.0f}%")
        gaya(f, 380).update_layout(bargap=.35, hovermode="closest"); f.update_xaxes(categoryorder="array", categoryarray=lb); f.update_yaxes(title="Puncak level per bulan (cm)"); st.plotly_chart(f, width="stretch", config=CFG)
        st.markdown("<div class='bulan'>" + "".join(f"<div><span>{l}</span><b>{r['median']:.0f} cm</b><span>peluang {r.peluang:.0f}%</span><i style='color:{WARNA[r.putusan]}'>{IKON[r.putusan]} {r.putusan}</i></div>" for l, (_, r) in zip(lb, y.iterrows())) + "</div>", unsafe_allow_html=True)
        st.caption(f"Pola {n} tahun arsip debit diputar ulang dari kondisi rawa hari ini. Banjir: peluang ≥{E.PELUANG['banjir']}%. Waspada: {E.PELUANG['waspada']}–{E.PELUANG['banjir']}%. Garis abu-abu: rentang 80%. Ini peluang musiman, bukan jadwal banjir.")

    with t3:
        d, er = tma(jam)
        if d is None: st.info(f"Data pos BWS Sumatera VI sedang tidak bisa diambil ({er}). Prediksi tidak terpengaruh.")
        else:
            wr = {"Normal": "#1f7a4d", "Waspada": "#b97800", "Siaga": "#c4541a", "Awas": "#b3261e"}; f = go.Figure()
            for s, g in d.groupby("status"): f.add_scattermap(lat=g.lat, lon=g.lon, mode="markers", marker=dict(size=13, color=wr.get(s, "#8a9aa3")), name=s, text=g.pos + "<br>" + g.level_cm.map(lambda v: "belum ada bacaan" if pd.isna(v) else f"{v:.0f} cm"), hovertemplate="%{text}")
            f.add_scattermap(lat=[-1.571679], lon=[103.691249], mode="markers+text", marker=dict(size=16, color=TUA), text=["PPS-15"], textposition="top right", name="PPS-15", hovertemplate="PPS-15")
            f.update_layout(map=dict(style="carto-positron", center=dict(lat=-1.75, lon=102.7), zoom=6.9), height=460, margin=dict(l=0, r=0, t=0, b=0), legend=dict(bgcolor="rgba(255,255,255,.9)", x=.01, y=.99)); st.plotly_chart(f, width="stretch", config=CFG)
            st.dataframe(d.drop(columns=["lat", "lon"]).rename(columns=dict(pos="Pos", kabupaten="Kabupaten", level_cm="Level (cm)", awas_cm="Batas awas (cm)", status="Status")), hide_index=True, width="stretch")
            st.caption("Sumber: BWS Sumatera VI. Hanya bacaan hari ini yang dipakai, status dihitung ulang dari ambang tiap pos. Bacaan disimpan tiap jam selama app dibuka.")

    with t4:
        ui, uo, mae = uji(versi, hari); c1, c2 = st.columns(2)
        with c1: st.subheader("Input level"); st.dataframe(ui.rename(columns=dict(dua_bacaan="Meleset, 2+ bacaan (cm)", satu_bacaan="Meleset, 1 bacaan (cm)")), hide_index=True, width="stretch"); st.caption("Uji silang: tiap kejadian ditebak dengan parameter dari kejadian lain.")
        with c2: st.subheader("Otomatis"); st.dataframe(uo.rename(columns=dict(kejadian="Kejadian", puncak_asli="Puncak asli (cm)", puncak_model="Puncak model (cm)")).round(0), hide_index=True, width="stretch"); st.caption(f"Rata-rata meleset {mae:.0f} cm. Kejadian ini juga dipakai saat kalibrasi, jadi angka aslinya bisa lebih besar.")
        st.markdown(f"""**Cara hitung.** Area PPS-15 diperlakukan seperti bak: debit Batanghari di Tebo mengisi, drainase alami menguras. Mode input memulai dari level lapangan. Setelah 7 hari tanpa bacaan baru, hasilnya bergeser ke mode otomatis.

**Batas status.** Banjir mulai {E.BATAS['banjir']} cm, sedang {E.BATAS['sedang']} cm, tinggi {E.BATAS['tinggi']} cm. Ubah di `engine.py` sesuai batas kritis lapangan.

**Keterbatasan.** Model disetel dari {len(mc.split_events(obs))} kejadian. Uji memakai debit yang sudah terjadi, jadi ramalan sesungguhnya bisa meleset lebih jauh. Pakai bersama pengecekan lapangan, bukan sebagai pengganti.""")

halaman()
