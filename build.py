#!/usr/bin/env python3
"""BAU AVT livery for the Tesla Model Y in-car "Paint Shop" (custom wraps).

Builds an SVG in the 1024x1024 UV space of Tesla's official wrap template
(github.com/teslamotors/custom-wraps), renders it in Chromium (render.mjs) and
masks it with the template's alpha so only the painted panels remain.

Outputs per variant (out/<variant>/):
  BAUAVT.png          1024x1024, < 1 MB  -> USB stick: /Wraps/BAUAVT.png
  BAUAVT-4096.png     same artwork at 4x (print / presentation)
  BAUAVT.svg          vector source (fonts referenced from assets/)
  onizleme.png        artwork over the template outline on a grey board

Template orientation (verified against Tesla's own examples): the car's front
is at the TOP of the image, the left panel column is the car's left side,
side panels have "car-up" pointing toward the image centre.
"""
import json
import math
import subprocess
import urllib.request
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter
import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

RED = "#FF001B"
RED_DEEP = "#A3020E"
NAVY_950 = "#050D1A"
NAVY_900 = "#0B1F3A"
NAVY_800 = "#12294D"
NAVY_700 = "#1B447D"
WHITE = "#F5F5F5"
SILVER = "#BDBDBD"

# Team surnames, from bauavt.com/kurumsal/ekip (2026-12-19). YILDIRIM appears
# once although two members (Berk, Melike) carry it.
SURNAMES = [
    "AGİN", "ALBAYRAK", "ALP", "BABÜROĞLU", "ÇETİNKAYA", "ÇİRPAN", "ÇOL",
    "DEMİRBAŞ", "DÖNMEZ", "DUYMUŞ", "EGEL", "EKİNCİ", "ERKENT", "ESİRGEN",
    "FİDANBOY", "GÖĞER", "KAYA", "KAYAN", "KESKİN", "KOCA", "ÖZER", "PİLAZ",
    "SAHİLLİ", "SALTER", "SONER", "TOK", "TÜRKMEN", "USTA", "YALÇIN",
    "YEGİN", "YILDIRIM", "YORKURT",
]
TR_ORDER = "ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ"


def tr_key(s):
    return [TR_ORDER.index(c) if c in TR_ORDER else 99 for c in s]


SURNAMES = sorted(set(SURNAMES), key=tr_key)

# Per-template geometry (1024 px UV space). Left side column; the right side is
# its mirror about x = MIRROR_X.
VARIANTS = {
    "modely-2025-base": dict(
        title="Model Y (2025+ / Juniper)",
        side=dict(x_out=140, x_in=305, y_front=95, y_rear=965),
        mirror_x=1024,
        door_logo=dict(u=0.405, v=0.74, length=168),
        bolt=dict(u=0.20, v=0.80, size=62),
        url=dict(u=0.815, v=0.50, size=12),
        # hood trapezoid in image coords: front edge (top) and windshield edge (bottom)
        hood=dict(y_front=112, y_ws=296, front=(428, 596), ws=(380, 642)),
        liftgate_logo=dict(cx=512, cy=897, w=118),
        rear_bumper=dict(cx=514, cy=978, size=17, box=(400, 936, 630, 1015)),
        front_bumper=dict(y0=0, y1=100, x=(0, 1024)),
        roof_strips=[(380, 330, 425, 760), (600, 330, 660, 760)],
        mirrors=[(305, 360, 382, 405), (645, 360, 722, 405)],
    ),
    "modely": dict(
        title="Model Y (2020–2024)",
        side=dict(x_out=27, x_in=212, y_front=5, y_rear=950),
        mirror_x=1024,
        door_logo=dict(u=0.425, v=0.75, length=185),
        bolt=dict(u=0.17, v=0.70, size=96),
        url=dict(u=0.88, v=0.52, size=15),
        hood=dict(y_front=165, y_ws=372, front=(440, 584), ws=(372, 652)),
        liftgate_logo=dict(cx=510, cy=800, w=160),  # above the plate recess
        rear_bumper=dict(cx=512, cy=1000, size=0, box=(245, 962, 780, 1024)),
        front_bumper=dict(y0=0, y1=150, x=(250, 775)),
        roof_strips=[(318, 135, 360, 640), (662, 135, 706, 640)],
        mirrors=[(215, 400, 305, 452), (720, 400, 810, 452)],
    ),
}


