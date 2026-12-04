"""
Build the YakHack logo kit (mark "Signal to data") as outlined SVGs.

Construction (symbol, 256 x 256 grid):
  seven bars, stroke 18, round caps, 28 apart from x=40 to x=208.
  Bars 1-3 are a waveform centred on y=128. Bar 4 is the hinge: centred on
  y=128 and standing on the baseline y=196 at once (60..196). Bars 5-7 stand
  on the baseline and rise. The data point (r=15) sits above bar 7.
Small cut (32 px and below): four bars, stroke 30, two wave + two rising,
  the hinge dropped, point above the last bar.
Wordmark: "YakHack" in IBM Plex Sans SemiBold, outlined, sitting on the
  symbol's baseline. Endorsement "by dateo" in Plex Medium at 30 % size,
  right-aligned under the wordmark.

Usage: python build_kit.py <fonts_dir> <out_dir>
"""
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

FONTS, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

C = {
    "fg": "#121823", "fg_dark": "#E8ECF2",
    "brand": "#1F5FD1", "brand_dark": "#5C95F2",
    "muted": "#4A5568", "muted_dark": "#A9B4C4",
    "white": "#FFFFFF",
}

# ---------- symbol geometry ----------
MAIN_BARS = [(40, 112, 144), (68, 80, 176), (96, 96, 160), (124, 60, 196),
             (152, 160, 196), (180, 124, 196), (208, 88, 196)]
MAIN_STROKE, MAIN_POINT = 18, (208, 52, 15)
SMALL_BARS = [(40, 100, 156), (92, 56, 200), (152, 156, 200), (204, 112, 200)]
SMALL_STROKE, SMALL_POINT = 30, (204, 56, 22)

BASELINE = 196  # symbol baseline, shared with the wordmark


def bar_rect(x, y1, y2, s):
    """A round-capped vertical bar as an outlined rounded rectangle."""
    r = s / 2
    return (f'<rect x="{x - r:g}" y="{y1 - r:g}" width="{s:g}" '
            f'height="{y2 - y1 + s:g}" rx="{r:g}"/>')


def symbol_body(bars, stroke, point, bar_color, point_color, dx=0, dy=0, k=1.0):
    g = "".join(bar_rect(x, a, b, stroke) for x, a, b in bars)
    px, py, pr = point
    t = f' transform="translate({dx:g} {dy:g}) scale({k:g})"' if (dx or dy or k != 1) else ""
    return (f'<g{t}><g fill="{bar_color}">{g}</g>'
            f'<circle cx="{px:g}" cy="{py:g}" r="{pr:g}" fill="{point_color}"/></g>')


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" '
            f'width="{w:g}" height="{h:g}" role="img" aria-label="{title}">'
            f'<title>{title}</title>{body}</svg>\n')


# ---------- type outlines ----------
class Typesetter:
    KERN = {("Y", "a"): -55, ("k", "H"): 0, ("c", "k"): 0}

    def __init__(self, path):
        self.font = TTFont(path)
        self.gs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        self.cap = self.font["OS/2"].sCapHeight

    def outline(self, text, size, x0, baseline, tracking=0.0):
        """Return (svg path d, advance width) for text at size, baseline y."""
        k = size / self.upm
        x = 0.0
        pen = SVGPathPen(self.gs)
        prev = None
        for ch in text:
            name = self.cmap[ord(ch)]
            if prev:
                x += self.KERN.get((prev, ch), 0) + tracking * self.upm
            tp = TransformPen(pen, (k, 0, 0, -k, x0 + x * k, baseline))
            self.gs[name].draw(tp)
            x += self.gs[name].width
            prev = ch
        return pen.getCommands(), x * k

    def ink_right(self, text, size, x0, baseline, tracking=0.0):
        """Right edge of the drawn ink, for optical right alignment."""
        k = size / self.upm
        x, prev, right = 0.0, None, x0
        for ch in text:
            name = self.cmap[ord(ch)]
            if prev:
                x += self.KERN.get((prev, ch), 0) + tracking * self.upm
            bp = BoundsPen(self.gs)
            self.gs[name].draw(bp)
            if bp.bounds:
                right = max(right, x0 + (x + bp.bounds[2]) * k)
            x += self.gs[name].width
            prev = ch
        return right


semi = Typesetter(FONTS / "IBMPlexSans-SemiBold.ttf")
med = Typesetter(FONTS / "IBMPlexSans-Medium.ttf")

CAP = 118                     # wordmark cap height in symbol units
WM_SIZE = CAP * semi.upm / semi.cap
TRACK = -0.01
ENDO_SIZE = WM_SIZE * 0.30
CLEAR = 30                    # clear space = the point's diameter

files = {}


def put(name, content):
    (OUT / name).write_text(content)
    files[name] = content


# ---------- symbols ----------
VARIANTS = {
    "light": (C["fg"], C["brand"]),
    "dark": (C["fg_dark"], C["brand_dark"]),
    "white": (C["white"], C["white"]),
    "black": (C["fg"], C["fg"]),
    "brand": (C["brand"], C["brand"]),
}
for v, (bc, pc) in VARIANTS.items():
    put(f"yakhack-symbol-{v}.svg",
        svg(256, 256, symbol_body(MAIN_BARS, MAIN_STROKE, MAIN_POINT, bc, pc), "YakHack"))
    put(f"yakhack-symbol-small-{v}.svg",
        svg(256, 256, symbol_body(SMALL_BARS, SMALL_STROKE, SMALL_POINT, bc, pc), "YakHack"))

