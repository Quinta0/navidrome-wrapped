"""Procedural design for navidrome-wrapped.

Every render grows its own design from a seed: palette, typography, a motion vocabulary
(generated @keyframes), generated SVG decorations, and for every slide which component
variant shows each piece of data and how it's laid out. Same seed -> same design.
"""
import base64, colorsys, functools, hashlib, html, json, math, os, random, re
from collections import Counter
from datetime import datetime

e = lambda s: html.escape(str(s))


# ---------- colour ----------

def hexc(h, l, s):
    return "#%02x%02x%02x" % tuple(round(c * 255) for c in colorsys.hls_to_rgb(h % 1, l, s))


def lum(hx):
    c = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * r + .7152 * g + .0722 * b


def contrast(x, y):
    a, b = sorted((lum(x), lum(y)))
    return (b + .05) / (a + .05)


def readable(h, l, s, fg, ratio=5.0):
    """Nudge lightness away from fg until the colour reaches the contrast ratio (5 > WCAG AA 4.5, headroom for decor)."""
    step = -.02 if lum(fg) > .5 else .02
    while contrast(hexc(h, l, s), fg) < ratio and 0 < l < 1:
        l += step
    return hexc(h, max(0, min(1, l)), s)


def oklch(l, c, h):
    """OKLCH (h in degrees) as hex. Equal l looks equally light in every hue, unlike HLS. Chroma shrinks until it fits sRGB."""
    while True:
        a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
        x, y, z = ((l + p * a + q * b) ** 3 for p, q in ((.3963377774, .2158037573), (-.1055613458, -.0638541728), (-.0894841775, -1.2914855480)))
        rgb = (4.0767416621 * x - 3.3077115913 * y + .2309699292 * z, -1.2684380046 * x + 2.6097574011 * y - .3413193965 * z,
               -.0041960863 * x - .7034186147 * y + 1.7076147010 * z)
        if c <= .002 or all(-.001 <= v <= 1.001 for v in rgb):
            return "#%02x%02x%02x" % tuple(round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)) for v in (min(1, max(0, v)) for v in rgb))
        c *= .94


def tone(l, c, h, *against, ratio=5.0):
    """oklch(), pushed darker or lighter (away from what it sits on) until it has the contrast ratio with every colour in against."""
    step = -.01 if lum(against[0]) > .3 else .01
    while (min(contrast(oklch(l, c, h), x) for x in against) < ratio) and 0 < l < 1:
        l += step
    return oklch(min(1, max(0, l)), c, h)


def mix(x, y, k):
    """k of hex x in hex y"""
    return "#" + "".join(f"{round(int(x[i:i + 2], 16) * k + int(y[i:i + 2], 16) * (1 - k)):02x}" for i in (1, 3, 5))


# What each recap is dressed as: (name, OKLCH hues its slides rotate through, motifs scattered on it). Months follow the calendar,
# the year's recap comes out on Christmas and is topped up on New Year's Day, so it's one of those two parties.
SEASONS = {1: ("frost", (250, 200, 300, 180), ("flake", "mitten")), 2: ("valentine", (10, 330, 40, 300), ("heart", "envelope")),
           3: ("first green", (145, 210, 165, 95), ("sprout", "kite")), 4: ("april rain", (235, 180, 290, 150), ("drop", "umbrella")),
           5: ("in bloom", (350, 145, 310, 60), ("flower", "sprout")), 6: ("solstice", (35, 230, 60, 350), ("sun", "cherry")),
           7: ("high summer", (200, 30, 230, 350), ("popsicle", "sun")), 8: ("shooting stars", (280, 60, 250, 330), ("star", "comet")),
           9: ("harvest", (30, 150, 55, 110), ("leaf", "acorn")), 10: ("halloween", (300, 45, 285, 145), ("bat", "pumpkin")),
           11: ("november fog", (35, 215, 60, 250), ("leaf", "mushroom")), 12: ("christmas", (20, 150, 265, 85), ("flake", "tree", "bauble"))}
YEAR_THEMES = [SEASONS[12], ("new year’s eve", (285, 85, 330, 240), ("burst", "clock", "coupe"))]
# 24-unit motifs, filled: {p} the pop colour, {b} the slide's second colour, {i} the detail colour
MOTIFS = {
    "flake": '<g stroke="{p}" stroke-width="1.7" stroke-linecap="round" fill="none">'
             + "".join(f'<path d="M12 12V2M12 5.5 9 3M12 5.5 15 3M12 9 9.8 7.2M12 9l2.2-1.8" transform="rotate({a} 12 12)"/>' for a in range(0, 360, 60)) + "</g>",
    "mitten": '<path d="M7 16V8a5 5 0 0 1 10 0v2.2c1.2-1.4 4-1 3.6 1.2-.3 1.8-2 3-3.6 4.6Z" fill="{p}"/><rect x="6" y="17" width="12" height="5" rx="1.5" fill="{i}"/>',
    "heart": '<path d="M12 21.3S3 15.8 3 9.6A4.9 4.9 0 0 1 12 6.9a4.9 4.9 0 0 1 9 2.7c0 6.2-9 11.7-9 11.7Z" fill="{p}"/>',
    "envelope": '<rect x="2" y="5" width="20" height="14" rx="1.5" fill="{p}"/><path d="m2.5 6 9.5 8 9.5-8" fill="none" stroke="{i}" stroke-width="1.6"/><path d="M12 15.6s-2.6-1.6-2.6-3.4a1.4 1.4 0 0 1 2.6-.8 1.4 1.4 0 0 1 2.6.8c0 1.8-2.6 3.4-2.6 3.4Z" fill="{i}"/>',
    "sprout": '<path d="M12 22V11" stroke="{p}" stroke-width="2" stroke-linecap="round"/><path d="M12 13C5 13 3 9 3 4c6 0 9 3 9 9ZM12 11c0-5 3-8 9-8 0 5-3 8-9 8Z" fill="{p}"/>',
    "kite": '<path d="M12 1 20 9 12 18 4 9Z" fill="{p}"/><path d="M12 1v17M4 9h16" stroke="{i}" stroke-width="1.2"/><path d="M12 18c3 1-3 3 0 5" stroke="{p}" stroke-width="1.4" fill="none"/>',
    "drop": '<path d="M12 2c4 6 6.5 9 6.5 13a6.5 6.5 0 0 1-13 0C5.5 11 8 8 12 2Z" fill="{p}"/><path d="M9 15a3 3 0 0 0 3 3" stroke="{i}" stroke-width="1.5" fill="none" stroke-linecap="round"/>',
    "umbrella": '<path d="M2 12a10 10 0 0 1 20 0c-1.7-1.6-3.3-1.6-5 0-1.7-1.6-3.3-1.6-5 0-1.7-1.6-3.3-1.6-5 0-1.7-1.6-3.3-1.6-5 0Z" fill="{p}"/><path d="M12 11v8.5a2 2 0 0 1-4 0" stroke="{p}" stroke-width="1.6" fill="none" stroke-linecap="round"/>',
    "flower": "".join(f'<ellipse cx="12" cy="6" rx="3.3" ry="4.7" transform="rotate({a} 12 12)" fill="{{p}}"/>' for a in range(0, 360, 60)) + '<circle cx="12" cy="12" r="3" fill="{i}"/>',
    "sun": '<circle cx="12" cy="12" r="5" fill="{p}"/><path d="M12 1v3.5M12 19.5V23M1 12h3.5M19.5 12H23M4.2 4.2l2.5 2.5M17.3 17.3l2.5 2.5M4.2 19.8l2.5-2.5M17.3 6.7l2.5-2.5" stroke="{p}" stroke-width="2" stroke-linecap="round"/>',
    "cherry": '<circle cx="7" cy="17" r="4.5" fill="{p}"/><circle cx="17" cy="18" r="4.5" fill="{p}"/><path d="M7 13C8 8 11 5 16 2c1 4 1.5 8 1 12" stroke="{p}" stroke-width="1.5" fill="none"/>',
    "popsicle": '<path d="M6 8a6 6 0 0 1 12 0v9H6Z" fill="{p}"/><path d="M9.5 8v5.5M14.5 8v5.5" stroke="{i}" stroke-width="1.5" stroke-linecap="round"/><rect x="10.5" y="17" width="3" height="6" rx="1.4" fill="{i}"/>',
    "star": '<path d="M12 1.5l3 7.3 7.8.6-6 5 1.9 7.6L12 17.9 5.3 22l1.9-7.6-6-5 7.8-.6Z" fill="{p}"/>',
    "comet": '<path d="M2 22 14 7l3 3Z" fill="{b}"/><path d="M16.5 2l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5Z" fill="{p}"/>',
    "leaf": '<path d="M4 21C3 10 9 3 21 3c0 12-6 18-15 16Z" fill="{p}"/><path d="M3.5 22 15 9" stroke="{i}" stroke-width="1.4" stroke-linecap="round"/>',
    "acorn": '<path d="M5 11h14c0 6-4 9-7 11-3-2-7-5-7-11Z" fill="{p}"/><path d="M3 11c0-5 4-7 9-7s9 2 9 7Z" fill="{i}"/><path d="M12 4V1.5" stroke="{i}" stroke-width="2" stroke-linecap="round"/>',
    "bat": '<path d="M12 8l1.5-2 .8 2.5C17 5 20 4.5 23.5 5c-2 2-2 4-2 6-2-1-3.5-.5-4 1-1.5-1-3 0-5.5 6-2.5-6-4-7-5.5-6-.5-1.5-2-2-4-1 0-2 0-4-2-6C4 4.5 7 5 9.7 8.5l.8-2.5Z" fill="{p}"/>',
    "pumpkin": '<ellipse cx="7.5" cy="14" rx="5.5" ry="7" fill="{p}"/><ellipse cx="16.5" cy="14" rx="5.5" ry="7" fill="{p}"/><ellipse cx="12" cy="14" rx="4.5" ry="7.5" fill="{p}"/><path d="M12 7c0-2 .5-4 3-5" stroke="{p}" stroke-width="2" fill="none"/><path d="M6.5 13l2-3 2 3ZM13.5 13l2-3 2 3ZM6.5 16h11c-2 4-9 4-11 0Z" fill="{i}"/>',
    "mushroom": '<path d="M2 12C2 5 7 2.5 12 2.5S22 5 22 12Z" fill="{p}"/><path d="M9 12h6l1 9H8Z" fill="{i}"/><circle cx="8" cy="8" r="1.5" fill="{i}"/><circle cx="14" cy="6" r="1.5" fill="{i}"/><circle cx="17" cy="9.5" r="1.2" fill="{i}"/>',
    "tree": '<path d="M12 1l5 7h-3l4.5 6H15l5 6H4l5-6H5.5L10 8H7Z" fill="{p}"/><rect x="10.5" y="20" width="3" height="3.5" fill="{i}"/>',
    "bauble": '<circle cx="12" cy="14" r="8" fill="{p}"/><path d="M4.5 12q3.7 3 7.5 0t7.5 0" stroke="{i}" stroke-width="1.7" fill="none"/><rect x="10" y="3.5" width="4" height="3" fill="{i}"/>',
    "burst": '<g stroke="{p}" stroke-width="1.7" stroke-linecap="round">' + "".join(f'<path d="M12 8V{2 if a % 60 else .8}" transform="rotate({a} 12 12)"/>' for a in range(0, 360, 30)) + '</g><circle cx="12" cy="12" r="1.5" fill="{p}"/>',
    "clock": '<circle cx="12" cy="12" r="10.5" fill="{p}"/><path d="M12 12V3.8M12 12l-1.8-5" stroke="{i}" stroke-width="1.8" stroke-linecap="round"/>',
    "coupe": '<path d="M3 4h18c0 6-4 8-9 8S3 10 3 4Z" fill="{p}"/><path d="M12 12v8M7.5 21.5h9" stroke="{p}" stroke-width="1.8" stroke-linecap="round"/><circle cx="9" cy="7" r="1" fill="{i}"/><circle cx="14" cy="8.5" r="1" fill="{i}"/>',
}


def motif(name, x, y, size, rot, p, b, i):
    """A MOTIFS glyph centred on x, y."""
    return (f'<g transform="translate({x:.1f} {y:.1f}) rotate({rot}) scale({size / 24:.3f}) translate(-12 -12)">'
            f'{MOTIFS[name].format(p=p, b=b, i=i)}</g>')


FONTS = {  # system font stacks (modernfontstacks.com): distinct looks, no downloads, works offline
    "grotesk": "Inter, Roboto, 'Helvetica Neue', 'Arial Nova', 'Nimbus Sans', Arial, sans-serif",
    "geometric": "Avenir, Montserrat, Corbel, 'URW Gothic', source-sans-pro, sans-serif",
    "humanist": "Seravek, 'Gill Sans Nova', Ubuntu, Calibri, 'DejaVu Sans', source-sans-pro, sans-serif",
    "rounded": "ui-rounded, 'Hiragino Maru Gothic ProN', Quicksand, Comfortaa, Manjari, 'Arial Rounded MT', Calibri, sans-serif",
    "system": "system-ui, sans-serif",
    "transitional": "Charter, 'Bitstream Charter', 'Sitka Text', Cambria, serif",
    "oldstyle": "'Iowan Old Style', 'Palatino Linotype', 'URW Palladio L', P052, serif",
    "industrial": "Bahnschrift, 'DIN Alternate', 'Franklin Gothic Medium', 'Nimbus Sans Narrow', sans-serif-condensed, sans-serif",
    "didone": "Didot, 'Bodoni MT', 'Noto Serif Display', 'URW Palladio L', P052, Sylfaen, serif",
    "slab": "Rockwell, 'Rockwell Nova', 'Roboto Slab', 'DejaVu Serif', 'Sitka Small', serif",
    "mono": "ui-monospace, 'Cascadia Code', 'Source Code Pro', Menlo, Consolas, 'DejaVu Sans Mono', monospace",
    "hand": "'Segoe Print', 'Bradley Hand', Chilanka, TSCu_Comic, casual, cursive",
}
BODY_FONTS = ["grotesk", "geometric", "humanist", "rounded", "system", "transitional", "oldstyle"]
# Tiny tileable SVG film/paper grain for tactile zine texture (zero JS, cached once per page)
GRAIN_URI = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E"
             "%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.82' numOctaves='2' stitchTiles='stitch'/%3E"
             "%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.55'/%3E%3C/svg%3E")
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
with open(os.path.join(FONT_DIR, "manifest.json")) as _mf:
    try:  # bundled OFL variable fonts (scripts/fetch_fonts.py); without them we fall back to system stacks
        MANIFEST = json.load(_mf)
    except ValueError:
        MANIFEST = {}
FALLBACK = {"Serif": "transitional", "Sans Serif": "grotesk", "Display": "grotesk", "Monospace": "mono", "Handwriting": "hand"}
PARAMETRIC = {"XOPQ", "YOPQ", "YTAS", "YTDE", "YTFI", "YTLC", "YTUC", "GRAD", "XTRA"}  # Roboto Flex internals: stay near default
BINARY = {"WONK", "CRSV"}
TEXTURED = {"Doto", "Sixtyfour", "Bitcount Grid Double", "Handjet", "Monoton", "Kablammo", "Danfo"}  # great big, unreadable at card size
LIMIT = {"BLED": (0, 20), "SCAN": (-15, 30), "XROT": (-25, 25), "YROT": (-25, 25)}  # beyond these glyphs stop reading as text
CARD_PATTERNS = ["checker", "stripes", "dots", "grid", "waves", "zigzag", "plus", "rings", "triangles", "diamonds", "crosses", "bricks", "scales", "chevron", "arches", "hatch"]
REPO = "https://github.com/Quinta0/navidrome-wrapped"
CURVE_N = 200  # samples per closed decoration curve; each path closes with Z, so no repeated end point
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "world.json"), encoding="utf-8") as _wf:
    WORLD = json.load(_wf)  # dot map and country names (scripts/fetch_map.py)
GLYPHS = "♪♫✦✺❋◐✱✳❂☀✶◎⬡♬✿❖✸☾◆"


_URI_ESC = re.compile(r"[%#&<>\"\t\n\r\f\v]")  # ASCII only: other characters stay raw, the URL parser UTF-8-encodes them


def svg_uri(svg):
    """SVG as a data: URI for an HTML attribute, escaping only what HTML or URL parsing needs (%, #, &, <, >, quotes and
    control whitespace). Full percent-encoding made decorations ~75% bigger: every space, = and / cost 3 bytes."""
    if "'" not in svg:
        svg = svg.replace('"', "'")  # every engine reads ' as well as " in SVG, and ' needs no escape inside src="..."
    return "data:image/svg+xml," + _URI_ESC.sub(lambda m: f"%{ord(m[0]):02X}", svg)


def in_range(c, rng):
    """c in a CSS unicode-range like 'U+0100-02BA, U+1E00-1EFF'"""
    for part in rng.replace("U+", "").split(","):
        lo, _, hi = part.strip().partition("-")
        if int(lo, 16) <= c <= int(hi or lo, 16):
            return True
    return False


@functools.lru_cache(maxsize=None)
def font_data(file):
    """A bundled font file as base64, read once per process: backfill renders many pages with the same fonts."""
    with open(os.path.join(FONT_DIR, file), "rb") as f:
        return base64.b64encode(f.read()).decode()


def font_face(name, text=""):
    """Inlined @font-face for a bundled font. Subsets no character of text falls in are left out
    (most pages never need latin-ext)."""
    used, out, ax = {ord(c) for c in set(text)}, "", MANIFEST[name]["axes"]  # set() first: a page is ~400k chars, ~100 distinct
    w = f"{ax['wght'][0]:g} {ax['wght'][1]:g}" if "wght" in ax else "400"
    st = f"font-stretch:{ax['wdth'][0]:g}% {ax['wdth'][1]:g}%;" if "wdth" in ax else ""
    for fl in MANIFEST[name]["files"]:
        if fl["subset"] != "latin" and not any(in_range(c, fl["range"]) for c in used):
            continue
        data = font_data(fl["file"])
        out += (f"@font-face{{font-family:'{name}';src:url(data:font/woff2;base64,{data}) format('woff2');"
                f"font-weight:{w};{st}font-display:block;unicode-range:{fl['range']}}}")
    return out


def sleeve_body(r, a, b, p, fg):
    """Abstract cover art in a 100x100 box, in four flat colours."""
    k, x = r.choice(["sun", "bars", "quarters", "target", "steps", "wave"]), r.randint(25, 75)
    out = f'<rect width="100" height="100" fill="{b}"/>'
    if k == "sun":
        out += f'<circle cx="{x}" cy="46" r="30" fill="{p}"/>' + "".join(f'<rect y="{52 + j * 9}" width="100" height="{2 + j * 1.6:.1f}" fill="{b}"/>' for j in range(4)) + f'<rect y="84" width="100" height="16" fill="{a}"/>'
    elif k == "bars":
        out += "".join(f'<rect x="{j * 12.5}" y="{(h := r.randint(8, 80))}" width="12.6" height="{100 - h}" fill="{r.choice([a, p, fg])}"/>' for j in range(8))
    elif k == "quarters":
        out += "".join(f'<path d="M0,0H33.4A33.4,33.4 0 0 1 0,33.4Z" transform="translate({u * 33.3 + 16.7:.1f} {v * 33.3 + 16.7:.1f}) rotate({r.randrange(4) * 90}) translate(-16.7 -16.7)" fill="{r.choice([a, p, p, fg])}"/>' for u in range(3) for v in range(3))
    elif k == "target":
        out += "".join(f'<circle cx="{x}" cy="{100 - x}" r="{R}" fill="{c}"/>' for R, c in ((62, a), (47, p), (32, b), (17, fg)))
    elif k == "steps":
        out += "".join(f'<path d="M{j * 20},100V{80 - j * 20}H100V100Z" fill="{c}"/>' for j, c in enumerate((a, p, fg, a, b))) + f'<circle cx="22" cy="24" r="12" fill="{p}"/>'
    else:
        out += "".join(f'<path d="{smooth([(u, 22 + j * 20 + 9 * math.sin(u / 16 + x + j)) for u in range(-10, 121, 10)])}L120,110L-10,110Z" fill="{c}"/>' for j, c in enumerate((p, a, fg, p)))
    return out if k == "sun" else f'<g transform="rotate({r.randrange(4) * 90} 50 50)">{out}</g>'


# outlines the cover art is cut to
_scallop = ",".join(f"{50 + (49.5 if k % 2 else 44) * math.cos(k * math.pi / 16):.1f}% {50 + (49.5 if k % 2 else 44) * math.sin(k * math.pi / 16):.1f}%" for k in range(32))
FRAMES = {"arch": "inset(0 round 50% 50% 6% 6%/50% 50% 6% 6%)", "circle": "circle(50%)", "square": "inset(0)", "round": "inset(0 round 18%)",
          "scallop": f"polygon({_scallop})", "leaf": "inset(0 round 50% 0 50% 0)"}