def logo_inner(name):
    """Return (viewBox, inner markup) of a brand SVG, ids made unique."""
    s = (ASSETS / name).read_text()
    vb = s.split('viewBox="', 1)[1].split('"', 1)[0]
    inner = s.split(">", 1)[1].rsplit("</svg>", 1)[0]
    inner = inner.split("</title>", 1)[-1]
    return vb, inner


LOGO_VB, LOGO = logo_inner("avt-logo-koyu.svg")
LOGO_TR_VB, LOGO_TR = logo_inner("avt-logo-tr-koyu.svg")
BOLT = "M943 100 L830 204 L874 204 L827 284 L940 180 L896 180Z"  # from the logo


def place_logo(cx, cy, w, rot=0, tr=False, uid="l"):
    vb, inner = (LOGO_TR_VB, LOGO_TR) if tr else (LOGO_VB, LOGO)
    x0, y0, vw, vh = map(float, vb.split())
    h = w * vh / vw
    inner = inner.replace('id="', f'id="{uid}-').replace("url(#", f"url(#{uid}-")
    return (
        f'<g transform="translate({cx:.1f} {cy:.1f}) rotate({rot})">'
        f'<svg x="{-w/2:.1f}" y="{-h/2:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'viewBox="{vb}" overflow="visible">{inner}</svg></g>'
    )


def side_pt(side, u, v):
    """Car-side coords (u: 0 front .. 1 rear, v: 0 rocker .. 1 beltline) -> left-column image."""
    x = side["x_out"] + v * (side["x_in"] - side["x_out"])
    y = side["y_front"] + u * (side["y_rear"] - side["y_front"])
    return x, y


def blade(side, centre, thick, u0=-0.05, u1=1.05, n=80):
    up, down = [], []
    for i in range(n + 1):
        u = u0 + (u1 - u0) * i / n
        c, t = centre(u), thick(u)
        up.append(side_pt(side, u, c + t / 2))
        down.append(side_pt(side, u, c - t / 2))
    pts = up + down[::-1]
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"


def seamless_sides(graphics, template_png, x_max=400):
    """Clip the side art per panel piece and shift each piece up by the gaps
    above it, so stripes run on across door/fender seams instead of jumping
    by the template's gap between pieces."""
    alpha = np.array(Image.open(template_png).convert("RGBA"))[:, :, 3] > 0
    lab, _ = ndimage.label(alpha)
    pieces = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        ys, xs = sl
        if (lab[sl] == i).sum() > 10000 and xs.stop <= x_max + 60:
            pieces.append((ys.start, i))
    ids = [i for _, i in sorted(pieces)]
    xs_all = range(0, x_max + 1, 2)
    mids, shifts, acc = [], [0.0], 0.0
    for a, b in zip(ids, ids[1:]):
        pts, gaps = {}, []
        for x in xs_all:
            ca = np.where(lab[:, x] == a)[0]
            cb = np.where(lab[:, x] == b)[0]
            if len(ca) and len(cb) and 0 <= cb.min() - ca.max() < 30:
                pts[x] = (ca.max() + cb.min()) / 2
                gaps.append(cb.min() - ca.max())
        known = sorted(pts)
        line = [(x, pts[min(known, key=lambda k: abs(k - x))]) for x in xs_all]
        mids.append(line)
        acc += float(np.median(gaps))
        shifts.append(acc)
    out = []
    for k in range(len(ids)):
        top = mids[k - 1] if k else [(x, -60) for x in xs_all]
        bot = mids[k] if k < len(mids) else [(x, 1100) for x in xs_all]
        poly = top + bot[::-1]
        d = "M" + " L".join(f"{x} {y:.1f}" for x, y in poly) + "Z"
        out.append(f'<clipPath id="seam{k}"><path d="{d}"/></clipPath>'
                   f'<g clip-path="url(#seam{k})"><g transform="translate(0 {shifts[k] - shifts[min(1, len(shifts) - 1)]:.1f})">{graphics}</g></g>')
    return "\n".join(out)


