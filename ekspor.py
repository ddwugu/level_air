"""Ekspor prediksi ke Excel (4 sheet, siap laporan)."""
from io import BytesIO
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
import engine as E

F = "Arial"; TUA, GARIS = "0B5C7A", Side(style="thin", color="D5DEE3")
isi = lambda c: PatternFill("solid", start_color=c, end_color=c)
WARNA = {"TIDAK": ("DDF1E5", "1F6B43"), "WASPADA": ("FFF0CC", "7A5200"), "RINGAN": ("FFF0CC", "7A5200"), "SEDANG": ("FBDDCB", "8F3A0E"), "TINGGI": ("F8D3D0", "8E1B14"), "BANJIR": ("F8D3D0", "8E1B14")}

def _judul(ws, teks, ket):
    ws["A1"] = teks; ws["A1"].font = Font(name=F, size=14, bold=True, color=TUA); ws["A2"] = ket; ws["A2"].font = Font(name=F, size=9, color="5A6F7A"); ws.sheet_view.showGridLines = False

def _tabel(ws, baris, kepala, data, lebar, fmt, grup=None):
    if grup:
        for a, b, t in grup:
            ws.merge_cells(start_row=baris - 1, start_column=a, end_row=baris - 1, end_column=b); c = ws.cell(baris - 1, a, t); c.font = Font(name=F, size=10, bold=True, color=TUA); c.alignment = Alignment(horizontal="center"); c.fill = isi("E6F0F4")
    for j, k in enumerate(kepala, 1):
        c = ws.cell(baris, j, k); c.font = Font(name=F, size=10, bold=True, color="FFFFFF"); c.fill = isi(TUA); c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True); ws.column_dimensions[L(j)].width = lebar[j - 1]
    for i, r in enumerate(data, baris + 1):
        for j, v in enumerate(r, 1):
            c = ws.cell(i, j, v); c.font = Font(name=F, size=10); c.border = Border(bottom=GARIS)
            if fmt[j - 1]: c.number_format = fmt[j - 1]
            c.alignment = Alignment(horizontal="center" if fmt[j - 1] is None else "right" if j > 1 else "left")
    ws.row_dimensions[baris].height = 32; ws.freeze_panes = ws.cell(baris + 1, 2); akhir = baris + len(data)
    for j, k in enumerate(kepala, 1):
        if "Status" in k:
            for kata, (lt, tx) in WARNA.items(): ws.conditional_formatting.add(f"{L(j)}{baris+1}:{L(j)}{akhir}", FormulaRule(formula=[f'ISNUMBER(SEARCH("{kata}",{L(j)}{baris+1}))'], fill=isi(lt), font=Font(color=tx, bold=True), stopIfTrue=True))
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.print_title_rows = f"{baris}:{baris}"; return akhir

def _grafik(g, judul, y):
    g.title = judul; g.y_axis.title = y; g.height, g.width = 9, 20; g.legend.position = "b"; g.roundedCorners = False; g.legend.overlay = False; g.title.overlay = False; g.y_axis.title.overlay = False
    g.x_axis.delete = False; g.y_axis.delete = False; g.y_axis.scaling.min = 0; g.y_axis.number_format = "0"; return g