class Gen:
    """Holds the seeded RNG, the generated CSS, and the theme-level choices every component draws from."""

    def __init__(self, seed, month=None, print_=""):
        """month: dresses the design for that month (None: the year's party). print_: the listener's fingerprint, for the badges."""
        self.seed, self.r, self.css, self.n = seed, random.Random(seed), [], 0
        r = self.r
        self.season = SEASONS[month] if month else random.Random(f"party{seed}").choice(YEAR_THEMES)
        self.month, self.key = month, hashlib.sha256(f"{seed}/{print_}".encode()).hexdigest()
        self.palette, self.pops = self._palette()
        self._type()
        self.eases = [self.ease() for _ in range(2)]
        self.vocab = [self.enter() for _ in range(r.randint(3, 5))]  # entrance moves this design "speaks"
        self.letter_kf, self.card_kf = self.enter(.4), self.enter(1.6)
        self.dur, self.stg = round(r.uniform(.5, 1.3), 2), round(r.uniform(.06, .2), 2)
        self.number_v = r.sample(["count", "odo", "ring", "echo", "ticker"], 3)
        self.head_v = r.sample(["plain", "letters", "mark", "marquee"], r.randint(2, 3))
        self.list_v = r.sample(["list", "podium", "tiles", "spines"], 3)
        self.chart_v = r.sample(["bars", "dots", "line", "radial", "heat"], 3)
        self.decor_v = r.sample(self.CORNER, 4) + r.sample(self.BAND, 2)
        self.frame = r.choice(["arch", "circle", "square", "round", "scallop", "leaf"])
        self.aligns = r.sample(["left", "left", "center", "right"], r.randint(1, 2))
        self.valigns = r.sample(["center", "center", "start", "end"], r.randint(1, 2))
        self.label_v = r.choice(["none", "index", "fraction", "line", "bullet", "slash", "bracket", "dash", "hash"])
        self._card()
        self.badge = {"tilt": random.Random(self.key).randint(-6, 6)}

    # ---- primitives ----
    def uid(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def f(self, a, b, nd=2):
        return round(self.r.uniform(a, b), nd)

    def sign(self):
        return self.r.choice([-1, 1])

    def ease(self):
        k = self.r.choice(["out", "back", "inout", "snap"])
        if k == "out":
            return f"cubic-bezier({self.f(.05, .3)},{self.f(.7, 1)},{self.f(.1, .4)},1)"
        if k == "back":
            return f"cubic-bezier({self.f(.2, .45)},{self.f(1.2, 1.9)},{self.f(.3, .7)},1)"
        if k == "inout":
            return f"cubic-bezier({self.f(.5, .8)},0,{self.f(.2, .5)},1)"
        return f"cubic-bezier({self.f(.7, .95)},{self.f(-.3, 0)},{self.f(.05, .25)},{self.f(1, 1.4)})"

    def enter(self, amp=1.0):
        """A generated entrance: 1-3 random transform/filter/clip ingredients with random amounts, maybe an overshoot."""
        r, name = self.r, self.uid("k")
        props = r.sample(["move", "rotate", "scale", "skew", "blur", "clip", "flip"], r.choice([1, 2, 2, 3]))
        tf = []
        if "flip" in props:
            tf.append(f"perspective(600px) rotate{r.choice('XY')}({self.sign() * r.randint(50, 90)}deg)")
        if "move" in props:
            a, d = r.uniform(0, 2 * math.pi), r.uniform(30, 120) * amp
            tf.append(f"translate({math.cos(a) * d:.0f}px,{math.sin(a) * d:.0f}px)")
        if "rotate" in props:
            tf.append(f"rotate({self.sign() * r.randint(4, 25) * amp:.0f}deg)")
        if "scale" in props:
            tf.append(f"scale({r.choice([self.f(.2, .8), self.f(1.2, 1.8)])})")
        if "skew" in props:
            tf.append(f"skew({self.sign() * r.randint(5, 20)}deg,{r.randint(-8, 8)}deg)")
        start = f"opacity:0;transform:{' '.join(tf) or 'none'}"
        end = "opacity:1;transform:none"
        if "blur" in props:
            px = r.randint(4, 10)  # a big blur on a whole text block costs phones every frame
            if amp >= 1:  # per-letter blur is one blur pass per letter per frame: too heavy for phones
                start, end = start + f";filter:blur({px}px)", end + ";filter:none"
        if "clip" in props:
            c0, c1 = r.choice([("inset(0 100% 0 0)", "inset(-30%)"), ("inset(0 0 0 100%)", "inset(-30%)"),
                               ("inset(100% 0 0 0)", "inset(-30%)"), ("inset(0 0 100% 0)", "inset(-30%)"),
                               ("circle(0% at 50% 50%)", "circle(150% at 50% 50%)")])
            start, end = start + f";clip-path:{c0}", end + f";clip-path:{c1}"
        mid = ""
        if tf and r.random() < .45:
            over = r.choice(["scale(1.05)", "translateY(-6px)", "rotate(-2deg)", "scale(.97)", "skew(-3deg)"])
            mid = f"{r.randint(55, 80)}%{{opacity:1;transform:{over}}}"
        self.css.append(f"@keyframes {name}{{0%{{{start}}}{mid}100%{{{end}}}}}")
        return name

    def ambient(self, amp=1.0, spin=True):
        r, name = self.r, self.uid("f")
        if spin and r.random() < .25:
            self.css.append(f"@keyframes {name}{{to{{transform:rotate({self.sign() * 360}deg)}}}}")
            return f"{name} {r.randint(30, 90)}s linear infinite"
        parts = [f"translate({r.randint(-40, 40) * amp:.0f}px,{r.randint(-40, 40) * amp:.0f}px)",
                 f"rotate({r.randint(-20, 20)}deg)", f"scale({self.f(.85, 1.2)})"]
        self.css.append(f"@keyframes {name}{{to{{transform:{' '.join(r.sample(parts, r.randint(1, 3)))}}}}}")
        return f"{name} {r.randint(6, 20)}s ease-in-out infinite alternate"

    def order(self, n):
        """Stagger order for a row of items: left-right, right-left, from the centre, from the edges, or shuffled."""
        k, mid = self.r.choice(["lr", "rl", "center", "edges", "random"]), (n - 1) / 2
        if k == "random":
            idx = list(range(n))
            self.r.shuffle(idx)
            return idx
        return [{"lr": i, "rl": n - 1 - i, "center": abs(i - mid), "edges": mid - abs(i - mid)}[k] for i in range(n)]

    def anim(self, inner, delay, tag="div", cls="", style=""):
        m = self.r.choice(self.vocab)
        return (f'<{tag} class="a {cls}" style="--m:{m};--d:{self.dur}s;--t:{delay:.2f}s;'
                f'--e:{self.r.choice(self.eases)};{style}">{inner}</{tag}>')

    # ---- theme ----
    def _palette(self, n=16):
        """[(ground, shape)] per slide, both readable under fg, and a pop colour per slide that's readable on both."""
        r = self.r
        self.h0 = r.random()
        mode = r.choice(["deep", "deep", "bold", "bold", "pastel"])  # white on deep colour, black on saturated colour, black on pale
        self.light = mode != "deep"
        self.fg, self.inv = ("#111111", "#ffffff") if self.light else ("#ffffff", "#111111")
        step, jump = r.choice([25, 47, 90, 120, 137.5, 180]), r.choice([28, 45, 70, 150, 180, 210]) * self.sign()
        hues = self.season[1]
        out, pops = [], []
        for i in range(n):
            # months stay in their season's colours; a year has too many slides for that, so every third is dressed for the party
            j = i // (1 if self.month else 3)
            h, hb = ((hues[(j + k) % len(hues)] + r.uniform(-9, 9) for k in (0, 1)) if self.month or i % 3 == 0
                     else (self.h0 * 360 + i * step + k for k in (0, jump)))
            if mode == "deep":  # dark yellow is brown: slide those hues to red or green
                h, hb = (x % 360 if not 48 < x % 360 < 135 else 34 if x % 360 < 92 else 150 for x in (h, hb))
                a, b = tone(r.uniform(.3, .42), r.uniform(.11, .19), h, self.fg), tone(r.uniform(.4, .5), r.uniform(.12, .2), hb, self.fg)
                p = tone(r.uniform(.8, .9), r.uniform(.13, .2), h + 180 + r.uniform(-50, 50), a, b, ratio=4.6)
            else:
                la, ca = (r.uniform(.74, .86), r.uniform(.13, .19)) if mode == "bold" else (r.uniform(.9, .95), r.uniform(.03, .07))
                a, b = tone(la, ca, h, self.fg, ratio=7), tone(la - r.uniform(.02, .1), ca + .04, hb, self.fg, ratio=6)
                hp = (h + 180 + r.uniform(-50, 50)) % 360  # a dark yellow is brown: use red or blue
                p = tone(.45, .23, 22 if 40 < hp < 85 else 265 if 85 <= hp < 140 else hp, a, b, ratio=4.6)
            out.append((a, b))
            pops.append(p)
        return out, pops

    def _instance(self, axes, heavy):
        """A random point in the font's design space (kept legible)."""
        r, v = self.r, {}
        for t, (lo, hi, df) in axes.items():
            lo, hi = LIMIT.get(t, (lo, hi))
            if t == "opsz":
                continue  # browsers pick optical size automatically
            if t in PARAMETRIC:
                x = df + r.uniform(-.25, .25) * (hi - lo)
            elif t in BINARY:
                x = r.choice([lo, hi])
            elif t == "wdth":
                x = r.uniform(max(lo, 62), hi)
            elif t == "wght" and heavy:
                x = r.uniform(min(max(lo, 500), hi), hi)
            else:
                x = r.uniform(lo, hi)
            v[t] = round(min(hi, max(lo, x)), 2)
        return v

    @staticmethod
    def _fvs(v):
        return ",".join(f'"{t}" {x:g}' for t, x in v.items()) or "normal"

    def _type(self):
        r = self.r
        effect = r.choice(["none", "none", "outline", "extrude", "echo", "offset", "glow", "shadow", "duotone"])
        if MANIFEST:
            disp = r.choice([n for n, f in MANIFEST.items() if "display" in f["roles"]])
            body = r.choice([n for n, f in MANIFEST.items() if "body" in f["roles"] and n != disp])
            self.fonts, axes = [disp, body], MANIFEST[disp]["axes"]
            stack = lambda n: f"'{n}', {FONTS[FALLBACK[MANIFEST[n]['category']]]}"
            self.head_ff, self.body_ff = stack(disp), stack(body)
        else:
            self.fonts, axes = [], {}
            self.head_ff, self.body_ff = FONTS[r.choice(list(FONTS))], FONTS[r.choice(BODY_FONTS)]
        inst = self._instance(axes, effect == "outline")
        self.head_fvs = self._fvs(inst)
        self.hw = round(inst["wght"]) if "wght" in inst else (400 if axes or MANIFEST else r.choice(range(300, 1000, 100)))
        # font motion: animate 1-2 of the font's own axes on entrance, maybe keep one breathing afterwards
        moving = [t for t in axes if t != "opsz" and t not in BINARY | PARAMETRIC]
        motion = ""
        if moving:
            pick = r.sample(moving, min(len(moving), r.randint(1, 2)))

            def elsewhere():
                w = dict(inst)
                for t in pick:
                    lo, hi = LIMIT.get(t, axes[t][:2])
                    w[t] = round(r.uniform(max(lo, 62) if t == "wdth" else lo, hi), 2)
                return self._fvs(w)
            ent = self.uid("v")
            self.css.append(f"@keyframes {ent}{{from{{font-variation-settings:{elsewhere()}}}}}")
            anims = [f"{ent} {self.f(1, 2.2)}s {self.ease()} var(--t,0s) both"]
            motion = f".in .disp{{animation:{','.join(anims)}}}"
        # small text (labels, tile/podium numbers) never in a font that only reads big
        self.small_ff = self.body_ff if self.fonts and self.fonts[0] in TEXTURED else self.head_ff
        dx, dy = r.choice([(1, 1), (-1, 1), (1, -1), (0, 1), (1, 0)])
        o = r.randint(3, 9)
        fx = {"none": "",
              "outline": "color:transparent;-webkit-text-stroke:max(2px,.025em) var(--fg);",
              "extrude": "text-shadow:" + ",".join(f"{dx * i * .012:.3f}em {dy * i * .012:.3f}em 0 color-mix(in srgb,var(--fg) 35%,var(--a))"
                                                    for i in range(1, r.randint(4, 12))) + ";",
              "echo": "text-shadow:" + ",".join(f"{dx * i * o * .004:.3f}em {dy * i * o * .004:.3f}em 0 color-mix(in srgb,var(--fg) {60 - i * 15}%,transparent)"
                                                 for i in range(1, 4)) + ";",
              "offset": f"text-shadow:{dx * o * .012:.3f}em {dy * o * .012:.3f}em 0 color-mix(in srgb,var(--fg) 30%,var(--b));",
              "glow": f"text-shadow:0 0 {r.randint(12, 40)}px color-mix(in srgb,var(--fg) 60%,transparent);",
              "shadow": f"text-shadow:{dx * .04:.2f}em {abs(dy) * .06 + .02:.2f}em {r.randint(8, 24)}px #0008;",
              "duotone": f"text-shadow:{dx * o * .008:.3f}em {dy * o * .008:.3f}em 0 var(--b),{-dx * o * .008:.3f}em {-dy * o * .008:.3f}em 0 color-mix(in srgb,var(--fg) 40%,var(--a));"}[effect]
        self.css.append(
            f".disp{{font-family:{self.head_ff};font-weight:{self.hw};font-variation-settings:{self.head_fvs};"
            f"letter-spacing:{self.f(-.05, .08)}em;text-transform:{r.choice(['none', 'none', 'uppercase', 'lowercase'])};"
            f"line-height:{self.f(.9, 1.1)};transform:skewX({r.choice([0, 0, 0, -8, -4, 6])}deg);{fx}}}{motion}"
            f".lbl{{font-family:{r.choice([self.small_ff, self.body_ff])};text-transform:{r.choice(['uppercase', 'uppercase', 'none'])};"
            f"letter-spacing:{self.f(0, .3)}em;font-weight:{r.choice([400, 600, 800])};font-size:{r.randint(12, 16)}px}}")

    def font_css(self, text=""):
        """@font-face for this design's two fonts, inlined so the page (and the PNG export) work offline."""
        return "".join(font_face(n, text) for n in self.fonts)

    def _card(self):
        r = self.r
        ink, bg = r.choice([("#111111", "#f1f0eb"), ("#f1f0eb", "#141414"),
                            ("#111111", hexc(self.h0, .93, .4)), ("#ffffff", hexc(self.h0, .12, .45))])
        accent_h, accent_s = r.random(), r.uniform(.65, .95)
        accent = readable(accent_h, .55, accent_s, ink, 4.5)  # 4.5:1 keeps small sticker text AA-readable
        poster_fill = accent if contrast(accent, bg) >= 3.0 else readable(accent_h, .55, accent_s, bg, 3.0)
        p1, p2 = r.choice([(ink, bg), (ink, accent), (bg, ink), (accent, bg)])
        self.card = {"bg": bg, "ink": ink, "accent": accent, "poster_fill": poster_fill, "p1": p1, "p2": p2,
                     "layout": r.choice(["band", "banner", "poster", "vinyl", "polaroid", "type"]), "pattern": r.choice(CARD_PATTERNS),
                     "tile": r.choice([12, 16, 20, 24]), "radius": r.choice([0, 8, 16, 24, 32]), "outline": r.random() < .5,
                     "sticker": r.random() < .55, "divider": r.choice(["none", "line", "dots"]), "glyph": r.choice(GLYPHS),
                     "art_r": r.choice([0, 0, 10, 24]), "tilt": r.choice([0, 0, -3, 3, -6]),
                     "footer": r.choice(["MY {y} WRAPPED", "{y} · ON REPEAT", "{y} IN SOUND", "WRAPPED {y}", "{y} · HEARD IT ALL",
                                         "{y} · TURNED UP", "SOUNDTRACK OF {y}", "{y} · NO SKIPS", "{y} ON LOOP"])}

    # ---- summary card: one generated SVG, shown on the page and rasterized as-is for "Save image" ----
    def _t(self, x, y, txt, size, head=True, w=None, anchor="start", fill=None, maxw=None, extra=""):
        c = self.card
        a = (f'x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-family="{e(self.head_ff if head else self.body_ff)}" '
             f'font-weight="{w or (self.hw if head else 400)}" fill="{fill or c["ink"]}" text-anchor="{anchor}"')
        if maxw:
            a += f' data-w="{maxw}"'
        if head and self.head_fvs != "normal":
            a += f" style='font-variation-settings:{e(self.head_fvs)}'"
        return f"<text {a} {extra}>{e(txt)}</text>"

    def _pattern(self):
        c, r = self.card, self.r
        S, p1, p2, k = c["tile"], c["p1"], c["p2"], c["pattern"]
        base = f'<rect width="{S}" height="{S}" fill="{p2}"/>'
        body = {"checker": f'<rect width="{S / 2}" height="{S / 2}" fill="{p1}"/><rect x="{S / 2}" y="{S / 2}" width="{S / 2}" height="{S / 2}" fill="{p1}"/>',
                "stripes": f'<rect width="{S / 2}" height="{S}" fill="{p1}"/>',
                "dots": f'<circle cx="{S / 2}" cy="{S / 2}" r="{S * .22:.1f}" fill="{p1}"/>',
                "grid": f'<rect width="{S}" height="2" fill="{p1}"/><rect width="2" height="{S}" fill="{p1}"/>',
                "waves": f'<path d="M0,{S / 2} Q{S / 4},{S * .15} {S / 2},{S / 2} T{S},{S / 2}" fill="none" stroke="{p1}" stroke-width="2"/>',
                "zigzag": f'<path d="M0,{S * .7} L{S / 2},{S * .3} L{S},{S * .7}" fill="none" stroke="{p1}" stroke-width="2"/>',
                "plus": f'<path d="M{S / 2},{S * .25}V{S * .75}M{S * .25},{S / 2}H{S * .75}" stroke="{p1}" stroke-width="2"/>',
                "rings": f'<circle cx="{S / 2}" cy="{S / 2}" r="{S * .32:.1f}" fill="none" stroke="{p1}" stroke-width="1.5"/>',
                "triangles": f'<path d="M0,{S} L{S / 2},0 L{S},{S}Z" fill="{p1}"/>',
                "diamonds": f'<path d="M{S / 2},0 L{S},{S / 2} L{S / 2},{S} L0,{S / 2}Z" fill="{p1}"/>',
                "crosses": f'<path d="M{S * .3},{S * .3}L{S * .7},{S * .7}M{S * .7},{S * .3}L{S * .3},{S * .7}" stroke="{p1}" stroke-width="2"/>',
                "bricks": f'<path d="M0,1H{S}M0,{S / 2 + 1}H{S}M{S / 2},1V{S / 2 + 1}M1,{S / 2 + 1}V{S}" stroke="{p1}" stroke-width="2" fill="none"/>',
                "scales": f'<path d="M0,{S / 2} A{S / 2},{S / 2} 0 0,0 {S},{S / 2} M{-S / 2},{S} A{S / 2},{S / 2} 0 0,0 {S / 2},{S} M{S / 2},{S} A{S / 2},{S / 2} 0 0,0 {S * 1.5},{S}" fill="none" stroke="{p1}" stroke-width="1.5"/>',
                "chevron": f'<path d="M0,{S * .35} L{S / 2},{S * .65} L{S},{S * .35}" fill="none" stroke="{p1}" stroke-width="{S * .18:.1f}"/>',
                "arches": f'<path d="M0,{S} A{S / 2},{S / 2} 0 0,1 {S},{S}Z" fill="{p1}"/><circle cx="{S / 2}" cy="{S}" r="{S * .2:.1f}" fill="{p2}"/>',
                "hatch": f'<path d="M0,0L{S},{S}M{S},0L0,{S}" stroke="{p1}" stroke-width="1.5"/>'}[k]
        rot = ' patternTransform="rotate(45)"' if k == "stripes" else ""
        period = S * 2 ** .5 if k == "stripes" else S
        self.css.append(f"@keyframes cpat{{to{{transform:translateX({period * 2:.2f}px)}}}}"
                        f".in .card .patmove{{animation:cpat {r.randint(4, 14)}s linear infinite {r.choice(['normal', 'reverse'])}}}")
        return f'<pattern id=cpat patternUnits=userSpaceOnUse width="{S}" height="{S}"{rot}>{base}{body}</pattern>', period

    def _patfill(self, x, y, w, h, period):
        return (f'<clipPath id=creg><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath>'
                f'<g clip-path="url(#creg)"><rect class=patmove x="{x - 2 * period:.1f}" y="{y}" width="{w + 4 * period:.1f}" height="{h}" fill="url(#cpat)"/></g>')

    def _art(self, d, x, y, w, h, rad=0, circle=False):
        c = self.card
        clip = (f'<clipPath id=cart><circle cx="{x + w / 2}" cy="{y + h / 2}" r="{w / 2}"/></clipPath>' if circle else
                f'<clipPath id=cart><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rad}"/></clipPath>')
        if d["art"]:
            inner = f'<image class=cart href="{e(d["art"])}" x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="xMidYMid slice"/>'
        elif circle:  # record label: two lines around the spindle hole, shrinking (not truncating) to fit
            words = d["name"].split()
            cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))), default=len(words))
            lines = [ln for ln in (" ".join(words[:cut]), " ".join(words[cut:])) if ln]
            dys = [-19, 21] if len(lines) == 2 else [-19]
            inner = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c["ink"]}"/>' + "".join(
                self._t(x + w / 2, y + h / 2 + dy, ln, 22, head=False, w=700, anchor="middle", fill=c["bg"], maxw=w - 36,
                        extra=f'dominant-baseline="central" data-fs="{w - 36}" data-min="9"') for ln, dy in zip(lines, dys))
        else:
            a, b = self.palette[3]
            inner = f'<g class=cart><g transform="translate({x} {y}) scale({w / 100} {h / 100})">{sleeve_body(random.Random(d["name"]), a, b, self.pops[3], self.fg)}</g></g>'
        return f'{clip}<g clip-path="url(#cart)">{inner}</g>'

    def _year(self, x, y, size, anchor="middle", rotate=None, fill=None, fit=360):
        c = self.card
        paint = (f'fill="none" stroke="{c["ink"]}" stroke-width="1.6"' if c["outline"] else "")
        t = self._t(x, y, str(self.year), size, anchor=anchor, fill=fill or c["ink"],
                    extra=f'dominant-baseline="central" letter-spacing="-2" data-fs="{fit}" {paint}' + (f' transform="rotate({rotate} {x} {y})"' if rotate else ""))
        return t.replace(f'fill="{fill or c["ink"]}"', "", 1) if c["outline"] else t

    def _sticker(self, cx, cy):
        c, r = self.card, self.r
        n, r1, r2 = r.randint(10, 18), 40, r.uniform(30, 35)
        pts = " ".join(f"{cx + (r1 if i % 2 == 0 else r2) * math.cos(math.pi * i / n):.1f},{cy + (r1 if i % 2 == 0 else r2) * math.sin(math.pi * i / n):.1f}"
                       for i in range(2 * n))
        return (f'<g transform="rotate({r.randint(-25, 25)} {cx} {cy})"><g class=sticker>'
                f'<polygon points="{pts}" fill="#000" opacity=".18" transform="translate(2 3)"/>'
                f'<polygon points="{pts}" fill="{c["accent"]}" stroke="{c["ink"]}" stroke-width="1.5"/>'
                + motif(self.season[2][0], cx, cy, 34, 0, c["ink"], c["accent"], c["accent"]) + "</g></g>")

    def card_svg(self, d):
        c, r, W, H = self.card, self.r, 400, 712 if d.get("badges") else 660
        self.year = d["year"]
        pat, period = self._pattern()
        L, top, info_y = c["layout"], "", 372
        if L == "band":
            top = (self._patfill(0, 0, W, 340, period) + f'<rect width="80" height="340" fill="{c["accent"]}"/>'
                   + self._year(40, 170, 66, rotate=-90, fit=310) + self._art(d, 80, 24, 292, 292, c["art_r"]))
            spots = [(340, 290), (330, 52)]
        elif L == "banner":
            top = (f'<rect width="{W}" height="96" fill="{c["accent"]}"/>' + self._year(W / 2, 50, 80, fit=360)
                   + self._patfill(0, 96, W, 268, period)
                   + f'<g transform="rotate({c["tilt"]} 200 230)">{self._art(d, 86, 116, 228, 228, c["art_r"])}</g>')
            spots, info_y = [(338, 304), (62, 304)], 392
        elif L == "poster":
            top = (self._art(d, 0, 0, W, 330)
                   + f'<linearGradient id=cfade x1=0 y1=0 x2=0 y2=1><stop offset=".55" stop-color="{c["bg"]}" stop-opacity="0"/><stop offset="1" stop-color="{c["bg"]}"/></linearGradient>'
                   + f'<rect width="{W}" height="330" fill="url(#cfade)"/>' + self._year(20, 290, 112, anchor="start", fill=c["poster_fill"], fit=360)
                   + self._patfill(0, 330, W, 18, period))
            spots, info_y = [(340, 60)], 384
        elif L == "polaroid":  # a tilted instant photo with soft shadow on the pattern, the period written in its margin
            tilt = c["tilt"] or r.choice([-4, 4])
            top = (self._patfill(0, 0, W, 350, period)
                   + f'<g transform="rotate({tilt} 200 175)">'
                   + f'<rect x="75" y="24" width="260" height="316" rx="3" fill="#000" opacity=".24"/>'
                   + f'<rect x="70" y="16" width="260" height="316" rx="3" fill="{c["bg"]}" stroke="{c["ink"]}" stroke-opacity=".45" stroke-width="1.2"/>'
                   + self._art(d, 86, 32, 228, 228) + self._year(200, 296, 40, fit=228) + "</g>")
            spots, info_y = [(342, 300), (58, 52)], 384
        elif L == "type":  # the period set huge on an accent block, a round cover tucked under it
            top = (f'<rect width="{W}" height="340" fill="{c["accent"]}"/>' + self._year(W / 2, 112, 140, fit=360)
                   + f'<circle cx="200" cy="259" r="74" fill="#000" opacity=".18"/>'
                   + self._art(d, 130, 186, 140, 140, circle=True) + self._patfill(0, 340, W, 14, period))
            spots, info_y = [(338, 290), (62, 290)], 386
        else:  # vinyl with realistic specular sheen wedge
            rec = "#111111" if lum(c["ink"]) < .5 else "#0d0d0d"
            grooves = "".join(f'<circle cx="200" cy="175" r="{rr}" fill="none" stroke="#fff" stroke-opacity=".09" stroke-width=".7"/>'
                              for rr in range(74, 149, r.randint(4, 7)))
            unit = f"{self.year} · {c['footer'].format(y=self.year)} · "
            ring_txt = unit * max(1, int(804 / (len(unit) * 8)))  # estimate; JS re-measures with the real font
            top = (self._patfill(0, 0, W, 350, period)
                   + f'<g class=vinyl><circle cx="200" cy="180" r="151" fill="#000" opacity=".26"/>'
                   + f'<circle cx="200" cy="175" r="150" fill="{rec}"/>{grooves}'
                   + '<path d="M200,175 L88,75 A150,150 0 0,1 215,26 Z" fill="#fff" opacity=".06"/>'
                   + '<path d="M200,175 L312,275 A150,150 0 0,1 185,324 Z" fill="#fff" opacity=".04"/>'
                   + f'<path id=cring d="M200,175 m-128,0 a128,128 0 1,1 256,0 a128,128 0 1,1 -256,0" fill="none"/>'
                   + f'<text font-size="11" font-family="{e(self.body_ff)}" font-weight="700" fill="#f1f0eb" fill-opacity=".86" letter-spacing="2">'
                   + f'<textPath href="#cring" textLength="804" lengthAdjust="spacing" data-unit="{e(unit)}">{e(ring_txt)}</textPath></text>'
                   + self._art(d, 132, 107, 136, 136, circle=True) + f'<circle cx="200" cy="175" r="5" fill="{c["bg"]}"/></g>')
            spots = [(352, 292), (48, 292)]
        spot = r.choice(spots) if c["sticker"] else None
        sticker = self._sticker(*spot) if spot else ""
        stamp = ""
        if d.get("sig"):  # the signature badge, stamped in a top corner clear of the sticker (and of the band's year column)
            right = (L == "band" or (spot[0] < W / 2 if spot and spot[1] < 150 else random.Random(f"sig{self.seed}c").random() < .5))
            x, tilt = (W - 88 if right else 8), random.Random(f"sig{self.seed}t").randint(-14, 14)
            stamp = (f'<g transform="rotate({tilt} {x + 40} 48)"><g class=stamp><svg x="{x}" y="8" width="80" height="80" viewBox="0 0 100 100" overflow="visible">'
                     f'{self.signature_body(d["sig"])}</svg></g></g>')
        # editorial info block: micro-caps headers, subtle row rules, boxed J-card stats strip
        y, col, cw = info_y, [22, 208], 170
        info = ""
        for i, (lab, items) in enumerate([("Top Artists", d["artists"]), ("Top Songs", d["songs"])]):
            info += self._t(col[i], y, lab, 9.5, head=False, w=700, extra='opacity=".6" letter-spacing="1.4" style="text-transform:uppercase"')
            info += f'<line x1="{col[i]}" x2="{col[i] + cw}" y1="{y + 7}" y2="{y + 7}" stroke="{c["ink"]}" stroke-opacity=".18" stroke-width="1"/>'
            for j, item in enumerate(items):
                yy = y + 27 + j * 21
                info += self._t(col[i], yy, f"{j + 1:02d}", 10.5, head=False, w=700, extra='opacity=".48"')
                info += self._t(col[i] + 20, yy, item, 14, head=False, w=700, maxw=cw - 22)
        if c["divider"] != "none":
            dash = ' stroke-dasharray="0.1 6" stroke-linecap="round" stroke-width="2.2"' if c["divider"] == "dots" else ' stroke-width="1"'
            info += f'<line x1="22" x2="{W - 22}" y1="{y + 132}" y2="{y + 132}" stroke="{c["ink"]}" stroke-opacity=".22"{dash}/>'
        info += (f'<rect x="22" y="{y + 140}" width="{W - 44}" height="68" rx="8" fill="{c["ink"]}" fill-opacity=".05" '
                 f'stroke="{c["ink"]}" stroke-opacity=".15" stroke-width="1"/>'
                 f'<line x1="196" x2="196" y1="{y + 150}" y2="{y + 198}" stroke="{c["ink"]}" stroke-opacity=".15" stroke-width="1"/>')
        info += self._t(34, y + 159, "MINUTES LISTENED", 9, head=False, w=700, extra='opacity=".58" letter-spacing="1.2"')
        info += self._t(210, y + 159, d["label"].upper(), 9, head=False, w=700, extra='opacity=".58" letter-spacing="1.2"')
        big = not (self.fonts and self.fonts[0] in TEXTURED)
        info += self._t(34, y + 192, f"{d['minutes']:,}", 28, head=big, w=None if big else 700, extra=f'data-n="{d["minutes"]}"')
        info += self._t(210, y + 192, d["value"], 28, head=big, w=None if big else 700, maxw=156, extra='data-fs="156" data-min="15"')
        if d.get("badges"):  # year cards: the rank emblems, in this design's badge style
            foot = "".join(f'<g transform="rotate({self.badge["tilt"]} {55 + k * 80} {H - 50})"><svg x="{18 + k * 80}" y="{H - 88}" width="74" height="74" '
                           f'viewBox="0 0 100 100" overflow="visible">{self.emblem_body(i, title, ic)}</svg></g>'
                           for k, (i, title, ic) in enumerate(d["badges"]))
        else:
            foot = (f'<circle cx="38" cy="{H - 38}" r="16" fill="{c["ink"]}"/>'
                    + self._t(38, H - 38, c["glyph"], 16, head=False, anchor="middle", fill=c["bg"], extra='dominant-baseline="central"'))
        cat = f"NO. {self.serial[:9]}"
        foot += self._t(W - 22, H - 44, cat, 9, head=False, w=600, anchor="end", extra='opacity=".48" letter-spacing="1.6"')
        foot += self._t(W - 22, H - 28, c["footer"].format(y=self.year), 12, head=False, w=800, anchor="end", extra='letter-spacing="1.2"')
        keyline = f'<rect x="7" y="7" width="{W - 14}" height="{H - 14}" rx="{max(0, c["radius"] - 5)}" fill="none" stroke="{c["ink"]}" stroke-opacity=".14" stroke-width="1" pointer-events="none"/>'
        label = f"{self.year} summary: top artist {d['artists'][0]}, top song {d['songs'][0]}, {d['minutes']:,} minutes"
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" style="border-radius:{c['radius']}px" role="img" aria-label="{e(label)}">'
                f'<defs>{pat}<clipPath id=cclip><rect width="{W}" height="{H}" rx="{c["radius"]}"/></clipPath></defs>'
                f'<g clip-path="url(#cclip)"><rect width="{W}" height="{H}" fill="{c["bg"]}"/>{top}{sticker}{info}{foot}{stamp}{keyline}</g></svg>')

    def root_css(self):
        r = self.r
        cols = 2
        return (f":root{{--fg:{self.fg};--inv:{self.inv};--body:{self.body_ff};--head:{self.head_ff};--small:{self.small_ff};"
                f"--lm:{self.letter_kf};--lstg:{r.randint(20, 70)}ms;"
                f"--rad:{r.choice([0, 4, 10, 20])}px;--dotr:{r.choice(['50%', '2px', '0'])};--cap:{r.choice(['round', 'butt'])};"
                f"--cols:{cols};--tr:{r.randint(-8, 8)}deg;--tks:{r.randint(15, 40)}s;"
                f"--tkd:{r.choice(['normal', 'reverse'])};--ex:{r.randint(-6, 6) / 100}em;--ey:{r.randint(-6, 6) / 100}em;"
                f"--np-r:{r.choice(['50%', '50%', '10px'])};--np-anim:{r.choice(['spin', 'bob'])};"
                f"--hw:{self.hw};--frame:{FRAMES[self.frame]};--row:{r.choice(['0', '4px', '99px'])}}}"
                f".echo{{animation:{self.ambient(.3)}}}")

    # ---- components ----
    def label(self, text, idx, total, t):
        pre, post = {"none": ("", ""), "index": (f"<b>{idx:02d}</b>&ensp;", ""), "fraction": (f"<b>{idx:02d}/{total:02d}</b>&ensp;", ""),
                     "line": ("<i class=ln></i>", ""), "bullet": ("●&ensp;", ""), "slash": ("//&ensp;", ""),
                     "bracket": ("[&ensp;", "&ensp;]"), "dash": ("—&ensp;", ""), "hash": (f"#{idx}&ensp;", "")}[self.label_v]
        return self.anim(f"<small class=lbl>{pre}{e(text)}{post}</small>", t)

    def text(self, html_, t, cls=""):
        return self.anim(f"<p class='{cls}'>{html_}</p>", t)

    def number(self, n, t, frac=None):
        v, s = self.r.choice(self.number_v), f"{n:,}"
        count = f'<h1 class="disp big" data-n="{n}">{s}</h1>'
        if v == "odo":
            digits = "".join(f'<span class=odo style="--d:{c};--i:{i}"><span>{"<br>".join("0123456789")}</span></span>'
                             if c.isdigit() else f"<span>{c}</span>" for i, c in enumerate(s))
            inner = f'<h1 class="disp big" aria-label="{s}"><span aria-hidden=true>{digits}</span></h1>'
        elif v == "ring":
            f = frac if frac is not None else self.r.uniform(.55, .95)
            inner = (f'<div class=ringwrap><svg class=ring viewBox="0 0 100 100" aria-hidden=true><circle class=track cx=50 cy=50 r=45 pathLength=100 />'
                     f'<circle class="arc" cx=50 cy=50 r=45 pathLength=100 stroke-dasharray="{max(.02, min(1, f)) * 100:.1f} 100"/></svg>'
                     f'<h1 class="disp" data-n="{n}">{s}</h1></div>')
        elif v == "echo":
            copies = "".join(f'<span class="disp big echo" aria-hidden=true style="--k:{k}">{s}</span>' for k in (3, 2, 1))
            inner = f"<div class=echowrap>{copies}{count}</div>"
        elif v == "ticker":
            reps = max(8, math.ceil(48 / max(1, len(s) + 3)))
            band = f"{s} {self.r.choice('·✦/—●')} " * reps
            inner = f'<div class=tkwrap><div class="tk disp" aria-hidden=true><span>{band}</span><span>{band}</span></div>{count}</div>'
        else:
            inner = count
        return self.anim(inner, t)

    def headline(self, text, t):
        v = self.r.choice(self.head_v)
        k = f' style="--hk:{min(1, (16 / max(1, len(text))) ** .5):.2f}"'  # long titles shrink instead of eating the slide
        if v == "letters" and len(text) <= 36:
            n, i, words = len(text.replace(" ", "")), 0, []
            order = self.order(n)
            for w in text.split(" "):
                ls = ""
                for ch in w:
                    ls += f'<span class=l style="--o:{order[i]}">{e(ch)}</span>'
                    i += 1
                words.append(f"<span class=w>{ls}</span>")
            return self.anim(f'<h1 class="disp big"{k} aria-label="{e(text)}"><span aria-hidden=true>{" ".join(words)}</span></h1>', t)
        if v == "mark":
            origin = self.r.choice(["0 100%", "100% 100%"])
            return self.anim(f'<h1 class="disp big"{k}><span class=mark style="background-position:{origin}">{e(text)}</span></h1>', t)
        if v == "marquee":
            reps = max(6, math.ceil(64 / max(1, len(text) + 3)))
            band = f"{e(text)} {self.r.choice('·✦/—●')} " * reps
            return self.anim(f'<div class=tkwrap><div class="tk disp" aria-hidden=true><span>{band}</span><span>{band}</span></div>'
                             f'<h1 class="disp big"{k}>{e(text)}</h1></div>', t)
        return self.anim(f'<h1 class="disp big"{k}>{e(text)}</h1>', t)

    def ranks(self, items, t, start=1):
        """items: [(label_html, count)]; start: rank number of items[0] (2 for runner-up lists)."""
        if not items:
            return ""
        v, mx = self.r.choice(self.list_v), max(c for _, c in items) or 1
        st = lambda i: t + self.stg + i * self.r.uniform(.04, .1)
        cr = f' style="counter-reset:n {start - 1}"' if start != 1 else ""
        bar = lambda c: f'<i class=barfill style="--p2:{c / mx * 100:.0f}%" aria-hidden=true></i>'
        if v == "podium" and len(items) >= 3:
            cols = ""
            for rank in (1, 0, 2):
                lab, c = items[rank]
                lead = " class=lead" if rank == 0 else ""
                cols += self.anim(f'<span>{lab}</span><i{lead} style="height:{(100, 74, 56)[rank]}%"><b>{rank + start}</b><small>{c:,}</small></i>',
                                  st(rank), cls="pod")
            rest = "".join(self.anim(f"{bar(c)}<span>{lab}</span><b>{c:,}</b>", st(i + 3), tag="li") for i, (lab, c) in enumerate(items[3:]))
            return f'<div class=podium>{cols}</div><ol class=rl start={start + 3} style="counter-reset:n {start + 2}">{rest}</ol>'
        if v == "tiles":
            return "<div class=tiles>" + "".join(self.anim(f"<b>{i + start}</b><span>{lab}</span><small>{c:,} plays</small>", st(i), cls="tile")
                                                  for i, (lab, c) in enumerate(items[:6])) + "</div>"
        if v == "spines":  # records on a shelf, as long as they were played
            return "<div class=spines>" + "".join(self.anim(f"<b>{i + start}</b><span>{lab}</span><small>{c:,}</small>", st(i), cls="spine", style=f"--w:{46 + 54 * c / mx:.0f}%")
                                                   for i, (lab, c) in enumerate(items)) + "</div>"
        return f"<ol class=rl{cr}>" + "".join(self.anim(f"{bar(c)}<span>{lab}</span><b>{c:,}</b>", st(i), tag="li") for i, (lab, c) in enumerate(items)) + "</ol>"

    def guess(self, options, answer, t):
        """Tap-to-guess: one button per option, the right one lights up and the deck moves on."""
        btns = "".join(f'<button{" data-ok=1" if o == answer else ""}><kbd>{"ABCD"[i] if i < 4 else i + 1}</kbd><span>{e(o)}</span></button>'
                       for i, o in enumerate(options))
        return self.anim(f'<div class=guess>{btns}</div><p class=gres>It was <b>{e(answer)}</b></p>', t)

    def emblem(self, i, title, ic, t, caption):
        """Year-recap rank badge on a slide, with its caption."""
        svg = (f'<svg viewBox="0 0 100 100" role=img aria-label="{e(title)}, rank {i + 1} of {len(METALS)}" '
               f'style="rotate:{self.badge["tilt"]}deg">{self.emblem_body(i, title, ic)}</svg>')
        return self.anim(f'<span class=emb>{svg}<small>{caption}</small></span>', t)

    def enamel(self, salt):
        """What makes a badge this listener's alone: an outline and three enamel colours drawn from the fingerprint (self.key)."""
        rs = random.Random(self.key + salt)
        h, m = rs.uniform(0, 360), rs.randint(4, 14)
        jump = rs.choice([60, 120, 150, 180, 210, 240, 300]) + rs.uniform(-20, 20)
        deep = oklch(rs.uniform(.27, .36), rs.uniform(.08, .16), h)
        amp, pw = rs.uniform(.06, .19), rs.choice([.5, 1, 1, 2, 3])  # low power: round lobes, high: points
        return rs, m, lambda a: 1 - amp * (1 - abs(math.cos(m * a / 2)) ** pw), (deep, tone(.74, .18, h + jump, deep, ratio=4.5), tone(.93, .07, h + jump * 2, deep, ratio=9))

    @staticmethod
    def _polar(f, n=180):
        """Closed path of radius f(angle) around 50,50."""
        return "M" + "L".join(f"{50 + f(a) * math.cos(a):.1f},{50 + f(a) * math.sin(a):.1f}" for a in (i * 2 * math.pi / n - math.pi / 2 for i in range(n))) + "Z"

    @staticmethod
    def _code(bits, r0, short, long, color, w):
        """The fingerprint engraved as a ring of ticks, clockwise from the top: a long tick is a 1, a short one a 0."""
        d = ""
        for k, bit in enumerate(bits):
            a = 2 * math.pi * (k + .5) / len(bits) - math.pi / 2
            r1 = r0 + (long if bit == "1" else short)
            d += f"M{50 + r0 * math.cos(a):.2f},{50 + r0 * math.sin(a):.2f}L{50 + r1 * math.cos(a):.2f},{50 + r1 * math.sin(a):.2f}"
        return f'<path class=code d="{d}" stroke="{color}" stroke-width="{w}" stroke-linecap="round" fill="none"/>'

    def _sigil(self, rs, m, R, colors):
        """A mark with m-fold symmetry: nested petals, stars and cogs, each layer its own curve."""
        out = ""
        for j, c in enumerate(colors):
            d, ex, w, k, ph = rs.uniform(.25, .8), rs.choice([.4, .7, 1, 2, 4]), rs.uniform(0, .14), rs.choice([1, 2, 3]), rs.choice([0, math.pi / m])
            size = R * (1, .68, .4, .18)[j]
            out += f'<path d="{self._polar(lambda a: size * ((1 - d) + d * abs(math.cos(m * (a + ph) / 2)) ** ex) * (1 + w * math.cos(k * m * a)))}" fill="{c}"/>'
        return out

    def emblem_body(self, i, title, ic, font=None):
        """A rank badge in a 100x100 box: metal and pips say the rank, everything else comes from the listener's fingerprint."""
        gid, stops = self.uid("bg"), METALS[i]
        rs, m, edge, (deep, bright, pale) = self.enamel(title)
        grad = "".join(f'<stop offset="{k / (len(stops) - 1):.2f}" stop-color="{c}"/>' for k, c in enumerate(stops))
        bits = f"{int(hashlib.sha256((self.key + title).encode()).hexdigest()[:10], 16):040b}"
        ink = "#16161b"
        body = (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">{grad}</linearGradient></defs>'
                f'<path d="{self._polar(lambda a: 49 * edge(a))}" fill="url(#{gid})"/><path d="{self._polar(lambda a: 43.5 * edge(a))}" fill="{deep}"/>'
                + self._code(bits, 33.5, .1, 3.2, bright, 1.5) + self._sigil(rs, m, 31, (bright, pale)) + f'<circle cx="50" cy="47" r="15.5" fill="{deep}"/>'
                + icon(ic, 39, 36, 22, pale, 2.3))
        if i >= 4:  # a sparkle per rank from sapphire up
            body += sparkles(i - 3, 50, 50, 45, "#fff", 4, -75)
        n = len(METALS)
        body += f'<path d="M4,76H96L91,86.5L96,97H4L9,86.5Z" fill="{ink}"/>' + "".join(
            f'<circle cx="{50 + (k - (n - 1) / 2) * 6:.1f}" cy="93" r="1.5" fill="{stops[0] if k <= i else "#55555f"}"/>' for k in range(n))
        return body + (f'<text x="50" y="84.6" text-anchor="middle" dominant-baseline="middle" font-size="{min(9, 78 / (.68 * max(1, len(title)))):.1f}" data-fs="78" data-min="5" '
                       f'fill="{stops[0]}" font-family="{e(font or self.body_ff)}" font-weight="700" letter-spacing=".4">{e(title.upper())}</text>')

    @property
    def serial(self):
        """The 64 bits engraved around the signature badge, as printed on it."""
        return "-".join(self.key[k:k + 4].upper() for k in range(0, 16, 4))

    def signature_body(self, st, font=None):
        """The year's one-of-one badge in a 100x100 box. Its rim spells out 64 bits of the listener's fingerprint, tick by tick, so two
        badges can only match if two people played the same songs at the same seconds under the same design seed. Inside that: a ray per
        week of the year, a dot per hour of the day, and a mark drawn from the rest of the fingerprint. The metal is the listening rank."""
        gid, top, bot = self.uid("sg"), self.uid("sg"), self.uid("sg")
        rs, m, edge, (deep, bright, pale) = self.enamel("signature")
        stops, ff = METALS[rank_of(st["minutes"], TIME_RANKS)], e(font or self.body_ff)
        grad = "".join(f'<stop offset="{k / (len(stops) - 1):.2f}" stop-color="{c}"/>' for k, c in enumerate(stops))
        ray = lambda n, k, r0, r1: (f"M{50 + r0 * math.sin(2 * math.pi * k / n):.1f},{50 - r0 * math.cos(2 * math.pi * k / n):.1f}"
                                    f"L{50 + r1 * math.sin(2 * math.pi * k / n):.1f},{50 - r1 * math.cos(2 * math.pi * k / n):.1f}")
        weeks, hours = st.get("weeks") or [1], st.get("hours") or [1]
        wm, hm = max(weeks) or 1, max(hours) or 1
        body = (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">{grad}</linearGradient>'
                f'<path id="{top}" d="M14.4,50A35.6,35.6 0 0 1 85.6,50"/><path id="{bot}" d="M11.6,50A38.4,38.4 0 0 0 88.4,50"/></defs>'
                f'<path d="{self._polar(lambda a: 50 * edge(a))}" fill="{bright}"/><path d="{self._polar(lambda a: 48.6 * edge(a))}" fill="{deep}"/><path d="{self._polar(lambda a: 47.4 * edge(a))}" fill="{bright}"/>'
                f'<g transform="translate(5.5 5.5) scale(.89)"><circle cx="50" cy="50" r="45.5" fill="url(#{gid})"/><circle cx="50" cy="50" r="41" fill="{deep}"/>'
                + self._code(f"{int(self.key[:16], 16):064b}", 41.1, .1, 2.2, "#16161b", 1.1)
                + f'<circle cx="50" cy="50" r="34" fill="none" stroke="{bright}" stroke-width=".4"/>'
                f'<path d="{"".join(ray(len(weeks), k, 24, 24 + 9 * w / wm) for k, w in enumerate(weeks) if w)}" stroke="{bright}" stroke-width="{min(2, 100 / len(weeks)):.1f}" fill="none"/>'
                + "".join(f'<circle cx="{50 + 21.4 * math.sin(2 * math.pi * k / 24):.1f}" cy="{50 - 21.4 * math.cos(2 * math.pi * k / 24):.1f}" r="{.3 + 1.2 * h / hm:.1f}" fill="{pale}"/>' for k, h in enumerate(hours))
                + self._sigil(rs, m, 18.5, (bright, deep, pale, bright)))
        txt = lambda pid, t, fs: (f'<text font-size="{fs:.2f}" font-family="{ff}" font-weight="700" letter-spacing=".5" fill="{pale}" '
                                  f'text-anchor="middle"><textPath href="#{pid}" startOffset="50%">{e(t)}</textPath></text>')
        tl = f"{st['year']} · {st['minutes']:,} MIN"
        return body + txt(top, tl, min(5.6, 88 / (.75 * len(tl)))) + txt(bot, self.serial, 4.4) + "</g>"

    def signature(self, st, t):
        """The badge on its slide: a coin to drag round or tap over; the back says what it's made of."""
        rs, m, edge, (deep, bright, pale) = self.enamel("signature")
        gid, stops = self.uid("sg"), METALS[rank_of(st["minutes"], TIME_RANKS)]
        rows = [(f"{st['minutes']:,}", "minutes"), (f"{st['artists']:,}", "artists"), (f"{st['albums']:,}", "albums"), (f"{st['genres']:,}", "genres")]
        back = (f'<defs><linearGradient id="{gid}" x1="1" y1="0" x2="0" y2="1"><stop stop-color="{stops[0]}"/><stop offset="1" stop-color="{stops[-1]}"/></linearGradient></defs>'
                f'<path d="{self._polar(lambda a: 50 * edge(math.pi - a))}" fill="{bright}"/><circle cx="50" cy="50" r="40.5" fill="url(#{gid})"/><circle cx="50" cy="50" r="37.5" fill="{bright}"/><circle cx="50" cy="50" r="35.5" fill="none" stroke="{deep}" stroke-width=".6"/>'
                + "".join(f'<text x="47" y="{34 + k * 11}" text-anchor="end" font-size="8.5" font-weight="800" fill="{deep}" font-family="{e(self.body_ff)}">{v}</text>'
                          f'<text x="51" y="{34 + k * 11}" font-size="6" font-weight="600" fill="{deep}" font-family="{e(self.body_ff)}">{l}</text>' for k, (v, l) in enumerate(rows)))
        return self.anim(f'<div class="sig ix" role=button tabindex=0 aria-label="Your {e(st["year"])} signature badge, number {self.serial}. Press to turn it over"><div class=coin>'
                         f'<div><svg viewBox="0 0 100 100" aria-hidden=true>{self.signature_body(st)}</svg></div><div class=back><svg viewBox="0 0 100 100" aria-hidden=true>{back}</svg></div></div></div>', t)

    def achievements(self, items, t):
        """GitHub-style badge grid: a coloured disc with its icon, a metal ring for the tier, an x2/x3 tag."""
        cells = ""
        for k, (name, hue, ic, tier, cap) in enumerate(items):
            tname, stops = TIERS[tier]
            tag = f'<i style="background:linear-gradient(135deg,{",".join(stops)})">{tname}</i>' if tier else ""
            svg = medal(hue, ic, tier, self.uid("ar"))
            cells += self.anim(f'<span>{svg}{tag}</span><b>{e(name)}</b><small>{e(cap)}</small>', t + k * .08,
                               cls="ach holo" if tier == len(TIERS) - 1 else "ach")
        return f"<div class=achs>{cells}</div>"

    def dial(self, n, t):
        """Guess the minutes on a slider, then see how close it was."""
        step = 10 ** max(1, len(str(n)) - 2)
        top = math.ceil(n * self.r.uniform(1.3, 3) / step) * step  # random headroom: the end of the scale gives nothing away
        return self.anim(f'<div class="dial ix" data-goal={n}><output>{top // 2 // step * step:,}</output><input type=range min=0 max={top} step={step} value={top // 2 // step * step} aria-label="Your guess, in minutes">'
                         f'<button>Lock it in</button></div><p class=gres aria-live=polite>&nbsp;</p>', t)

    def versus(self, pairs, t):
        """Higher or lower: pairs of [(name, plays), (name, plays)]."""
        rows = "".join("<div class=vs>" + "<i>or</i>".join(f'<button data-c={c}><span>{e(x)}</span><b>{c:,}</b></button>' for x, c in p) + "</div>" for p in pairs)
        return self.anim(f'<div class="versus ix">{rows}</div><p class=gres aria-live=polite>&nbsp;</p>', t)

    def scratch(self, inner):
        """Hides inner under a scratch-off panel. The panel is added by the script, so without it the text is just there."""
        return f'<div class="scratch ix">{inner}</div>'

    def record(self, n, t, name, i):
        """A record to spin by hand, as many turns as the song was looped."""
        return self.anim(f'<div class="rec ix" data-goal={n} role=img aria-label="A record to spin"><img alt="" src="{self.sleeve(name, i)}"></div><p class="gres sub">&nbsp;</p>', t)

    def world(self, rows, t):
        """Dot map with the played countries lit. rows: [(code, name, plays, top artist)], most played first."""
        mx, lit = rows[0][2], {c for c, *_ in rows}
        # filled shapes, not zero-length strokes with a cap: some phone browsers join those up into streaks
        dot = random.Random(f"map{self.seed}").choice(["h.76v.76h-.76z", "m.38-.12l.5.5-.5.5-.5-.5z"])  # a square or a diamond
        path = lambda ds: "".join(f"M{x},{y}{dot}" for x, y in (d.split(",") for d in ds.split()))
        rest = "".join(path(d) for c, d in WORLD["dots"].items() if c not in lit)
        land = f'<path class=land d="{rest}"/>' + "".join(
            f'<path class=ct data-c={c} style="--k:{35 + 65 * (n / mx) ** .5:.0f}%" d="{path(WORLD["dots"][c])}"/>' for c, _, n, _ in reversed(rows))
        btns = "".join(f'<button data-c={c}>{e(nm)} <b>{n:,}</b></button>' for c, nm, n, _ in rows[:6])
        tips = e(json.dumps({c: f"{nm}: {n:,} plays, mostly {a}" for c, nm, n, a in rows}, ensure_ascii=False))
        return self.anim(f'<div class="world ix" data-tips="{tips}"><div class=map><svg viewBox="-1 -1 {WORLD["w"] + 1} {WORLD["h"] + 1}" aria-hidden=true><g>{land}</g></svg></div>'
                         f'<output class=read>Tap a country</output><div class=cts>{btns}</div></div>', t)

    def chart(self, values, labels, t, full=None, hint="Slide across to read it"):
        """full: what each value is called when it's picked, if the axis labels are too short to say."""
        v, mx, n = self.r.choice(self.chart_v), max(values) or 1, len(values)
        o = self.order(n)
        # bars/dots/heat reveal with one clip-path wipe per chart: a separate pop-in per bar or dot (up to ~190)
        # made WebKit (Safari) stutter. The wipe follows the stagger order, so no extra random draws.
        wipe = ("inset(0 100% 0 0)" if o[0] == 0 else "inset(0 0 0 100%)" if o[-1] == 0
                else "inset(0 50% 0 50%)" if min(o) == o[n // 2] else "inset(100% 0 0 0)")
        ws = f' style="--wipe:{wipe}"'
        if v == "line" and n > 2:
            pts = [(i / (n - 1) * 100, 95 - x / mx * 82) for i, x in enumerate(values)]
            d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}" + "".join(
                f"C{(pts[i - 1][0] + p[0]) / 2:.1f},{pts[i - 1][1]:.1f} {(pts[i - 1][0] + p[0]) / 2:.1f},{p[1]:.1f} {p[0]:.1f},{p[1]:.1f}"
                for i, p in enumerate(pts) if i)
            pk_i = values.index(mx)
            px, py = pts[pk_i]
            grid = "".join(f'<line class=gridline x1="0" x2="100" y1="{yy}" y2="{yy}"/>' for yy in (25, 55, 85))
            inner = (f'<svg class=lc viewBox="0 0 100 100" preserveAspectRatio=none aria-hidden=true>{grid}'
                     f'<path class=area d="{d} L100,100 L0,100Z"/>'
                     f'<path class=draw d="{d}" pathLength=100 />'
                     f'<circle class=pkdot cx="{px:.1f}" cy="{py:.1f}" r="3"/></svg>'
                     f'<div class=labels>{"".join(f"<span>{e(l)}</span>" for l in labels)}</div>')
        elif v == "radial":
            wide = max((len(str(l)) for l in labels if l), default=1) >= 3
            r0 = 46 if wide else 38
            rmax = 46 if wide else 50
            rl = r0 + rmax + 27 if wide else r0 - 10  # clear gap past the peak endpoint dot for multi-char labels
            sw = min(7, max(2, 2 * math.pi * r0 / n * .55))
            lines = (f'<circle class=rbase cx="100" cy="100" r="{r0}"/>'
                     f'<circle class=rguide cx="100" cy="100" r="{r0 + rmax * .5:.1f}"/>'
                     f'<circle class=rguide cx="100" cy="100" r="{r0 + rmax:.1f}"/>')
            for i, x in enumerate(values):
                a = 2 * math.pi * i / n - math.pi / 2
                r1 = r0 + 3 + x / mx * rmax
                pk = " pk" if x == mx and mx > 0 else ""
                lines += (f'<line class="draw{pk}" pathLength=100 x1="{100 + r0 * math.cos(a):.1f}" y1="{100 + r0 * math.sin(a):.1f}" '
                          f'x2="{100 + r1 * math.cos(a):.1f}" y2="{100 + r1 * math.sin(a):.1f}" stroke-width="{sw:.1f}" style="--o:{o[i]}"/>')
                if pk:
                    lines += f'<circle class=pkdot cx="{100 + (r1 + 5.5) * math.cos(a):.1f}" cy="{100 + (r1 + 5.5) * math.sin(a):.1f}" r="2.6"/>'
                if labels[i]:
                    lines += f'<text{" class=pk" if pk else ""} x="{100 + rl * math.cos(a):.1f}" y="{100 + rl * math.sin(a):.1f}">{e(labels[i])}</text>'
            vb = "-30 -30 260 260" if wide else "-6 -6 212 212"
            inner = f'<svg class=radial viewBox="{vb}" aria-hidden=true>{lines}</svg>'
        elif v == "dots":
            inner = f"<div class=dots{ws}>" + "".join(
                f'<div class="dcol{" pk" if x == mx and mx > 0 else ""}"><span>{e(l)}</span>' + "".join(f'<i style="--o:{o[i] + j * .5}"></i>' for j in range(round(x / mx * 8)))
                + "</div>" for i, (x, l) in enumerate(zip(values, labels))) + "</div>"
        elif v == "heat":
            inner = f"<div class=heat{ws}>" + "".join(f'<div{" class=pk" if x == mx and mx > 0 else ""}><i style="opacity:{.14 + .86 * x / mx:.2f};--o:{o[i]}"></i><span>{e(l)}</span></div>'
                                                 for i, (x, l) in enumerate(zip(values, labels))) + "</div>"
        else:
            inner = f"<div class=bars{ws}>" + "".join(
                f'<div class="bar{" pk" if x == mx and mx > 0 else ""}" title="{e(l)}: {x}"><div class=trk><i style="height:{x / mx * 100:.0f}%;min-height:{2 if x else 0}px;--o:{o[i]}"></i></div><span>{e(l)}</span></div>'
                for i, (x, l) in enumerate(zip(values, labels))) + "</div>"
        names = e(json.dumps([f"{l}: {x:,} play{'s' * (x != 1)}" for x, l in zip(values, full or labels)], ensure_ascii=False))
        return self.anim(f'<div class="chart ix" data-l="{names}"><div role=img aria-label="{e(", ".join(f"{l}: {x}" for x, l in zip(values, full or labels)))}">{inner}</div>'
                         f'<output class=read>{hint}</output></div>', t)

    # ---- decorations: flat, screen-printed shapes at a corner or along an edge, in the slide's own second colour (text stays
    # readable on it); the pop colour only shows up deep in the corner and along the bottom edge, where no text goes ----
    CORNER = ["arcs", "rays", "disc", "blob", "vinyl", "bloom", "tiles", "spiro", "contours", "halftone"]
    BAND = ["strata", "eq", "piano", "scallops", "skyline", "garland", "checks"]

    def decors(self, i):
        """One slide's scene: a corner piece, something at the opposite edge, and on every third slide the season falling past."""
        r, (a, b), p = self.r, self.palette[i % len(self.palette)], self.pops[i % len(self.pops)]
        spot = r.choice(["tl", "tr", "bl", "br"])
        out = self.decor(r.choice(self.decor_v[:4]), a, b, p, spot)
        opposite = {"t": "b", "b": "t"}[spot[0]] + {"l": "r", "r": "l"}[spot[1]]
        k = r.choice(["band", "band", "motif"])
        out += (self.decor(r.choice(self.decor_v[4:]), a, b, p, "bottom" if spot[0] == "t" else "top") if k == "band"
                else self.decor("motif", a, b, p, opposite))
        return out + (self.falling(a, b) if i % 3 == 0 else "")

    def falling(self, a, b):
        """The season drifting down behind the text: one small tile, repeated, moved by the compositor alone."""
        r, S = self.r, 320
        spots = r.sample([(x, y) for x in (50, 160, 270) for y in (50, 160, 270)], 5)
        body = "".join(motif(r.choice(self.season[2]), x + r.randint(-24, 24), y + r.randint(-24, 24), r.randint(20, 44), r.randint(-40, 40), b, b, a) for x, y in spots)
        uri = svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">{body}</svg>')
        return f'<i class=fall style="background-image:url(&quot;{uri}&quot;);animation-duration:{r.randint(16, 30)}s"></i>'

    def decor(self, k, a, b, p, spot):
        r, pi2 = self.r, 2 * math.pi
        m = mix(self.fg, b, .1)
        q = m if spot == "top" else p
        at = lambda R, t, o=50: f"{o + R * math.cos(t):.1f},{o + R * math.sin(t):.1f}"
        circ = lambda R, c, x=50, y=50, more="": f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R:.1f}" fill="{c}"{more}/>'
        vb, body = "0 0 100 100", ""
        if k == "arcs":  # a rainbow of discs
            n = r.choice([3, 4, 5])
            for j in range(n):
                body += circ(50 - j * 50 / (n + .5), (b, a)[j % 2])
            body += circ(8, p)
        elif k == "rays":
            n = r.choice([9, 12, 16, 20])
            body = f'<path d="{"".join(f"M50,50L{at(50, i * pi2 / n)}L{at(50, (i + .5) * pi2 / n)}Z" for i in range(n))}" fill="{b}"/>' + circ(17, a) + circ(12, p)
        elif k == "disc":
            t = r.uniform(0, pi2)
            body = circ(40, b) + f'<circle cx="50" cy="50" r="46" fill="none" stroke="{b}" stroke-width="1.6"/>' + circ(4, b, 50 + 46 * math.cos(t), 50 + 46 * math.sin(t)) + circ(9, p)
        elif k == "blob":
            harm = [(h, r.uniform(.04, .15), r.uniform(0, pi2)) for h in (2, 3, 5)]
            shape = lambda R: smooth([(50 + R * (1 + sum(x * math.sin(h * t + f) for h, x, f in harm)) * math.cos(t),
                                       50 + R * (1 + sum(x * math.sin(h * t + f) for h, x, f in harm)) * math.sin(t)) for t in (j / 12 * pi2 for j in range(12))], True)
            body = f'<path d="{shape(39)}" fill="{b}"/><path d="{shape(27)}" fill="{a}"/><path d="{shape(12)}" fill="{p}"/>'
        elif k == "vinyl":
            body = circ(48, b) + "".join(f'<circle cx="50" cy="50" r="{x}" fill="none" stroke="{a}" stroke-width="{r.choice([.5, .5, 1.2])}"/>' for x in range(20, 46, 3)) + circ(14, p) + circ(2, a)
        elif k == "bloom":
            n, w = r.choice([5, 6, 8, 10, 12]), r.uniform(.5, .9)
            body = "".join(f'<ellipse cx="50" cy="26" rx="{24 * pi2 / n * w:.1f}" ry="23" transform="rotate({j * 360 / n:.1f} 50 50)" fill="{b}"/>' for j in range(n)) + circ(11, p)
        elif k == "tiles":  # quarter circles turned at random, like a floor of tiles
            for x in range(5):
                for y in range(5):
                    u, v = x * 20, y * 20
                    body += r.choice([f'<path d="M{u},{v}h20a20,20 0 0 1 -20,20Z" fill="{b}"/>', f'<path d="M{u + 20},{v + 20}h-20a20,20 0 0 1 20,-20Z" fill="{b}"/>',
                                      f'<path d="M{u},{v + 20}v-20a20,20 0 0 1 20,20Z" fill="{b}"/>', circ(8, p if x == y == 2 else b, u + 10, v + 10), ""])
        elif k == "spiro":
            R, w = r.choice([(5, 3), (7, 2), (8, 3), (7, 4), (9, 4), (11, 4)])
            d, z = r.uniform(.5, 1.1), 46 / (R - w + w * 1.1)
            pts = " L".join(f"{50 + z * ((R - w) * math.cos(t) + d * w * math.cos((R - w) / w * t)):.1f},{50 + z * ((R - w) * math.sin(t) - d * w * math.sin((R - w) / w * t)):.1f}"
                            for t in (j * w * pi2 / CURVE_N for j in range(CURVE_N)))
            body = f'<path d="M{pts}Z" fill="{b}" fill-rule="evenodd"/>' + circ(5, p)
        elif k == "contours":
            harm, n = [(h, r.uniform(0, .13), r.uniform(0, pi2)) for h in (2, 3, 5)], 6
            for j in range(n, 0, -1):
                pts = [(50 + j * 7 * (1 + sum(x * math.sin(h * t + f + j * .25) for h, x, f in harm)) * math.cos(t),
                        50 + j * 7 * (1 + sum(x * math.sin(h * t + f + j * .25) for h, x, f in harm)) * math.sin(t)) for t in (i / 16 * pi2 for i in range(16))]
                body += f'<path d="{smooth(pts, True)}" fill="{p if j == 1 else mix(b, a, 1 - (j - 1) / n)}"/>'
        elif k == "halftone":
            sp = r.choice([5, 6])
            for y in range(sp // 2, 100, sp):
                for x in range(sp // 2, 100, sp):
                    if (rad := (1 - math.hypot(x - 50, y - 50) / 50) * sp * .62) > .3:
                        body += f'<circle cx="{x}" cy="{y}" r="{rad:.1f}"/>'
            body = f'<g fill="{b}">{body}</g>'
        elif k == "motif":  # one big and two small, on the side of the piece that's on screen
            sx, sy, (big, *rest) = (1 if "l" in spot else -1), (1 if "t" in spot else -1), self.season[2]
            small = rest[0] if rest else big
            body = (motif(r.choice(self.season[2]), 50 + sx * 14, 50 + sy * 16, 48, r.randint(-25, 25), b, b, a)
                    + motif(small, 50 + sx * 40, 50 - sy * 2, 13, r.randint(-40, 40), b, b, a) + motif(big, 50 - sx * 1, 50 + sy * 1, 11, r.randint(-40, 40), p, b, a))
        else:  # a strip along the top or bottom edge, drawn standing on y=50
            vb, wv = "0 0 200 50", [(r.uniform(.5, 3), r.uniform(0, pi2), r.uniform(.3, 1)) for _ in range(3)]
            noise = lambda x: sum(z * math.sin(f * x / 200 * pi2 + h) for f, h, z in wv) / sum(z for *_, z in wv)
            if k == "strata":
                for j, c in enumerate((b, mix(b, a, .5), q if spot != "top" else m)):
                    pts = [(x, 14 + j * 14 + (9 - j * 2) * noise(x * (1 + j * .4) + j * 40)) for x in range(-10, 211, 20)]
                    body += f'<path d="{smooth(pts)} L210,51 L-10,51Z" fill="{c}"/>'
            elif k == "eq":
                n = r.choice([12, 16, 24])
                w = 200 / n
                hs = [8 + 34 * (noise(j * w * 1.7) + 1) / 2 for j in range(n)]
                for j, h in enumerate(hs):
                    body += f'<rect x="{j * w + w * .1:.1f}" y="{50 - h:.1f}" width="{w * .8:.1f}" height="{h + 2:.1f}" fill="{b}"/><rect x="{j * w + w * .1:.1f}" y="{50 - h * .3:.1f}" width="{w * .8:.1f}" height="{h * .3 + 2:.1f}" fill="{q if h == max(hs) else b}"/>'
            elif k == "piano":
                n = r.choice([14, 21])
                w, held = 200 / n, set(r.sample(range(n), 3))
                for j in range(n):
                    body += f'<rect x="{j * w + .4:.1f}" y="18" width="{w - .8:.1f}" height="33" fill="{q if j in held else b}"/>'
                body += "".join(f'<rect x="{(j + 1) * w - w * .3:.1f}" y="17" width="{w * .6:.1f}" height="19" fill="{a}"/>' for j in range(n) if j % 7 not in (2, 6))
            elif k == "scallops":
                w = r.choice([20, 25, 40])
                for j, c in enumerate((b, mix(b, a, .45), q)):
                    body += "".join(circ(w * .5, c, x * w + (w / 2 if j % 2 else 0), 50 - w * .36 * (1 - j) + 4) for x in range(int(200 / w) + 1))
            elif k == "skyline":
                x = 0
                while x < 200:
                    w, h, top = r.choice([10, 15, 20]), r.uniform(8, 40), r.choice(["flat", "round", "slant"])
                    d = f"M{x},51V{50 - h:.1f}" + {"flat": f"h{w}", "round": f"a{w / 2},{w / 2} 0 0 1 {w},0", "slant": f"l{w},-6"}[top] + "V51Z"
                    body += f'<path d="{d}" fill="{r.choice([b, b, mix(b, a, .6)])}"/>'
                    x += w
                body += circ(5, q, r.randint(40, 160), 44)
            elif k == "garland":  # the season's motifs on a string
                n = 7
                y = lambda x: 26 + 7 * math.sin(x / 200 * pi2 * 2)
                body = f'<path d="{smooth([(x, y(x)) for x in range(-10, 211, 10)])}" fill="none" stroke="{b}" stroke-width="1.4"/>' + "".join(
                    motif(self.season[2][j % len(self.season[2])], (j + .5) * 200 / n, y((j + .5) * 200 / n) + 8, 17, r.randint(-14, 14), q if j % 2 else b, b, a) for j in range(n))
            else:  # checks
                w = 200 / r.choice([16, 20])
                body = "".join(f'<rect x="{x * w:.1f}" y="{50 - (y + 1) * w:.1f}" width="{w + .1:.1f}" height="{w + .1:.1f}" fill="{q if y == 0 else b}"/>' for y in range(3) for x in range(int(200 / w)) if (x + y) % 2)
            if spot == "top" and k != "garland":
                body = f'<g transform="matrix(1 0 0 -1 0 50)">{body}</g>'
        # an <img>, not inline SVG: every browser rasterizes an image once and then just moves it, while Firefox
        # redraws animated inline SVG every frame (the stutter on phones). Only the corner piece moves
        band = spot in ("top", "bottom")
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" preserveAspectRatio="xMidY{("Min" if spot == "top" else "Max") if band else "Mid"} {"slice" if band else "meet"}">{body}</svg>'
        move = "" if band or k == "motif" else f' style="animation:{self.ambient(.4)}"'
        return f'<img class="decor {spot}" alt="" src="{svg_uri(svg)}"{move}>'

    def sleeve(self, name, i=0):
        """A record sleeve for music without a cover: the same name gets the same sleeve within a design."""
        r, (a, b), p = random.Random(f"{name}{self.seed}"), self.palette[i % len(self.palette)], self.pops[i % len(self.pops)]
        return svg_uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">{sleeve_body(r, a, b, p, self.fg)}</svg>')

    def layout(self):
        return f"--al:{self.r.choice(self.aligns)};--va:{self.r.choice(self.valigns)}"


CSS = """
html{-webkit-tap-highlight-color:transparent;scroll-snap-type:y mandatory;scroll-behavior:smooth}
body{margin:0;font:17px/1.42 var(--body);color:var(--fg);background:#0c0c0f;-webkit-font-smoothing:antialiased}
/* flat posters: --a ground, --b shapes, --p pop. No blurs, no blend modes, no backdrop filters: they cost phones a repaint per frame */
section{position:relative;overflow:hidden;contain:strict;height:100vh;height:100dvh;scroll-snap-align:start;scroll-snap-stop:always;display:grid;grid-template-columns:minmax(0,1fr);justify-items:center;align-items:var(--va);
  padding:calc(84px + env(safe-area-inset-top)) calc(44px + env(safe-area-inset-right)) calc(112px + env(safe-area-inset-bottom)) calc(44px + env(safe-area-inset-left));box-sizing:border-box;
  background:var(--a);--soft:color-mix(in srgb,var(--fg) 14%,transparent);--mid:color-mix(in srgb,var(--fg) 42%,transparent);--muted:color-mix(in srgb,var(--fg) 82%,transparent)}
section:not(.in),section:not(.in) *{animation-play-state:paused!important}
.decor{position:absolute;pointer-events:none;z-index:0}
.decor.tl,.decor.tr,.decor.bl,.decor.br{width:min(104vmin,760px);height:min(104vmin,760px)}
.tl{left:0;top:0;translate:-40% -40%}.tr{right:0;top:0;translate:40% -40%}.bl{left:0;bottom:0;translate:-40% 40%}.br{right:0;bottom:0;translate:40% 40%}
.decor.top,.decor.bottom{left:0;width:100%;height:min(26vmin,190px)}.decor.top{top:0}.decor.bottom{bottom:0}
.fall{position:absolute;left:0;right:0;top:-320px;bottom:0;z-index:0;pointer-events:none;background-size:320px 320px;animation:fall 20s linear infinite;will-change:transform}
@keyframes fall{to{transform:translateY(320px)}}
section>div{position:relative;z-index:1;max-width:560px;width:100%;text-align:var(--al)}
.a{opacity:0}.in .a{animation:var(--m) var(--d) var(--e) var(--t) both}
h1,.big{font-size:max(30px,calc(clamp(40px,min(17.5vw,10svh),120px) * var(--hk,1)));margin:.1em 0 .2em;transform-origin:var(--al) 50%;font-variant-numeric:tabular-nums;text-wrap:balance}h1:has(.mark){line-height:1.2!important}.fit *{animation:none!important}
.lbl{display:inline-flex;align-items:center;gap:6px;margin-bottom:.5em;color:var(--p);font-size:14px!important;line-height:1.2;letter-spacing:.04em!important;font-weight:700!important;font-variant-numeric:tabular-nums}
.ln{display:inline-block;width:1.8em;height:3px;background:currentColor}
.sub{color:var(--muted);font-size:15.5px;line-height:1.42}em{color:var(--muted);font-style:normal;margin-left:.45em;font-size:.88em;font-weight:400}p{margin:.42em 0;text-wrap:pretty}
/* cover art, cut to this design's outline */
.pic{width:min(46vw,210px,25svh);aspect-ratio:1;margin:0 0 .4em;display:inline-block;clip-path:var(--frame);background:var(--b)}
.pic img{display:block;width:100%;height:100%;object-fit:cover}
/* number variants */
.odo{display:inline-block;height:1em;line-height:1;overflow:hidden;vertical-align:top;-webkit-text-stroke:0;color:var(--fg)}
.odo>span{display:block;transform:translateY(calc(var(--d) * -1em))}
.in .odo>span{animation:odo calc(var(--d) * .12s + .8s) var(--e) calc(var(--t) + var(--i) * 90ms) both}@keyframes odo{from{transform:translateY(0)}}
.ringwrap{position:relative;width:min(76vw,330px,40svh);aspect-ratio:1;display:inline-grid;place-items:center;margin:.2em 0}
.ring{position:absolute;inset:0;transform:rotate(-90deg)}.ring circle{fill:var(--b);stroke-width:9}
.ring .track{stroke:var(--soft)}.ring .arc{fill:none;stroke:var(--p)}
.in .ring .arc{animation:ring 1.8s var(--e) var(--t) both}@keyframes ring{from{stroke-dasharray:0 100}}
.ringwrap h1{font-size:clamp(34px,13vw,72px);position:relative;margin:0}
.echowrap{position:relative;display:inline-block}.echo{position:absolute;left:0;top:0;margin:.1em 0 .2em;color:transparent;
  -webkit-text-stroke:1.5px var(--p);text-shadow:none;translate:calc(var(--k) * var(--ex)) calc(var(--k) * var(--ey))}
.echowrap h1{position:relative}
.tk.disp{color:var(--b);-webkit-text-stroke:0;text-shadow:none}.echo.disp{color:transparent;-webkit-text-stroke:1.5px var(--p);text-shadow:none}
.tkwrap{position:relative}.tk{position:absolute;left:-40vw;right:-40vw;top:50%;translate:0 -50%;rotate:var(--tr);white-space:nowrap;overflow:hidden;
  color:var(--b);font-size:clamp(64px,20vw,150px);pointer-events:none;text-shadow:none;-webkit-text-stroke:0}
.tk>span{display:inline-block;animation:tick var(--tks) linear infinite var(--tkd)}@keyframes tick{to{transform:translateX(-100%)}}
.tkwrap h1{position:relative}
/* headline variants */
.w{display:inline-block;white-space:nowrap}.l{display:inline-block}
.in .l{animation:var(--lm) var(--d) var(--e) calc(var(--t) + var(--o) * var(--lstg)) both}
.mark{background:linear-gradient(var(--p),var(--p)) no-repeat;background-size:100% 100%;color:var(--a);-webkit-text-stroke:0;text-shadow:none;
  padding:0 .16em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.in .mark{animation:mark .9s var(--e) calc(var(--t) + .25s) both}@keyframes mark{from{background-size:0% 100%;color:var(--fg)}}
/* list variants */
.rl{padding:0;list-style:none;counter-reset:n;text-align:left;margin:1em 0}
.rl li{position:relative;counter-increment:n;display:flex;align-items:center;gap:.6em;padding:.5em .7em;margin-bottom:4px;overflow:hidden;isolation:isolate;font-size:16px;background:var(--a);border-radius:var(--row)}
.rl li>i.barfill{position:absolute;z-index:-1;inset:0 auto 0 0;width:max(var(--p2,0%),2.4em);background:var(--b);transform-origin:left}
.in .rl li>i.barfill{animation:barin .9s var(--e) calc(var(--t) + .12s) both}@keyframes barin{from{transform:scaleX(0)}}
.rl li::before{position:relative;content:counter(n);color:var(--p);width:1.4em;flex:none;font-weight:800;font-variant-numeric:tabular-nums}
.rl li>span{position:relative;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}
.rl li>b{position:relative;font-size:14px;font-weight:700;font-variant-numeric:tabular-nums}
.podium{display:flex;align-items:flex-end;gap:6px;height:min(230px,28svh);margin:1em 0 .8em}
.pod{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;text-align:center}
.pod>span{font-weight:700;font-size:14px;line-height:1.2;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;padding:0 2px;margin-bottom:8px;flex:none}.pod>span em{display:none}
.pod i{min-height:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;background:var(--b);border-radius:var(--rad) var(--rad) 0 0;font:normal 800 38px/1 var(--small)}
.pod i.lead{background:var(--p);color:var(--a)}.pod i small{font:700 13px/1.2 var(--body);font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(var(--cols),minmax(0,1fr));gap:6px;margin:1em 0;text-align:left}
.tile{overflow:hidden;background:var(--b);border-radius:var(--rad);padding:11px 13px 12px;min-width:0}.tile:first-child{background:var(--p);color:var(--a)}.tile:first-child :is(em,small,b){color:var(--a)}
.tile b{display:block;font:800 25px/1.1 var(--small);color:var(--p);font-variant-numeric:tabular-nums}
.tile span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:700;font-size:15.5px}.tile em{display:none}
.tile small{font-size:13px;font-variant-numeric:tabular-nums}
.spines{display:grid;gap:5px;margin:1em 0;justify-items:var(--al);text-align:left}
.spine{display:flex;align-items:center;gap:10px;box-sizing:border-box;width:var(--w);padding:.55em .8em;background:var(--b);font-weight:700;font-size:16px;border-radius:var(--row)}
.spine:nth-child(3n+1){background:var(--p);color:var(--a)}.spine:nth-child(3n+1) em{color:var(--a)}.spine:nth-child(3n){background:var(--fg);color:var(--inv)}.spine:nth-child(3n) em{color:var(--inv)}
.spine span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.spine small{font-variant-numeric:tabular-nums;font-size:13.5px}
/* chart variants */
.chart{touch-action:pan-y;cursor:crosshair;margin:1em 0 .6em}.read{display:block;min-height:1.4em;margin-top:.35em;font-size:14.5px;font-weight:600;color:var(--p);font-variant-numeric:tabular-nums}
.bars,.dots{display:flex;gap:clamp(2px,.9vw,8px);height:min(150px,18svh);align-items:flex-end}
.bar{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center}
.bar .trk{width:100%;flex:1;min-height:0;display:flex;align-items:flex-end}
.bar i{display:block;width:100%;background:var(--mid);border-radius:min(var(--rad),6px) min(var(--rad),6px) 0 0}
.pk i,.sel i{background:var(--p)!important;opacity:1!important}
.bar span,.dcol span,.heat span,.labels span{font-size:12px;line-height:1.2;height:1.3em;margin-top:6px;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}.pk span{color:var(--fg);font-weight:700}
.in .bars,.in .dots,.in .heat{animation:wipe 1.1s var(--e) var(--t) both}@keyframes wipe{from{clip-path:var(--wipe)}to{clip-path:inset(-9% -1% -9% -1%)}}
.dcol{flex:1;min-width:0;display:flex;flex-direction:column-reverse;align-items:center;gap:3px}
.dcol i{height:calc(min(150px,18svh) / 8 - 6px);max-width:86%;aspect-ratio:1;border-radius:var(--dotr);background:var(--mid)}
.heat{display:flex;gap:2px}.heat>div{flex:1;min-width:0;text-align:center}.heat span{display:inline-block}
.heat i{display:block;height:min(72px,9svh);background:var(--fg);border-radius:min(var(--rad),8px)}
.lc{display:block;width:100%;height:min(150px,18svh);overflow:visible}.lc .gridline{stroke:var(--soft);vector-effect:non-scaling-stroke}
.lc .area{fill:var(--b)}.lc .draw{fill:none;stroke:var(--p);stroke-width:4;vector-effect:non-scaling-stroke;stroke-linecap:round;stroke-dasharray:none}.lc .pkdot{display:none}
.in .lc{animation:wipe 1.3s var(--e) var(--t) both;--wipe:inset(-9% 100% -9% 0)}.in .lc .draw{animation:none}
.labels{display:flex;justify-content:space-between}
.radial{width:min(100%,320px,31svh);display:block;margin:0 auto;overflow:visible}
.radial line{stroke:var(--mid);stroke-linecap:var(--cap)}.radial line.pk,.radial line.sel{stroke:var(--p)}
.radial .rbase{fill:var(--b)}.radial .rguide{fill:none;stroke:var(--soft)}.radial .pkdot{fill:var(--p)}
.radial text{fill:var(--muted);font-size:12px;font-weight:600;text-anchor:middle;dominant-baseline:middle}.radial text.pk{fill:var(--fg);font-weight:800}
.draw{stroke-dasharray:100;stroke-dashoffset:0}.in .draw{animation:draw 1.4s var(--e) calc(var(--t) + var(--o,0) * 40ms) both}@keyframes draw{from{stroke-dashoffset:100}}
/* world map */
.map{margin:0 -20px;overflow:hidden}.map svg{display:block;width:100%;aspect-ratio:97/60}.map g{transition:transform .9s cubic-bezier(.3,.7,.2,1);transform-origin:0 0}
.land{fill:var(--soft)}.ct{fill:color-mix(in srgb,var(--p) var(--k),var(--b))}
.world.zoom .ct{opacity:.35}.world .ct.sel{fill:var(--p);opacity:1}.map svg{cursor:pointer}
.cts{display:flex;flex-wrap:wrap;gap:6px;margin-top:.5em;justify-content:var(--al)}
.cts button{padding:.5em .85em;min-height:40px;font-size:14px;background:var(--b);color:var(--fg);border-radius:var(--row)}.cts button b{color:var(--p);margin-left:.3em}.cts .sel{background:var(--p);color:var(--a)}.cts .sel b{color:var(--a)}
/* badges */
.emb{display:inline-flex;align-items:center;gap:14px;margin-top:.7em;text-align:left}
.emb svg{width:min(118px,15svh);flex:none;overflow:visible}.emb small{font-size:14.5px;line-height:1.4;max-width:14em;color:var(--fg);padding:9px 12px;background:var(--b);border-radius:var(--rad)}
.achs{display:grid;grid-template-columns:repeat(auto-fit,minmax(92px,1fr));gap:14px 6px;margin:1em 0;text-align:center}
.ach>span{position:relative;display:block;width:64px;margin:0 auto}.ach svg{display:block;width:64px;height:64px}
.ach i{position:absolute;right:-10px;bottom:-2px;padding:1px 6px;border-radius:99px;font:800 10px/1.5 var(--body);color:#1d1d22}
.ach.holo>span::after{content:"";position:absolute;inset:0;border-radius:50%;pointer-events:none;background:linear-gradient(120deg,transparent 30%,#fff9 50%,transparent 70%) -150% 0/250% 100% no-repeat;animation:holo 3.8s ease-in-out infinite}@keyframes holo{to{background-position:150% 0}}
.ach b{display:block;margin-top:7px;font-size:13.5px;line-height:1.2}.ach small{display:block;margin-top:2px;font-size:12px;line-height:1.3;color:var(--muted)}
/* games */
button{font:inherit;color:var(--a);background:var(--fg);border:0;border-radius:99px;padding:.72em 1.5em;font-weight:700;cursor:pointer;touch-action:manipulation;transition:transform .15s,background-color .2s,opacity .2s}
button:active{transform:scale(.96)}button:focus-visible,.ix:focus-visible,input:focus-visible{outline:3px solid var(--p);outline-offset:3px}
div.guess{display:grid;gap:7px;margin:1em 0 .6em;text-align:left}
.guess button{display:flex;align-items:center;gap:12px;color:var(--fg);background:var(--b);border-radius:max(6px,var(--rad));padding:.85em 1em;text-align:inherit;font-size:18px}
.guess kbd{font:800 20px/1 var(--small);color:var(--p);width:1em;flex:none}.done button{pointer-events:none}
.guess.done [data-ok],.vs.done .top{background:var(--p);color:var(--a)}.guess.done [data-ok]>kbd{color:var(--a)}
.guess.done button:not([data-ok]){opacity:.45}.done .picked:not([data-ok],.top){text-decoration:line-through}
.gres{min-height:1.42em;font-weight:600}.guess+.gres{opacity:0;transition:opacity .4s .2s}.guess.done+.gres{opacity:1}
div.dial{margin:.8em 0}.dial output{display:block;font:var(--hw) clamp(52px,16vw,104px)/1.05 var(--small);color:var(--p);font-variant-numeric:tabular-nums}
.dial input{-webkit-appearance:none;appearance:none;width:100%;height:48px;margin:.5em 0 .9em;background:none;cursor:grab;touch-action:pan-y}
.dial input::-webkit-slider-runnable-track{height:14px;border-radius:9px;background:var(--b)}.dial input::-moz-range-track{height:14px;border-radius:9px;background:var(--b)}
.dial input::-webkit-slider-thumb{-webkit-appearance:none;width:40px;height:40px;margin-top:-13px;border-radius:50%;background:var(--p);border:0}.dial input::-moz-range-thumb{width:40px;height:40px;border-radius:50%;background:var(--p);border:0}
.dial.done :is(input,button){opacity:.45;pointer-events:none}
div.versus{display:grid;gap:12px;margin:1em 0 .5em}.vs{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px}.vs>i{font-style:normal;font-weight:700;font-size:14px}
.vs button{background:var(--b);color:var(--fg);border-radius:max(6px,var(--rad));min-width:0;height:72px;padding:6px 10px;line-height:1.2;font-size:15px}
.vs span{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}.vs b{display:none;font-size:14px}.vs.done b{display:block}
.scratch{position:relative}.scratch canvas{position:absolute;inset:-6px -10px;width:calc(100% + 20px);height:calc(100% + 12px);touch-action:none;cursor:grab;transition:opacity .5s;border-radius:var(--rad)}
.scratch.done canvas{opacity:0;pointer-events:none}.skip{margin-top:12px;padding:.5em 1em;font-size:14px;background:var(--b);color:var(--fg)}
.hid .np,.hid .after{visibility:hidden}
.rec{width:min(64vw,270px,34svh);aspect-ratio:1;border-radius:50%;display:inline-grid;place-items:center;margin:.3em 0;touch-action:none;cursor:grab;
  background:conic-gradient(from 20deg,#fff0,#fff3 6%,#fff0 13% 50%,#fff3 56%,#fff0 63%),repeating-radial-gradient(circle,#0f0f12 0 2px,#24242a 3px 5px)}
.rec img{width:38%;aspect-ratio:1;border-radius:50%;pointer-events:none}
.bit{position:absolute;z-index:3;width:12px;height:12px;pointer-events:none}
/* signature badge */
.sig{width:min(82vw,380px,44svh);margin:.2em auto;perspective:900px;touch-action:pan-y;cursor:grab;user-select:none;-webkit-user-select:none;border-radius:50%}
.coin{display:grid;transform-style:preserve-3d;transform:rotateY(var(--ry,0deg))}
.coin svg{display:block;width:100%;overflow:visible}.coin>div{grid-area:1/1;-webkit-backface-visibility:hidden;backface-visibility:hidden}.coin .back{transform:rotateY(180deg)}
.in .coin{animation:coin 1.8s cubic-bezier(.15,.75,.25,1) .2s backwards}@keyframes coin{from{transform:rotateY(-900deg) scale(.4)}}
.card .stamp{transform-box:fill-box;transform-origin:center}.in .card .stamp{animation:stamp .55s cubic-bezier(.3,1.6,.5,1) 1s both}
@keyframes stamp{from{transform:scale(2.8) rotate(-25deg);opacity:0}60%{opacity:1}}
/* chrome */
.np{position:absolute;z-index:2;left:50%;bottom:calc(26px + env(safe-area-inset-bottom));translate:-50% 0;margin:0;box-sizing:border-box;
  display:flex;gap:10px;align-items:center;max-width:min(400px,calc(100% - 40px));width:max-content;padding:6px 16px 6px 6px;border-radius:99px;background:var(--fg);color:var(--a);font-size:14px;line-height:1.25;opacity:0;transition:opacity .5s .5s}
.in .np{opacity:1}.np img{width:42px;height:42px;flex:none;border-radius:var(--np-r);animation:var(--np-anim) 8s linear infinite paused}
.np figcaption{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:700}.np em{margin-left:0;font-size:12.5px;color:inherit}
.eq{display:flex;align-items:flex-end;gap:2px;height:14px;flex:none}.eq i{width:3px;height:14px;background:currentColor;transform:scaleY(.3);transform-origin:bottom}
.playing .eq i{animation:eqb .85s ease-in-out infinite alternate}.playing .eq i:nth-child(2){animation-delay:-.3s}.playing .eq i:nth-child(3){animation-delay:-.6s}
@keyframes eqb{to{transform:scaleY(1)}}
.playing .np img{animation-play-state:running}@keyframes spin{to{transform:rotate(1turn)}}
@keyframes bob{25%{transform:translateY(-4px) rotate(-4deg)}75%{transform:translateY(2px) rotate(4deg)}}
#mute,#home{position:fixed;top:calc(24px + env(safe-area-inset-top));z-index:9;width:44px;height:44px;box-sizing:border-box;padding:0;display:grid;place-items:center;border-radius:99px;color:var(--inv);background:var(--fg)}
#mute{right:calc(14px + env(safe-area-inset-right))}#home{left:calc(14px + env(safe-area-inset-left))}
#mute .on{display:none}#mute.unmuted .on{display:block}#mute.unmuted .off{display:none}#home:focus-visible{outline:3px solid var(--fg);outline-offset:3px}
#dots{position:fixed;z-index:9;top:calc(10px + env(safe-area-inset-top));left:calc(14px + env(safe-area-inset-left));right:calc(14px + env(safe-area-inset-right));display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:3px;max-width:760px;margin:auto}
#dots i{height:4px;background:color-mix(in srgb,var(--fg) 34%,transparent)}#dots i.on,#dots i.past{background:var(--fg)}
@media (max-width:640px){section{padding-left:calc(24px + env(safe-area-inset-left));padding-right:calc(24px + env(safe-area-inset-right))}}
@media (max-height:700px){h1,.big{font-size:max(28px,calc(min(15vw,7.6svh) * var(--hk,1)))}.guess button{padding:.6em .9em;font-size:16px}.cts button{padding:.35em .7em}.map svg{aspect-ratio:97/50}.bars,.dots,.lc{height:15svh}.radial{width:25svh}.pic{width:18svh}.tile:nth-child(n+5),.spine:nth-child(n+5),.rl li:nth-child(n+5),.cts button:nth-child(n+5){display:none}.sig{width:38svh}.rec{width:25svh}.podium{height:24svh}}
@media (max-height:480px){section{padding-top:calc(30px + env(safe-area-inset-top));padding-bottom:calc(24px + env(safe-area-inset-bottom))}.np{display:none}
  section>div{columns:2;column-gap:32px;max-width:780px}section>div>*{break-inside:avoid}.card{width:auto;max-width:230px}.map{margin:0}.pic{width:30svh}.sig,.rec{width:min(62svh,300px)}}
/* summary card (SVG) */
.summary:not([data-audio]){padding-bottom:calc(30px + env(safe-area-inset-bottom))}
.card{width:min(400px,100%);margin:auto}.card svg{display:block;width:100%;height:auto}.card>svg{box-shadow:0 18px 40px #0005}
.card .patmove,.card .sticker,.card .vinyl,.card .cart{transform-box:fill-box;transform-origin:center}
.playing .card .vinyl{animation:spin 9s linear infinite}
.save{display:flex;justify-content:center;gap:10px;margin-top:16px}
.own{text-align:center;margin:8px 0 0;font-size:14px}.own a{color:inherit;text-underline-offset:4px}.own b{color:var(--p)}
#seed{position:fixed;right:calc(14px + env(safe-area-inset-right));bottom:calc(5px + env(safe-area-inset-bottom));z-index:9;font-size:10.5px;opacity:.6;font-variant-numeric:tabular-nums;user-select:all}
/* loading screen: a record in its sleeve, dressed for the season */
html.loading{overflow:hidden}
#load{position:fixed;inset:0;z-index:20;display:grid;place-content:center;justify-items:center;gap:20px;padding:28px;text-align:center;cursor:pointer;overflow:hidden;background:var(--a);color:var(--fg);transition:opacity .5s,visibility .5s}
#load.done{opacity:0;visibility:hidden}#load>:not(.fall,.decor){position:relative;z-index:1}
.disc{width:min(68vw,300px);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;animation:spin 2.4s linear infinite;
  background:radial-gradient(circle,var(--a) 0 2.4%,var(--p) 2.7% 33%,#0000 33.4%),conic-gradient(from 20deg,#fff0,#fff3 6%,#fff0 13% 50%,#fff3 56%,#fff0 63%),repeating-radial-gradient(circle,#0f0f12 0 2px,#24242a 3px 5px)}
.disc b{font:var(--hw) clamp(18px,6vw,28px)/1 var(--small);translate:0 -.9em;color:var(--a)}.disc b.mo{font-size:16px;max-width:30%;line-height:1.05;translate:0 -1.15em}
#load.ready .disc{animation-duration:1.6s}#load p{margin:0;font-weight:700;font-size:18px}#load small{font-size:14px}
.prog{width:min(56vw,220px);height:6px;background:var(--b)}.prog i{display:block;height:100%;background:var(--p);transform:scaleX(0);transform-origin:left;transition:transform .4s}
#start{visibility:hidden}#load.ready #start{visibility:visible}#load.ready .prog{display:none}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}.a{opacity:1}html{scroll-behavior:auto}}
"""

JS = """
const secs=[...document.querySelectorAll('section')],dots=document.getElementById('dots'),mute=document.getElementById('mute');
secs.forEach(()=>dots.append(document.createElement('i')));
const players={};let sound=false,cur=null;
function fade(a,to){const from=a.volume,t0=performance.now();cancelAnimationFrame(a._f);
  (function f(t){const k=Math.max(0,Math.min(1,(t-t0)/700));a.volume=from+(to-from)*k;if(k<1)a._f=requestAnimationFrame(f);else if(!to)a.pause()})(t0)}
// one looping player per song, made when its slide is next up, not all at load: a phone on mobile data fetches only what gets heard.
// Parked at 35% once its length is known, usually past the intro.
function player(src){
  if(!players[src]){const a=players[src]=Object.assign(new Audio(),{loop:true,volume:0,preload:'auto'});
    a._ready=new Promise(r=>{a.addEventListener('loadedmetadata',()=>{a.currentTime=a.duration*.35;r()},{once:true});
      a.addEventListener('error',r,{once:true})});a.src=src}
  return players[src]}
const warm=sec=>sec&&sec.dataset.audio&&player(sec.dataset.audio);
function play(sec){
  const src=sec&&sec.dataset.audio,next=src&&player(src);
  // fade out every other player, not just the last one: fast scrolling could leave a half-faded song running
  Object.values(players).forEach(a=>{if(a!==next||!sound)a.paused?cancelAnimationFrame(a._f):fade(a,0)});
  if(next&&sound){next.play().catch(()=>{});fade(next,1)}
  cur=next||null;secs.forEach(s=>s.classList.toggle('playing',sound&&s===sec&&!!next));
  // lock screen / headphone controls show the slide's song
  if(next&&'mediaSession'in navigator){const d=sec.dataset;navigator.mediaSession.metadata=new MediaMetadata({title:d.title,artist:d.artist,
    album:document.title,artwork:d.cover?[{src:new URL(d.cover,location).href}]:[]});navigator.mediaSession.playbackState=sound?'playing':'paused'}
}
if('mediaSession'in navigator)[['play',()=>setSound(true)],['pause',()=>setSound(false)],['nexttrack',()=>go(1)],['previoustrack',()=>go(-1)]]
  .forEach(([k,f])=>{try{navigator.mediaSession.setActionHandler(k,f)}catch{}});
// keep the screen on while the soundtrack plays (the lock is dropped by the browser when the tab hides)
let lock=null;async function wake(){try{lock=sound&&!document.hidden?await navigator.wakeLock?.request('screen'):(lock?.release(),null)}catch{}}
const theme=document.querySelector('meta[name=theme-color]');
const nf=new Intl.NumberFormat('en-US');  // toLocaleString() would build a new formatter every frame
function count(h){const n=+h.dataset.n,t0=performance.now();
  if(matchMedia('(prefers-reduced-motion:reduce)').matches)return;
  (function f(t){const k=Math.min(1,(t-t0)/1400),s=nf.format(Math.round(n*(1-Math.pow(1-k,4))));
    if(h.textContent!==s)h.textContent=s;if(k<1)requestAnimationFrame(f)})(t0)}
let active=null,settled=false,st;  // settled turns true when the loading screen is dismissed
// a slide animates in only once scrolling has stopped, so the swipe itself never competes with text animation
function enter(sec){if(sec.classList.contains('in'))return;sec.classList.add('in');
  const idx=secs.indexOf(sec);[...dots.children].forEach((d,i)=>d.className=i===idx?'on':i<idx?'past':'');
  theme.content=sec.style.getPropertyValue('--a');  // browser bar matches the slide
  sec.querySelectorAll('[data-n]').forEach(count);play(sec);warm(secs[idx+1])}
const settle=()=>{clearTimeout(st);settled=true;active&&enter(active)};
addEventListener('scrollend',settle);  // the timeout covers browsers without scrollend
addEventListener('scroll',()=>{settled=false;clearTimeout(st);st=setTimeout(settle,'onscrollend'in window?800:150)},{passive:true});
const io=new IntersectionObserver(es=>es.forEach(en=>{
  if(!en.isIntersecting)return en.target.classList.remove('in');
  active=en.target;if(settled)enter(active);
}),{threshold:.55});
secs.forEach(s=>io.observe(s));
// ---- things to play with (.ix). Pointer events throughout, so a finger, a pen and a mouse all work; everything also has a button or a key
const still=matchMedia('(prefers-reduced-motion:reduce)').matches,$=(q,f)=>document.querySelectorAll(q).forEach(f),say=(el,t)=>{const r=el.closest('.a').querySelector('.gres');r.textContent=t};
// a handful of confetti from el, on the compositor
function burst(el,n=26){if(still)return;const s=el.closest('section'),b=el.getBoundingClientRect(),o=s.getBoundingClientRect();
  for(let i=0;i<n;i++){const d=document.createElement('i'),an=Math.random()*6.283,v=90+Math.random()*190;d.className='bit';
    d.style.cssText=`left:${b.left-o.left+b.width/2}px;top:${b.top-o.top+b.height/2}px;background:var(--${['p','fg','b'][i%3]});border-radius:${i%2?'50%':'0'}`;s.append(d);
    d.animate([{transform:'none',opacity:1},{transform:`translate(${Math.cos(an)*v}px,${Math.sin(an)*v+120}px) rotate(${an*300}deg)`,opacity:0}],{duration:900+Math.random()*700,easing:'cubic-bezier(.1,.7,.4,1)'}).onfinish=()=>d.remove()}}
// move on by itself, unless they already did: a tap during the reveal plus this would skip the next slide
const onward=(el,ms)=>{const sec=el.closest('section');setTimeout(()=>{if(tgt==null&&active===sec)go(1)},ms)};
$('.guess button',b=>b.onclick=()=>{const g=b.parentNode;if(g.classList.contains('done'))return;
  b.classList.add('picked');g.classList.add('done');g.nextElementSibling.firstChild.textContent=b.dataset.ok?'Nailed it: ':'Nope. It was ';if(b.dataset.ok)burst(b);onward(b,1800)});
$('div.dial',d=>{const i=d.querySelector('input'),o=d.querySelector('output'),n=+d.dataset.goal;i.oninput=()=>o.textContent=nf.format(i.value);
  d.querySelector('button').onclick=()=>{const off=Math.abs(i.value-n)/n;d.classList.add('done');o.textContent=nf.format(n);
    say(d,off<.05?'Dead on. Were you counting?':off<.2?'Close! You know yourself.':+i.value<n?`You guessed ${nf.format(i.value)}. It was a lot more.`:`You guessed ${nf.format(i.value)}. Bit optimistic.`);if(off<.2)burst(o)}});
$('div.versus',v=>{const rows=[...v.children];let ok=0,n=0;rows.forEach(r=>{const bs=[...r.querySelectorAll('button')],top=bs[0].dataset.c-bs[1].dataset.c>0?bs[0]:bs[1];
  bs.forEach(b=>b.onclick=()=>{r.classList.add('done');b.classList.add('picked');top.classList.add('top');n++;if(b===top)ok++,burst(b,12);
    say(v,n<rows.length?`${ok} of ${n} so far`:ok===n?'Perfect score. You really were there.':`${ok} of ${n}. ${ok?'Not bad.':'Who was holding your phone?'}`)})})});
// charts: slide a finger or the mouse across to read any value
$('.chart',c=>{const l=JSON.parse(c.dataset.l),out=c.querySelector('output'),rad=c.querySelector('.radial'),items=[...c.querySelectorAll('.bar,.dcol,.heat>div,.radial line')];
  const at=ev=>{const b=(rad||c.querySelector('[role=img]')).getBoundingClientRect(),x=ev.clientX-b.left,y=ev.clientY-b.top;
    const i=rad?Math.round(((Math.atan2(y-b.height/2,x-b.width/2)/6.2832+1.25)%1)*l.length)%l.length:Math.max(0,Math.min(l.length-1,Math.floor(x/b.width*l.length)));
    out.textContent=l[i];items.forEach((e,j)=>e.classList.toggle('sel',i===j))};c.onpointermove=at;c.onpointerdown=at});
// map: tap a country (or near it) or its button to fly there, again to fly back
$('.world',w=>{const tips=JSON.parse(w.dataset.tips),svg=w.querySelector('svg'),g=svg.querySelector('g'),out=w.querySelector('output');let sel=null;
  const pick=c=>{sel=c===sel?null:c;w.classList.toggle('zoom',!!sel);w.querySelectorAll('[data-c]').forEach(e=>e.classList.toggle('sel',e.dataset.c===sel));
    out.textContent=sel?tips[sel]:'Tap a country';if(!sel)return g.style.transform='';
    const b=w.querySelector(`path[data-c=${sel}]`).getBBox(),v=svg.viewBox.baseVal,k=Math.min(4,Math.max(1.4,30/Math.max(b.width,b.height,6)));
    g.style.transform=`translate(${v.x+v.width/2-(b.x+b.width/2)*k}px,${v.y+v.height/2-(b.y+b.height/2)*k}px) scale(${k})`};
  w.querySelectorAll('button').forEach(b=>b.onclick=()=>pick(b.dataset.c));
  svg.onclick=ev=>{let best=null,bd=40;w.querySelectorAll('.ct').forEach(p=>{const b=p.getBoundingClientRect(),dx=Math.max(b.left-ev.clientX,0,ev.clientX-b.right),dy=Math.max(b.top-ev.clientY,0,ev.clientY-b.bottom),d=Math.hypot(dx,dy)+Math.min(b.width,60)/9;
    if(d<bd)bd=d,best=p.dataset.c});best?pick(best):sel&&pick(sel)}});
// scratch-off panel over the answer; the song's name in the player stays hidden with it
$('.scratch',s=>{const sec=s.closest('section'),cv=document.createElement('canvas'),skip=Object.assign(document.createElement('button'),{className:'skip',textContent:'Just show me'});
  sec.classList.add('hid');s.append(cv);s.after(skip);let x,down=0,last,strokes=0;
  const paint=()=>{const c=getComputedStyle(sec),W=cv.width=cv.clientWidth*2,H=cv.height=cv.clientHeight*2;x=cv.getContext('2d',{willReadFrequently:true});x.fillStyle=c.getPropertyValue('--p');x.fillRect(0,0,W,H);
    x.strokeStyle=c.getPropertyValue('--a');x.globalAlpha=.16;x.lineWidth=10;for(let i=-H;i<W;i+=38){x.beginPath();x.moveTo(i,H);x.lineTo(i+H,0);x.stroke()}
    x.globalAlpha=1;x.fillStyle=c.getPropertyValue('--a');x.textAlign='center';x.textBaseline='middle';x.font=`800 ${Math.min(52,W/11)}px ${getComputedStyle(document.body).fontFamily}`;x.fillText('Scratch to reveal',W/2,H/2);
    x.globalCompositeOperation='destination-out';x.lineCap='round';x.lineWidth=Math.max(76,H/4)};
  const done=()=>{if(s.classList.contains('done'))return;s.classList.add('done');sec.classList.remove('hid');skip.remove();burst(s)};
  s._paint=()=>s.classList.contains('done')||paint();skip.onclick=done;
  const pos=ev=>{const b=cv.getBoundingClientRect();return[(ev.clientX-b.left)/b.width*cv.width,(ev.clientY-b.top)/b.height*cv.height]};
  cv.onpointerdown=ev=>{down=1;last=pos(ev);cv.setPointerCapture(ev.pointerId)};
  cv.onpointermove=ev=>{if(!down)return;const q=pos(ev);x.beginPath();x.moveTo(...last);x.lineTo(...q);x.stroke();last=q};
  cv.onpointerup=cv.onpointercancel=()=>{if(!down)return;down=0;const d=x.getImageData(0,0,cv.width,cv.height).data;let n=0,t=0;for(let i=3;i<d.length;i+=404)t++,d[i]<99&&n++;if(n/t>.42||++strokes>7)done()}});
// spin the record by hand: it scrubs the song, and counts the turns
const angle=(el,ev)=>{const b=el.getBoundingClientRect();return Math.atan2(ev.clientY-b.top-b.height/2,ev.clientX-b.left-b.width/2)};
$('.rec',el=>{const n=+el.dataset.goal;let a=0,p=null,turns=0;const idle='Give it a spin';say(el,idle);
  el.onpointerdown=ev=>{p=angle(el,ev);el.setPointerCapture(ev.pointerId)};el.onpointerup=el.onpointercancel=()=>p=null;
  el.onpointermove=ev=>{if(p==null)return;let d=angle(el,ev)-p;p+=d;d=Math.atan2(Math.sin(d),Math.cos(d));a+=d;el.style.transform=`rotate(${a}rad)`;
    if(cur&&sound&&cur.duration)cur.currentTime=Math.max(0,Math.min(cur.duration-1,cur.currentTime+d*.6));
    const t=Math.floor(Math.abs(a)/6.2832);if(t!==turns){turns=t;say(el,t<n?`${t} of ${n} turns`:t===n?`All ${n}. Now you know how it felt.`:`${t} turns. You can stop now.`);if(t===n)burst(el,40)}}});
// the coin: drag it round and let go, or tap to turn it over
$('.sig',el=>{const c=el.querySelector('.coin');let ry=0,v=0,p=null,moved=0,f;const set=()=>c.style.setProperty('--ry',ry+'deg');
  const glide=to=>{cancelAnimationFrame(f);if(still){ry=to;return set()}(function s(){ry+=(to-ry)*.12;set();Math.abs(to-ry)>.3?f=requestAnimationFrame(s):(ry=to,set())})()};
  el.onpointerdown=ev=>{cancelAnimationFrame(f);p=ev.clientX;moved=v=0;c.style.animation='none';el.setPointerCapture(ev.pointerId)};
  el.onpointermove=ev=>{if(p==null)return;v=ev.clientX-p;p=ev.clientX;moved+=Math.abs(v);ry+=v*.9;set()};
  el.onpointerup=()=>{if(p==null)return;p=null;glide(moved<6?Math.round(ry/180)*180+180:Math.round((ry+v*14)/180)*180)};el.onpointercancel=()=>{p=null;glide(Math.round(ry/180)*180)};
  el.onkeydown=ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();ev.stopPropagation();c.style.animation='none';glide(Math.round(ry/180)*180+180)}}});
function setSound(on){sound=on;mute.classList.toggle('unmuted',on);mute.setAttribute('aria-label',on?'Mute':'Unmute');play(active);wake()}
mute.onclick=()=>setSound(!sound);
// loading screen: everything a slide needs is ready before the first one shows, so nothing pops in or hitches mid-animation
const load=document.getElementById('load'),wait=ms=>new Promise(r=>setTimeout(r,ms));
document.documentElement.classList.add('loading');
{const jobs=[document.fonts.ready.then(fit),
    ...[...document.images].map(i=>i.decode().catch(()=>{})),  // decoded now, not on the frame the slide arrives
    ...secs.filter(s=>s.dataset.audio).slice(0,1).map(s=>player(s.dataset.audio)._ready)];  // the first song; the rest load a slide ahead
  let n=0;jobs.forEach(j=>Promise.resolve(j).finally(()=>load.querySelector('.prog i').style.transform=`scaleX(${++n/jobs.length})`));
  // at least long enough to see the record, never more than 8s even on a slow connection
  Promise.all([Promise.race([Promise.all(jobs),wait(8000)]),wait(1200)]).then(()=>{fitH();panels();load.classList.add('ready');
    load.querySelector('p').textContent='Ready when you are'})}
function begin(){if(!load.classList.contains('ready')||load.classList.contains('done'))return;
  load.classList.add('done');document.documentElement.classList.remove('loading');setSound(true);settle();
  // once faded out, take it out of rendering: hidden, its record still spun and cost a style update every frame on every slide
  setTimeout(()=>load.style.display='none',750)}
load.onclick=begin;
// Save image: the card is an SVG, so serialize it with the embedded fonts and rasterize it: exactly what's on screen.
document.getElementById('save').onclick=async ev=>{
  const btn=ev.currentTarget;btn.disabled=true;
  try{
    const svg=document.querySelector('.card svg'),vb=svg.viewBox.baseVal,W=1080,H=Math.round(W*vb.height/vb.width),clone=svg.cloneNode(true);
    clone.setAttribute('width',W);clone.setAttribute('height',H);
    clone.querySelectorAll('[data-n]').forEach(n=>n.textContent=nf.format(+n.dataset.n));
    const st=document.createElementNS('http://www.w3.org/2000/svg','style');st.textContent=document.getElementById('fonts').textContent;clone.prepend(st);
    const img=new Image();img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(clone));await img.decode();
    const cv=Object.assign(document.createElement('canvas'),{width:W,height:H});cv.getContext('2d').drawImage(img,0,0,W,H);
    const blob=await new Promise(r=>cv.toBlob(r,'image/png')),file=new File([blob],`wrapped-${btn.dataset.year}.png`,{type:'image/png'});
    if(navigator.canShare?.({files:[file]}))try{await navigator.share({files:[file]});return}catch(err){if(err.name==='AbortError')return}
    const a=Object.assign(document.createElement('a'),{href:URL.createObjectURL(blob),download:file.name});a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }finally{btn.disabled=false}
};
// Share the page link: share sheet where supported, otherwise copy it. Pointless on file://, so hidden there.
const share=document.getElementById('share');share.hidden=location.protocol==='file:';
share.onclick=async()=>{const url=location.href.split('#')[0];
  if(navigator.share)try{await navigator.share({title:document.title,url});return}catch(err){if(err.name==='AbortError')return}
  try{await navigator.clipboard.writeText(url);share.textContent='✓ Link copied'}catch{prompt('Copy this link',url)}
  setTimeout(()=>share.textContent='↗ Share',2000)};
// SVG text can't wrap or ellipsize: once fonts are in, shrink data-fs text to fit, then trim data-w text with an ellipsis.
// Each shrink runs in rounds: measure every item, then resize the ones still too big. Measuring right after a resize forces a
// synchronous layout of the whole page, so one item at a time cost a layout per step per item; a round costs one in total.
function rounds(items,big,step){while((items=items.filter(big)).length)items.forEach(step)}
function fit(){
  const tps=[...document.querySelectorAll('textPath[data-unit]')];tps.forEach(tp=>tp.textContent=tp.dataset.unit);
  tps.map(tp=>tp.parentNode.getComputedTextLength()).forEach((w,i)=>{if(w)tps[i].textContent=tps[i].dataset.unit.repeat(Math.max(1,Math.floor(804/w)))});
  // headlines: shrink until the longest word fits (wide fonts would otherwise overflow or split words)
  const hs=[...document.querySelectorAll('section h1')];hs.forEach(h=>h.classList.add('fit'));
  rounds(hs.map(h=>({h,f:parseFloat(getComputedStyle(h).fontSize),w:h.closest('section>div').clientWidth})),
    x=>x.f>20&&x.h.scrollWidth>x.w+1,x=>{x.f*=.93;x.h.style.fontSize=x.f.toFixed(1)+'px'});
  hs.forEach(h=>{h.classList.remove('fit');if(h.scrollWidth>h.clientWidth+8)h.style.overflowWrap='anywhere'});  // one endless word
  rounds([...document.querySelectorAll('text[data-fs]')].map(t=>({t,w:+t.dataset.fs,f:+t.getAttribute('font-size'),min:+t.dataset.min||14})),
    x=>x.f>x.min&&x.t.getComputedTextLength()>x.w,x=>{x.f*=.94;x.t.setAttribute('font-size',x.f.toFixed(1))});
  rounds([...document.querySelectorAll('text[data-w]')].map(t=>({t,w:+t.dataset.w,s:t.textContent})),
    x=>x.s&&x.t.getComputedTextLength()>x.w,x=>{x.s=x.s.slice(0,-1);x.t.textContent=x.s.trimEnd()+'…'});fitH()}
// a slide whose content is taller than the screen (long lists, big rings, the card on a short phone) is scaled down to fit it:
// slides are 100dvh (the screen as the URL bar slides in and out); fit to 100svh, the height with the bar showing. One round: reset, read every slide, then write.
function fitH(){const ds=secs.map(s=>s.querySelector(':scope>div'));ds.forEach(d=>d&&(d.style.zoom=d.style.width=''));
  const p=document.body.appendChild(document.createElement('i'));p.style.cssText='position:absolute;height:100svh';const vh=p.offsetHeight;p.remove();
  const room=s=>{const c=getComputedStyle(s);return vh-parseFloat(c.paddingTop)-parseFloat(c.paddingBottom)-4},set=(d,k)=>{d.style.zoom=k=Math.floor(k*1000)/1000;d.style.width=k*100+'%'};
  const ks=secs.map((s,i)=>ds[i]&&room(s)/ds[i].offsetHeight);
  ds.forEach((d,i)=>{if(ks[i]<1)set(d,ks[i])});
  // columns and zoomed text don't scale to the pixel, so look again and trim what still sticks out
  secs.map((s,i)=>ks[i]<1?ds[i].getBoundingClientRect().height/room(s):0).forEach((o,i)=>{if(o>1)set(ds[i],ks[i]/o*.99)})}  // narrower too: width-filling content (the card) would grow back
const panels=()=>$('.scratch',s=>s._paint());let fw=innerWidth;addEventListener('resize',()=>{if(innerWidth!==fw)fw=innerWidth,fitH(),panels()});  // rotation, not the URL bar sliding
let tgt=null;  // pending target while a smooth scroll runs, so quick taps queue up instead of being lost
function go(d){
  const i=tgt??secs.reduce((b,s,j)=>Math.abs(s.getBoundingClientRect().top)<Math.abs(secs[b].getBoundingClientRect().top)?j:b,0),t=secs[i+d];
  if(!t)return;tgt=i+d;t.scrollIntoView();clearTimeout(go.t);go.t=setTimeout(()=>tgt=null,900);return true}
document.addEventListener('keydown',ev=>{
  if(document.documentElement.classList.contains('loading')){if(['Enter',' '].includes(ev.key))begin(),ev.preventDefault();return}
  if(ev.target.closest('input')||ev.key===' '&&ev.target.closest('button,a'))return;
  if(['ArrowDown','PageDown',' '].includes(ev.key)&&go(1))ev.preventDefault();
  if(['ArrowUp','PageUp'].includes(ev.key)&&go(-1))ev.preventDefault()});
// tap/click to advance (left edge goes back), like stories; scrolling still works
document.addEventListener('click',ev=>{
  if(ev.target.closest('button,a,input,.ix,#load')||String(getSelection()).length)return;
  go(ev.clientX<innerWidth*.25?-1:1)});
// background tab or screen off: rAF fades stall, so pause hard and resume on return
document.addEventListener('visibilitychange',()=>{
  if(document.hidden)Object.values(players).forEach(a=>{cancelAnimationFrame(a._f);a.pause()});else play(active),wake()});
"""


# minutes it takes to do each thing once; the slide picks the ones that land on a readable count
THINGS = [(6, "soft-boiled eggs, back to back"), (3, "bags of microwave popcorn"), (20, "power naps"),
          (92, "laps of the Earth on the ISS"), (686, "Lord of the Rings marathons (extended, obviously)"),
          (960, "full runs of Wagner's Ring cycle"), (1320, "flights from London to Sydney"), (1460, "years of brushing your teeth, twice a day"),
          (44640, "months of doing nothing else"), (90, "football matches, no extra time"), (25, "pomodoros of not working"),
          (5.9, "Bohemian Rhapsodies"), (45, "loads of laundry, washed and spun"), (480, "full nights of sleep"),
          (194, "screenings of Titanic, iceberg included"), (121, "marathons at world-record pace"), (4.55, "performances of John Cage's 4′33″"),
          (1477, "days on Mars"), (140, "Eurostar rides from London to Paris"), (22, "sitcom episodes, no ads"), (4, "cups of tea, properly steeped"),
          (270, "Tour de France mountain stages"), (10, "pots of pasta, al dente"), (210, "Hamilton runs, intermission included"),
          (2.5, "average TikTok scroll sessions"), (60 * 24 * 7, "weeks with no weekend")]
# streak: the longest thing it beats
DAYS = [(7, "a week at summer camp"), (12, "the twelve days of Christmas"), (14, "a fortnight in Ibiza"), (40, "Lent"), (66, "the 66 days it takes to form a habit"),
        (80, "Phileas Fogg's trip around the world"), (100, "the first hundred days in office"), (183, "a tour on the ISS"), (365, "a full lap around the Sun")]


def hour_quip(h):
    return ("Prime time for vampires and night-shift DJs." if h < 5 else "Up with the birds, and louder than them." if h < 9
            else "Coffee in one hand, aux cord in the other." if h < 12 else "Lunch break, but make it a concert." if h < 14
            else "The afternoon slump never stood a chance." if h < 18 else "Dinner, served with a soundtrack." if h < 21
            else "Lights low, volume up.")


def mood(trend, unit, pace):
    """A cheeky line about plays vs the period before."""
    p = abs(round(trend * 100))
    was = f"{'You’re on pace to listen' if pace else 'You listened'} {p}% {'more' if trend >= 0 else 'less'} than last {unit}"
    if trend >= .5:
        return f"{was}. Your neighbours have noticed."
    if trend >= .1:
        return f"{was}. Headphones: thoroughly worn in."
    if trend > -.1:
        return f"{'You’re on pace to land' if pace else 'You landed'} within {p}% of last {unit}. Steady as a metronome."
    if trend > -.5:
        return f"{was}. Touching grass, are we?"
    return f"{was}. Did a podcast get to you?"


def smooth(pts, closed=False):
    """Catmull-Rom through pts as cubic Béziers: soft curves from a handful of points."""
    n = len(pts)
    P = (lambda i: pts[i % n]) if closed else (lambda i: pts[max(0, min(n - 1, i))])
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(n if closed else n - 1):
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = P(i - 1), P(i), P(i + 1), P(i + 2)
        d += f"C{x1 + (x2 - x0) / 6:.1f},{y1 + (y2 - y0) / 6:.1f} {x2 - (x3 - x1) / 6:.1f},{y2 - (y3 - y1) / 6:.1f} {x2:.1f},{y2:.1f}"
    return d + ("Z" if closed else "")


# (yearly threshold, title, unit): a rank for how much you listened and how far you roamed (year recaps only)
TIME_RANKS = [(0, "Casual Listener"), (5000, "Daily Commuter"), (15000, "Headphone Regular"), (30000, "Certified Audiophile"),
              (45000, "Human Jukebox"), (60000, "Walking Soundtrack"), (80000, "Volume Eleven"), (100000, "Never Takes Them Off")]
EXPLORE_RANKS = [(0, "Homebody"), (50, "Weekend Wanderer"), (150, "Crate Digger"), (300, "Backpacker"), (500, "Cartographer"),
                 (800, "Globetrotter"), (1100, "Deep Space Explorer"), (1500, "Interdimensional Traveller")]
# rank 1..8: bronze, silver, gold, platinum, sapphire, ruby, diamond, holographic (gradient stops, light to dark)
METALS = [["#f0b27a", "#b06a2c", "#7a4318"], ["#f4f6f8", "#b8c0c8", "#7d8791"], ["#ffe48a", "#e0a81e", "#9c6b00"],
          ["#ffffff", "#d7dde3", "#9aa6b2"], ["#d6e4ff", "#6f95ea", "#2f55b8"], ["#ffd3da", "#e55a72", "#a3203a"],
          ["#e9fdff", "#8fe3f2", "#3fa9c4"], ["#ffd1f0", "#c8b6ff", "#9ee7ff", "#b6ffcf", "#fff1a8"]]
# monthly achievement tiers: (name, ring gradient stops); the rank metals minus platinum
TIERS = [(n, METALS[i]) for n, i in (("Bronze", 0), ("Silver", 1), ("Gold", 2), ("Sapphire", 4), ("Ruby", 5), ("Diamond", 6), ("Holographic", 7))]


def medal(hue, ic, tier, gid):
    """An achievement: its icon on flat enamel, in a metal ring for the tier."""
    stops = TIERS[tier][1]
    grad = "".join(f'<stop offset="{j / (len(stops) - 1):.2f}" stop-color="{c}"/>' for j, c in enumerate(stops))
    return (f'<svg viewBox="0 0 64 64" aria-hidden=true><defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">{grad}</linearGradient></defs>'
            f'<circle cx="32" cy="32" r="30" fill="url(#{gid})"/><circle cx="32" cy="32" r="25" fill="{oklch(.36, .13, hue)}"/><path d="M32,7A25,25 0 0 1 32,57Z" fill="{oklch(.42, .14, hue)}"/>'
            f'{icon(ic, 18, 18, 28, "#fff", 2.2)}{sparkles(tier - 2, 32, 32, 28, stops[0], 3.4) if tier >= 3 else ""}</svg>')


def sparkles(n, cx, cy, r, color, size=3.2, start=-60):
    """Decal: n four-point sparkles spread along an arc of radius r around (cx, cy), for the top tiers and ranks."""
    out = ""
    for k in range(n):
        a = math.radians(start + k * 34)
        x, y, z = cx + r * math.cos(a), cy + r * math.sin(a), size * (1 - .12 * (k % 2))
        out += (f'<path d="M{x:.1f},{y - z:.1f}Q{x:.1f},{y:.1f} {x + z:.1f},{y:.1f}Q{x:.1f},{y:.1f} {x:.1f},{y + z:.1f}'
                f'Q{x:.1f},{y:.1f} {x - z:.1f},{y:.1f}Q{x:.1f},{y:.1f} {x:.1f},{y - z:.1f}Z" fill="{color}"/>')
    return out
# 24-unit line icons, drawn in currentColor
ICONS = {
    "headphones": '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3" y="14" width="4.5" height="7" rx="1.8"/><rect x="16.5" y="14" width="4.5" height="7" rx="1.8"/>',
    "compass": '<circle cx="12" cy="12" r="9.5"/><path d="M15.5 8.5l-2 5-5 2 2-5z" fill="currentColor"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
    "repeat": '<path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/>',
    "spiral": '<path d="M12 12a1.5 1.5 0 1 1 1.5 1.5A3 3 0 1 1 16.5 10.5 4.5 4.5 0 1 1 12 6a6 6 0 1 1-6 6 7.5 7.5 0 0 1 7.5-7.5"/>',
    "flame": '<path d="M12 2.5c1 3.5 5.5 5.5 5.5 11a5.5 5.5 0 0 1-11 0c0-3 1.8-4.5 2.2-7 1 1.8 2 2.8 3.3 3.2-.4-2.6-.8-4.8 0-7.2z"/>',
    "hourglass": '<path d="M6 2.5h12M6 21.5h12M7.5 2.5v3.5L12 12l-4.5 6v3.5M16.5 2.5v3.5L12 12l4.5 6v3.5"/>',
    "wave": '<path d="M3 12h1.5M7 8.5v7M11 4.5v15M15 7v10M19 10v4M21.5 12H21"/>',
    "heart": '<path d="M12 20.5s-8-5.2-8-10.8a4.4 4.4 0 0 1 8-2.6 4.4 4.4 0 0 1 8 2.6c0 5.6-8 10.8-8 10.8z"/>',
    "users": '<circle cx="8.5" cy="8" r="3.5"/><circle cx="16.5" cy="9.5" r="3"/><path d="M2.5 20.5a6 6 0 0 1 12 0M13.5 15.2a5 5 0 0 1 8 4.3"/>',
    "palette": '<path d="M12 2.5a9.5 9.5 0 0 0 0 19c1.4 0 2-1 1.4-2.2-.7-1.4.2-2.8 1.7-2.8h2.4a4 4 0 0 0 4-4c0-5.5-4.3-10-9.5-10z"/><circle cx="7.5" cy="11" r="1.3" fill="currentColor"/><circle cx="10.5" cy="6.8" r="1.3" fill="currentColor"/><circle cx="15.5" cy="7.2" r="1.3" fill="currentColor"/>',
    "disc": '<circle cx="12" cy="12" r="9.5"/><circle cx="12" cy="12" r="2.5"/><path d="M12 5.5a6.5 6.5 0 0 1 6.5 6.5"/>',
    "needle": '<path d="M4 20l9-9"/><circle cx="15.5" cy="8.5" r="3.5"/><path d="M18 6l3-3"/>',
    "lunch": '<path d="M5 2.5v7a2 2 0 0 0 4 0v-7M7 9.5v12M17 21.5v-19c-2.5 1.5-3.5 4-3.5 8h3.5"/>',
    "calendar": '<rect x="3" y="4.5" width="18" height="16.5" rx="2.5"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/><path d="M15 13h3v3h-3z" fill="currentColor"/>',
}


def icon(name, x, y, size, color, width=2):
    """An ICONS glyph as an SVG group, top-left at x, y."""
    return (f'<g transform="translate({x:.1f} {y:.1f}) scale({size / 24:.3f})" fill="none" stroke="{color}" stroke-width="{width}" '
            f'stroke-linecap="round" stroke-linejoin="round" color="{color}">{ICONS[name]}</g>')


def rank_of(value, ladder):
    return max(j for j, (t, _) in enumerate(ladder) if value >= t)


def achievements(s):
    """Monthly badges, GitHub-achievement style: [(name, hue, icon, tier 0..2, caption)] for each one earned."""
    h, wd, se = s["hours"], s["weekdays"], s.get("session")
    ses_h = (se["end"] - se["start"]).total_seconds() / 3600 if se else 0
    defs = [  # name, hue, icon, value, thresholds for the 7 TIERS (bronze..holographic), caption; Time Traveller counts down
        ("Night Owl", 250, "moon", sum(h[0:5]), (15, 50, 120, 200, 300, 450, 600), "{v:,} plays after midnight"),
        ("Early Bird", 40, "sun", sum(h[5:9]), (15, 50, 120, 200, 300, 450, 600), "{v:,} plays before 9am"),
        ("Lunch Break", 95, "lunch", sum(h[12:14]), (15, 50, 120, 200, 300, 450, 600), "{v:,} plays over lunch"),
        ("On Repeat", 320, "repeat", (s.get("loop") or {}).get("n", 0), (5, 10, 20, 30, 50, 75, 100), "one song {v} times in a row"),
        ("Deep Diver", 200, "spiral", ses_h, (3, 5, 8, 10, 12, 16, 20), "a {v:.1f} hour session"),
        ("Explorer", 160, "compass", s["n_new"], (5, 15, 40, 60, 90, 130, 200), "{v} new artists"),
        ("On Fire", 10, "flame", s["streak"], (7, 14, 25, 27, 28, 30, 31), "{v} days in a row"),
        ("Marathoner", 280, "headphones", s["minutes"], (1500, 3000, 6000, 9000, 12000, 16000, 20000), "{v:,} minutes"),
        ("Ride or Die", 345, "heart", s.get("loyalty", 0) * 100, (50, 70, 85, 90, 94, 97, 99), "{v:.0f}% on the top 5"),
        ("Weekend Warrior", 120, "calendar", (wd[5] + wd[6]) / max(1, sum(wd)) * 100 if sum(wd) >= 50 else 0, (40, 50, 60, 67, 75, 85, 95), "{v:.0f}% on weekends"),
        ("Audiophile", 185, "wave", s.get("lossless", 0) * 100 if s.get("formats") and s["formats"][0][0] != "?" else 0, (50, 80, 95, 97, 98, 99, 100), "{v:.0f}% lossless"),
        ("Genre Hopper", 60, "palette", s.get("n_genres", 0), (8, 15, 25, 35, 50, 70, 100), "{v} genres"),
        ("Album Collector", 220, "disc", s.get("n_albums", 0), (30, 60, 120, 180, 250, 350, 500), "{v:,} albums"),
        ("Deep Cuts", 300, "needle", s.get("n_tracks", 0), (150, 300, 600, 900, 1200, 1600, 2000), "{v:,} different songs"),
        ("Kindred Spirit", 330, "users", (s.get("soulmate") or {}).get("match", 0) * 100, (8, 12, 16, 20, 30, 40, 55), "{v:.0f}% match with a soulmate"),
    ]
    out = [(n, hue, ic, sum(v >= x for x in th) - 1, cap.format(v=v)) for n, hue, ic, v, th, cap in defs if v >= th[0]]
    yrs = s.get("years") or []
    if len(yrs) >= 20 and s["median_year"] <= 2000:
        out.append(("Time Traveller", 30, "hourglass", sum(s["median_year"] <= x for x in (2000, 1995, 1990, 1985, 1980, 1975, 1970)) - 1,
                    f"median year {s['median_year']}"))
    return out


ACHIEVEMENT_COUNT = 16


def card_badges(s):
    """The two year ranks as (rank, title, icon) for the summary card."""
    return [(rank_of(v, lad), lad[rank_of(v, lad)][1], ic) for v, lad, ic in
            ((s["minutes"], TIME_RANKS, "headphones"), (s["n_artists"], EXPLORE_RANKS, "compass"))]


def signature_stats(s, year):
    return {"year": year, "minutes": s["minutes"], "genres": s.get("n_genres", len(s["genres"])), "artists": s["n_artists"], "albums": s["n_albums"],
            "weeks": s.get("weeks"), "hours": s["hours"]}


def rank_badge(g, value, ladder, ic, unit, t):
    i = rank_of(value, ladder)
    nxt = (f"Next: <b>{ladder[i + 1][1]}</b> at {ladder[i + 1][0]:,} {unit}" if i + 1 < len(ladder)
           else "Top rank. Nowhere left to climb.")
    return g.emblem(i, ladder[i][1], ic, t, f"<b>Rank {i + 1} of {len(ladder)}</b><br>{nxt}")


def gap(days):
    """'2 years, 3 months' / '14 months'-ish, for comebacks."""
    y, m = divmod(round(days / 30.44), 12)
    return ", ".join(p for p in (f"{y} year{'s' * (y != 1)}" if y else "", f"{m} month{'s' * (m != 1)}" if m else "") if p) or "a while"


def render(s, year, media=None, seed=None, month=None):
    """month=None: the year's recap; month=1..12: just that month."""
    media = media or {}
    period = f"{datetime(year, month, 1):%B %Y}" if month else str(year)
    unit, short = ("month", f"{datetime(year, month, 1):%b %Y}") if month else ("year", str(year))
    slug = f"{year}-{month:02d}" if month else str(year)
    if not s["plays"]:
        return f"<h1>No listens found for {period}.</h1>"
    g = Gen(seed if seed is not None else random.getrandbits(64), month, s.get("print", ""))
    wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    a1, t1 = s["artists"][0], s["tracks"][0]
    partial = datetime.now() < datetime(year + (month or 12) // 12, (month or 12) % 12 + 1, 1)
    artist_item = lambda k: f"{e(k[0])} <em>{e(k[1])}</em>"
    lib_frac = 1 - s["never_played"] / s["lib_songs"] if s["lib_songs"] else None

    def pic(key, name):
        """The slide's cover, or a generated sleeve when the library has none."""
        m, i = media.get(key) or {}, g.r.randrange(16)
        src = m.get("cover_lg") or m.get("cover")
        return lambda t: g.anim(f'<div class=pic><img alt="" src="{e(src) if src else g.sleeve(name, i)}"></div>', t)

    slides = []  # (key, label, [block(t) ...])
    if s["minutes"] >= 100:
        slides.append(("dial", "Before we start", [
            lambda t: g.headline("How many minutes?", t), lambda t: g.text(f"Guess how long you listened in {period}.", t), lambda t: g.dial(s["minutes"], t)]))
    slides += [
        ("intro", f"Your {period} in music", [
            lambda t: g.number(s["minutes"], t),
            lambda t: g.text("minutes listened", t),
            lambda t: g.text(f"{s['plays']:,} plays · {s['active_days']} active days · {s['minutes'] / 60 / 24:.1f} days of audio", t, "sub"),
        ] + ([] if month else [lambda t: rank_badge(g, s["minutes"], TIME_RANKS, "headphones", "minutes", t)])),
    ]
    fits = [(s["minutes"] / m, what) for m, what in THINGS if 3 <= s["minutes"] / m <= 9999]
    if fits:
        (n1, w1), *more = g.r.sample(fits, min(2, len(fits)))
        fmt = lambda n: f"{n:,.0f}" if n >= 10 else f"{n:.1f}"
        slides.append(("minutes", "Put another way", [
            lambda t: g.headline(fmt(n1), t), lambda t: g.text(w1, t)]
            + [lambda t, n=n, w=w: g.text(f"or {fmt(n)} {w}", t, "sub") for n, w in more]
            + ([lambda t: g.text(f"<b>{mood(s['trend'], unit, partial)}</b>", t)] if s.get("trend") is not None else [])))
    if len(s["artists"]) >= 4:
        opts = [a for a, _ in s["artists"][:4]]
        g.r.shuffle(opts)
        slides.append(("guess", "Quick question", [
            lambda t: g.headline("Who was your top artist?", t), lambda t: g.guess(opts, a1[0], t)]))
    slides += [
        ("artist", "Your top artist", [
            pic("artist", a1[0]), lambda t: g.headline(a1[0], t), lambda t: g.text(f"{a1[1]:,} plays", t),
            lambda t: g.ranks([(e(a), n) for a, n in s["artists"][1:6]], t, start=2)]),
        ("track", f"Your song of the {unit}", [
            lambda t: g.scratch(pic("track", t1[0][0])(t) + g.headline(t1[0][0], t) + g.text(f"{e(t1[0][1])} · {t1[1]:,} plays", t)),
            lambda t: "<div class=after>" + g.ranks([(artist_item(k), n) for k, n in s["tracks"][1:5]], t, start=2) + "</div>"]),
    ]
    # higher or lower: neighbours in the ranking, never a tie
    pool = [((nm, n), (nm2, n2)) for (nm, n), (nm2, n2) in zip(s["artists"][1:], s["artists"][3:]) if n > n2]
    if len(pool) >= 3:
        rounds = [tuple(g.r.sample(p, 2)) for p in g.r.sample(pool, 3)]
        slides.append(("versus", "Higher or lower", [lambda t: g.headline("Who did you play more?", t), lambda t: g.versus(rounds, t)]))
    top5 = s["artists"][:5]
    persona = ("Ride or die" if s["loyalty"] >= .6 else "Loyal, with a wandering ear" if s["loyalty"] >= .35 else "Free spirit")
    if not month:  # a month has the Ride or Die badge instead
        slides.append(("loyalty", "Loyalty score", [
            lambda t: g.headline(f"{s['loyalty'] * 100:.0f}%", t), lambda t: g.text(f"of your plays went to your top {len(top5)} artists", t),
            lambda t: g.text(f"Verdict: <b>{persona}</b>", t, "sub"), lambda t: g.ranks([(e(a), n) for a, n in top5], t)]))
    if not month and isinstance(fan := s.get("fans"), list) and fan:  # a list of ranks, else None or "pending"
        f0 = fan[0]
        slides.append(("fans", "Top listener", [
            lambda t: g.headline(f"Top {f0['top']:g}%", t),
            lambda t: g.text(f"of <b>{e(f0['artist'])}</b> listeners on ListenBrainz in {year}", t),
            lambda t: g.text(f"You’re <b>#{f0['rank']}</b> of {f0['users']:,} listeners" if f0["rank"] else
                             f"Your {f0['plays']:,} plays, against an average of {f0['mean']:,.0f} across {f0['users']:,} listeners", t, "sub")]
            + ([lambda t: g.ranks([(f"{e(r['artist'])} <em>top {r['top']:g}%</em>", r["plays"]) for r in fan[1:]], t)] if len(fan) > 1 else [])))
    if sm := s.get("soulmate"):
        slides.append(("soulmate", "Your listening soulmate", [
            lambda t: g.headline(sm["user"], t),
            lambda t: g.text(f"<b>{sm['match'] * 100:.0f}%</b> musical match on ListenBrainz", t),
            ] + ([lambda t: g.text("You both had these on repeat", t, "sub"),
                  lambda t: g.ranks([(e(a), n) for a, n in sm["common"]], t)] if sm["common"] else [])))
    if s["albums"]:
        top_album = s["albums"][0]
        slides.append(("album", f"Your album of the {unit}", [
            pic("album", top_album[0][0]), lambda t: g.headline(top_album[0][0], t), lambda t: g.text(f"{e(top_album[0][1])} · {top_album[1]:,} plays", t),
            lambda t: g.ranks([(artist_item(k), n) for k, n in s["albums"][1:5]], t, start=2)]))
    slides.append(("explore", "You explored", [
        lambda t: g.number(s["n_artists"], t), lambda t: g.text("artists", t),
        lambda t: g.text(f"{s['n_tracks']:,} tracks · {s['n_albums']:,} albums", t, "sub"),
        ] + ([lambda t: g.text(f"Booked as one festival, 45 minutes a set, that’s {s['n_artists'] * 45 / 1440:.0f} days of non-stop headliners", t, "sub")]
             if s["n_artists"] * 45 >= 1440 * 2 else []) + ([] if month else [lambda t: rank_badge(g, s["n_artists"], EXPLORE_RANKS, "compass", "artists", t)])))
    if s["new"]:
        slides.append(("new", f"New to you in {period}", [
            lambda t: g.number(s["n_new"], t, s["n_new"] / max(1, s["n_artists"])), lambda t: g.text("artists discovered", t),
            lambda t: g.text(f"Your biggest find: <b>{e(s['new'][0][0])}</b>", t, "sub"),
            lambda t: g.ranks([(e(a), n) for a, n in s["new"][:5]], t)]))
    if s["comebacks"]:
        cb = s["comebacks"][0]
        slides.append(("comeback", "The comeback", [
            lambda t: g.headline(cb[0], t), lambda t: g.text(f"back after {gap(cb[2])} away · {cb[1]} plays", t),
            lambda t: g.ranks([(f"{e(a)} <em>{gap(d)}</em>", n) for a, n, d in s["comebacks"][1:]], t, start=2)]))
    if s["rising"] or s["fading"]:
        delta = lambda rows: [(f"{e(a)} <em>{p} → {c}</em>", abs(c - p)) for a, p, c in rows]
        slides.append(("rising", f"Since last {unit}", (
            [lambda t: g.text("<b>↑ On the rise</b>", t), lambda t: g.ranks(delta(s["rising"][:4]), t)] if s["rising"] else [])
            + ([lambda t: g.text("<b>↓ Cooling off</b>", t), lambda t: g.ranks(delta(s["fading"][:4]), t)] if s["fading"] else [])))
    if s["genres"]:
        slides.append(("genre", "Your top genre", [
            lambda t: g.headline(s["genres"][0][0], t), lambda t: g.ranks([(e(x), n) for x, n in s["genres"][1:7]], t, start=2)]))
    if s.get("origins"):
        o = s["origins"]
        code, home, n, who = o["countries"][0]
        slides.append(("region", "Where your music comes from", [
            lambda t: g.headline(home, t),
            lambda t: g.text(f"is home to <b>{n / o['plays'] * 100:.0f}%</b> of your plays, led by <b>{e(who)}</b>" if len(o["countries"]) > 1 else f"is home to all of it, led by <b>{e(who)}</b>", t),
            lambda t: g.world(o["countries"], t),
            lambda t: g.text(f"Artists from {o['n']} countr{'ies' if o['n'] != 1 else 'y'}" + (f", for the {o['known'] * 100:.0f}% of plays we could place" if o["known"] < .9 else ""), t, "sub")]))
    if not month and len(s["years"]) >= 20:  # a month has the Time Traveller badge instead
        lo, hi = s["years"][0] // 10, s["years"][-1] // 10
        lo = max(lo, hi - 9)  # ten decades at most; older outliers fold into the first
        per = Counter(max(lo, y // 10) for y in s["years"])
        dec = [per[d] for d in range(lo, hi + 1)]
        slides.append(("decade", "Time machine", [
            lambda t: g.headline(str(s["median_year"]), t), lambda t: g.text("is the median year of the music you played", t),
            lambda t: g.chart(dec, [f"{d * 10 % 100:02d}s" for d in range(lo, hi + 1)], t, [f"{d * 10}s" for d in range(lo, hi + 1)]),
            lambda t: g.text(f"Oldest: {s['years'][0]} · newest: {s['years'][-1]}", t, "sub")]))
    if not month:
        slides.append(("month", "Your peak month", [
            lambda t: g.headline(f"{datetime(year, s['peak_month'], 1):%B}", t), lambda t: g.chart(s["months"], "JFMAMJJASOND", t, [f"{datetime(2000, m, 1):%B}" for m in range(1, 13)])]))
    slides += [
        ("hour", "Your listening hour", [
            lambda t: g.headline(f"{s['peak_hour']:02d}:00", t),
            lambda t: g.chart(s["hours"], [f"{h}" if h % 6 == 0 else "" for h in range(24)], t, [f"{h:02d}:00" for h in range(24)]),
            lambda t: g.chart(s["weekdays"], wd, t, hint=""), lambda t: g.text(hour_quip(s["peak_hour"]), t, "sub")]),
        ("streak", "Longest streak", [
            lambda t: g.number(s["streak"], t, s["streak"] / (31 if month else 365)), lambda t: g.text("days in a row with music", t)]
         + ([lambda t: g.text(f"Longer than {beat[-1]}.", t, "sub")] if (beat := [w for d, w in DAYS if s["streak"] > d]) else [])
         + ([lambda t: g.text(f"Biggest day: {s['top_day'][0]:%d %B} with {s['top_day'][1]} plays", t, "sub")] if s["top_day"] else [])),
    ]
    if s["session"]:
        se, path = s["session"], s["session"]["path"]
        hrs, mins = divmod(round((se["end"] - se["start"]).total_seconds() / 60), 60)
        route = path if len(path) <= 5 else path[:3] + ["…"] + path[-2:]
        fit = [((hrs * 60 + mins) / m, w) for m, w in THINGS if 2 <= (hrs * 60 + mins) / m <= 30]
        fit = random.Random(g.seed).choice(fit) if fit else None  # own RNG: the design's draws stay as they were
        slides.append(("session", "Down the rabbit hole", [
            lambda t: g.headline(f"{hrs}h {mins:02d}m", t),
            lambda t: g.text(f"non-stop on {se['start']:%A %d %B}, {se['start']:%H:%M} to {se['end']:%H:%M}", t),
            lambda t: g.text(" → ".join(f"<b>{e(a)}</b>" if a != "…" else a for a in route), t),
            lambda t: g.text(f"{se['plays']} songs · {len(path)} artists", t, "sub")]
            + ([lambda t: g.text(f"Long enough for {fit[0]:.0f} {fit[1]}", t, "sub")] if fit else [])))
    if s["loop"]:
        lp = s["loop"]
        slides.append(("loop", "On a loop", [
            lambda t: g.headline(f"{lp['n']} times in a row", t), lambda t: g.record(lp["n"], t, lp["title"], 2),
            lambda t: g.text("Even a broken record would ask for a break." if lp["n"] >= 6 else "Just making sure you heard it right.", t, "sub"),
            lambda t: g.text(f"<b>{e(lp['title'])}</b> · {e(lp['artist'])}, on {lp['when']:%d %B}", t, "sub")]))
    if s["segue"]:
        (sa, sb), sn = s["segue"]
        slides.append(("segue", "Your favourite segue", [
            lambda t: g.headline(f"{sa} → {sb}", t), lambda t: g.text(f"{sn} times you went straight from one to the other", t)]))
    if s["fling"]:
        fl = s["fling"]
        slides.append(("fling", "The fling", [
            lambda t: g.headline(fl["title"], t), lambda t: g.text(f"{e(fl['artist'])} · {fl['n']} plays from {fl['start']:%d %b} to {fl['end']:%d %b}", t),
            lambda t: g.text("…and then never again", t, "sub")]))
    if not month and s["formats"] and s["formats"][0][0] != "?":  # a month has the Audiophile badge instead
        slides.append(("audio", "Audiophile check", [
            lambda t: g.headline(f"{s['lossless'] * 100:.0f}%", t), lambda t: g.text("of your plays were lossless", t),
            lambda t: g.ranks([(e(f.upper()), n) for f, n in s["formats"]], t)]
            + ([lambda t: g.text(f"Average bitrate: {s['bitrate']:,} kbps", t, "sub")] if s["bitrate"] else [])))
    if month and (earned := achievements(s)):
        slides.append(("badges", "Badges earned", [
            lambda t: g.headline(f"{len(earned)} of {ACHIEVEMENT_COUNT}", t), lambda t: g.text(f"badges unlocked in {period}", t),
            lambda t: g.achievements(sorted(earned, key=lambda x: -x[3]), t)]))
    if not month and s["lib_songs"]:  # all-time server stats: the same every month
        slides.append(("library", "Your Navidrome library", [
            lambda t: g.number(s["lib_songs"], t, lib_frac), lambda t: g.text("songs", t),
            lambda t: g.text(f"{s['lib_starred']:,} starred · {s['never_played']:,} never played", t, "sub"),
            lambda t: g.text("All-time most played on your server:", t),
            lambda t: g.ranks([(artist_item((x.get("title"), x.get("artist"))), x.get("playCount", 0)) for x in s["lib_top"]], t)]))

    sig = None if month else signature_stats(s, short)
    if sig:
        slides.append(("signature", "Your signature", [
            lambda t: g.headline("One of one", t), lambda t: g.signature(sig, t),
            lambda t: g.text(f"Drawn from your {sig['minutes']:,} minutes, {sig['genres']} genres, {sig['artists']:,} artists and "
                             f"{sig['albums']:,} albums. The ticks round the rim spell out its number, {g.serial}, so no two are alike.", t, "sub"),
            lambda t: g.text("Drag it round, or tap to turn it over.", t)]))
    total = len(slides) + 1
    body = ""
    for i, (key, label, blocks) in enumerate(slides):
        content = g.label(label, i + 1, total, 0) + "".join(b((j + 1) * g.stg) for j, b in enumerate(blocks))
        body += section(g, i, key, content, media)

    # summary card
    greeting = "<b>" + {"christmas": "Merry Christmas.", "new year’s eve": f"Happy {year + 1}.", "halloween": "Happy Halloween.", "valentine": "With love."}.get(g.season[0], "") + "</b> "
    art = media.get("card_art") or (media.get("artist") or {}).get("cover") or (media.get("summary") or {}).get("cover")
    last_label, last_value = ("Top Genre", s["genres"][0][0]) if s["genres"] else ("New Artists", f"{s['n_new']:,}")
    d = {"year": short, "artists": [a for a, _ in s["artists"][:5]], "songs": [t for (t, _), _ in s["tracks"][:5]],
         "minutes": s["minutes"], "label": last_label, "value": last_value, "name": a1[0], "art": art,
         "badges": None if month else card_badges(s), "sig": sig}
    content = (f'<div class=a style="--m:{g.card_kf};--d:1.2s;--t:0s;--e:{g.eases[0]}"><div class=card>{g.card_svg(d)}</div></div>'
               + g.anim(f"<p class=save><button id=save data-year={slug}>⬇ Save image</button> <button id=share hidden>↗ Share</button></p><p class=own>{greeting}<a href=\"{REPO}\" target=_blank rel=noopener>Make your own Wrapped ↗</a></p>", .6))
    body += section(g, len(slides), "summary", content, media, decor=False)

    root = g.root_css()  # after components, so all generated keyframes exist
    mute_svg = ('<svg class=off viewBox="0 0 24 24" width=18 height=18 fill=none stroke=currentColor stroke-width=2 stroke-linecap=round stroke-linejoin=round aria-hidden=true>'
                '<path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="m22 9-6 6m0-6 6 6"/></svg>'
                '<svg class=on viewBox="0 0 24 24" width=18 height=18 fill=none stroke=currentColor stroke-width=2 stroke-linecap=round stroke-linejoin=round aria-hidden=true>'
                '<path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/></svg>')
    disc_cls = ' class=mo' if len(short) > 4 else ''
    return (f'<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name=theme-color content="{g.palette[0][0]}">'
            f'<meta name=generator content="navidrome-wrapped, design seed {g.seed}"><title>Wrapped {short}</title>'
            f'<style id=fonts>{g.font_css(body)}</style><style>{CSS}{root}{"".join(g.css)}</style><a id=home href="../" aria-label="All recaps"><svg viewBox="0 0 24 24" width=18 height=18 aria-hidden=true><path d="M3 11 12 3l9 8M5 9.5V21h5v-6h4v6h5V9.5" fill=none stroke=currentColor stroke-width=2 stroke-linejoin=round /></svg></a><button id=mute aria-label=Unmute>{mute_svg}</button><nav id=dots aria-hidden=true></nav><small id=seed>seed {g.seed}</small>'
            f'<div id=load style="--a:{g.palette[0][0]};--b:{g.palette[0][1]};--p:{g.pops[0]}" role=dialog aria-label="Wrapped {short}">{g.falling(*g.palette[0])}{g.decor("motif", *g.palette[0], g.pops[0], "br")}<div class=disc><b{disc_cls}>{e(short)}</b></div>'
            f'<p>Warming up your {unit}</p><div class=prog><i></i></div><button id=start>Tap to play</button><small>Sound on</small></div>'
            f'<noscript><style>#load{{display:none}}</style></noscript>{body}<script>{JS}</script></html>')


def section(g, i, key, content, media, decor=True):
    m = media.get(key, {})
    a, b = g.palette[i % len(g.palette)]
    p = g.pops[i % len(g.pops)]
    attr = (f' data-audio="{e(m["audio"])}" data-title="{e(m["title"])}" data-artist="{e(m["artist"])}"'
            + (f' data-cover="{e(m["cover"])}"' if m.get("cover") else "")) if m.get("audio") else ""
    img = f'src="{e(m["cover"])}" alt=""' if m.get("cover") else ""
    deco = g.decors(i) if decor else g.falling(a, b)
    np = (f"<figure class=np>{f'<img {img}>' if img else ''}"
          f'<figcaption>{e(m["title"])}<br><em>{e(m["artist"])}</em></figcaption>'
          f'<span class=eq aria-hidden=true><i></i><i></i><i></i></span></figure>') if m.get("audio") else ""
    return f'<section class={key} style="--a:{a};--b:{b};--p:{p};{g.layout()}"{attr}>{deco}<div>{content}</div>{np}</section>'


# Kanso (the design language of the overview and the website): warm paper, ink, and one paint (Structural blue) used only
# as light: focus ring, active line, sweep. Recap slides keep their own generated designs.
# --light is the paint as a thin line: Structural #1C4286 on paper; its dark paint-text #97ACC8 on ink, since #1C4286 on
# black is under 3:1 and a focus ring or active line has to be seen.
KANSO_CSS = """
:root{color-scheme:light;--canvas:#FDFBF2;--surface:#FFFFFF;--sunken:#FAF6E4;--highlight:#F5ECC2;--ink:#111314;--text-2:#34454C;
  --text-3:#606D71;--hair:#E1DFD7;--strong:#848E8E;--light:#1C4286;--hover:#FAF6E4;--mesh-o:.06;
  --mesh:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='8' height='8'%3E%3Cpath d='M2 1.5v5h5' fill='none' stroke='%231C4286'/%3E%3C/svg%3E");
  --serif:'Instrument Serif','Libre Caslon Display',Georgia,serif;--sans:Jost,'Futura PT','Avenir Next',system-ui,sans-serif;
  --mono:'Geist Mono','SF Mono',ui-monospace,Menlo,monospace;
  --launch:cubic-bezier(.2,.8,.2,1);--glide:cubic-bezier(.4,0,.2,1);--brake:cubic-bezier(.4,0,1,1);--m:64px;--bonnet:128px}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--canvas:#111314;--surface:#171C1E;--sunken:#1D2428;--highlight:#242E33;
  --ink:#FCFAF0;--text-2:#B6BFC1;--text-3:#A1A39A;--hair:#2A2D2E;--strong:#64696A;--light:#97ACC8;--hover:#242E33;--mesh-o:.14;
  --mesh:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='8' height='8'%3E%3Cpath d='M2 1.5v5h5' fill='none' stroke='%2397ACC8'/%3E%3C/svg%3E")}}
@media (max-width:1023px){:root{--m:40px}}@media (max-width:639px){:root{--m:20px;--bonnet:48px}}
*,::before,::after{box-sizing:border-box}
html{background:var(--canvas);-webkit-text-size-adjust:100%}
body{margin:0;background:var(--canvas);color:var(--ink);font:400 16px/24px var(--sans);-webkit-font-smoothing:antialiased;-webkit-tap-highlight-color:transparent}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:url(""" + f'"{GRAIN_URI}"' + """) 0 0/160px 160px;opacity:.08;mix-blend-mode:soft-light}
h1,h2,h3{font-weight:400;margin:0}a{color:inherit}
:focus-visible{outline:2px solid var(--light);outline-offset:2px}
.wrap{max-width:1200px;margin:0 auto;padding:0 var(--m)}
.top{height:64px;display:flex;align-items:center;justify-content:space-between;gap:24px;font:500 17px/24px var(--sans)}
.top a{text-decoration:none}
.lbl{font:500 11px/16px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--text-3);margin:0}
.chip{display:inline-block;font:500 11px/16px var(--sans);letter-spacing:.14em;text-transform:uppercase;padding:3px 7px;border-radius:2px;
  background:var(--highlight);color:var(--ink);font-style:normal;white-space:nowrap}
.num{font-variant-numeric:tabular-nums}
.link{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;height:44px;padding:0 24px;border-radius:999px;border:0;
  font:500 13px/16px var(--sans);letter-spacing:.02em;text-decoration:none;cursor:pointer;background:none;color:var(--ink);
  transition:background-color 140ms var(--glide),transform 80ms var(--glide)}
.btn:active{transform:scale(.98)}
.btn.primary{background:var(--ink);color:var(--canvas)}.btn.primary:hover{background:color-mix(in srgb,var(--ink) 94%,var(--canvas))}
.btn.secondary{box-shadow:inset 0 0 0 1px var(--strong)}.btn.secondary:hover{background:var(--hover)}
@media (max-width:639px){.btn.primary{height:56px}}
/* Mesh: L strokes in an 8px lattice, plus a 4px one near the far edge, so the tension grows across the surface.
   ponytail: density by two masked layers, not a true gradient of stroke weight; enough at 6% opacity */
.mesh{position:relative;isolation:isolate}
.mesh::before,.mesh::after{content:"";position:absolute;inset:0;z-index:-1;pointer-events:none;border-radius:inherit;opacity:var(--mesh-o);
  background:var(--mesh) 0 0/8px 8px;-webkit-mask:linear-gradient(100deg,#0000 15%,#000);mask:linear-gradient(100deg,#0000 15%,#000)}
.mesh::after{background-size:4px 4px;-webkit-mask:linear-gradient(100deg,#0000 60%,#000);mask:linear-gradient(100deg,#0000 60%,#000)}
/* page-level progress: a 2px line of light sweeping across in 1200ms */
.sweep{height:2px;overflow:hidden;position:relative;background:var(--hair)}
.sweep::after{content:"";position:absolute;inset:0 auto 0 0;width:30%;background:var(--light);animation:sweep 1200ms var(--glide) infinite}
@keyframes sweep{from{transform:translateX(-100%)}to{transform:translateX(334%)}}
/* arrive like a well-damped suspension: 16px, launch curve, 40ms apart (callers cap --i at 6) */
.rv{animation:rv 360ms var(--launch) calc(var(--i,0) * 40ms) both}
@keyframes rv{from{opacity:0;transform:translateY(16px)}}@keyframes fd{from{opacity:0}}
@media (prefers-reduced-motion:reduce){*,::before,::after{transition-duration:120ms!important}.rv{animation:fd 120ms both}
  .sweep::after{animation:none;width:40%}}
"""

INDEX_CSS = """
:root{--serif:'Bricolage Grotesque',system-ui,sans-serif;--sans:Figtree,system-ui,sans-serif;--canvas:#fff;--sunken:#f1f1ef;--highlight:#dcdcd8;--ink:#141416;--text-2:#3d3d42;--text-3:#64646b}
@media (prefers-color-scheme:dark){:root{--canvas:#121214;--sunken:#1f1f23;--highlight:#36363c;--ink:#fafafa;--text-2:#c9c9ce;--text-3:#a0a0a8}}
body::before{display:none}main{padding-bottom:calc(64px + env(safe-area-inset-bottom))}html{scroll-behavior:smooth}
h1,h2,h3,.fig{font-family:var(--serif);font-weight:800;font-variation-settings:"wdth" 88;letter-spacing:-.035em}
.top{font-weight:700}.top nav{display:flex;gap:4px}.top nav a,.top button{display:grid;place-items:center;min-height:44px;min-width:44px;padding:0 12px;box-sizing:border-box;font:600 15px/1 var(--sans);color:inherit;background:none;border:0;border-radius:99px;cursor:pointer}
.top nav a:hover,.top button:hover{background:var(--sunken)}
.intro{padding:40px 0 36px}.intro h1{font-size:clamp(46px,9vw,104px);line-height:.94;max-width:9em;text-wrap:balance}.intro p{margin:18px 0 0;font-size:18px;color:var(--text-2)}
.yr{margin-bottom:80px;scroll-margin-top:16px}.yr>h2{font-size:34px;line-height:1;margin:0 0 14px}
/* the year: a poster in its recap's own colours, the badge as big as it fits */
.hero{position:relative;overflow:hidden;display:grid;grid-template-columns:minmax(0,1fr) min(38%,400px);gap:32px;align-items:center;padding:44px;margin-bottom:12px;border-radius:20px;background:var(--a,var(--sunken));color:var(--fg,var(--ink));text-decoration:none}
.hero>*{position:relative;z-index:1}.hero .decor{position:absolute;z-index:0;right:calc(44px + min(19%,200px) - 400px);top:50%;width:800px;height:800px;translate:0 -50%;pointer-events:none}
.hero p{margin:0}.hero .lbl{color:var(--p);font:700 16px/1.3 var(--sans);letter-spacing:0;text-transform:none}
.fig{font-size:clamp(68px,10.5vw,148px);line-height:.86;margin:10px 0 14px!important;font-variant-numeric:tabular-nums}.fig span{display:block;font:600 20px/1.3 var(--sans);letter-spacing:0;margin-top:10px}
.top-a{font-size:18px}.top-a b{font-weight:700}
.ranks{display:flex;flex-wrap:wrap;gap:12px 24px;margin-top:26px!important}.ranks>span{display:flex;align-items:center;gap:10px;font-weight:600}
.ranks svg{width:72px;height:72px;flex:none;overflow:visible}
.ach{display:flex;flex-wrap:wrap;gap:6px}.ach svg{width:34px;height:34px}.hero .ach{margin-top:20px}
.sigb{perspective:900px}.sigb svg{display:block;width:100%;overflow:visible;transform:rotateX(var(--rx,0deg)) rotateY(var(--ry,0deg));transition:transform .25s ease-out}
.chip{background:var(--p,var(--ink));color:var(--a,var(--canvas));border-radius:99px;padding:4px 10px;letter-spacing:0;text-transform:none;font:700 12px/16px var(--sans)}
.go{display:inline-block;margin-top:26px;padding:14px 24px;border-radius:99px;background:var(--fg);color:var(--a);font-weight:700}
/* the months: a shelf of sleeves */
.cards{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px}
.card{position:relative;display:flex;flex-direction:column;border-radius:12px;overflow:hidden;background:var(--a);color:var(--fg);text-decoration:none;transition:transform .2s var(--launch)}
.card:hover{transform:translateY(-6px) rotate(-1deg)}.card .art{position:relative;aspect-ratio:1}.card img{display:block;width:100%;height:100%;object-fit:cover}
.card .chip{position:absolute;top:8px;left:8px}.card>div+div{padding:12px 12px 14px;display:grid;gap:3px;align-content:start}
.card h3{font-size:23px;line-height:1.1}.card p{margin:0;font-size:14px;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.card p b{font-weight:700}
.card .ach{gap:3px;margin-top:6px}.card .ach svg{width:24px;height:24px}
.gone{display:grid;place-items:center;align-content:center;border-radius:12px;min-height:120px;background:var(--sunken);color:var(--text-3);font-weight:600}
.empty{padding:56px 32px;border-radius:20px;background:var(--sunken)}.empty h2{font-size:44px;line-height:1}.empty p{max-width:34em;margin:16px 0 32px}
a:focus-visible,button:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
@media (max-width:900px){.cards{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media (max-width:639px){.intro{padding:20px 0 28px}.yr{margin-bottom:56px}.hero{grid-template-columns:1fr;gap:22px;padding:26px 22px 28px}.hero .decor{right:auto;left:50%;top:-110px;width:560px;height:560px;translate:-50% 0}
  .sigb{order:-1;width:min(78%,300px);margin:0 auto}.cards{grid-template-columns:1fr 1fr;gap:10px}.gone{display:none}.go{display:block;text-align:center}}
"""


def index_fonts(text):
    """The home page's fonts, inlined and cut to the subsets text needs."""
    return font_face("Bricolage Grotesque", text) + font_face("Figtree", text)


def kanso_fonts(text):
    """Instrument Serif and Jost, inlined and cut to the subsets text needs."""
    return font_face("Instrument Serif", text) + font_face("Jost", text)


def kanso_head(title, extra=""):
    """The <head> both Kanso pages share: viewport, browser bar in the canvas colour, title."""
    return ('<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<meta name=theme-color content="#FDFBF2" media="(prefers-color-scheme: light)">'
            f'<meta name=theme-color content="#111314" media="(prefers-color-scheme: dark)"><title>{e(title)}</title>{extra}')


def year_badges(recaps):
    """The year's best: each badge any of its months earned, at the highest tier it reached. recaps: [(slug, meta)]."""
    best = {}
    for slug, m in recaps:
        if len(slug) > 4:
            for n, hue, ic, tier in m.get("badges") or []:
                if n not in best or tier > best[n][3]:
                    best[n] = [n, hue, ic, tier]
    return list(best.values())



# the year's card before 25 December: a wrapped gift you can poke but not open
TEASE_CSS = """
.tease{cursor:pointer;user-select:none}
.sk i{display:block;height:.7em;border-radius:4px;background:linear-gradient(90deg,var(--sunken) 30%,var(--highlight) 50%,var(--sunken) 70%) 0 0/300% 100%;
  animation:sk 1.6s linear infinite}
.fig.sk i{height:48px;margin:8px 0}.sk-row{display:flex;gap:24px;margin-top:24px}.sk-row i{width:48px;height:48px;border-radius:50%}
@keyframes sk{from{background-position:100% 0}to{background-position:0 0}}
.tz-msg{margin-top:24px!important;color:var(--text-2);min-height:24px}
.tz-clock{margin-top:4px!important;font-variant-numeric:tabular-nums;color:var(--text-3);letter-spacing:.04em}
.fig.sk .gl{display:block;height:48px;margin:8px 0;font-size:44px;line-height:48px;color:var(--text-3);font-variant-numeric:tabular-nums}.tz-msg b{font-weight:500;color:var(--ink)}
.gift{position:relative;justify-self:center;width:min(100%,240px);aspect-ratio:1;border-radius:8px;background:linear-gradient(90deg,#0000 42%,#ffd76a 42% 58%,#0000 58%),#b3202e}
.gift::before{content:"";position:absolute;left:-5%;right:-5%;top:-4%;height:24%;border-radius:8px;background:linear-gradient(90deg,#0000 42%,#ffd76a 42% 58%,#0000 58%),#8d1522;
  transform:translateY(calc(var(--peek,0) * -28px)) rotate(calc(var(--peek,0) * -9deg));transition:transform 240ms var(--launch)}
.gift::after{content:"";position:absolute;left:50%;top:-24%;width:44%;height:22%;translate:-50% 0;transform:translateY(calc(var(--peek,0) * -34px));transition:transform 240ms var(--launch);
  background:radial-gradient(ellipse 26% 50% at 26% 55%,#0000 54%,#ffd76a 56% 98%,#0000),radial-gradient(ellipse 26% 50% at 74% 55%,#0000 54%,#ffd76a 56% 98%,#0000)}
.tease{padding-top:64px}
.tease.shake .gift{animation:shake 420ms var(--glide)}
@keyframes shake{20%{rotate:-6deg}40%{rotate:5deg}60%{rotate:-3deg}80%{rotate:2deg}}
@media (prefers-reduced-motion:reduce){.sk i,.tease.shake .gift{animation:none}}
@media (max-width:639px){.gift{width:150px}}
"""
TEASE_MSGS = ["Nice try. It’s still wrapped.", "No peeking. {left} to go.", "Shaking it won’t help.",
              "Okay, it helped a little. Still no.", "It rattles. Sounds like a lot of minutes.",
              "The bow stays tied until 25 December {year}.", "Your year isn’t done yet. Neither are your headphones.",
              "Persistent. We respect that.", "Every poke adds a day. (It doesn’t. But imagine.)", "We’re telling the elves.",
              "Achievement unlocked: <b>Professional Peeker</b>", "Was that a bass drop? No. Still wrapped.",
              "Try shaking your phone. (It won’t open. But it’s fun.)", "The minutes are counting themselves in there.",
              "Still wrapped.", "Yep. Still wrapped."]
TEASE_JS = """<script>
const TZ=%s,still=matchMedia('(prefers-reduced-motion:reduce)').matches,pokes=[];
document.querySelectorAll('.tease').forEach(el=>{
  let n=0;const m=el.querySelector('.tz-msg'),nx=+el.dataset.year,end=new Date(nx,11,25),d=Math.max(1,Math.floor((end-Date.now())/864e5)),
    left=`${d} day${d==1?'':'s'}`,clock=el.querySelector('.tz-clock'),fig=el.querySelector('.fig.sk'),sk=fig.innerHTML;
  m.innerHTML=`Unwraps 25 December ${nx} · <b>${left} to go</b>`;
  // a live countdown, down to the second
  const p2=x=>String(x).padStart(2,'0'),tick=()=>{const t=Math.max(0,end-Date.now())/1e3|0;
    clock.textContent=`${t/86400|0}d ${p2(t/3600%%24|0)}:${p2(t/60%%60|0)}:${p2(t%%60)}`};tick();setInterval(tick,1000);
  // the hidden number flickers through made-up values, then hides again: it's in there, honest
  const glitch=()=>{if(still)return;let k=0;clearInterval(fig.t);fig.t=setInterval(()=>{
    fig.innerHTML=k++<9?`<span class=gl>${'██,███'.replace(/█/g,()=>'█▓▒░0123456789'[Math.random()*14|0])}</span>`:(clearInterval(fig.t),sk)},60)};
  const poke=()=>{n++;el.classList.remove('shake');void el.offsetWidth;el.classList.add('shake');glitch();
    el.style.setProperty('--peek',n>=TZ.length?0:Math.min(n,8)/8);  // the lid creeps up, then gets slammed shut
    m.innerHTML=TZ[Math.min(n,TZ.length)-1].replace('{left}',left).replace('{year}',nx)};
  pokes.push(poke);
  el.addEventListener('click',ev=>{ev.preventDefault();ask();poke()});
  el.addEventListener('keydown',ev=>{if(ev.key=='Enter'||ev.key==' '){ev.preventDefault();poke()}})});
// shake the phone to shake the gift (iOS asks for motion access on the first tap)
let asked=0,last=0;const ask=()=>{if(!asked++&&window.DeviceMotionEvent?.requestPermission)DeviceMotionEvent.requestPermission().catch(()=>{})};
addEventListener('devicemotion',ev=>{const a=ev.acceleration||ev.accelerationIncludingGravity;if(!a)return;
  const f=Math.hypot(a.x,a.y,a.z)-(ev.acceleration?0:9.8);if(f>14&&Date.now()-last>600){last=Date.now();pokes.forEach(p=>p())}});
</script>""" % json.dumps(TEASE_MSGS)


def tease(year, i=0):
    """Skeleton of a year still in progress: no numbers, no music, just a gift that won't open."""
    return (f'<div class="hero tease rv" role=button tabindex=0 aria-label="The {year} recap, still wrapped" data-year={year} style="--i:{i}">'
            f'<div><p class=lbl>The whole year so far<i class=chip>still wrapped</i></p><p class="fig sk"><i style="width:min(5.5em,100%)"></i></p>'
            f'<p class=sk><i style="width:min(14em,100%)"></i></p><p class="sk sk-row"><i></i><i></i></p>'
            f'<p class=tz-msg aria-live=polite>Unwraps 25 December {year}</p><p class=tz-clock aria-hidden=true></p></div><div class=gift aria-hidden=true></div></div>')


def tease_page(year):
    """site/<year>/index.html before the year is over."""
    body = (f'<header class="wrap top"><a href="../">Wrapped</a></header><main class=wrap><div class=intro><h1>{year} isn’t over yet</h1>'
            f'<p>Your year in music unwraps on 25 December. Until then, keep listening.</p></div>{tease(year)}</main>')
    return (kanso_head(f"{year} · Wrapped") + f"<style>{index_fonts(body + ' '.join(TEASE_MSGS) + '0123456789 days to go ·:█▓▒░,')}"
            f"{KANSO_CSS}{INDEX_CSS}{TEASE_CSS}</style>{body}{TEASE_JS}</html>")


def ach_text(items):
    """Earned achievements as plain words, highest tier first: 'Night Owl x3, On Fire x2'."""
    return ", ".join(n + (f" ({TIERS[tier][0].lower()})" if tier else "") for n, _, _, tier in sorted(items or [], key=lambda x: -x[3]))


HOME_JS = """<script>
document.querySelectorAll('.hero').forEach(h=>{const b=h.querySelector('.sigb');if(!b||matchMedia('(prefers-reduced-motion:reduce)').matches)return;
  h.onpointermove=ev=>{const r=h.getBoundingClientRect();b.style.setProperty('--ry',((ev.clientX-r.left)/r.width-.5)*50+'deg');b.style.setProperty('--rx',(.5-(ev.clientY-r.top)/r.height)*40+'deg')};
  h.onpointerleave=()=>{b.style.setProperty('--rx','0deg');b.style.setProperty('--ry','0deg')}});
const links=[...document.querySelectorAll('a.hero,a.card')],luck=document.getElementById('luck');if(luck)luck.onclick=()=>{location.href=links[Math.random()*links.length|0].href};
</script>"""


def index_page(recaps):
    """The overview at /: per year, the year's recap as a poster with its badge, then a shelf of its months.
    recaps: [(slug, meta)], slug '2026' or '2026-11'."""
    years, n, body = {}, 0, ""
    for slug, m in recaps:
        years.setdefault(slug[:4], []).append((slug, m))
    own_ids = lambda svg, slug: re.sub(r"\b([bs]g|ar)(\d+)\b", rf"\1\2-{slug}", svg)  # ids unique per card
    font = "Figtree,system-ui,sans-serif"

    def medals(items, slug, most):
        if not items:
            return ""
        items = sorted(items, key=lambda x: -x[3])
        return (f'<p class=ach role=img aria-label="Achievements: {e(ach_text(items))}">'
                + "".join(medal(hue, ic, tier, f"ar{k}-{slug}") for k, (_, hue, ic, tier) in enumerate(items[:most])) + "</p>")

    for y in sorted(years, reverse=True):
        hero, rows, have = "", "", dict(years[y])
        for slug, m in sorted(years[y], key=lambda x: (len(x[0]) == 4, x[0]), reverse=True):  # year first, then newest month
            n += 1
            month = int(slug[5:]) if len(slug) > 4 else None
            chip = "<i class=chip>in progress</i>" if m.get("partial") else ""
            mins, i = m.get("minutes"), min(n, 6)
            if not month and m.get("sealed", m.get("partial")):  # older metas: sealed while partial
                hero = tease(int(y), i)
                continue
            g = Gen(m.get("seed") or 0, month, m.get("print") or "")
            (a, b), p = g.palette[0], g.pops[0]
            style = f"--i:{i};--a:{a};--b:{b};--p:{p};--fg:{g.fg}"
            if not month:
                fig = f"<p class=fig>{mins:,}<span>minutes of music</span></p>" if mins is not None else ""
                top = f'<p class=top-a>Top artist <b>{e(m["artist"])}</b></p>' if m.get("artist") else ""
                ranks = "".join(f'<span><svg viewBox="0 0 100 100" role=img aria-label="{e(t)}, rank {k + 1} of {len(METALS)}" style="rotate:{g.badge["tilt"]}deg">'
                                f'{g.emblem_body(k, t, ic, font=font)}</svg>{e(t)}</span>' for k, t, ic in m.get("ranks") or [])
                ranks = f"<p class=ranks>{own_ids(ranks, slug)}</p>" if ranks else ""
                badge = (f'<div class=sigb><svg viewBox="0 0 100 100" role=img aria-label="Signature badge {g.serial}">{own_ids(g.signature_body(m["sig"], font=font), slug)}</svg></div>'
                         if m.get("sig") else f'<div class=sigb><img src="{e(slug)}/{e(m["cover"])}" alt="" loading=lazy style="width:100%;border-radius:12px"></div>' if m.get("cover") else "")
                hero = (f'<a class="hero rv" href="{e(slug)}/" style="{style}">{g.decor("rays", a, b, b, "").replace(" style=", " data-s=")}<div><p class=lbl>The whole year{" so far" if m.get("partial") else ""} {chip}</p>'
                        f'{fig}{top}{ranks}{medals(year_badges(years[y]), slug, 16)}<span class=go>Play {y}</span></div>{badge}</a>')
        for mo in range(12, 0, -1):
            slug = f"{y}-{mo:02d}"
            name = f"{datetime(2000, mo, 1):%B}"
            if slug not in have:
                if any(x < slug for x in have if len(x) > 4) and rows:  # a gap in the shelf, not the months still to come
                    rows += f"<div class=gone>{name}</div>"
                continue
            m = have[slug]
            g = Gen(m.get("seed") or 0, mo, m.get("print") or "")
            (a, b), p = g.palette[0], g.pops[0]
            img = f'{e(slug)}/{e(m["cover"])}' if m.get("cover") else g.sleeve(m.get("artist") or slug)
            chip = "<i class=chip>in progress</i>" if m.get("partial") else ""
            mins = f'<p>{m["minutes"]:,} min</p>' if m.get("minutes") is not None else ""
            top = f'<p><b>{e(m["artist"])}</b></p>' if m.get("artist") else ""
            rows += (f'<a class="card rv" href="{e(slug)}/" style="--i:{13 - mo if mo > 6 else 6};--a:{a};--b:{b};--p:{p};--fg:{g.fg}">'
                     f'<div class=art><img src="{img}" alt="" loading=lazy>{chip}</div><div><h3>{name}</h3>{mins}{top}{medals(m.get("badges"), slug, 5)}</div></a>')
        body += f'<section class=yr id=y{y} aria-label="{y}"><h2>{y}</h2>{hero}' + (f"<div class=cards>{rows}</div>" if rows else "") + "</section>"
    if not recaps:
        body = ('<section class=empty><h2>Your first recap is on its way</h2><p>It\'s being built from your listening history. '
                'This page refreshes on its own and lists it when it\'s ready.</p><div class=sweep role=progressbar aria-label="Building your first recap"></div></section>')
    count = f"{len(recaps)} recap{'s' if len(recaps) != 1 else ''}" if recaps else "Nothing here yet"
    # a year counts once: its own recap if it's out, else its months
    total = sum(next((m["minutes"] for s_, m in ms if len(s_) == 4 and m.get("minutes") and not m.get("sealed", m.get("partial"))), 0)
                or sum(m.get("minutes") or 0 for s_, m in ms if len(s_) > 4) for ms in years.values())
    count += f", {total:,} minutes of listening" if total else ""
    nav = "<nav>" + ("".join(f'<a href="#y{y}">{y}</a>' for y in sorted(years, reverse=True)[:4]) if len(years) > 1 else "") + ("<button id=luck>Surprise me</button>" if len(recaps) > 1 else "") + "</nav>"
    teasing = "hero tease" in body
    return (kanso_head("Wrapped", "" if recaps else "<meta http-equiv=refresh content=60>")
            + f"<style>{index_fonts(body + 'Your music, recapped Make your own Wrapped Surprise me' + count + (' '.join(TEASE_MSGS) + '0123456789 days to go ·:█▓▒░,') * teasing)}"
            f"{KANSO_CSS}{INDEX_CSS}{TEASE_CSS * teasing}</style>"
            f'<header class="wrap top">Wrapped{nav}</header><main class=wrap><div class=intro><h1>Your music, recapped</h1><p>{count}</p></div>{body}'
            f'<footer><a class=link href="{REPO}">Make your own Wrapped</a></footer></main>{HOME_JS}{TEASE_JS * teasing}</html>')