def side_graphics(cfg):
    """Mirrored livery shapes for one side (drawn for the left column)."""
    s = cfg["side"]
    t = lambda u: min(max(u, 0.0), 1.0)
    # main red blade: low at the nose, rising to the beltline at the rear,
    # thick in the middle and razor-thin at both ends (the logo's swoosh).
    main_c = lambda u: 0.10 + 0.66 * t(u) ** 1.6
    main_t = lambda u: 0.01 + 0.34 * math.sin(math.pi * min(max(u, 0), 1) ** 1.5) ** 1.3
    hi_c = lambda u: main_c(u) + main_t(u) / 2 + 0.045 + 0.02 * t(u)
    hi_t = lambda u: 0.012 + 0.018 * math.sin(math.pi * t(u))
    lo_c = lambda u: main_c(u) - main_t(u) / 2 - 0.05
    lo_t = lambda u: 0.006 + 0.03 * math.sin(math.pi * t(u)) ** 2
    out = [
        # darker rocker band so the car sits low
        f'<path d="{blade(s, lambda u: 0.0, lambda u: 0.34 - 0.18 * t(u))}" fill="{NAVY_950}" opacity=".75"/>',
        f'<path d="{blade(s, main_c, main_t)}" fill="url(#redBlade)"/>',
        f'<path d="{blade(s, hi_c, hi_t)}" fill="{WHITE}"/>',
        f'<path d="{blade(s, lo_c, lo_t)}" fill="{RED}" opacity=".9"/>',
    ]
    # lightning bolt on the front fender, upright in car frame, leaning forward
    b = cfg["bolt"]
    bx, by = side_pt(s, b["u"], b["v"])
    k = b["size"] / 184.0  # bolt path is ~116 x 184
    out.append(
        f'<g transform="translate({bx:.1f} {by:.1f}) rotate(90) scale({-k:.3f} {k:.3f}) translate(-885 -192)">'
        f'<path d="{BOLT}" fill="{RED}"/></g>'
    )
    return "\n".join(out)


def side_texts(cfg):
    """Logos/text per side — never mirrored, rotated so they read upright."""
    s, mx = cfg["side"], cfg["mirror_x"]
    out = []
    d = cfg["door_logo"]
    x, y = side_pt(s, d["u"], d["v"])
    out.append(place_logo(x, y, d["length"], rot=90, tr=True, uid="dl"))
    out.append(place_logo(mx - x, y, d["length"], rot=-90, tr=True, uid="dr"))
    return "\n".join(out)
    u = cfg["url"]
    x, y = side_pt(s, u["u"], u["v"])
    txt = 'font-family="SG" font-weight="700" letter-spacing="2" text-anchor="middle" dominant-baseline="central"'
    for xx, rot in ((x, 90), (mx - x, -90)):
        out.append(
            f'<text transform="translate({xx:.1f} {y:.1f}) rotate({rot})" {txt} '
            f'font-size="{u["size"]}" fill="{WHITE}">BAUAVT<tspan fill="{RED}">.</tspan>COM</text>'
        )
    return "\n".join(out)