def buat_excel(H, obs, now, disarankan, awal, live):
    wb = Workbook(); ws = wb.active; ws.title = "Ringkasan"; r = H[disarankan]; p = r["pendek"]; ip = p["median"].idxmax(); urut = [disarankan] + [k for k in H if k != disarankan]
    _judul(ws, "Prediksi banjir Cluster PPS-15", "Puspa Asri, Kumpeh Ulu, Muaro Jambi"); k = E.kelas(p["median"].iloc[0]); B = E.BATAS
    d = [("Diunduh (WIB)", now, "dd/mm/yyyy hh:mm"), ("Mode yang disarankan", disarankan, None), ("Level lapangan terakhir (cm)", awal[1], "0.0"), ("Waktu level terakhir (WIB)", pd.Timestamp(awal[0]).to_pydatetime(), "dd/mm/yyyy hh:mm"), None,
         ("Status sekarang", k, None), ("Perkiraan level sekarang (cm)", p["median"].iloc[0], "0"), ("Perkiraan puncak 14 hari (cm)", p["median"][ip], "0"), ("Waktu puncak (WIB)", p.waktu[ip].to_pydatetime(), "dd/mm/yyyy hh:mm"), ("Rentang 80% saat puncak (cm)", f"{p.p10[ip]:.0f} - {p.p90[ip]:.0f}", None), None,
         ("Batas banjir ringan (cm)", B["banjir"], "0"), ("Batas banjir sedang (cm)", B["sedang"], "0"), ("Batas banjir tinggi (cm)", B["tinggi"], "0")]
    for i, x in enumerate(d, 4):
        if x:
            a, b = ws.cell(i, 1, x[0]), ws.cell(i, 2, x[1]); a.font = Font(name=F, size=10, color="5A6F7A"); b.font = Font(name=F, size=10, bold=True); b.alignment = Alignment(horizontal="left"); a.border = b.border = Border(bottom=GARIS)
            if x[2]: b.number_format = x[2]
            if x[0] == "Status sekarang": lt, tx = next(v for q, v in WARNA.items() if q in k); b.fill = isi(lt); b.font = Font(name=F, size=10, bold=True, color=tx)
    cat = ["Catatan", "Angka adalah hasil model, bukan pengukuran. Pakai bersama pengecekan lapangan.", "Setelah hari ke-3, baca prediksi 14 hari sebagai skenario.", "Prediksi 12 bulan adalah peluang musiman, bukan jadwal banjir.", "Batas banjir adalah asumsi awal, belum dikonfirmasi lapangan.",
           f"Sumber debit: GloFAS via Open-Meteo, {'data terbaru' if live else 'data simpanan (koneksi gagal)'}."]
    if r["n"] < 20: cat.append(f"PERHATIAN: arsip debit baru {r['n']} tahun. Angka 12 bulan belum bisa dipakai.")
    for i, t in enumerate(cat, 20): c = ws.cell(i, 1, t); c.font = Font(name=F, size=10, bold=i == 20 or t.startswith("PERHATIAN"), color="8E1B14" if t.startswith("PERHATIAN") else "14252E")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 34, 24

    ws = wb.create_sheet("14 hari"); _judul(ws, "Potensi level air 14 hari ke depan", "Per 6 jam. Rendah dan Tinggi adalah rentang 80%."); kep, grup, kol = ["Waktu (WIB)"], [], [p.waktu.dt.to_pydatetime()]
    for n, m in enumerate(urut):
        q = H[m]["pendek"]; kep += ["Level (cm)", "Rendah (cm)", "Tinggi (cm)", "Peluang banjir", "Status"]; grup.append((2 + 5 * n, 6 + 5 * n, m + (" (disarankan)" if m == disarankan else ""))); kol += [q["median"].round(1), q.p10.round(1), q.p90.round(1), (q.peluang / 100).round(3), q["median"].map(E.kelas)]
    ak = _tabel(ws, 5, kep, list(zip(*kol)), [18] + [11, 11, 11, 11, 17] * len(urut), ["dd/mm/yyyy hh:mm"] + ["0", "0", "0", "0%", None] * len(urut), grup)
    g = LineChart()
    for j, w in ((2, TUA), (3, "9DB8C4"), (4, "9DB8C4")): g.add_data(Reference(ws, min_col=j, min_row=5, max_row=ak), titles_from_data=True); s = g.series[-1]; s.graphicalProperties.line.solidFill = w; s.graphicalProperties.line.width = 28000 if j == 2 else 12000; s.smooth = False
    g.set_categories(Reference(ws, min_col=1, min_row=6, max_row=ak)); _grafik(g, f"Level air 14 hari, {disarankan}", "cm"); g.x_axis.number_format = "dd/mm"; g.x_axis.tickLblSkip = g.x_axis.tickMarkSkip = 4; ws.add_chart(g, f"{L(len(kep) + 2)}4")

    ws = wb.create_sheet("12 bulan"); _judul(ws, "Potensi level air 12 bulan ke depan", f"Puncak level per bulan, dari pola {r['n']} tahun arsip debit." + (" ARSIP BELUM LENGKAP, jangan dipakai." if r["n"] < 20 else "")); kep, grup, kol = ["Bulan"], [], [[f"{E.BLN[b.month-1]} {b.year}" for b in r["tahun"].bulan]]
    for n, m in enumerate(urut):
        q = H[m]["tahun"]; kep += ["Puncak (cm)", "Rendah (cm)", "Tinggi (cm)", "Peluang banjir", "Hari banjir", "Status"]; grup.append((2 + 6 * n, 7 + 6 * n, m + (" (disarankan)" if m == disarankan else ""))); kol += [q["median"].round(1), q.p10.round(1), q.p90.round(1), (q.peluang / 100).round(3), q.hari_banjir.round(1), q.putusan]
    ak = _tabel(ws, 5, kep, list(zip(*kol)), [13] + [11, 11, 11, 11, 11, 16] * len(urut), ["@"] + ["0", "0", "0", "0%", "0.0", None] * len(urut), grup)
    g = BarChart(); g.add_data(Reference(ws, min_col=2, min_row=5, max_row=ak), titles_from_data=True); g.set_categories(Reference(ws, min_col=1, min_row=6, max_row=ak)); g.series[0].graphicalProperties.solidFill = TUA; g.gapWidth = 60; _grafik(g, f"Puncak level per bulan, {disarankan}", "cm"); ws.add_chart(g, f"A{ak + 3}")

    ws = wb.create_sheet("Level lapangan"); _judul(ws, "Bacaan level PPS-15", "Diurutkan dari yang terbaru."); o = obs.sort_values("waktu_wib", ascending=False); _tabel(ws, 4, ["Waktu (WIB)", "Level (cm)", "Status"], list(zip(o.waktu_wib.dt.to_pydatetime(), o.level_cm, o.level_cm.map(E.kelas))), [20, 13, 18], ["dd/mm/yyyy hh:mm", "0.0", None])
    b = BytesIO(); wb.save(b); return b.getvalue()
