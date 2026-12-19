"""Procedural design for navidrome-wrapped.

Every render grows its own design from a seed: palette, typography, a motion vocabulary
(generated @keyframes), generated SVG decorations, and for every slide which component
variant shows each piece of data and how it's laid out. Same seed -> same design.
"""
import base64, colorsys, functools, html, json, math, os, random, re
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
BACKGROUNDS = [  # editorial atmospheric canvases from each section's --a/--b (--c: quiet blend), drifted gently behind subtle grain
    ("radial-gradient(ellipse 85% 60% at 20% 10%,var(--b),transparent 70%),radial-gradient(ellipse 75% 55% at 85% 88%,var(--c),transparent 65%),var(--a)", "140% 140%"),
    ("radial-gradient(circle at 30% 25%,var(--b),var(--a) 68%)", "170% 170%"),
    ("radial-gradient(at 15% 18%,var(--b) 0,transparent 55%),radial-gradient(at 88% 78%,var(--b) 0,transparent 50%),linear-gradient({ang}deg,var(--a),var(--c))", "160% 160%"),
    ("conic-gradient(from {ang}deg at 50% 42%,var(--a),var(--b) 35%,var(--c) 65%,var(--a))", "200% 200%"),
    ("linear-gradient({ang}deg,var(--a) 0%,var(--b) 48%,var(--c) 100%)", "220% 220%"),
    ("radial-gradient(65% 45% at 18% 12%,var(--b),transparent),radial-gradient(55% 50% at 92% 58%,var(--c),transparent),radial-gradient(75% 45% at 32% 100%,var(--b),transparent),var(--a)", "150% 150%"),
    ("radial-gradient(ellipse 90% 55% at 50% 112%,var(--b),transparent 65%),radial-gradient(ellipse 60% 40% at 80% 10%,var(--c),transparent 60%),var(--a)", "145% 145%"),
    ("radial-gradient(circle at 72% 24%,var(--b) 0,transparent 55%),linear-gradient({ang}deg,var(--a),var(--c) 70%,var(--a))", "170% 170%"),
    ("linear-gradient({ang}deg,var(--c) 0%,var(--a) 45%,var(--b) 100%)", "210% 210%"),
    ("conic-gradient(from {ang}deg at 10% 95%,var(--a),var(--b) 28%,var(--c) 56%,var(--a))", "180% 180%"),
]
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