def hood(cfg):
    """Logo + surnames on the hood, rotated 180° so it reads from the front of the car."""
    h = cfg["hood"]
    cx = (h["ws"][0] + h["ws"][1] + h["front"][0] + h["front"][1]) / 4
    cy = (h["y_front"] + h["y_ws"]) / 2
    # local (upright) frame: top = windshield edge (wide), bottom = nose (narrow)
    top, bot = h["y_front"], h["y_ws"]
    wide = h["ws"][1] - h["ws"][0]
    narrow = h["front"][1] - h["front"][0]
    H = bot - top
    logo_w = wide * 0.40
    logo_h = logo_w * 403 / 952
    logo_cy = top + H * 0.04 + logo_h / 2
    names_top = logo_cy + logo_h / 2 + H * 0.07
    region = dict(cx=cx, top=names_top, bottom=bot - H * 0.035, y0=top, H=H,
                  wide=wide * 0.86, narrow=narrow * 0.86)
    rule_y = names_top - H * 0.04
    rule_w = wide * 0.55
    g = [
        f'<g transform="rotate(180 {cx:.1f} {cy:.1f})">',
        f'<path d="M{cx - wide/2 - 20:.1f} {top - 10:.1f} H{cx + wide/2 + 20:.1f} V{bot + 10:.1f} H{cx - wide/2 - 20:.1f}Z" fill="url(#hoodGlow)"/>',
        place_logo(cx, logo_cy, logo_w, tr=True, uid="hl"),
        f'<path d="M{cx - rule_w/2:.1f} {rule_y:.1f} L{cx + rule_w/2:.1f} {rule_y:.1f}" '
        f'stroke="url(#ruleGrad)" stroke-width="1.6"/>',
        '<g id="names"></g>',
        "</g>",
    ]
    return "\n".join(g), region


def rows_for(names, n_rows):
    """Split names into n_rows rows of near-equal count (earlier rows take the extra)."""
    q, r = divmod(len(names), n_rows)
    rows, k = [], 0
    for i in range(n_rows):
        n = q + (1 if i < r else 0)
        rows.append(names[k:k + n])
        k += n
    return rows


def build_svg(variant, cfg, font_dir):
    hood_svg, region = hood(cfg)
    rows = rows_for(SURNAMES, 8)
    fb = cfg["front_bumper"]
    rb = cfg["rear_bumper"]
    lg = cfg["liftgate_logo"]
    mx = cfg["mirror_x"]
    strips = "".join(
        f'<rect x="{a}" y="{b}" width="{c-a}" height="{d-b}" fill="url(#stripGrad)"/>'
        for a, b, c, d in cfg["roof_strips"])
    mirrors = "".join(
        f'<rect x="{a}" y="{b}" width="{c-a}" height="{d-b}" fill="{RED}"/>'
        for a, b, c, d in cfg["mirrors"])
    sides = seamless_sides(side_graphics(cfg), ROOT / "sablon" / variant / "template.png")
    x0, y0, x1, y1 = rb["box"]
    rear_text = f'''<text x="{rb['cx']}" y="{rb['cy']}" font-family="SG" font-weight="700" font-size="{rb['size']}" letter-spacing="3"
  text-anchor="middle" dominant-baseline="central" fill="{WHITE}">BAUAVT<tspan fill="{NAVY_950}">.</tspan>COM</text>''' if rb["size"] else ""
    lift_url = ""
    if lg.get("url"):
        lift_url = (f'<text x="{lg["cx"]}" y="{lg["url"]}" font-family="SG" font-weight="700" font-size="11" '
                    f'letter-spacing="2.5" text-anchor="middle" dominant-baseline="central" fill="{WHITE}">'
                    f'BAUAVT<tspan fill="{RED}">.</tspan>COM</text>')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
<defs>
  <style>
    @font-face {{ font-family: "SG"; src: url("{font_dir}/space-grotesk-latin-wght-normal.woff2") format("woff2"); font-weight: 300 700; }}
    @font-face {{ font-family: "SG"; src: url("{font_dir}/space-grotesk-latin-ext-wght-normal.woff2") format("woff2"); font-weight: 300 700; unicode-range: U+0100-024F, U+1E00-1EFF; }}
  </style>
  <linearGradient id="base" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{NAVY_800}"/><stop offset=".45" stop-color="{NAVY_900}"/><stop offset="1" stop-color="{NAVY_950}"/>
  </linearGradient>
  <radialGradient id="hoodGlow" cx=".5" cy=".42" r=".7">
    <stop offset="0" stop-color="{NAVY_700}" stop-opacity=".95"/><stop offset=".6" stop-color="{NAVY_800}" stop-opacity=".55"/><stop offset="1" stop-color="{NAVY_900}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="redBlade" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{RED}"/><stop offset=".7" stop-color="{RED}"/><stop offset="1" stop-color="{RED_DEEP}"/>
  </linearGradient>
  <linearGradient id="ruleGrad" x1="0" x2="1">
    <stop offset="0" stop-color="{RED}" stop-opacity="0"/><stop offset=".5" stop-color="{RED}"/><stop offset="1" stop-color="{RED}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="stripGrad" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{RED}"/><stop offset="1" stop-color="{RED_DEEP}"/>
  </linearGradient>
  <linearGradient id="bumperRed" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{RED}"/><stop offset="1" stop-color="{RED_DEEP}"/>
  </linearGradient>
  <pattern id="carbon" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="6" height="6" fill="none"/><rect width="3" height="6" fill="#ffffff" opacity=".025"/>
  </pattern>
