"""Penampang PPS-15 (SVG). Skala tegak sesuai cm, bentuk peralatan hanya ilustrasi."""
import base64, math
import engine as E

def penampang(level, puncak):
    atas = max(160, math.ceil(max(level, puncak) * 1.15 / 40) * 40); T, D = 26, 236; y = lambda cm: D - (D - T) * min(max(cm, 0), atas) / atas; B = E.BATAS; W = "#5a6f7a"
    warna = "#1f7a4d" if level < B["banjir"] else "#b97800" if level < B["sedang"] else "#c4541a" if level < B["tinggi"] else "#b3261e"; yl, yp = y(level), y(puncak); s = []
    for a, b, c in ((0, B["banjir"], "#dff1e6"), (B["banjir"], B["sedang"], "#fff1cf"), (B["sedang"], B["tinggi"], "#fbdfce"), (B["tinggi"], atas, "#f8d7d4")): s.append(f'<rect x="46" y="{y(b):.1f}" width="8" height="{y(a)-y(b):.1f}" fill="{c}"/>')
    for v in range(0, atas + 1, 40): s.append(f'<line x1="54" x2="600" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#e3e9ed"/><text x="40" y="{y(v)+4:.1f}" text-anchor="end" font-size="12" fill="{W}">{v}</text>')
    s.append(f'<path d="M54 {D} H430 C465 {D} 470 292 505 292 H600 V310 H54Z" fill="#b9a183"/><path d="M54 {D} H430" stroke="#7f8f5a" stroke-width="4"/>')
    # sumur
    s.append(f'<g fill="#41545e"><rect x="118" y="{D-14}" width="44" height="14"/><rect x="132" y="{D-92}" width="16" height="80"/><rect x="122" y="{D-40}" width="36" height="7"/><rect x="122" y="{D-66}" width="36" height="7"/><rect x="104" y="{D-56}" width="72" height="8"/><circle cx="110" cy="{D-52}" r="9"/><circle cx="170" cy="{D-52}" r="9"/><circle cx="140" cy="{D-98}" r="9"/></g><rect x="136" y="{D}" width="8" height="74" fill="#41545e"/>')
    # fasprod
    s.append(f'<g><path d="M272 {D}V{D-26}M392 {D}V{D-26}" stroke="#41545e" stroke-width="6"/><rect x="262" y="{D-32}" width="140" height="7" fill="#41545e"/><rect x="276" y="{D-92}" width="44" height="60" rx="5" fill="#8fa3ad"/><rect x="334" y="{D-76}" width="56" height="44" rx="4" fill="#a9bac2"/></g>')
    s.append(f'<path d="M505 292 C470 292 465 {D} 430 {D} V{min(yl, D):.1f} H600 V292Z" fill="#0b7fa5" fill-opacity=".45"/>')
    if level > 0: s.append(f'<rect x="54" y="{yl:.1f}" width="376" height="{D-yl:.1f}" fill="#0b7fa5" fill-opacity=".45"/><path d="M54 {yl:.1f} H600" stroke="#0b5c7a" stroke-width="2.5"/>')
    if puncak > level + 3: s.append(f'<path d="M54 {yp:.1f} H600" stroke="#b3261e" stroke-width="1.8" stroke-dasharray="7 5"/><text x="596" y="{yp-6:.1f}" text-anchor="end" font-size="13" font-weight="600" fill="#b3261e">puncak {puncak:.0f} cm</text>')
    s.append(f'<rect x="186" y="{yl-13:.1f}" width="66" height="26" rx="6" fill="{warna}"/><text x="219" y="{yl+5:.1f}" text-anchor="middle" font-size="14" font-weight="700" fill="#fff">{level:.0f} cm</text>')
    s.append(f'<g font-size="12" fill="#fff" font-weight="600" text-anchor="middle"><text x="180" y="{D+24}">PPS-15</text><text x="332" y="{D+24}">Fasprod</text></g><text x="552" y="{D+32}" text-anchor="middle" font-size="12" font-weight="600" fill="#14252e">Sungai Kumpeh</text><text x="46" y="14" font-size="12" fill="{W}">cm</text>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 610 312" font-family="Segoe UI,Arial,sans-serif">{"".join(s)}</svg>'
    return f'<img style="width:100%;display:block" alt="Penampang PPS-15, air {level:.0f} cm, puncak {puncak:.0f} cm" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'