class Gen:
    """Holds the seeded RNG, the generated CSS, and the theme-level choices every component draws from."""

    def __init__(self, seed):
        self.seed, self.r, self.css, self.n = seed, random.Random(seed), [], 0
        r = self.r
        self.palette = self._palette()
        self._type()
        self.eases = [self.ease() for _ in range(2)]
        self.vocab = [self.enter() for _ in range(r.randint(3, 5))]  # entrance moves this design "speaks"
        self.letter_kf, self.card_kf = self.enter(.4), self.enter(1.6)
        self.dur, self.stg = round(r.uniform(.5, 1.3), 2), round(r.uniform(.06, .2), 2)
        self.number_v = r.sample(["count", "odo", "ring", "echo", "ticker"], 3)
        self.head_v = r.sample(["plain", "letters", "mark", "marquee"], r.randint(2, 3))
        self.list_v = r.sample(["list", "podium", "tiles", "cloud", "ticker"], 3)
        self.chart_v = r.sample(["bars", "dots", "line", "radial", "heat"], 3)
        self.decor_v = r.sample(self.CORNER, 2) + r.sample(self.BAND + self.FULL, r.randint(1, 2))  # a corner piece always fits
        self.aligns = r.sample(["left", "left", "center", "right"], r.randint(1, 2))
        self.valigns = r.sample(["center", "center", "start", "end"], r.randint(1, 2))
        self.label_v = r.choice(["none", "index", "fraction", "line", "bullet", "slash", "bracket", "dash", "hash"])
        self._card()
        rb = random.Random(f"badge{seed}")  # its own stream: adding badges doesn't change any other part of a design
        self.badge = {"shape": rb.choice(["circle", "hexagon", "shield", "seal", "octagon", "diamond"]),
                      "ribbon": rb.choice(["notch", "flat", "swallow"]), "laurel": rb.random() < .5,
                      "pips": rb.choice(["dots", "stars", "bars"]), "ring": rb.choice(["solid", "dashed", "double"]),
                      "tilt": rb.randint(-6, 6)}
        if rb.random() < .3:  # drawn last: the picks above stay what they were for every seed
            self.badge["shape"] = rb.choice(["star", "flower"])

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
        r = self.r
        self.light = r.random() < .3  # pastel slides with dark text, otherwise deep slides with white text
        self.fg, self.inv = ("#111111", "#ffffff") if self.light else ("#ffffff", "#111111")
        self.h0, sat = r.random(), r.choice([(.25, .45), (.55, .75), (.7, .95), (.3, .9)])
        scheme, d = r.choice(["analogous", "rainbow", "golden", "duo", "mono", "triad", "split", "tetrad", "square", "pentad", "wave", "warm", "cool"]), r.uniform(.02, .12)
        shift = r.uniform(.04, .25) * self.sign()
        base_l = (.82, .92) if self.light else (.22, .42)
        out = []
        for i in range(n):
            h = self.h0 + {"analogous": i * d / 2, "rainbow": i * d, "golden": i * .382,
                           "duo": (i % 2) * .5, "mono": 0, "triad": (i % 3) / 3, "split": (0, .42, .58)[i % 3],
                           "tetrad": (0, .17, .5, .67)[i % 4], "square": (i % 4) / 4, "pentad": i * .2,
                           "wave": .12 * math.sin(i * 1.3), "warm": .97 - self.h0 + i * .03 % .14, "cool": .5 - self.h0 + i * .04 % .2}[scheme] + r.uniform(-.02, .02)
            out.append(tuple(readable(hh, r.uniform(*base_l), r.uniform(*sat), self.fg) for hh in (h, h + shift)))
        return out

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
            inner = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c["ink"]}"/>'
                     + self._t(x + w / 2, y + h / 2, d["name"], 28, head=not (self.fonts and self.fonts[0] in TEXTURED), w=700, anchor="middle", fill=c["bg"], maxw=w - 24,
                               extra=f'dominant-baseline="central" data-fs="{w - 24}"'))
        return f'{clip}<g clip-path="url(#cart)">{inner}</g>'

    def _year(self, x, y, size, anchor="middle", rotate=None, fill=None, fit=360):
        c = self.card
        paint = (f'fill="none" stroke="{c["ink"]}" stroke-width="1.6"' if c["outline"] else "")
        t = self._t(x, y, str(self.year), size, anchor=anchor, fill=fill or c["ink"],
                    extra=f'dominant-baseline="central" letter-spacing="-2" data-fs="{fit}" {paint}' + (f' transform="rotate({rotate} {x} {y})"' if rotate else ""))
        return t.replace(f'fill="{fill or c["ink"]}"', "", 1) if c["outline"] else t

    def _sticker(self, cx, cy, text):
        c, r = self.card, self.r
        n, r1, r2 = r.randint(10, 18), 40, r.uniform(30, 35)
        pts = " ".join(f"{cx + (r1 if i % 2 == 0 else r2) * math.cos(math.pi * i / n):.1f},{cy + (r1 if i % 2 == 0 else r2) * math.sin(math.pi * i / n):.1f}"
                       for i in range(2 * n))
        return (f'<g transform="rotate({r.randint(-25, 25)} {cx} {cy})"><g class=sticker>'
                f'<polygon points="{pts}" fill="#000" opacity=".18" transform="translate(2 3)"/>'
                f'<polygon points="{pts}" fill="{c["accent"]}" stroke="{c["ink"]}" stroke-width="1.5"/>'
                + self._t(cx, cy - 6, "TOP", 9, head=False, w=800, anchor="middle", extra='letter-spacing="1.8"')
                + self._t(cx, cy + 9, text, 12, w=None, anchor="middle", maxw=52) + "</g></g>")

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
        sticker = self._sticker(*spot, d["value"]) if spot else ""
        stamp = ""
        if d.get("sig"):  # the signature badge, stamped in a top corner clear of the sticker (and of the band's year column)
            right = (L == "band" or (spot[0] < W / 2 if spot and spot[1] < 150 else random.Random(f"sig{self.seed}c").random() < .5))
            x, tilt = (W - 88 if right else 8), random.Random(f"sig{self.seed}t").randint(-14, 14)
            stamp = (f'<g transform="rotate({tilt} {x + 40} 48)"><g class=stamp><svg x="{x}" y="8" width="80" height="80" viewBox="0 0 100 100" overflow="visible">'
                     f'<circle cx="50" cy="52" r="48" fill="#000" opacity=".28"/>{self.signature_body(d["sig"])}</svg></g></g>')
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
        info += self._t(210, y + 192, d["value"], 28, head=big, w=None if big else 700, maxw=156)
        if d.get("badges"):  # year cards: the rank emblems, in this design's badge style
            foot = "".join(f'<g transform="rotate({self.badge["tilt"]} {55 + k * 80} {H - 50})"><svg x="{18 + k * 80}" y="{H - 88}" width="74" height="74" '
                           f'viewBox="0 0 100 100" overflow="visible">{self.emblem_body(i, title, ic)}</svg></g>'
                           for k, (i, title, ic) in enumerate(d["badges"]))
        else:
            foot = (f'<circle cx="38" cy="{H - 38}" r="16" fill="{c["ink"]}"/>'
                    + self._t(38, H - 38, c["glyph"], 16, head=False, anchor="middle", fill=c["bg"], extra='dominant-baseline="central"'))
        cat = f"NO. {self.seed & 0xFFFFFF:06X}"
        foot += self._t(W - 22, H - 44, cat, 9, head=False, w=600, anchor="end", extra='opacity=".48" letter-spacing="1.6"')
        foot += self._t(W - 22, H - 28, c["footer"].format(y=self.year), 12, head=False, w=800, anchor="end", extra='letter-spacing="1.2"')
        keyline = f'<rect x="7" y="7" width="{W - 14}" height="{H - 14}" rx="{max(0, c["radius"] - 5)}" fill="none" stroke="{c["ink"]}" stroke-opacity=".14" stroke-width="1" pointer-events="none"/>'
        label = f"{self.year} summary: top artist {d['artists'][0]}, top song {d['songs'][0]}, {d['minutes']:,} minutes"
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" style="border-radius:{c['radius']}px" role="img" aria-label="{e(label)}">'
                f'<defs>{pat}<clipPath id=cclip><rect width="{W}" height="{H}" rx="{c["radius"]}"/></clipPath></defs>'
                f'<g clip-path="url(#cclip)"><rect width="{W}" height="{H}" fill="{c["bg"]}"/>{top}{sticker}{info}{foot}{stamp}{keyline}</g></svg>')

    def root_css(self):
        r = self.r
        bg, size = r.choice(BACKGROUNDS)
        cols = r.choice([2, 3])
        orphan = ".tiles .tile:nth-child(9):last-child{display:none}" if cols == 2 else ""
        return (f":root{{--fg:{self.fg};--inv:{self.inv};--body:{self.body_ff};--head:{self.head_ff};--small:{self.small_ff};"
                f"--lm:{self.letter_kf};--lstg:{r.randint(20, 70)}ms;"
                f"--rad:{r.choice([0, 4, 10, 20])}px;--dotr:{r.choice(['50%', '2px', '0'])};--cap:{r.choice(['round', 'butt'])};"
                f"--cols:{cols};--tr:{r.randint(-8, 8)}deg;--tks:{r.randint(15, 40)}s;"
                f"--tkd:{r.choice(['normal', 'reverse'])};--ex:{r.randint(-6, 6) / 100}em;--ey:{r.randint(-6, 6) / 100}em;"
                f"--np-r:{r.choice(['50%', '50%', '10px'])};--np-anim:{r.choice(['spin', 'bob'])};"
                f"--hw:{self.hw}}}{orphan}"
                f"section::before{{background:{bg.format(ang=r.randrange(0, 360, 15))};background-size:{size};"
                f"animation:{r.choice(['drift', 'drift', 'none'])} {r.randint(8, 25)}s ease-in-out infinite alternate}}"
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
                     f'<circle class="arc" cx=50 cy=50 r=45 pathLength=100 style="--f:{max(.02, min(1, f)) * 100:.1f}"/></svg>'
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
        bar = lambda c: f'<i class=barfill style="--p:{c / mx * 100:.0f}%" aria-hidden=true></i>'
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
                                                  for i, (lab, c) in enumerate(items[:9])) + "</div>"
        if v == "cloud":
            return "<p class=cloud>" + "".join(self.anim(lab, st(i), tag="span", style=f"font-size:{14 + 14 * c / mx:.0f}px;opacity:{.62 + .38 * c / mx:.2f}")
                                                for i, (lab, c) in enumerate(items)) + "</p>"
        if v == "ticker" and len(items) >= 3:
            row = "".join(f"<span><b>{i + start}</b> {lab} <small>{c:,}</small></span>" for i, (lab, c) in enumerate(items))
            return self.anim(f'<div class=tl><div>{row}</div><div aria-hidden=true>{row}</div></div>', st(0))
        return f"<ol class=rl{cr}>" + "".join(self.anim(f"{bar(c)}<span>{lab}</span><b>{c:,}</b>", st(i), tag="li") for i, (lab, c) in enumerate(items)) + "</ol>"

    def guess(self, options, answer, t):
        """Tap-to-guess: one button per option, the right one lights up and the deck moves on."""
        btns = "".join(f'<button{" data-ok=1" if o == answer else ""}><kbd>{"ABCD"[i] if i < 4 else i + 1}</kbd><span>{e(o)}</span></button>'
                       for i, o in enumerate(options))
        return self.anim(f'<div class=guess>{btns}</div><p class=gres>It was <b>{e(answer)}</b></p>', t)

    def emblem(self, i, title, ic, t, caption):
        """Year-recap rank badge on a slide, with its caption."""
        svg = (f'<svg viewBox="0 0 100 100" role=img aria-label="{e(title)}, rank {i + 1} of {len(METALS)}" '
               f'style="transform:rotate({self.badge["tilt"]}deg)">{self.emblem_body(i, title, ic)}</svg>')
        return self.anim(f'<span class=emb>{svg}<small>{caption}</small></span>', t)

    def emblem_body(self, i, title, ic, font=None):
        """The badge drawing in a 100x100 box: shape, ribbon, laurels and pips from this design's badge style, metal from the rank."""
        st, gid = self.badge, self.uid("bg")
        stops = METALS[i]
        grad = "".join(f'<stop offset="{k / (len(stops) - 1):.2f}" stop-color="{c}"/>' for k, c in enumerate(stops))
        poly = lambda n, r1, r2=None, off=-90: "M" + " L".join(
            f"{50 + (r1 if k % 2 == 0 or r2 is None else r2) * math.cos(math.radians(off + k * 360 / n)):.1f},"
            f"{48 + (r1 if k % 2 == 0 or r2 is None else r2) * math.sin(math.radians(off + k * 360 / n)):.1f}" for k in range(n)) + "Z"
        d = {"circle": "M50,6 A42,42 0 1 1 49.99,6Z", "hexagon": poly(6, 44), "octagon": poly(8, 44, None, -67.5),
             "seal": poly(28, 44, 39), "diamond": "M50,2 L95,48 L50,94 L5,48Z",
             "shield": "M50,4 L88,16 V48 C88,74 72,90 50,98 C28,90 12,74 12,48 V16Z", "star": poly(16, 46, 36),
             "flower": "M50,8" + "".join(  # ten petals: arcs bulging out between points on a circle
                 f" Q{50 + 54 * math.sin(math.radians(k * 36 + 18)):.1f},{48 - 54 * math.cos(math.radians(k * 36 + 18)):.1f} "
                 f"{50 + 40 * math.sin(math.radians(k * 36 + 36)):.1f},{48 - 40 * math.cos(math.radians(k * 36 + 36)):.1f}" for k in range(10)) + "Z"}[st["shape"]]
        ink = "#1d1d22"
        body = f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">{grad}</linearGradient></defs>'
        if st["laurel"]:
            for side in (-1, 1):
                for k in range(6):
                    a = math.radians(100 + k * 17)
                    x, y = 50 + side * 47 * math.cos(a - math.pi / 2 + .25), 50 + 47 * math.sin(a - math.pi / 2 + .25)
                    body += (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="2.6" ry="6" transform="rotate({side * (k * 17 + 15)} {x:.1f} {y:.1f})" '
                             f'fill="{stops[1]}" opacity=".9"/>')
        body += f'<path d="{d}" fill="url(#{gid})" stroke="{ink}" stroke-opacity=".35" stroke-width="1.5"/>'
        dash = ' stroke-dasharray="2 3"' if st["ring"] == "dashed" else ""
        body += f'<circle cx="50" cy="48" r="29" fill="none" stroke="{ink}" stroke-opacity=".3" stroke-width="1.5"{dash}/>'
        if st["ring"] == "double":
            body += f'<circle cx="50" cy="48" r="25.5" fill="none" stroke="{ink}" stroke-opacity=".2" stroke-width="1"/>'
        for k in range(len(METALS)):  # rank pips over the icon: filled up to the rank
            a = math.radians(-90 + (k - 3.5) * 11)
            x, y, on = 50 + 35 * math.cos(a), 48 + 35 * math.sin(a), k <= i
            op = ".75" if on else ".2"
            body += {"dots": f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2" fill="{ink}" opacity="{op}"/>',
                     "bars": f'<rect x="{x - 1.2:.1f}" y="{y - 2.8:.1f}" width="2.4" height="5.6" rx="1" fill="{ink}" opacity="{op}" transform="rotate({(k - 3.5) * 11:.0f} {x:.1f} {y:.1f})"/>',
                     "stars": f'<path d="M{x:.1f},{y - 2.8:.1f}L{x + .9:.1f},{y - .9:.1f}L{x + 2.8:.1f},{y:.1f}L{x + .9:.1f},{y + .9:.1f}L{x:.1f},{y + 2.8:.1f}L{x - .9:.1f},{y + .9:.1f}L{x - 2.8:.1f},{y:.1f}L{x - .9:.1f},{y - .9:.1f}Z" fill="{ink}" opacity="{op}"/>'}[st["pips"]]
        body += icon(ic, 37, 34, 26, ink, 2.2).replace('<g ', '<g opacity=".8" ', 1)
        if i >= 4:  # decal: a sparkle per rank from sapphire up, on the top-right shoulder
            body += sparkles(i - 3, 50, 48, 46, "#fff", 4, -75)
        rib = {"notch": "M2,80 H98 L93,88.5 L98,97 H2 L7,88.5Z", "flat": "M6,80 H94 Q97,80 97,83 V94 Q97,97 94,97 H6 Q3,97 3,94 V83 Q3,80 6,80Z",
               "swallow": "M0,82 L10,80 H90 L100,82 L95,89 L100,96 L90,98 H10 L0,96 L5,89Z"}[st["ribbon"]]
        body += (f'<path d="{rib}" fill="{ink}"/><text x="50" y="89.2" text-anchor="middle" dominant-baseline="middle" font-size="{min(9, 80 / (.68 * max(1, len(title)))):.1f}" '
                 f'data-fs="80" data-min="5" fill="{stops[0]}" font-family="{e(font or self.head_ff)}" font-weight="700" letter-spacing=".4">{e(title.upper())}</text>')
        return body

    def signature_body(self, st):
        """The year's one-of-one badge in a 100x100 box. Stats shape it: minutes the metal and rim teeth, genres the rosette lobes,
        albums its layered curves, artists the stars of the constellation; the seed picks rim, sigil, hues and every jitter."""
        rs = random.Random(f"sig{self.seed}")  # own stream: the rest of the design is unchanged
        mins, ng, na, nal = st["minutes"], st["genres"], st["artists"], st["albums"]
        stops, hue, ink = METALS[rank_of(mins, TIME_RANKS)], rs.randrange(360), "#1d1d22"
        gid, top, bot = self.uid("sg"), self.uid("sg"), self.uid("sg")
        grad = "".join(f'<stop offset="{k / (len(stops) - 1):.2f}" stop-color="{c}"/>' for k, c in enumerate(stops))
        pt = lambda r, a: f"{50 + r * math.cos(a):.2f},{50 + r * math.sin(a):.2f}"
        n, off = 20 + min(40, mins // 2000), rs.uniform(0, math.pi)
        rim = rs.choice(["scallop", "gear", "sun", "bead"])
        step = 2 * math.pi / n
        if rim == "bead":
            edge = f'<circle cx="50" cy="50" r="46.5" fill="url(#{gid})"/>' + "".join(
                '<circle cx="{}" cy="{}" r="1.7" fill="url(#{})"/>'.format(*pt(47, off + j * step).split(","), gid) for j in range(n))
        else:
            hi, lo, prof = {"scallop": (49, 46.5, (0, .5)), "sun": (49.5, 45, (0, .5)), "gear": (49, 46, (0, .45, .5, .95))}[rim]
            ring = [hi, lo] if len(prof) == 2 else [hi, hi, lo, lo]
            edge = f'<path d="M{" L".join(pt(ring[i], off + (j + f) * step) for j in range(n) for i, f in enumerate(prof))}Z" fill="url(#{gid})"/>'
        body = (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">{grad}</linearGradient>'
                f'<path id="{top}" d="M10,50 A40,40 0 0 1 90,50"/><path id="{bot}" d="M5.5,50 A44.5,44.5 0 0 0 94.5,50"/></defs>'
                f'<g stroke="{ink}" stroke-opacity=".35" stroke-width="1">{edge}</g>'
                f'<circle cx="50" cy="50" r="38.6" fill="none" stroke="{ink}" stroke-opacity=".4" stroke-width=".8"/>')
        # guilloche rosette: one lobe per genre, one layered curve per doubling of albums
        k, m = max(3, min(16, ng)), max(2, min(8, math.ceil(math.log2(nal + 1))))
        b, q = rs.uniform(.5, 2.5), rs.choice([2, 3])
        curves = ""
        for j in range(m):
            rot = j * 2 * math.pi / k / m
            curves += "M" + " L".join(pt(20 + 7 * math.sin(k * (a - rot)) + b * math.sin(q * k * (a - rot)), a)
                                      for a in (i * math.pi / 120 for i in range(240))) + "Z"
        body += (f'<g class=gl><path d="{curves}" fill="none" stroke="hsl({hue} 55% 28%)" stroke-opacity=".55" stroke-width=".45"/>'
                 f'<circle cx="50" cy="50" r="30.5" fill="none" stroke="{ink}" stroke-opacity=".25" stroke-width=".5" stroke-dasharray=".6 1.2"/></g>')
        # constellation: a star per ~artist^2, joined in order around the band
        stars = sorted((rs.uniform(0, 2 * math.pi), rs.uniform(32.5, 36.5), rs.uniform(.5, 1.3)) for _ in range(max(4, min(36, round(na ** .5)))))
        body += (f'<path d="M{" L".join(pt(r, a) for a, r, _ in stars)}" fill="none" stroke="{ink}" stroke-opacity=".35" stroke-width=".35"/>'
                 + "".join('<circle cx="{}" cy="{}" r="{:.2f}" fill="{}" opacity=".7"/>'.format(*pt(r, a).split(","), z, ink) for a, r, z in stars))
        # the sigil on its seal
        sig = SIGILS[rs.choice(sorted(SIGILS))]
        body += (f'<circle cx="50" cy="50" r="11.5" fill="{ink}"/><circle cx="50" cy="50" r="9.8" fill="none" stroke="hsl({hue} 80% 72%)" stroke-opacity=".5" stroke-width=".5"/>'
                 f'<path d="{sig}" fill="hsl({hue} 85% 74%)" fill-rule="evenodd" transform="translate(41.6 41.6) scale(.7)"/>')
        tl = f"{st['year']} · {mins:,} MIN"
        bl = f"{ng} GENRES · {na:,} ARTISTS · {nal:,} ALBUMS"
        txt = lambda pid, t, fs: (f'<text font-size="{fs:.2f}" font-family="{e(self.head_ff)}" font-weight="700" letter-spacing=".5" fill="{ink}" fill-opacity=".8" '
                                  f'text-anchor="middle"><textPath href="#{pid}" startOffset="50%">{e(t)}</textPath></text>')
        return body + txt(top, tl, min(5.2, 100 / (.75 * len(tl)))) + txt(bot, bl, min(4.6, 118 / (.75 * len(bl))))

    def signature(self, st, t):
        """The badge on its slide: it spins in like a GitHub achievement, and again on hover."""
        # the guilloche turns slowly forever: as a <g> inside the SVG, Firefox redraws the whole badge every frame (see decor()),
        # so the slide stacks it as its own <svg>, a plain element every engine can rotate on the compositor
        body = self.signature_body(st)
        i = body.index("<g class=gl>")
        j = body.index("</g>", i) + 4
        lay = lambda inner, cls="": f'<svg{cls} viewBox="0 0 100 100" aria-hidden=true>{inner}</svg>'
        svg = (f'<svg viewBox="0 0 100 100" role=img aria-label="Your {e(st["year"])} signature badge">{body[:i]}</svg>'
               + lay(body[i + 12:j - 4], " class=gl") + lay(body[j:]))
        return self.anim(f'<div class=sig><div class=coin>{svg}</div><i class=shine></i></div>', t)

    def achievements(self, items, t):
        """GitHub-style badge grid: a coloured disc with its icon, a metal ring for the tier, an x2/x3 tag."""
        cells = ""
        for k, (name, hue, ic, tier, cap) in enumerate(items):
            gid, rid = self.uid("ag"), self.uid("ar")
            tname, stops = TIERS[tier]
            grad = lambda: "".join(f'<stop offset="{j / (len(stops) - 1):.2f}" stop-color="{c}"/>' for j, c in enumerate(stops))
            tag = f'<i style="background:linear-gradient(135deg,{",".join(stops)})">{tname}</i>' if tier else ""
            svg = (f'<svg viewBox="0 0 64 64" aria-hidden=true><defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
                   f'<stop offset="0" stop-color="hsl({hue} 75% 64%)"/><stop offset="1" stop-color="hsl({hue + 25} 70% 38%)"/></linearGradient>'
                   f'<linearGradient id="{rid}" x1="0" y1="0" x2="1" y2="1">{grad()}</linearGradient></defs>'
                   f'<circle cx="32" cy="32" r="28" fill="url(#{gid})" stroke="url(#{rid})" stroke-width="{4 + (tier >= 3)}"/>'
                   f'<circle cx="32" cy="32" r="22" fill="none" stroke="#fff" stroke-opacity=".25"/>{icon(ic, 19, 19, 26, "#fff", 2.2)}'
                   f'{sparkles(tier - 2, 32, 32, 30, stops[0], 3.4) if tier >= 3 else ""}</svg>')
            cells += self.anim(f'<span>{svg}{tag}</span><b>{e(name)}</b><small>{e(cap)}</small>', t + k * .08,
                               cls="ach holo" if tier == len(TIERS) - 1 else "ach")
        return f"<div class=achs>{cells}</div>"

    def chart(self, values, labels, t):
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
        return self.anim(f'<div role=img aria-label="{e(", ".join(f"{l}: {x}" for x, l in zip(values, labels) if l))}">{inner}</div>', t)

    # ---- decorations: composed pieces at a corner or along an edge, never a scatter across the text ----
    CORNER = ["blob", "rings", "vinyl", "contours", "sunburst", "orbit", "halftone", "sparkle", "spiro", "rose", "lissajous"]
    BAND = ["waves", "eq", "waveform", "staff", "piano", "ridges"]
    FULL = ["grid", "lines", "confetti"]

    def decors(self, b, n):
        """n decorations for one slide, each in its own spot (two corners, a corner and a band, ...)."""
        out, spots = "", ["tl", "tr", "bl", "br", "top", "bottom", "full"]
        for k in self.r.sample(self.decor_v, min(n, len(self.decor_v))):
            fits = [x for x in spots if (x == "full") == (k in self.FULL) and (x in ("top", "bottom")) == (k in self.BAND)]
            if not fits:
                continue
            spot = self.r.choice(fits)
            spots.remove(spot)
            out += self.decor(k, b, spot)
        return out

    def decor(self, k, b, spot):
        r = self.r
        line = lambda w=1.2, op=.25: f'fill="none" stroke="var(--fg)" stroke-width="{w}" vector-effect="non-scaling-stroke" opacity="{op:.2f}"'
        vb, body = "0 0 100 100", ""
        if k == "blob":  # one soft organic shape with an offset outline
            harm = [(h, r.uniform(.04, .14), r.uniform(0, 6.3)) for h in (2, 3, 5)]
            shape = lambda R, ph=0: smooth([(50 + R * (1 + sum(a * math.sin(h * t + p + ph) for h, a, p in harm)) * math.cos(t),
                                             50 + R * (1 + sum(a * math.sin(h * t + p + ph) for h, a, p in harm)) * math.sin(t))
                                            for t in (i / 12 * 2 * math.pi for i in range(12))], True)
            body = f'<path d="{shape(34)}" fill="var(--fg)" opacity="{self.f(.07, .12)}"/><path d="{shape(40, .6)}" {line(1.5, .3)}/>'
        elif k == "rings":  # concentric, geometric spacing, one dashed, one bead
            q, R = r.uniform(1.15, 1.35), r.uniform(6, 10)
            for i in range(r.randint(5, 8)):
                dash = ' stroke-dasharray="2 5"' if i == 2 else ""
                body += f'<circle cx="50" cy="50" r="{R:.1f}" {line(1, .3 - i * .025)}{dash}/>'
                R *= q
            t = r.uniform(0, 6.3)
            R0 = 6 * q ** 3
            body += f'<circle cx="{50 + R0 * math.cos(t):.1f}" cy="{50 + R0 * math.sin(t):.1f}" r="2" fill="var(--fg)" opacity=".5"/>'
        elif k == "vinyl":  # grooves, a label, a sheen
            body = "".join(f'<circle cx="50" cy="50" r="{x / 2:.1f}" {line(.8, .12 if x % 6 else .2)}/>' for x in range(36, 97, 3))
            body += (f'<circle cx="50" cy="50" r="15" fill="var(--fg)" opacity=".16"/><circle cx="50" cy="50" r="1.4" fill="var(--fg)" opacity=".5"/>'
                     f'<path d="M50,3 A47,47 0 0 1 83,17" fill="none" stroke="var(--fg)" stroke-width="12" stroke-linecap="round" opacity=".05"/>')
        elif k == "contours":  # topographic rings around one summit
            harm = [(h, r.uniform(0, .12), r.uniform(0, 6.3)) for h in (2, 3, 5)]
            for j in range(1, r.randint(7, 11)):
                R = j * 5.2
                pts = [(50 + R * (1 + sum(a * math.sin(h * t + p + j * .25) for h, a, p in harm)) * math.cos(t),
                        50 + R * (1 + sum(a * math.sin(h * t + p + j * .25) for h, a, p in harm)) * math.sin(t))
                       for t in (i / 16 * 2 * math.pi for i in range(16))]
                body += f'<path d="{smooth(pts, True)}" {line(1, .3 - j * .02)}/>'
        elif k == "sunburst":  # alternating rays from the centre
            n = r.choice([16, 20, 24, 32])
            for i in range(0, n, 2):
                a0, a1 = i / n * 2 * math.pi, (i + 1) / n * 2 * math.pi
                body += f'M50,50L{50 + 75 * math.cos(a0):.1f},{50 + 75 * math.sin(a0):.1f}L{50 + 75 * math.cos(a1):.1f},{50 + 75 * math.sin(a1):.1f}Z'
            body = f'<path d="{body}" fill="var(--fg)" opacity="{self.f(.05, .09)}"/><circle cx="50" cy="50" r="9" fill="var(--fg)" opacity=".14"/>'
        elif k == "orbit":  # tilted ellipses with a planet or two
            tilt = r.randint(-35, 35)
            for i in range(r.randint(3, 5)):
                rx = 16 + i * 9
                body += f'<ellipse cx="50" cy="50" rx="{rx}" ry="{rx * .42:.1f}" {line(1, .28 - i * .03)}/>'
                if r.random() < .5:
                    t = r.uniform(0, 6.3)
                    body += f'<circle cx="{50 + rx * math.cos(t):.1f}" cy="{50 + rx * .42 * math.sin(t):.1f}" r="{r.uniform(1.2, 2.6):.1f}" fill="var(--fg)" opacity=".45"/>'
            body = f'<g transform="rotate({tilt} 50 50)">{body}<circle cx="50" cy="50" r="6" fill="var(--fg)" opacity=".2"/></g>'
        elif k == "halftone":  # a dot disc fading out from the centre
            sp = r.choice([4, 5])
            for y in range(sp // 2, 100, sp):
                for x in range(sp // 2, 100, sp):
                    rad = (1 - math.hypot(x - 50, y - 50) / 48) * sp * .42
                    if rad > .25:
                        body += f'<circle cx="{x}" cy="{y}" r="{rad:.2f}"/>'
            body = f'<g fill="var(--fg)" opacity="{self.f(.12, .18)}">{body}</g>'
        elif k == "sparkle":  # a small cluster, one big and a few small
            for i in range(r.randint(3, 5)):
                x, y = (50, 50) if not i else (50 + r.uniform(-30, 30), 50 + r.uniform(-30, 30))
                sz, q = (r.uniform(14, 20) if not i else r.uniform(3, 7)), .16
                body += (f'<path d="M{x:.1f},{y - sz:.1f}Q{x:.1f},{y:.1f} {x + sz:.1f},{y:.1f}Q{x:.1f},{y:.1f} {x:.1f},{y + sz:.1f}'
                         f'Q{x:.1f},{y:.1f} {x - sz:.1f},{y:.1f}Q{x:.1f},{y:.1f} {x:.1f},{y - sz:.1f}Z" fill="var(--fg)" opacity="{.22 if not i else .3}"/>')
        elif k == "spiro":  # a spirograph: a wheel rolling inside a ring, traced until the loop closes
            R, q = r.choice([(5, 3), (7, 2), (8, 3), (7, 4), (9, 4), (11, 4)])  # coprime: q laps, R lobes... closes after q turns
            d, s_ = r.uniform(.5, 1.1), 44 / (R - q + q * 1.1)
            pts = [(50 + s_ * ((R - q) * math.cos(t) + d * q * math.cos((R - q) / q * t)),
                    50 + s_ * ((R - q) * math.sin(t) - d * q * math.sin((R - q) / q * t))) for t in (i * q * 2 * math.pi / CURVE_N for i in range(CURVE_N))]
            body = f'<path d="M{" L".join(f"{x:.1f},{y:.1f}" for x, y in pts)}Z" {line(1, .3)}/>'
        elif k == "rose":  # a rose curve: filled petals with an outline
            n = r.choice([3, 4, 5, 6, 7])
            k_ = n if n % 2 else n / 2  # odd k draws k petals, even k draws 2k: keep the count at n either way
            pts = [(50 + 42 * math.cos(k_ * t) * math.cos(t), 50 + 42 * math.cos(k_ * t) * math.sin(t)) for t in (i * math.pi * (1 if n % 2 else 2) / CURVE_N for i in range(CURVE_N))]
            dd = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z"
            body = (f'<g transform="rotate({r.randint(0, 90)} 50 50)"><path d="{dd}" fill="var(--fg)" fill-rule="nonzero" opacity="{self.f(.06, .1)}"/>'
                    f'<path d="{dd}" {line(1, .3)}/><circle cx="50" cy="50" r="4" fill="var(--fg)" opacity=".3"/></g>')
        elif k == "lissajous":  # an oscilloscope trace, with fading afterimages
            fa, fb = r.choice([(3, 2), (5, 4), (3, 4), (5, 6), (1, 2), (5, 2)])
            ph = r.uniform(0, math.pi)
            for j in range(3):
                pts = [(50 + 42 * math.sin(fa * t + ph + j * .12), 50 + 42 * math.sin(fb * t)) for t in (i * 2 * math.pi / CURVE_N for i in range(CURVE_N))]
                body += f'<path d="M{" L".join(f"{x:.1f},{y:.1f}" for x, y in pts)}Z" {line(1.4 - j * .3, .34 - j * .1)}/>'
        elif k in self.BAND:  # a strip along the top or bottom edge, drawn bottom-up
            vb, wv = "0 0 200 50", [(r.uniform(.5, 3), r.uniform(0, 6.3), r.uniform(.3, 1)) for _ in range(3)]
            noise = lambda x: sum(a * math.sin(f * x / 200 * 2 * math.pi + p) for f, p, a in wv) / sum(a for *_, a in wv)
            if k == "waves":
                for j in range(r.randint(4, 7)):
                    pts = [(x, 30 + j * 3.5 + 7 * noise(x + j * 9)) for x in range(-10, 211, 15)]
                    body += f'<path d="{smooth(pts)}" {line(1.2, .32 - j * .04)}/>'
            elif k == "eq":
                n = r.choice([24, 32, 40])
                w = 200 / n
                for i in range(n):
                    h = 6 + 34 * (noise(i * w) + 1) / 2
                    body += f'<rect x="{i * w + w * .2:.1f}" y="{50 - h:.1f}" width="{w * .6:.1f}" height="{h:.1f}" rx="{w * .3:.1f}"/>'
                body = f'<g fill="var(--fg)" opacity="{self.f(.1, .16)}">{body}</g>'
            elif k == "waveform":
                for x in range(2, 200, 3):
                    h = (1.5 + 12 * abs(noise(x * 3))) * math.sin(math.pi * x / 200) ** .5
                    body += f'M{x},{32 - h:.1f}V{32 + h:.1f}'
                body = f'<path d="{body}" stroke="var(--fg)" stroke-width="2" stroke-linecap="round" vector-effect="non-scaling-stroke" opacity="{self.f(.18, .26)}"/>'
            elif k == "piano":  # a keyboard along the edge, a few keys held down
                n = r.choice([21, 28, 35])
                w, held = 200 / n, set(r.sample(range(n), r.randint(2, 4)))
                for i in range(n):
                    body += f'<rect x="{i * w:.1f}" y="18" width="{w:.1f}" height="32" {line(1, .3)}/>'
                    if i in held:
                        body += f'<rect x="{i * w:.1f}" y="18" width="{w:.1f}" height="32" fill="var(--fg)" opacity=".12"/>'
                    if i % 7 not in (2, 6):  # black keys after C D F G A
                        body += f'<rect x="{(i + 1) * w - w * .3:.1f}" y="18" width="{w * .6:.1f}" height="19" fill="var(--fg)" opacity=".28"/>'
            elif k == "ridges":  # layered hills, nearer ones darker
                for j in range(r.randint(3, 4)):
                    pts = [(x, 14 + j * 8 + 10 * noise(x * (1.5 + j * .7) + j * 40)) for x in range(-10, 211, 20)]
                    body += f'<path d="{smooth(pts)} L210,50 L-10,50Z" fill="var(--fg)" opacity="{.05 + j * .03:.2f}"/>'
            else:  # staff: five lines that sway, a few notes riding them
                bend = lambda x: 4 * noise(x)
                for j in range(5):
                    body += f'<path d="{smooth([(x, 18 + j * 4 + bend(x)) for x in range(-10, 211, 20)])}" {line(1, .26)}/>'
                for x in sorted(r.sample(range(20, 190, 12), r.randint(4, 7))):
                    step = r.randint(0, 8)
                    y = 34 - step * 2 + bend(x)
                    up = step < 4
                    body += (f'<ellipse cx="{x}" cy="{y:.1f}" rx="2.6" ry="1.8" transform="rotate(-20 {x} {y:.1f})" fill="var(--fg)" opacity=".35"/>'
                             f'<path d="M{x + (2.3 if up else -2.3):.1f},{y:.1f}V{y + (-13 if up else 13):.1f}" {line(1.2, .35)}/>')
            if spot == "top":
                body = f'<g transform="matrix(1 0 0 -1 0 50)">{body}</g>'
        else:  # full-bleed textures, faded out where the text sits
            if k == "grid":
                gap = r.choice([5, 6, 8])
                body = (f'<defs><pattern id="gp" width="{gap}" height="{gap}" patternUnits="userSpaceOnUse">'
                        f'<circle cx="{gap / 2:g}" cy="{gap / 2:g}" r=".34" fill="var(--fg)" opacity=".22"/></pattern></defs>'
                        f'<rect width="100" height="100" fill="url(#gp)"/>')
            elif k == "confetti":  # small shapes tossed around, every one at its own angle
                for _ in range(r.randint(50, 80)):
                    x, y, a, z = r.uniform(0, 100), r.uniform(0, 100), r.randint(0, 180), r.uniform(.8, 1.6)
                    body += r.choice([f'<rect x="{x - z:.1f}" y="{y - z / 3:.1f}" width="{z * 2:.1f}" height="{z * .7:.1f}" transform="rotate({a} {x:.1f} {y:.1f})"/>',
                                      f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{z * .5:.1f}"/>',
                                      f'<path d="M{x:.1f},{y - z:.1f}l{z:.1f},{z * 1.7:.1f}h{-2 * z:.1f}Z" transform="rotate({a} {x:.1f} {y:.1f})"/>'])
                body = f'<g fill="var(--fg)" opacity=".2">{body}</g>'
            else:
                ang, gap = r.choice([30, 45, 60, 120, 135, 150]), r.uniform(2.5, 4)
                body = (f'<g transform="rotate({ang} 50 50)" {line(1, .18)}>'
                        + "".join(f'<path d="M-50,{y:.1f}H150"/>' for y in [i * gap - 50 for i in range(int(200 / gap))]) + "</g>")
            body = ('<defs><radialGradient id="f" gradientUnits="userSpaceOnUse" cx="50" cy="50" r="50"><stop offset=".45" stop-color="#000"/>'
                    '<stop offset="1" stop-color="#fff"/></radialGradient><mask id="m"><rect width="100" height="100" fill="url(#f)"/></mask></defs>'
                    f'<g mask="url(#m)">{body}</g>')
        # an <img>, not inline SVG: every browser rasterizes an image once and then just moves it, while Firefox
        # redraws animated inline SVG every frame (the stutter on phones)
        body = body.replace("var(--fg)", self.fg).replace("var(--b)", b)
        fit = "slice" if spot == "full" or k in self.BAND else "meet"
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" preserveAspectRatio="xMidYMid {fit}">{body}</svg>'
        return (f'<img class="decor {spot}" alt="" src="{svg_uri(svg)}" '
                f'style="animation:{self.ambient(.4, False) if spot in ("top", "bottom", "full") else self.ambient()}">')

    def layout(self):
        return f"--al:{self.r.choice(self.aligns)};--va:{self.r.choice(self.valigns)}"


CSS = """
html{-webkit-tap-highlight-color:transparent;scroll-snap-type:y mandatory;scroll-behavior:smooth}
body{margin:0;font:17px/1.45 var(--body);color:var(--fg);background:#0c0c0f;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
section{position:relative;overflow:hidden;min-height:100vh;min-height:100dvh;scroll-snap-align:start;display:grid;grid-template-columns:minmax(0,1fr);justify-items:center;align-items:var(--va);
  padding:calc(76px + env(safe-area-inset-top)) calc(44px + env(safe-area-inset-right)) calc(122px + env(safe-area-inset-bottom)) calc(44px + env(safe-area-inset-left));box-sizing:border-box;
  background:var(--a);--c:color-mix(in srgb,var(--b) 35%,var(--a));
  --glass:color-mix(in srgb,var(--fg) 8%,transparent);--glass-hi:color-mix(in srgb,var(--fg) 14%,transparent);
  --hair:color-mix(in srgb,var(--fg) 16%,transparent);--hair-hi:color-mix(in srgb,var(--fg) 30%,transparent);
  --muted:color-mix(in srgb,var(--fg) 72%,transparent);
  box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--fg) 6%,transparent)}
/* drifting atmospheric canvas + subtle analog paper/film grain + hairline editorial poster frame */
section::before{content:"";position:absolute;inset:-16%;z-index:0}
section::after{content:"";position:absolute;inset:0;z-index:0;pointer-events:none;
  background:
    linear-gradient(var(--hair),var(--hair)) 18px 18px/14px 1px no-repeat,
    linear-gradient(var(--hair),var(--hair)) 18px 18px/1px 14px no-repeat,
    linear-gradient(var(--hair),var(--hair)) calc(100% - 18px) 18px/14px 1px no-repeat,
    linear-gradient(var(--hair),var(--hair)) calc(100% - 18px) 18px/1px 14px no-repeat,
    linear-gradient(var(--hair),var(--hair)) 18px calc(100% - 18px)/14px 1px no-repeat,
    linear-gradient(var(--hair),var(--hair)) 18px calc(100% - 18px)/1px 14px no-repeat,
    linear-gradient(var(--hair),var(--hair)) calc(100% - 18px) calc(100% - 18px)/14px 1px no-repeat,
    linear-gradient(var(--hair),var(--hair)) calc(100% - 18px) calc(100% - 18px)/1px 14px no-repeat,
    url(""" + f'"{GRAIN_URI}"' + """);
  background-size:14px 1px,1px 14px,14px 1px,1px 14px,14px 1px,1px 14px,14px 1px,1px 14px,160px 160px;
  opacity:.72;mix-blend-mode:soft-light}
@keyframes drift{from{transform:translate(-4%,-4%) scale(1.02)}to{transform:translate(4%,4%) scale(1.05)}}
.bg{position:absolute;inset:-14%;width:128%;height:128%;object-fit:cover;filter:blur(42px) saturate(1.5);opacity:0;mix-blend-mode:soft-light;transition:opacity 1.5s;z-index:0}
.in .bg{opacity:.75}
section:not(.in),section:not(.in) *,section:not(.in)::before{animation-play-state:paused!important}
.decor{position:absolute;pointer-events:none;z-index:0;opacity:.82}.decor.full{inset:-5%;width:110%;height:110%}
.decor.tl,.decor.tr,.decor.bl,.decor.br{width:min(94vmin,620px);height:min(94vmin,620px)}
.tl{left:0;top:0;translate:-38% -38%}.tr{right:0;top:0;translate:38% -38%}.bl{left:0;bottom:0;translate:-38% 38%}.br{right:0;bottom:0;translate:38% 38%}
.decor.top,.decor.bottom{left:-5%;width:110%;height:min(32vmin,240px)}.decor.top{top:-14px}.decor.bottom{bottom:-14px}
section>div{position:relative;z-index:1;max-width:620px;width:100%;text-align:var(--al)}
.a{opacity:0}.in .a{animation:var(--m) var(--d) var(--e) var(--t) both}
h1,.big{font-size:max(26px,calc(clamp(42px,10.5vw,90px) * var(--hk,1)));margin:.16em 0 .12em;transform-origin:var(--al) 50%;letter-spacing:-.025em;font-variant-numeric:tabular-nums}.fit *{animation:none!important}
small{opacity:.85}
/* editorial kicker label */
.lbl{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;margin-bottom:.6em;border-radius:999px;
  background:var(--glass);border:1px solid var(--hair);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);
  color:var(--fg);font-size:11px!important;line-height:1.2;letter-spacing:.14em!important;font-variant-numeric:tabular-nums}
.lbl b{font-weight:700;opacity:.68}
.ln{display:inline-block;width:1.4em;height:1.5px;background:currentColor;vertical-align:middle;margin-right:.2em;opacity:.7}
.sub{color:var(--muted);font-size:15.5px;line-height:1.48}em{color:var(--muted);font-style:normal;margin-left:.45em;font-size:.9em}p{margin:.42em 0}
/* number variants */
.odo{display:inline-block;height:1em;line-height:1;overflow:hidden;vertical-align:top;font-variant-numeric:tabular-nums;-webkit-text-stroke:0;color:var(--fg)}
.odo>span{display:block;transform:translateY(calc(var(--d) * -1em))}
.in .odo>span{animation:odo calc(var(--d) * .12s + .8s) var(--e) calc(var(--t) + var(--i) * 90ms) both}@keyframes odo{from{transform:translateY(0)}}
.ringwrap{position:relative;width:min(76vw,320px,42svh);aspect-ratio:1;display:inline-grid;place-items:center;margin:.4em 0}
.ring{position:absolute;inset:0;transform:rotate(-90deg);filter:drop-shadow(0 0 18px color-mix(in srgb,var(--fg) 18%,transparent))}.ring circle{fill:none;stroke-width:5.5;stroke-linecap:var(--cap)}
.ring .track{stroke:var(--hair)}.ring .arc{stroke:var(--fg);stroke-dasharray:100;stroke-dashoffset:calc(100 - var(--f))}
.in .ring .arc{animation:ring 1.8s var(--e) var(--t) both}@keyframes ring{from{stroke-dashoffset:100}}
.ringwrap h1{font-size:clamp(32px,11.5vw,66px);position:relative;margin:0}
.echowrap{position:relative;display:inline-block}.echo{position:absolute;left:0;top:0;margin:.16em 0 .12em;color:transparent;
  -webkit-text-stroke:1px color-mix(in srgb,var(--fg) 42%,transparent);text-shadow:none;translate:calc(var(--k) * var(--ex)) calc(var(--k) * var(--ey))}
.echowrap h1{position:relative}
.tkwrap{position:relative}.tk{position:absolute;left:-40vw;right:-40vw;top:50%;translate:0 -50%;rotate:var(--tr);white-space:nowrap;overflow:hidden;
  opacity:.1;font-size:clamp(48px,14vw,116px);pointer-events:none;text-shadow:none}
.tk>span{display:inline-block;animation:tick var(--tks) linear infinite var(--tkd)}@keyframes tick{to{transform:translateX(-100%)}}
.tkwrap h1{position:relative}
/* headline variants */
.w{display:inline-block;white-space:nowrap}.l{display:inline-block}
.in .l{animation:var(--lm) var(--d) var(--e) calc(var(--t) + var(--o) * var(--lstg)) both}
.mark{background:linear-gradient(var(--fg),var(--fg)) no-repeat;background-size:100% 100%;color:var(--a);-webkit-text-stroke:0;text-shadow:none;
  padding:.04em .22em .08em;border-radius:10px;-webkit-box-decoration-break:clone;box-decoration-break:clone;box-shadow:0 8px 24px color-mix(in srgb,var(--inv) 25%,transparent)}
.in .mark{animation:mark .9s var(--e) calc(var(--t) + .25s) both}@keyframes mark{from{background-size:0% 100%;color:var(--fg)}}
/* list variants: glass & proportional data bars */
.rl{padding:0;list-style:none;counter-reset:n;text-align:left;margin:1.1em 0;border-top:1px solid var(--hair)}
.rl li{position:relative;counter-increment:n;display:flex;align-items:center;gap:.7em;padding:.52em .6em;overflow:hidden;
  border-bottom:1px solid var(--hair);font-size:15.5px;transition:background .2s}
.rl li>i.barfill{position:absolute;inset:0 auto 0 0;width:var(--p,0%);background:linear-gradient(90deg,var(--glass),var(--glass-hi));
  pointer-events:none;z-index:0;transform-origin:left}
.in .rl li>i.barfill{animation:barin .9s var(--e) calc(var(--t) + .12s) both}@keyframes barin{from{transform:scaleX(0)}}
.rl li::before{position:relative;z-index:1;content:counter(n,decimal-leading-zero);color:var(--muted);width:1.6em;flex:none;font-size:12px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:.04em}
.rl li>span{position:relative;z-index:1;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500}
.rl li>b{position:relative;z-index:1;font-size:13.5px;font-weight:700;font-variant-numeric:tabular-nums;padding:2px 8px;border-radius:99px;background:var(--glass);border:1px solid var(--hair)}
.podium{display:flex;align-items:flex-end;gap:10px;height:240px;margin:1.4em 0 1em}
.pod{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;text-align:center}
.pod>span{font-weight:700;font-size:13.5px;line-height:1.22;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;padding:0 2px 8px}.pod>span em{display:none}
.pod i{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;
  background:linear-gradient(180deg,color-mix(in srgb,var(--fg) 22%,transparent),color-mix(in srgb,var(--fg) 5%,transparent));
  border:1px solid var(--hair-hi);border-top:3px solid var(--fg);border-bottom:0;
  backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  color:var(--fg);border-radius:max(6px,var(--rad)) max(6px,var(--rad)) 0 0;font:normal 800 34px/1 var(--small);
  box-shadow:inset 0 14px 28px color-mix(in srgb,var(--fg) 8%,transparent)}
.pod i.lead{background:linear-gradient(180deg,color-mix(in srgb,var(--fg) 92%,transparent),color-mix(in srgb,var(--fg) 76%,transparent));color:var(--a);border-color:var(--fg);box-shadow:0 12px 32px color-mix(in srgb,var(--inv) 30%,transparent)}
.pod i b{font-weight:800;letter-spacing:-.03em}.pod i small{font:700 11px/1.2 var(--body);padding:3px 8px;border-radius:99px;background:color-mix(in srgb,currentColor 14%,transparent);font-variant-numeric:tabular-nums;letter-spacing:.02em}
.tiles{display:grid;grid-template-columns:repeat(var(--cols),minmax(0,1fr));gap:9px;margin:1.1em 0;text-align:left}
.tile{position:relative;overflow:hidden;border:1px solid var(--hair);border-top-color:var(--hair-hi);
  background:linear-gradient(160deg,var(--glass-hi),var(--glass));backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border-radius:max(8px,var(--rad));padding:13px 12px 12px;min-width:0;box-shadow:0 8px 20px color-mix(in srgb,var(--inv) 14%,transparent)}
.tile b{position:absolute;top:6px;right:10px;font:800 28px/1 var(--small);opacity:.22;font-variant-numeric:tabular-nums}
.tile span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:700;font-size:15px;padding-right:26px;margin-bottom:4px}
.tile small{display:inline-block;font-size:11.5px;font-weight:600;color:var(--muted);font-variant-numeric:tabular-nums}
.cloud{display:flex;flex-wrap:wrap;gap:8px;justify-content:var(--al);margin:1.1em 0}.cloud em{display:none}
.cloud>.a{display:inline-flex;align-items:center;padding:.24em .68em;border-radius:999px;background:var(--glass);border:1px solid var(--hair);
  backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);font-weight:700;line-height:1.25}
.tl{overflow:hidden;white-space:nowrap;margin:1.2em -44px;padding:14px 0;font-size:21px;
  border-top:1px solid var(--hair);border-bottom:1px solid var(--hair);background:var(--glass);
  backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);
  mask-image:linear-gradient(90deg,transparent,#000 10%,#000 90%,transparent)}
.tl>div{display:inline-block;animation:tick var(--tks) linear infinite var(--tkd)}.tl span{margin-right:1.6em}.tl b{opacity:.55;font-size:.82em;margin-right:.35em;font-variant-numeric:tabular-nums}.tl small{font-size:.66em;opacity:.7;margin-left:.38em;font-variant-numeric:tabular-nums}
/* chart variants: tracked, peak-highlighted */
.bars{display:flex;gap:clamp(4px,1.2vw,10px);height:164px;align-items:flex-end;margin:1.2em 0}
.bar{position:relative;flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center}
.bar .trk{width:100%;flex:1;display:flex;align-items:flex-end;background:color-mix(in srgb,var(--fg) 7%,transparent);border-radius:max(4px,min(var(--rad),9px));overflow:hidden;border:1px solid color-mix(in srgb,var(--fg) 10%,transparent)}
.bar i{display:block;width:100%;background:color-mix(in srgb,var(--fg) 48%,transparent);border-radius:min(var(--rad),7px) min(var(--rad),7px) 0 0;transform-origin:bottom}
.bar.pk i{background:var(--fg);box-shadow:0 0 18px color-mix(in srgb,var(--fg) 35%,transparent)}.bar.pk span{opacity:1;font-weight:700}
.bar span,.dcol span,.heat span,.labels span{font-size:11.5px;line-height:1.2;height:1.3em;margin-top:7px;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}
.in .bars,.in .dots,.in .heat{animation:wipe 1.1s var(--e) var(--t) both}@keyframes wipe{from{clip-path:var(--wipe)}to{clip-path:inset(0 0 0 0)}}
.dots{display:flex;gap:clamp(4px,1.2vw,10px);height:164px;margin:1.2em 0}
.dcol{position:relative;flex:1;display:flex;flex-direction:column-reverse;align-items:center;gap:5px}
.dcol i{width:min(18px,76%);aspect-ratio:1;border-radius:var(--dotr);background:color-mix(in srgb,var(--fg) 50%,transparent)}
.dcol.pk i{background:var(--fg);box-shadow:0 0 10px color-mix(in srgb,var(--fg) 35%,transparent)}.dcol.pk span{opacity:1;font-weight:700}
.heat{display:flex;gap:3px;margin:1.2em 0}.heat>div{flex:1;min-width:0;text-align:center}
.heat i{display:block;height:56px;background:var(--fg);border-radius:min(max(3px,var(--rad)),12px);border:1px solid color-mix(in srgb,var(--fg) 14%,transparent)}
.heat>div.pk i{box-shadow:0 0 0 1.5px var(--fg)}.heat span{display:inline-block;overflow:visible}
.lc{width:100%;height:152px;margin-top:1.1em;overflow:visible}
.lc .gridline{stroke:var(--hair);stroke-width:1;stroke-dasharray:2 3;vector-effect:non-scaling-stroke}
.lc .area{fill:color-mix(in srgb,var(--fg) 16%,transparent)}
.lc .draw{fill:none;stroke:var(--fg);stroke-width:2.8;vector-effect:non-scaling-stroke;stroke-linecap:var(--cap)}
.lc .pkdot{fill:var(--fg);stroke:var(--a);stroke-width:2}
.in .lc .area,.in .lc .pkdot{animation:fade 1.4s var(--t) both}@keyframes fade{from{opacity:0}}
.labels{display:flex;justify-content:space-between}
.radial{width:min(100%,336px,35svh);display:block;margin:1.1em auto;overflow:visible}
.radial line{stroke:color-mix(in srgb,var(--fg) 52%,transparent);stroke-linecap:var(--cap)}.radial line.pk{stroke:var(--fg)}
.radial .rbase{fill:color-mix(in srgb,var(--fg) 5%,transparent);stroke:var(--hair-hi);stroke-width:1}
.radial .rguide{fill:none;stroke:var(--hair);stroke-width:.7;stroke-dasharray:2 3}
.radial .pkdot{fill:var(--fg)}
.radial text{fill:var(--muted);font-size:10px;font-weight:600;text-anchor:middle;dominant-baseline:middle;font-variant-numeric:tabular-nums}.radial text.pk{fill:var(--fg);font-weight:800}
.draw{stroke-dasharray:100;stroke-dashoffset:0}.in .draw{animation:draw 1.4s var(--e) calc(var(--t) + var(--o,0) * 40ms) both}@keyframes draw{from{stroke-dashoffset:100}}
/* badges */
.emb{display:inline-flex;align-items:center;gap:16px;margin-top:1em;padding:12px 16px;border-radius:16px;background:var(--glass);border:1px solid var(--hair);
  backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);text-align:left}
.emb svg{width:96px;flex:none;overflow:visible;filter:drop-shadow(0 8px 16px #0005)}
.emb small{font-size:13.5px;line-height:1.4;max-width:15em;color:var(--muted)}.emb small b{color:var(--fg)}
.achs{display:grid;grid-template-columns:repeat(auto-fit,minmax(92px,1fr));gap:10px;margin:1.1em 0;text-align:center}
.ach{padding:12px 6px 10px;border-radius:14px;background:var(--glass);border:1px solid var(--hair);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
.ach>span{position:relative;display:block;width:62px;margin:0 auto}.ach svg{display:block;width:62px;height:62px}
.ach i{position:absolute;right:-10px;bottom:-2px;padding:1px 6px;border-radius:99px;font:800 9.5px/1.5 var(--body);color:#1d1d22;box-shadow:0 2px 6px #0004}
.ach.holo>span::after{content:"";position:absolute;inset:0;border-radius:50%;pointer-events:none;background:linear-gradient(120deg,transparent 30%,#fff9 50%,transparent 70%) -150% 0/250% 100% no-repeat;animation:holo 3.8s ease-in-out infinite}@keyframes holo{to{background-position:150% 0}}
@media (prefers-reduced-motion:reduce){.ach.holo>span::after{animation:none}}
.ach b{display:block;margin-top:8px;font-size:12.5px;line-height:1.2}.ach small{display:block;margin-top:2px;font-size:10.5px;line-height:1.3;color:var(--muted)}
/* guess: tactile A/B/C/D option cards */
.guess{display:grid;gap:10px;margin:1.3em 0 .7em;text-align:left}
.guess button{display:flex;align-items:center;gap:12px;color:var(--fg);background:var(--glass);border:1px solid var(--hair-hi);border-radius:14px;
  padding:.85em 1.1em;backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);text-align:inherit;font-weight:600;
  transition:transform .2s,background .3s,border-color .3s,opacity .3s}
.guess button>kbd{display:inline-grid;place-items:center;width:26px;height:26px;border-radius:8px;flex:none;
  background:var(--glass-hi);border:1px solid var(--hair);font:700 12px/1 var(--body);color:var(--muted)}
.guess button:hover{background:var(--glass-hi);border-color:var(--fg);transform:translateY(-1px)}
.guess.done button{pointer-events:none}
.guess.done [data-ok]{background:var(--fg);color:var(--a);border-color:var(--fg);transform:scale(1.02);box-shadow:0 12px 28px color-mix(in srgb,var(--inv) 28%,transparent)}
.guess.done [data-ok]>kbd{background:color-mix(in srgb,var(--a) 18%,transparent);border-color:transparent;color:var(--a)}
.guess.done button:not([data-ok]){opacity:.32}.guess.done .picked:not([data-ok]){text-decoration:line-through;opacity:.55}
.gres{opacity:0;transition:opacity .5s .3s;font-size:15.5px;color:var(--muted)}.gres b{color:var(--fg)}.guess.done+.gres{opacity:1}
/* chrome: frosted Now Playing pill + animated EQ + glass header controls */
.np{position:absolute;z-index:2;left:50%;bottom:calc(24px + env(safe-area-inset-bottom));translate:-50% 20px;margin:0;
  display:flex;gap:12px;align-items:center;max-width:min(420px,calc(100% - 40px));width:max-content;
  padding:8px 14px 8px 8px;border-radius:999px;background:color-mix(in srgb,var(--inv) 38%,transparent);
  border:1px solid var(--hair-hi);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);
  box-shadow:0 10px 30px #0004;font-size:13.5px;line-height:1.28;opacity:0;transition:opacity .7s .65s,translate .7s .65s}
.in .np{opacity:1;translate:-50% 0}
.np img{width:40px;height:40px;flex:none;border-radius:var(--np-r);box-shadow:0 3px 10px #0005;animation:var(--np-anim) 8s linear infinite paused}
.np figcaption{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}
.np em{margin-left:0;font-weight:400;font-size:12px;color:var(--muted)}
.eq{display:flex;align-items:flex-end;gap:2px;height:14px;width:14px;flex:none;margin-left:4px}
.eq i{display:block;width:3px;height:4px;border-radius:2px;background:var(--fg);opacity:.55}
.playing .eq i{opacity:1;animation:eqb .85s ease-in-out infinite alternate}
.playing .eq i:nth-child(2){animation-delay:-.3s}.playing .eq i:nth-child(3){animation-delay:-.6s}
@keyframes eqb{from{height:3px}to{height:14px}}
.playing .np img{animation-play-state:running}@keyframes spin{to{transform:rotate(1turn)}}
@keyframes bob{25%{transform:translateY(-4px) rotate(-4deg)}75%{transform:translateY(2px) rotate(4deg)}}
button{font:inherit;color:var(--inv);background:var(--fg);border:0;border-radius:99px;padding:.72em 1.65em;font-weight:700;cursor:pointer;transition:transform .2s,box-shadow .2s}
button:hover{transform:scale(1.04)}button:focus-visible{outline:2px solid var(--fg);outline-offset:3px}
#mute,#home{position:fixed;top:calc(16px + env(safe-area-inset-top));z-index:9;width:42px;height:42px;padding:0;display:grid;place-items:center;border-radius:99px;
  color:var(--fg);background:color-mix(in srgb,var(--inv) 34%,transparent);border:1px solid color-mix(in srgb,var(--fg) 26%,transparent);
  backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);box-shadow:0 4px 16px #0003;transition:transform .2s,background .2s}
#mute{right:calc(16px + env(safe-area-inset-right))}#home{left:calc(16px + env(safe-area-inset-left))}
#mute .on{display:none}#mute.unmuted .on{display:block}#mute.unmuted .off{display:none}
#home:hover,#mute:hover{transform:scale(1.06);background:color-mix(in srgb,var(--inv) 50%,transparent)}#home:focus-visible{outline:2px solid var(--fg);outline-offset:3px}
#dots{position:fixed;right:calc(16px + env(safe-area-inset-right));top:50%;transform:translateY(-50%);display:grid;gap:7px;z-index:9}
#dots i{width:5px;height:5px;border-radius:9px;background:color-mix(in srgb,var(--fg) 32%,transparent);transition:all .4s}#dots i.on{background:var(--fg);height:22px}
@media (max-width:640px){
  section{padding:calc(74px + env(safe-area-inset-top)) calc(24px + env(safe-area-inset-right)) calc(116px + env(safe-area-inset-bottom)) calc(24px + env(safe-area-inset-left))}
  section::after{
    background:
      linear-gradient(var(--hair),var(--hair)) 10px 10px/10px 1px no-repeat,
      linear-gradient(var(--hair),var(--hair)) 10px 10px/1px 10px no-repeat,
      linear-gradient(var(--hair),var(--hair)) calc(100% - 10px) 10px/10px 1px no-repeat,
      linear-gradient(var(--hair),var(--hair)) calc(100% - 10px) 10px/1px 10px no-repeat,
      linear-gradient(var(--hair),var(--hair)) 10px calc(100% - 10px)/10px 1px no-repeat,
      linear-gradient(var(--hair),var(--hair)) 10px calc(100% - 10px)/1px 10px no-repeat,
      linear-gradient(var(--hair),var(--hair)) calc(100% - 10px) calc(100% - 10px)/10px 1px no-repeat,
      linear-gradient(var(--hair),var(--hair)) calc(100% - 10px) calc(100% - 10px)/1px 10px no-repeat,
      url(""" + f'"{GRAIN_URI}"' + """);
    background-size:10px 1px,1px 10px,10px 1px,1px 10px,10px 1px,1px 10px,10px 1px,1px 10px,160px 160px}
  .tl{margin:1.1em -24px}
  #dots{top:calc(10px + env(safe-area-inset-top));left:calc(14px + env(safe-area-inset-left));right:calc(14px + env(safe-area-inset-right));transform:none;grid-auto-flow:column;grid-auto-columns:1fr;gap:4px}
  #dots i,#dots i.on{width:auto;height:3px}#dots i.past{background:color-mix(in srgb,var(--fg) 75%,transparent)}
  #mute,#home{top:calc(22px + env(safe-area-inset-top))}
  #seed{bottom:calc(6px + env(safe-area-inset-bottom));font-size:10px;opacity:.42}}
/* signature badge */
.sig{position:relative;width:min(64vmin,320px);margin:.6em auto;perspective:900px}
.coin{display:grid}.coin svg{grid-area:1/1;position:relative;display:block;width:100%;overflow:visible}
.coin svg:first-child{filter:drop-shadow(0 18px 28px #0007)}
.in .coin{animation:coin 2.6s cubic-bezier(.15,.75,.25,1) .3s both}.coin:hover{animation:coin2 1.4s cubic-bezier(.15,.75,.25,1)}
@keyframes coin{from{transform:rotateY(-1440deg) scale(.4);opacity:0}15%{opacity:1}}@keyframes coin2{from{transform:rotateY(-720deg)}}
.in .sig .gl{animation:spin 60s linear infinite}
.shine{position:absolute;inset:0;border-radius:50%;pointer-events:none;mix-blend-mode:overlay;opacity:0;
  background:linear-gradient(115deg,transparent 35%,#fff 50%,transparent 65%) -150% 0/300% 100% no-repeat}
.in .shine{animation:shine 1.2s ease-out 2.7s}@keyframes shine{from{opacity:1}to{opacity:1;background-position:150% 0}}
.card .stamp{transform-box:fill-box;transform-origin:center}.in .card .stamp{animation:stamp .55s cubic-bezier(.3,1.6,.5,1) 1.5s both}
@keyframes stamp{from{transform:scale(2.8) rotate(-25deg);opacity:0}60%{opacity:1}}
/* summary card (SVG) */
.card{width:min(400px,100%);margin:auto}.card svg{display:block;width:100%;height:auto;box-shadow:0 32px 64px #0008,0 0 0 1px color-mix(in srgb,var(--fg) 14%,transparent)}
.card .patmove,.card .sticker,.card .vinyl,.card .cart{transform-box:fill-box;transform-origin:center}
.in .card .sticker{animation:spin 30s linear infinite}.playing .card .vinyl{animation:spin 9s linear infinite}
.in .card .cart{animation:breathe 7s ease-in-out infinite alternate}@keyframes breathe{to{transform:scale(1.04)}}
.save{display:flex;justify-content:center;gap:10px;margin-top:22px}.save button{box-shadow:0 10px 24px #0004}
.own{text-align:center;margin:14px 0 0;font-size:13.5px}.own a{color:inherit;opacity:.75;text-underline-offset:4px}.own a:hover{opacity:1}
#seed{position:fixed;right:calc(16px + env(safe-area-inset-right));bottom:calc(8px + env(safe-area-inset-bottom));z-index:9;font-size:10.5px;letter-spacing:.08em;opacity:.45;font-variant-numeric:tabular-nums;user-select:all}
/* loading screen: turntable sleeve reveal with tonearm silhouette */
html.loading{overflow:hidden}
#load{position:fixed;inset:0;z-index:20;display:grid;place-content:center;justify-items:center;gap:22px;padding:28px;text-align:center;cursor:pointer;
  background:radial-gradient(circle at 50% 40%,var(--b),var(--a) 72%);color:var(--fg);transition:opacity .7s,visibility .7s}
#load::after{content:"";position:absolute;inset:0;pointer-events:none;background:url(""" + f'"{GRAIN_URI}"' + """) 0 0/160px 160px;opacity:.6;mix-blend-mode:soft-light}
#load.done{opacity:0;visibility:hidden}
.deck{position:relative;width:min(66vw,300px);aspect-ratio:1;transition:transform .7s cubic-bezier(.5,0,.2,1)}#load.done .deck{transform:scale(1.45)}
.deck::before{content:"";position:absolute;right:-6%;top:-4%;width:3px;height:66%;border-radius:3px;z-index:3;transform-origin:50% 0;transform:rotate(24deg);
  background:linear-gradient(180deg,color-mix(in srgb,var(--fg) 80%,transparent),color-mix(in srgb,var(--fg) 35%,transparent));
  box-shadow:0 0 0 4px color-mix(in srgb,var(--a) 40%,transparent),0 8px 18px #0006;pointer-events:none;transition:transform .6s}
#load.ready .deck::before{transform:rotate(30deg)}
.disc{position:absolute;inset:0;border-radius:50%;display:grid;place-items:center;box-shadow:0 28px 70px #000a,0 0 0 1px color-mix(in srgb,var(--fg) 14%,transparent);animation:spin 2.4s linear infinite;
  background:radial-gradient(circle,var(--a) 0 2.4%,transparent 2.7%),radial-gradient(circle,var(--b) 0 31.5%,color-mix(in srgb,var(--fg) 35%,transparent) 31.8%,transparent 32.4%),
  radial-gradient(circle,#0000 0 95%,#2a2a2a 96%),repeating-radial-gradient(circle,#121215 0 2px,#1d1d22 2px 4px)}
.disc b{font:var(--hw) clamp(18px,6vw,30px)/1 var(--small);translate:0 -.85em;color:var(--fg);text-align:center;letter-spacing:-.02em}.disc b.mo{font-size:clamp(12px,3.6vw,17px);max-width:30%;line-height:1.1;translate:0 -1.2em}
.deck::after{content:"";position:absolute;inset:0;border-radius:50%;pointer-events:none;
  background:conic-gradient(from 18deg,#0000,#fff3 9%,#0000 18%,#0000 48%,#fff2 57%,#0000 66%);mask:radial-gradient(circle,#0000 32%,#000 32.5% 96%,#0000 96.5%)}
#load.ready .disc{animation-duration:1.6s}
#load p{margin:0;font-weight:600;letter-spacing:.03em;font-size:15px}#load small{opacity:.68;font-size:12px;letter-spacing:.12em;text-transform:uppercase}
.prog{width:min(56vw,220px);height:3px;border-radius:9px;background:color-mix(in srgb,var(--fg) 22%,transparent);overflow:hidden}
.prog i{display:block;height:100%;width:0;background:var(--fg);transition:width .4s}
#start{visibility:hidden;opacity:0;box-shadow:0 12px 30px #0005;transition:opacity .4s,transform .2s}#load.ready #start{visibility:visible;opacity:1}#load.ready .prog{display:none}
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
  theme.content=getComputedStyle(sec).getPropertyValue('--a').trim();  // browser bar matches the slide
  sec.querySelectorAll('[data-n]').forEach(count);play(sec);warm(secs[idx+1])}
const settle=()=>{clearTimeout(st);settled=true;active&&enter(active)};
addEventListener('scrollend',settle);  // the timeout covers browsers without scrollend
addEventListener('scroll',()=>{settled=false;clearTimeout(st);st=setTimeout(settle,'onscrollend'in window?800:150)},{passive:true});
const io=new IntersectionObserver(es=>es.forEach(en=>{
  if(!en.isIntersecting)return en.target.classList.remove('in');
  active=en.target;if(settled)enter(active);
}),{threshold:.55});
secs.forEach(s=>io.observe(s));
// guess slides: tap an answer, the right one lights up, then on to the reveal
document.querySelectorAll('.guess button').forEach(b=>b.onclick=()=>{const g=b.parentNode;if(g.classList.contains('done'))return;
  b.classList.add('picked');g.classList.add('done');g.nextElementSibling.firstChild.textContent=b.dataset.ok?'Nailed it: ':'Nope. It was ';
  // move on by itself, unless they already did: a tap during the reveal plus this would skip the next slide
  const sec=b.closest('section');setTimeout(()=>{if(tgt==null&&active===sec)go(1)},1800)});
function setSound(on){sound=on;mute.classList.toggle('unmuted',on);mute.setAttribute('aria-label',on?'Mute':'Unmute');play(active);wake()}
mute.onclick=()=>setSound(!sound);
// loading screen: everything a slide needs is ready before the first one shows, so nothing pops in or hitches mid-animation
const load=document.getElementById('load'),wait=ms=>new Promise(r=>setTimeout(r,ms));
document.documentElement.classList.add('loading');
{const jobs=[document.fonts.ready.then(fit),
    ...[...document.images].map(i=>i.decode().catch(()=>{})),  // decoded now, not on the frame the slide arrives
    ...secs.filter(s=>s.dataset.audio).slice(0,1).map(s=>player(s.dataset.audio)._ready)];  // the first song; the rest load a slide ahead
  let n=0;jobs.forEach(j=>Promise.resolve(j).finally(()=>load.querySelector('.prog i').style.width=++n/jobs.length*100+'%'));
  // at least long enough to see the record, never more than 8s even on a slow connection
  Promise.all([Promise.race([Promise.all(jobs),wait(8000)]),wait(1200)]).then(()=>{fitH();load.classList.add('ready');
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
  hs.forEach(h=>h.classList.remove('fit'));
  rounds([...document.querySelectorAll('text[data-fs]')].map(t=>({t,w:+t.dataset.fs,f:+t.getAttribute('font-size'),min:+t.dataset.min||14})),
    x=>x.f>x.min&&x.t.getComputedTextLength()>x.w,x=>{x.f*=.94;x.t.setAttribute('font-size',x.f.toFixed(1))});
  rounds([...document.querySelectorAll('text[data-w]')].map(t=>({t,w:+t.dataset.w,s:t.textContent})),
    x=>x.s&&x.t.getComputedTextLength()>x.w,x=>{x.s=x.s.slice(0,-1);x.t.textContent=x.s.trimEnd()+'…'});fitH()}
// a slide whose content is taller than the screen (long lists, big rings, the card on a short phone) is scaled down to fit it:
// slides are 100dvh (the screen as the URL bar slides in and out); fit to 100svh, the height with the bar showing. One round: reset, read every slide, then write.
function fitH(){const ds=secs.map(s=>s.querySelector(':scope>div'));ds.forEach(d=>d&&(d.style.zoom=d.style.width=''));
  const p=document.body.appendChild(document.createElement('i'));p.style.cssText='position:absolute;height:100svh';const vh=p.offsetHeight;p.remove();
  const ks=secs.map((s,i)=>{const c=getComputedStyle(s);return ds[i]&&(vh-parseFloat(c.paddingTop)-parseFloat(c.paddingBottom)-4)/ds[i].offsetHeight});
  ds.forEach((d,i)=>{if(ks[i]<1)d.style.zoom=ks[i]=Math.floor(ks[i]*1000)/1000,d.style.width=ks[i]*100+'%'})}  // narrower too: width-filling content (the card) would grow back
let fw=innerWidth;addEventListener('resize',()=>{if(innerWidth!==fw)fw=innerWidth,fitH()});  // rotation, not the URL bar sliding
let tgt=null;  // pending target while a smooth scroll runs, so quick taps queue up instead of being lost
function go(d){
  const i=tgt??secs.reduce((b,s,j)=>Math.abs(s.getBoundingClientRect().top)<Math.abs(secs[b].getBoundingClientRect().top)?j:b,0),t=secs[i+d];
  if(!t)return;tgt=i+d;t.scrollIntoView();clearTimeout(go.t);go.t=setTimeout(()=>tgt=null,900);return true}
document.addEventListener('keydown',ev=>{
  if(document.documentElement.classList.contains('loading')){if(['Enter',' '].includes(ev.key))begin(),ev.preventDefault();return}
  if(['ArrowDown','PageDown',' '].includes(ev.key)&&go(1))ev.preventDefault();
  if(['ArrowUp','PageUp'].includes(ev.key)&&go(-1))ev.preventDefault()});
// tap/click to advance (left edge goes back), like stories; scrolling still works
document.addEventListener('click',ev=>{
  if(ev.target.closest('button,a,input,#load')||String(getSelection()).length)return;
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
DAYS = [(7, "a week at summer camp"), (8, "Hanukkah"), (14, "a fortnight in Ibiza"), (40, "Lent"), (66, "the 66 days it takes to form a habit"),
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
# the signature badge's centre glyphs, filled, in a 24 box
SIGILS = {
    "note": "M9 18a3 3 0 1 1-2-2.83V5l12-2.2v12a3 3 0 1 1-2-2.83V6.4l-8 1.5Z",
    "bolt": "M13.5 2 4 14h6.5L9.5 22 20 9.5h-6.5Z",
    "star": "M12 2l2.9 6.6 7.1.6-5.4 4.7 1.6 7L12 17.2 5.8 20.9l1.6-7L2 9.2l7.1-.6Z",
    "eye": "M1.5 12S5.5 4.5 12 4.5 22.5 12 22.5 12 18.5 19.5 12 19.5 1.5 12 1.5 12Zm10.5 4a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z",
    "crown": "M3 19 1.8 7.5l5.4 4.2L12 4l4.8 7.7 5.4-4.2L21 19Z",
    "moon": "M20.5 14.8A9 9 0 1 1 9.2 3.5a7.2 7.2 0 0 0 11.3 11.3Z",
    "heart": "M12 21.3S3 15.8 3 9.6A4.9 4.9 0 0 1 12 6.9a4.9 4.9 0 0 1 9 2.7c0 6.2-9 11.7-9 11.7Z",
    "vinyl": "M12 1.5a10.5 10.5 0 1 0 0 21 10.5 10.5 0 0 0 0-21Zm0 8a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5Z",
    "gem": "M6.5 3h11L22 9 12 21.5 2 9Z",
    "wave": "M2 10h2v4H2Zm4-4h2v12H6Zm4 2h2v8h-2Zm4-6h2v20h-2Zm4 5h2v10h-2Z",
    "flame": "M12 22c-4.4 0-7.5-3-7.5-7 0-4.3 3.6-6.4 4.6-11 2.6 1.6 3.1 4.4 2.9 6.2 1.1-.9 1.6-2.3 1.6-3.7 2.6 2 5.9 5.3 5.9 8.6 0 4-3.1 6.9-7.5 6.9Z",
    "planet": "M12 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12ZM1.5 17.5c-.9-1.6 3.6-5.2 10-8.1s12.1-4 13-2.4l-1.7.6c-.6-.4-4.4.3-10.4 3.1S3.3 16.3 3.3 16.9Z",
}
# monthly achievement tiers: (name, ring gradient stops); the rank metals minus platinum
TIERS = [(n, METALS[i]) for n, i in (("Bronze", 0), ("Silver", 1), ("Gold", 2), ("Sapphire", 4), ("Ruby", 5), ("Diamond", 6), ("Holographic", 7))]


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
    return {"year": year, "minutes": s["minutes"], "genres": s.get("n_genres", len(s["genres"])), "artists": s["n_artists"], "albums": s["n_albums"]}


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
    g = Gen(seed if seed is not None else random.getrandbits(64))
    wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    a1, t1 = s["artists"][0], s["tracks"][0]
    partial = datetime.now() < datetime(year + (month or 12) // 12, (month or 12) % 12 + 1, 1)
    artist_item = lambda k: f"{e(k[0])} <em>{e(k[1])}</em>"
    lib_frac = 1 - s["never_played"] / s["lib_songs"] if s["lib_songs"] else None

    slides = [  # (key, label, [block(t) ...])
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
            lambda t: g.headline(a1[0], t), lambda t: g.text(f"{a1[1]} plays", t),
            lambda t: g.ranks([(e(a), n) for a, n in s["artists"][1:10]], t, start=2)]),
        ("track", f"Your song of the {unit}", [
            lambda t: g.headline(t1[0][0], t), lambda t: g.text(f"{e(t1[0][1])} · {t1[1]} plays", t),
            lambda t: g.ranks([(artist_item(k), n) for k, n in s["tracks"][1:10]], t, start=2)]),
    ]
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
            lambda t: g.headline(top_album[0][0], t), lambda t: g.text(f"{e(top_album[0][1])} · {top_album[1]} plays", t),
            lambda t: g.ranks([(artist_item(k), n) for k, n in s["albums"][1:10]], t, start=2)]))
    slides.append(("explore", "You explored", [
        lambda t: g.number(s["n_artists"], t), lambda t: g.text("artists", t),
        lambda t: g.text(f"{s['n_tracks']:,} tracks · {s['n_albums']:,} albums", t, "sub"),
        ] + ([lambda t: g.text(f"Booked as one festival, 45 minutes a set, that’s {s['n_artists'] * 45 / 1440:.0f} days of non-stop headliners", t, "sub")]
             if s["n_artists"] * 45 >= 1440 * 2 else []) + ([] if month else [lambda t: rank_badge(g, s["n_artists"], EXPLORE_RANKS, "compass", "artists", t)])))
    if s["new"]:
        slides.append(("new", f"New to you in {period}", [
            lambda t: g.number(s["n_new"], t, s["n_new"] / max(1, s["n_artists"])), lambda t: g.text("artists discovered", t),
            lambda t: g.text(f"Your biggest find: <b>{e(s['new'][0][0])}</b>", t, "sub"),
            lambda t: g.ranks([(e(a), n) for a, n in s["new"][:8]], t)]))
    if s["comebacks"]:
        cb = s["comebacks"][0]
        slides.append(("comeback", "The comeback", [
            lambda t: g.headline(cb[0], t), lambda t: g.text(f"back after {gap(cb[2])} away · {cb[1]} plays", t),
            lambda t: g.ranks([(f"{e(a)} <em>{gap(d)}</em>", n) for a, n, d in s["comebacks"][1:]], t, start=2)]))
    if s["rising"] or s["fading"]:
        delta = lambda rows: [(f"{e(a)} <em>{p} → {c}</em>", abs(c - p)) for a, p, c in rows]
        slides.append(("rising", f"Since last {unit}", (
            [lambda t: g.text("<b>↑ On the rise</b>", t), lambda t: g.ranks(delta(s["rising"]), t)] if s["rising"] else [])
            + ([lambda t: g.text("<b>↓ Cooling off</b>", t), lambda t: g.ranks(delta(s["fading"]), t)] if s["fading"] else [])))
    if s["genres"]:
        slides.append(("genre", "Your top genre", [
            lambda t: g.headline(s["genres"][0][0], t), lambda t: g.ranks([(e(x), n) for x, n in s["genres"][1:]], t, start=2)]))
    if not month and len(s["years"]) >= 20:  # a month has the Time Traveller badge instead
        lo, hi = s["years"][0] // 10, s["years"][-1] // 10
        lo = max(lo, hi - 9)  # ten decades at most; older outliers fold into the first
        per = Counter(max(lo, y // 10) for y in s["years"])
        dec = [per[d] for d in range(lo, hi + 1)]
        slides.append(("decade", "Time machine", [
            lambda t: g.headline(str(s["median_year"]), t), lambda t: g.text("is the median year of the music you played", t),
            lambda t: g.chart(dec, [f"{d * 10 % 100:02d}s" for d in range(lo, hi + 1)], t),
            lambda t: g.text(f"Oldest: {s['years'][0]} · newest: {s['years'][-1]}", t, "sub")]))
    if not month:
        slides.append(("month", "Your peak month", [
            lambda t: g.headline(f"{datetime(year, s['peak_month'], 1):%B}", t), lambda t: g.chart(s["months"], "JFMAMJJASOND", t)]))
    slides += [
        ("hour", "Your listening hour", [
            lambda t: g.headline(f"{s['peak_hour']:02d}:00", t),
            lambda t: g.chart(s["hours"], [f"{h}" if h % 6 == 0 else "" for h in range(24)], t),
            lambda t: g.chart(s["weekdays"], wd, t), lambda t: g.text(hour_quip(s["peak_hour"]), t, "sub")]),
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
            lambda t: g.number(lp["n"], t), lambda t: g.text("times in a row", t),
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
                             f"{sig['albums']:,} albums. No. {g.seed & 0xFFFFFF:06X}: nobody else has this one.", t, "sub")]))
    total = len(slides) + 1
    body = ""
    for i, (key, label, blocks) in enumerate(slides):
        content = g.label(label, i + 1, total, 0) + "".join(b((j + 1) * g.stg) for j, b in enumerate(blocks))
        body += section(g, i, key, content, media)

    # summary card
    art = media.get("card_art") or (media.get("artist") or {}).get("cover") or (media.get("summary") or {}).get("cover")
    last_label, last_value = ("Top Genre", s["genres"][0][0]) if s["genres"] else ("New Artists", f"{s['n_new']:,}")
    d = {"year": short, "artists": [a for a, _ in s["artists"][:5]], "songs": [t for (t, _), _ in s["tracks"][:5]],
         "minutes": s["minutes"], "label": last_label, "value": last_value, "name": a1[0], "art": art,
         "badges": None if month else card_badges(s), "sig": sig}
    content = (f'<div class=a style="--m:{g.card_kf};--d:1.2s;--t:0s;--e:{g.eases[0]}"><div class=card>{g.card_svg(d)}</div></div>'
               + g.anim(f"<p class=save><button id=save data-year={slug}>⬇ Save image</button> <button id=share hidden>↗ Share</button></p><p class=own><a href=\"{REPO}\" target=_blank rel=noopener>Make your own Wrapped ↗</a></p>", .6))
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
            f'<div id=load style="--a:{g.palette[0][0]};--b:{g.palette[0][1]}" role=dialog aria-label="Wrapped {short}"><div class=deck><div class=disc><b{disc_cls}>{e(short)}</b></div></div>'
            f'<p>Warming up your {unit}</p><div class=prog><i></i></div><button id=start>▶ Tap to play</button><small>sound on</small></div>'
            f'<noscript><style>#load{{display:none}}</style></noscript>{body}<script>{JS}</script></html>')


def section(g, i, key, content, media, decor=True):
    m = media.get(key, {})
    a, b = g.palette[i % len(g.palette)]
    attr = (f' data-audio="{e(m["audio"])}" data-title="{e(m["title"])}" data-artist="{e(m["artist"])}"'
            + (f' data-cover="{e(m["cover"])}"' if m.get("cover") else "")) if m.get("audio") else ""
    img = f'src="{e(m["cover"])}" alt=""' if m.get("cover") else ""
    bg = f"<img class=bg {img}>" if img else ""
    deco = g.decors(b, g.r.choice([1, 1, 2])) if decor else ""
    np = (f"<figure class=np>{f'<img {img}>' if img else ''}"
          f'<figcaption>{e(m["title"])}<br><em>{e(m["artist"])}</em></figcaption>'
          f'<span class=eq aria-hidden=true><i></i><i></i><i></i></span></figure>') if m.get("audio") else ""
    return f'<section class={key} style="--a:{a};--b:{b};{g.layout()}"{attr}>{bg}{deco}<div>{content}</div>{np}</section>'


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
main{padding-bottom:calc(64px + env(safe-area-inset-bottom))}
.intro{padding:var(--bonnet) 0 32px;border-bottom:1px solid var(--ink);margin-bottom:64px}
.intro h1{font:400 56px/60px var(--serif);letter-spacing:-.015em}.intro p{margin:12px 0 0;color:var(--text-3)}
.yr{margin-bottom:96px}.yr>h2{font:400 32px/38px var(--serif);letter-spacing:-.005em;margin:0 0 24px}
.hero{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:24px;align-items:start;padding:28px;margin-bottom:20px;border-radius:16px;
  background:var(--surface);border:1px solid var(--hair);box-shadow:0 1px 2px rgba(0,0,0,.04),0 14px 36px -22px rgba(0,0,0,.18);text-decoration:none;
  transition:background-color 140ms var(--glide),transform 180ms var(--launch),border-color 140ms var(--glide),box-shadow 180ms var(--glide)}
.hero .lbl{display:flex;align-items:center;gap:12px}
.fig{font:400 64px/64px var(--serif);letter-spacing:-.02em;margin:24px 0 8px;font-variant-numeric:tabular-nums}
.fig span{font:400 20px/28px var(--sans);letter-spacing:0;color:var(--text-3);margin-left:8px}
.hero p{margin:0}.top-a{color:var(--text-2)}.top-a b{font-weight:500;color:var(--ink)}
.hero>img{width:160px;height:160px;object-fit:cover;border-radius:6px}
.ranks{display:flex;flex-wrap:wrap;gap:8px 24px;margin-top:24px!important}.ranks span{display:flex;align-items:center;gap:8px;font-size:14px;line-height:20px;color:var(--text-2)}
.ranks svg{width:48px;height:48px;flex:none;overflow:visible}
.ach{margin-top:16px!important;font-size:14px;line-height:20px;color:var(--text-3)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,200px),1fr));gap:16px}
.card{display:flex;flex-direction:column;border-radius:16px;overflow:hidden;background:var(--surface);border:1px solid var(--hair);
  box-shadow:0 1px 2px rgba(0,0,0,.04),0 10px 24px -18px rgba(0,0,0,.18);text-decoration:none;
  transition:background-color 140ms var(--glide),transform 180ms var(--launch),border-color 140ms var(--glide),box-shadow 180ms var(--glide)}
.card:focus-visible{outline-offset:2px}
.art{position:relative;aspect-ratio:4/3;background:linear-gradient(150deg,var(--a),var(--b))}
.art img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transition:transform 360ms var(--launch)}
.card:hover .art img{transform:scale(1.03)}
.art .chip{position:absolute;top:12px;left:12px}
.card>div{padding:16px;display:flex;flex-direction:column;gap:4px}
.card h3{font:400 28px/32px var(--serif);letter-spacing:-.005em;display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.card h3 span{font:400 14px/20px var(--sans);color:var(--text-3);font-variant-numeric:tabular-nums;white-space:nowrap}
.card p{margin:0;font-size:14px;line-height:20px;color:var(--text-2)}.card p b{font-weight:500;color:var(--ink)}
.card .ach{margin:4px 0 0!important;color:var(--text-3);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.hero:hover,.card:hover{background:var(--hover);border-color:var(--strong);transform:translateY(-2px);box-shadow:0 18px 40px -20px rgba(0,0,0,.22)}
.empty{padding:64px 24px;margin-bottom:64px;border-radius:12px;background:var(--surface)}
.empty h2{font:400 40px/44px var(--serif);letter-spacing:-.01em;max-width:14em}.empty p{max-width:36em;margin:16px 0 32px;color:var(--text-2)}
footer{font-size:14px;line-height:20px;color:var(--text-3)}
@media (max-width:639px){.intro h1{font:400 40px/44px var(--serif);letter-spacing:-.01em}.intro{margin-bottom:48px}.yr{margin-bottom:64px}
  .hero{padding:16px;gap:16px}.hero>img{width:72px;height:72px}.cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.card>div{padding:12px}.card h3{flex-direction:column;gap:0;font-size:24px;line-height:28px}.empty{padding:48px 16px}}
"""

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
.gift{position:relative;width:160px;height:160px;border-radius:6px;background:var(--sunken);
  background-image:linear-gradient(90deg,#0000 44%,var(--light) 44% 56%,#0000 56%),linear-gradient(#0000 44%,var(--light) 44% 56%,#0000 56%)}
.gift::before{content:"";position:absolute;left:-6px;right:-6px;top:0;height:34px;border-radius:6px;background:var(--highlight);
  background-image:linear-gradient(90deg,#0000 44%,var(--light) 44% 56%,#0000 56%);box-shadow:0 2px 0 var(--hair);
  transform:translateY(calc(var(--peek,0) * -28px)) rotate(calc(var(--peek,0) * -9deg));transition:transform 240ms var(--launch)}
.tease.shake .gift{animation:shake 420ms var(--glide)}
@keyframes shake{20%{rotate:-6deg}40%{rotate:5deg}60%{rotate:-3deg}80%{rotate:2deg}}
@media (prefers-reduced-motion:reduce){.sk i,.tease.shake .gift{animation:none}}
@media (max-width:639px){.gift{width:72px;height:72px}.gift::before{height:18px}}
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
    return (kanso_head(f"{year} · Wrapped") + f"<style>{kanso_fonts(body + ' '.join(TEASE_MSGS) + '0123456789 days to go ·:█▓▒░,')}"
            f"{KANSO_CSS}{INDEX_CSS}{TEASE_CSS}</style>{body}{TEASE_JS}</html>")


def ach_text(items):
    """Earned achievements as plain words, highest tier first: 'Night Owl x3, On Fire x2'."""
    return ", ".join(n + (f" ({TIERS[tier][0].lower()})" if tier else "") for n, _, _, tier in sorted(items or [], key=lambda x: -x[3]))


def index_page(recaps):
    """The overview at /: per year, the year's recap as a hero card, then its months as rows. recaps: [(slug, meta)], slug '2026' or '2026-11'."""
    years, n = {}, 0
    for slug, m in recaps:
        years.setdefault(slug[:4], []).append((slug, m))
    body = ""
    for y in sorted(years, reverse=True):
        hero, rows = "", ""
        for slug, m in sorted(years[y], key=lambda x: (len(x[0]) == 4, x[0]), reverse=True):  # year first, then newest month
            n += 1
            chip = "<i class=chip>in progress</i>" if m.get("partial") else ""
            mins = m.get("minutes")
            if len(slug) == 4 and m.get("sealed", m.get("partial")):  # older metas: sealed while partial
                hero = tease(int(y), min(n, 6))
            elif len(slug) == 4:
                img = f'<img src="{e(slug)}/{e(m["cover"])}" alt="" loading=lazy>' if m.get("cover") else ""
                fig = f'<p class=fig>{mins:,}<span>minutes</span></p>' if mins is not None else ""
                top = f'<p class=top-a>Top artist <b>{e(m["artist"])}</b></p>' if m.get("artist") else ""
                ranks = ""
                if m.get("ranks") and m.get("seed") is not None:  # the year's rank emblems, drawn from its design seed
                    g = Gen(m["seed"])
                    ranks = "".join(f'<span><svg viewBox="0 0 100 100" role=img aria-label="{e(t)}, rank {i + 1} of {len(METALS)}" style="rotate:{g.badge["tilt"]}deg">'
                                    f'{g.emblem_body(i, t, ic, font="Jost,\'Avenir Next\',system-ui,sans-serif")}</svg>{e(t)}</span>' for i, t, ic in m["ranks"])
                    ranks = "<p class=ranks>" + re.sub(r'\bbg(\d+)\b', rf'bg\1-{slug}', ranks) + "</p>"  # ids unique per card
                ach = ach_text(year_badges(years[y]))
                ach = f"<p class=ach>Achievements: {e(ach)}</p>" if ach else ""
                hero = (f'<a class="hero rv" href="{e(slug)}/" style="--i:{min(n, 6)}"><div><p class=lbl>The whole year{" so far" if m.get("partial") else ""}{chip}</p>'
                        f'{fig}{top}{ranks}{ach}</div>{img}</a>')
            else:
                img = f'<img src="{e(slug)}/{e(m["cover"])}" alt="" loading=lazy>' if m.get("cover") else ""
                v = f'<span>{mins:,} min</span>' if mins is not None else ""
                top = f'<p>Top artist <b>{e(m["artist"])}</b></p>' if m.get("artist") else ""
                ach = ach_text(m.get("badges"))
                ach = f"<p class=ach>{e(ach)}</p>" if ach else ""
                rows += (f'<a class="card rv" href="{e(slug)}/" style="--i:{min(n, 6)};--a:{m.get("a", "#2a2a33")};--b:{m.get("b", "#46465a")}">'
                         f'<div class=art>{img}{chip}</div><div><h3>{datetime.strptime(slug, "%Y-%m"):%B}{v}</h3>{top}{ach}</div></a>')
        body += f'<section class=yr aria-label="{y}"><h2>{y}</h2>{hero}' + (f"<div class=cards>{rows}</div>" if rows else "") + "</section>"
    if not recaps:
        body = ('<section class="empty mesh"><h2>Your first recap is on its way</h2><p>It\'s being built from your listening history. '
                'This page refreshes on its own and lists it when it\'s ready.</p><div class=sweep role=progressbar aria-label="Building your first recap"></div></section>')
    count = f"{len(recaps)} recap{'s' if len(recaps) != 1 else ''}" if recaps else "Nothing here yet"
    teasing = "hero tease" in body
    return (kanso_head("Wrapped", "" if recaps else "<meta http-equiv=refresh content=60>")
            + f"<style>{kanso_fonts(body + 'Your music, recapped Make your own Wrapped' + count + (' '.join(TEASE_MSGS) + '0123456789 days to go ·:█▓▒░,') * teasing)}"
            f"{KANSO_CSS}{INDEX_CSS}{TEASE_CSS * teasing}</style>"
            f'<header class="wrap top">Wrapped</header><main class=wrap><div class=intro><h1>Your music, recapped</h1><p>{count}</p></div>{body}'
            f'<footer><a class=link href="{REPO}">Make your own Wrapped</a></footer></main>{TEASE_JS * teasing}</html>')