# app icon: small cut in white on a brand tile, 22 % corner radius
icon_body = (f'<rect width="256" height="256" rx="56" fill="{C["brand"]}"/>'
             + symbol_body(SMALL_BARS, SMALL_STROKE, SMALL_POINT, C["white"], C["white"],
                           dx=48, dy=50, k=0.625))
put("yakhack-app-icon.svg", svg(256, 256, icon_body, "YakHack"))

# ---------- wordmark ----------
wm_d, wm_w = semi.outline("YakHack", WM_SIZE, 0, 0, TRACK)
wm_right = semi.ink_right("YakHack", WM_SIZE, 0, 0, TRACK)
endo_d_probe, endo_w = med.outline("by dateo", ENDO_SIZE, 0, 0)
endo_right = med.ink_right("by dateo", ENDO_SIZE, 0, 0)

def ink_top(ts, text, size):
    k = size / ts.upm
    top = 0
    for ch in text:
        bp = BoundsPen(ts.gs)
        ts.gs[ts.cmap[ord(ch)]].draw(bp)
        if bp.bounds:
            top = max(top, bp.bounds[3] * k)
    return top


ASC = ink_top(semi, "YakHack", WM_SIZE)  # k and H ascend above cap height
for v, col in {"light": C["fg"], "dark": C["fg_dark"], "white": C["white"], "black": C["fg"]}.items():
    w, h = wm_right + 2 * CLEAR, ASC + 2 * CLEAR  # the word has no descenders
    d, _ = semi.outline("YakHack", WM_SIZE, CLEAR, CLEAR + ASC, TRACK)
    put(f"yakhack-wordmark-{v}.svg", svg(w, h, f'<path d="{d}" fill="{col}"/>', "YakHack"))

# ---------- horizontal lockup ----------
GAP = 44                          # symbol to wordmark
SYM_LEFT, SYM_RIGHT, SYM_TOP = 31, 225, 37  # ink bounds of the symbol


def horizontal(bar_c, pt_c, word_c, endo_c=None):
    ox = CLEAR - SYM_LEFT
    oy = CLEAR - SYM_TOP
    body = symbol_body(MAIN_BARS, MAIN_STROKE, MAIN_POINT, bar_c, pt_c, dx=ox, dy=oy)
    wx = ox + SYM_RIGHT + GAP
    base = oy + BASELINE
    d, _ = semi.outline("YakHack", WM_SIZE, wx, base, TRACK)
    body += f'<path d="{d}" fill="{word_c}"/>'
    right = wx + wm_right
    bottom = oy + 205
    if endo_c:
        ebase = base + ENDO_SIZE * 1.15
        ex = right - endo_right
        ed, _ = med.outline("by dateo", ENDO_SIZE, ex, ebase)
        body += f'<path d="{ed}" fill="{endo_c}"/>'
        bottom = max(bottom, ebase + ENDO_SIZE * 0.22)
    return svg(right + CLEAR, bottom + CLEAR, body, "YakHack by dateo" if endo_c else "YakHack")


put("yakhack-horizontal-light.svg", horizontal(C["fg"], C["brand"], C["fg"]))
put("yakhack-horizontal-dark.svg", horizontal(C["fg_dark"], C["brand_dark"], C["fg_dark"]))
put("yakhack-horizontal-white.svg", horizontal(C["white"], C["white"], C["white"]))
put("yakhack-horizontal-black.svg", horizontal(C["fg"], C["fg"], C["fg"]))
put("yakhack-horizontal-by-dateo-light.svg", horizontal(C["fg"], C["brand"], C["fg"], C["muted"]))
put("yakhack-horizontal-by-dateo-dark.svg", horizontal(C["fg_dark"], C["brand_dark"], C["fg_dark"], C["muted_dark"]))


# ---------- stacked lockup ----------
def stacked(bar_c, pt_c, word_c, endo_c=None):
    ks = 1.4                       # symbol scale in the stacked lockup
    width = max(wm_right, 256 * ks) + 2 * CLEAR
    sx = (width - (SYM_RIGHT - SYM_LEFT) * ks) / 2 - SYM_LEFT * ks
    sy = CLEAR - SYM_TOP * ks
    body = symbol_body(MAIN_BARS, MAIN_STROKE, MAIN_POINT, bar_c, pt_c, dx=sx, dy=sy, k=ks)
    base = sy + 205 * ks + 48 + ASC
    wx = (width - wm_right) / 2
    d, _ = semi.outline("YakHack", WM_SIZE, wx, base, TRACK)
    body += f'<path d="{d}" fill="{word_c}"/>'
    bottom = base
    if endo_c:
        ebase = base + ENDO_SIZE * 1.15
        ed, _ = med.outline("by dateo", ENDO_SIZE, wx + wm_right - endo_right, ebase)
        body += f'<path d="{ed}" fill="{endo_c}"/>'
        bottom = ebase + ENDO_SIZE * 0.22
    return svg(width, bottom + CLEAR, body, "YakHack by dateo" if endo_c else "YakHack")


put("yakhack-stacked-light.svg", stacked(C["fg"], C["brand"], C["fg"]))
put("yakhack-stacked-dark.svg", stacked(C["fg_dark"], C["brand_dark"], C["fg_dark"]))
put("yakhack-stacked-by-dateo-light.svg", stacked(C["fg"], C["brand"], C["fg"], C["muted"]))
put("yakhack-stacked-by-dateo-dark.svg", stacked(C["fg_dark"], C["brand_dark"], C["fg_dark"], C["muted_dark"]))

print(f"wordmark size {WM_SIZE:.1f}, cap {CAP}, endorsement {ENDO_SIZE:.1f}")
for n in sorted(files):
    print(n, len(files[n]))