</defs>
<rect width="1024" height="1024" fill="url(#base)"/>
<rect width="1024" height="1024" fill="url(#carbon)"/>

<!-- front bumper: red chin + white pinstripe -->
<clipPath id="fbClip"><rect x="{fb['x'][0]}" y="0" width="{fb['x'][1]-fb['x'][0]}" height="{fb['y1']}"/></clipPath>
<g clip-path="url(#fbClip)">
<path d="M0 {fb['y0']} H1024 V{fb['y0'] + (fb['y1']-fb['y0'])*0.38:.1f} C700 {fb['y0'] + (fb['y1']-fb['y0'])*0.55:.1f} 324 {fb['y0'] + (fb['y1']-fb['y0'])*0.55:.1f} 0 {fb['y0'] + (fb['y1']-fb['y0'])*0.38:.1f}Z" fill="url(#bumperRed)"/>
<path d="M0 {fb['y0'] + (fb['y1']-fb['y0'])*0.45:.1f} C324 {fb['y0'] + (fb['y1']-fb['y0'])*0.62:.1f} 700 {fb['y0'] + (fb['y1']-fb['y0'])*0.62:.1f} 1024 {fb['y0'] + (fb['y1']-fb['y0'])*0.45:.1f}" stroke="{WHITE}" stroke-width="2.2" fill="none"/>
</g>

<!-- sides (left drawn, right mirrored) -->
<g id="sideL">{sides}</g>
<g transform="translate({mx} 0) scale(-1 1)">{sides}</g>
{side_texts(cfg)}

{strips}
{mirrors}

<!-- hood -->
{hood_svg}

