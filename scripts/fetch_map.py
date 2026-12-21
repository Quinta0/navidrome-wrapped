#!/usr/bin/env python3
"""Rebuild world.json, the dot map behind the "Where your music comes from" slide, from Natural Earth (public domain).

world.json: {"w", "h", "dots": {ISO code: "x,y x,y ..."} on a w x h grid, "names": {ISO code: name}, "alias": {lowercase name: ISO code}}
Usage: python3 scripts/fetch_map.py
"""
import json, math, os, urllib.request

URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "world.json")
W, H, TOP, BOTTOM = 96, 46, 78, -56  # degrees of latitude kept: no Antarctica, no empty Arctic
# names MusicBrainz uses that Natural Earth doesn't
EXTRA = {"türkiye": "TR", "england": "GB", "scotland": "GB", "wales": "GB", "northern ireland": "GB", "turkey": "TR", "czech republic": "CZ", "macedonia": "MK",
         "ivory coast": "CI", "cape verde": "CV", "swaziland": "SZ", "burma": "MM", "holland": "NL", "soviet union": "RU",
         "yugoslavia": "RS", "west germany": "DE", "east germany": "DE", "czechoslovakia": "CZ", "hong kong": "HK", "macao": "MO"}


def inside(x, y, ring):
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def main():
    with urllib.request.urlopen(URL, timeout=120) as r:
        feats = json.load(r)["features"]
    dots, names, alias, polys = {}, {}, {}, []
    for f in feats:
        p, g = f["properties"], f["geometry"]
        code = p["ISO_A2_EH"] if len(p["ISO_A2_EH"]) == 2 else p["ISO_A2"]
        if len(code) != 2 or code == "AQ":
            continue
        names.setdefault(code, p["NAME_EN"] if len(p["NAME_EN"]) <= len(p["NAME_LONG"]) else p["NAME_LONG"])
        for k in ("NAME", "NAME_LONG", "NAME_EN", "FORMAL_EN", "NAME_CIAWF"):
            if p.get(k):
                alias.setdefault(p[k].lower(), code)
        for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
            xs, ys = [c[0] for c in poly[0]], [c[1] for c in poly[0]]
            polys.append((code, poly[0], min(xs), max(xs), min(ys), max(ys)))
    for j in range(H):
        for i in range(W):
            x, y = -180 + (i + .5) * 360 / W, TOP - (j + .5) * (TOP - BOTTOM) / H
            code = next((c for c, ring, x0, x1, y0, y1 in polys if x0 <= x <= x1 and y0 <= y <= y1 and inside(x, y, ring)), None)
            if code:
                dots.setdefault(code, []).append((i, j))
    for code in names:  # too small to catch a grid point: one dot at the middle of its largest part
        if code not in dots:
            _, _, x0, x1, y0, y1 = max((p for p in polys if p[0] == code), key=lambda p: (p[3] - p[2]) * (p[5] - p[4]))
            dots[code] = [(min(W - 1, math.floor(((x0 + x1) / 2 + 180) / 360 * W)),
                           max(0, min(H - 1, math.floor((TOP - (y0 + y1) / 2) / (TOP - BOTTOM) * H))))]
    alias.update(EXTRA)
    names.update(US="United States", CZ="Czechia", TR="Turkey", CN="China", KR="South Korea", GB="United Kingdom", RU="Russia")
    with open(OUT, "w") as f:
        json.dump({"w": W, "h": H, "dots": {c: " ".join(f"{x},{y}" for x, y in d) for c, d in sorted(dots.items())},
                   "names": dict(sorted(names.items())), "alias": dict(sorted(alias.items()))}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(dots)} countries, {sum(map(len, dots.values()))} dots -> {os.path.normpath(OUT)}")


if __name__ == "__main__":
    main()