<!-- liftgate + rear bumper -->
{place_logo(lg['cx'], lg['cy'], lg['w'], tr=False, uid="lg")}
<rect x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" fill="url(#bumperRed)"/>
{rear_text}
{lift_url}

</svg>'''
    return svg, rows, region


HTML = """<!doctype html><html><head><meta charset="utf-8">
<style>html,body{{margin:0;padding:0;background:transparent}} svg{{display:block}}</style></head>
<body>{svg}
<script>
const ROWS = {rows};
const R = {region};
const NS = "http://www.w3.org/2000/svg";
const widthAt = y => R.wide + (R.narrow - R.wide) * (y - R.y0) / R.H;
function layout(base) {{
  const g = document.getElementById("names");
  g.innerHTML = "";
  let y = R.top;
  ROWS.forEach((row, i) => {{
    const t = document.createElementNS(NS, "text");
    t.setAttribute("font-family", "SG"); t.setAttribute("font-weight", "700");
    t.setAttribute("text-anchor", "middle"); t.setAttribute("x", R.cx);
    t.setAttribute("letter-spacing", "0.6");
    row.forEach((nm, j) => {{
      if (j) {{ const s = document.createElementNS(NS, "tspan"); s.setAttribute("fill", "{red}");
                s.textContent = "  \\u2022  "; t.appendChild(s); }}
      const s = document.createElementNS(NS, "tspan");
      s.setAttribute("fill", i % 2 ? "{silver}" : "{white}"); s.textContent = nm; t.appendChild(s);
    }});
    t.setAttribute("font-size", base);
    g.appendChild(t);
    let fs = base;
    for (let k = 0; k < 3; k++) {{
      const target = widthAt(y + fs * 0.8);
      fs = Math.min(base * 1.25, fs * target / t.getComputedTextLength());
      t.setAttribute("font-size", fs.toFixed(2));
    }}
    const target = widthAt(y + fs * 0.8);
    if (t.getComputedTextLength() < target * 0.995) {{
      t.setAttribute("textLength", target.toFixed(1)); t.setAttribute("lengthAdjust", "spacing");
    }}
    y += fs * 0.78;
    t.setAttribute("y", y.toFixed(2));
    y += fs * 0.42;
  }});
  return y;
}}
document.fonts.ready.then(() => {{
  let base = 20;
  for (let i = 0; i < 40 && layout(base) > R.bottom; i++) base *= 0.96;
  document.body.dataset.done = "1";
}});
</script></body></html>"""


def render(html_path, png_path, scale):
    subprocess.run(["node", str(ROOT / "render.mjs"), str(html_path), str(png_path), str(scale)], check=True)


def mask_with_template(art_png, template_png, out_png, size):
    art = Image.open(art_png).convert("RGBA").resize((size, size), Image.LANCZOS)
    a = Image.open(template_png).convert("RGBA").getchannel("A")
    a = a.resize((size, size), Image.LANCZOS if size != a.width else Image.NEAREST)
    art.putalpha(ImageChops.multiply(art.getchannel("A"), a))
    art.save(out_png, optimize=True)
    return art


def preview(art, template_png, out_png):
    t = Image.open(template_png).convert("RGBA")
    board = Image.new("RGBA", t.size, (58, 62, 70, 255))
    board.alpha_composite(art.resize(t.size, Image.LANCZOS))
    lines = t.copy()
    dark = Image.eval(lines.convert("L"), lambda p: 255 if p < 100 else 0)
    ink = Image.new("RGBA", t.size, (0, 0, 0, 160))
    board.paste(ink, (0, 0), ImageChops.multiply(dark, lines.getchannel("A")))
    board.convert("RGB").save(out_png)


TEMPLATE_URL = "https://raw.githubusercontent.com/teslamotors/custom-wraps/master/{}/template.png"


def fetch_template(variant):
    """Tesla's template is not redistributed here; download it on first build."""
    path = ROOT / "sablon" / variant / "template.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(TEMPLATE_URL.format(variant), path)
    return path


def main():
    variants = sys.argv[1:] or list(VARIANTS)
    for v in variants:
        cfg = VARIANTS[v]
        out = ROOT / "out" / v
        out.mkdir(parents=True, exist_ok=True)
        template = fetch_template(v)
        svg, rows, region = build_svg(v, cfg, (ASSETS / "fonts").as_uri())
        html = out / "_render.html"
        html.write_text(HTML.format(svg=svg, rows=json.dumps(rows, ensure_ascii=False),
                                    region=json.dumps(region), red=RED, white=WHITE, silver=SILVER),
                        encoding="utf-8")
        for scale, name in ((1, "BAUAVT.png"), (4, "BAUAVT-4096.png")):
            raw = out / f"_raw{scale}.png"
            render(html, raw, scale)
            art = mask_with_template(raw, template, out / name, 1024 * scale)
            raw.unlink()
            if scale == 1:
                preview(art, template, out / "onizleme.png")
        # vector source with the names laid out (render.mjs dumps the final DOM)
        svg_out = (out / "_render.html.svg").read_text(encoding="utf-8")
        svg_out = svg_out.replace((ASSETS / "fonts").as_uri(), "../../assets/fonts")
        (out / "BAUAVT.svg").write_text(svg_out, encoding="utf-8")
        (out / "_render.html.svg").unlink()
        html.unlink()
        kb = (out / "BAUAVT.png").stat().st_size / 1024
        print(f"{v}: BAUAVT.png {kb:.0f} KB, rows={[len(r) for r in rows]}")


if __name__ == "__main__":
    main()
