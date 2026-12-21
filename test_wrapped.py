from datetime import date, datetime
from design import Gen, contrast, render
from wrapped import compute, longest_streak, merge

ts = int(datetime(2026, 3, 1, 20).timestamp())
lb = [{"ts": ts, "artist": "A", "title": "Song", "album": "X", "secs": 200},
      {"ts": ts + 86400, "artist": "B", "title": "Other", "album": "Y", "secs": None}]
fm = [{"ts": ts + 30, "artist": "a", "title": "song ", "album": "X", "secs": None}]  # cross-scrobble dupe

listens = merge(lb, fm)
assert len(listens) == 2, listens
assert longest_streak([date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 4)]) == 2

lib = [{"id": "s1", "artist": "B", "title": "Other", "duration": 100, "genre": "Rock;Pop", "playCount": 3, "starred": "x"}]
s = compute(listens, lib, last={"a": 0})
assert s["plays"] == 2 and s["minutes"] == 5  # 200s + 100s from navidrome
assert dict(s["genres"]) == {"Rock": 1, "Pop": 1}
assert s["streak"] == 2 and s["lib_starred"] == 1
assert s["new"] == [("B", 1)] and s["n_new"] == 1  # A was heard before the year
assert s["songs"]["new"]["id"] == "s1" and s["songs"]["artist"] is None  # A isn't in the library
page = render(s, 2026, {"new": {"title": "Other", "artist": "B", "audio": "media/s1.mp3", "cover": "media/s1.jpg"}})
assert 'data-n="5"' in page and 'data-audio="media/s1.mp3"' in page and "artists discovered" in page and "Top Artists" in page
# designs: reproducible by seed, different across seeds, always readable
assert render(s, 2026, seed=42) == render(s, 2026, seed=42)
assert len({render(s, 2026, seed=i) for i in range(30)}) == 30
for i in range(300):
    g = Gen(i)
    assert all(contrast(c, g.fg) >= 5 for pair in g.palette for c in pair), (i, g.palette)
    assert contrast(g.card["accent"], g.card["ink"]) >= 3, i
assert "design seed 7" in render(s, 2026, seed=7)
assert {Gen(i).card["layout"] for i in range(200)} >= {"polaroid", "type"}
for i in range(120):  # every roster entry gets drawn somewhere in here; they must all render
    render(s, 2026, seed=i)
nov = render(s, 2026, seed=1, month=11)
assert "Your November 2026 in music" in nov and "song of the month" in nov and "peak month" not in nov and "data-year=2026-11" in nov
print("ok")
# order-based and history-based slides
from wrapped import past, prev_start, sequence
t0 = int(datetime(2026, 5, 1, 21).timestamp())
seq = [{"ts": t0 + i * 200, "artist": a, "title": t, "album": "", "secs": 200}
       for i, (a, t) in enumerate([("A", "x")] * 4 + [("B", "y"), ("C", "z")] * 3)]
seq += [{"ts": t0 + 86400 * d, "artist": "F", "title": "fling", "album": "", "secs": 200} for d in (2, 2.1, 3, 4, 5)]
seq += [{"ts": t0 + 86400 * 30, "artist": "Old", "title": "o", "album": "", "secs": 200}]
for l in seq:
    l["when"] = datetime.fromtimestamp(l["ts"])
q = sequence(seq)
assert q["loop"]["n"] == 4 and q["loop"]["title"] == "x"
assert q["session"]["plays"] == 10 and q["session"]["path"] == ["A", "B", "C"], q["session"]
assert q["segue"] == (("B", "C"), 3), q["segue"]
assert q["fling"]["title"] == "fling" and q["fling"]["n"] == 5
hist = [{"ts": t0 - 400 * 86400, "artist": "Old"}, {"ts": t0 - 20 * 86400, "artist": "B"}, {"ts": t0 - 19 * 86400, "artist": "Gone"}]
p = past(hist, prev_start(2026, 5))
assert p["last"]["old"] == t0 - 400 * 86400 and p["prev"] == {"b": ["B", 1], "gone": ["Gone", 1]}, p
assert prev_start(2026, 1) == int(datetime(2025, 12, 1).timestamp()) and prev_start(2026) == int(datetime(2025, 1, 1).timestamp())
lib2 = [{"id": "x", "artist": "A", "title": "x", "year": 1984, "suffix": "flac", "bitRate": 900},
        {"id": "y", "artist": "B", "title": "y", "year": 2001, "suffix": "mp3", "bitRate": 320}]
s2 = compute([dict(l) for l in seq], lib2, p["last"], p["prev"], int(datetime(2026, 5, 1).timestamp()))
assert [a for a, *_ in s2["comebacks"]] == ["Old"] and s2["rising"][0][0] == "B" and s2["fading"] == [("Gone", 1, 0)]
assert s2["median_year"] == 1984 and s2["lossless"] == 4 / 7 and s2["bitrate"] == 651, (s2["median_year"], s2["lossless"], s2["bitrate"])
assert abs(s2["loyalty"] - 1) < 1e-9  # 5 artists: all of them are the top 5
page = render(s2, 2026, seed=3, month=5)
for txt in ("On a loop", "rabbit hole", "favourite segue", "The fling", "The comeback", "Since last month", "class=guess"):
    assert txt in page, txt
from design import mood, rank_of, achievements, TIME_RANKS, EXPLORE_RANKS
assert rank_of(0, TIME_RANKS) == 0 and rank_of(60000, TIME_RANKS) == 5 and rank_of(10 ** 6, TIME_RANKS) == 7 and rank_of(150, EXPLORE_RANKS) == 2
earned = {n: tier for n, _, _, tier, _ in achievements(s2)}
assert earned == {"Ride or Die": 6, "Audiophile": 0}, earned  # all plays on the top 5: holographic; 4/7 lossless: bronze; 7 years: no traveller
nov = render(s2, 2026, seed=3, month=5)
assert "class=\"a ach holo" in nov and ">Holographic</i>" in nov  # the top tier: named tag, shimmering
assert {n: t for n, _, _, t, _ in achievements({**s2, "soulmate": {"match": .21}})}["Kindred Spirit"] == 3  # 21%: sapphire
assert "Badges earned" in nov and "2 of 16" in nov and "class=emb" not in nov  # monthly: achievements, no rank emblems
assert not any(x in nov for x in ("Loyalty score", "Audiophile check", "Time machine", "Navidrome library"))  # badges cover these; library is all-time
yr = render(s2, 2026, seed=3)
assert yr.count("class=emb") == 2 and "Badges earned" not in yr and "Next: <b>Daily Commuter</b>" in yr
assert "Loyalty score" in yr and "Audiophile check" in yr and yr.count("CASUAL LISTENER") == 2  # slide emblem + card emblem
assert "Your signature" in yr and "class=stamp" in yr and "class=coin" in yr and "Your signature" not in nov  # year only: badge slide + card stamp
assert nov.count("CASUAL LISTENER") == 0 and 'viewBox="0 0 400 712"' in yr and 'viewBox="0 0 400 660"' in nov
s3 = compute([dict(l) for l in seq], lib2, p["last"], p["prev"], int(datetime(2026, 5, 1).timestamp()), int(datetime(2026, 6, 1).timestamp()) - 1)
assert abs(s3["trend"] - (16 / 2 - 1)) < 1e-9, s3["trend"]  # 16 plays vs 2 in April, May is over
assert "Put another way" in render(s3, 2026, seed=3, month=5) and "neighbours" in mood(7.5, "month", False)
assert mood(-.3, "year", True).startswith("You’re on pace to listen 30% less than last year.")
print("new slides ok")
# overview: year card first, months newest first, recaps without meta.json still listed
import json, os, re, tempfile
from wrapped import build_index
site = tempfile.mkdtemp()
for slug, meta in (("2026", {"minutes": 34011, "artist": "A&B", "seed": 7,
                            "ranks": [[2, "Headphone Regular", "headphones"], [0, "Homebody", "compass"]]}), ("2026-10", None),
                   ("2026-11", {"minutes": 900, "partial": True, "badges": [["Night Owl", 250, "moon", 0], ["On Fire", 10, "flame", 1]]}),
                   ("2026-09", {"badges": [["Night Owl", 250, "moon", 2]]})):
    os.makedirs(f"{site}/{slug}")
    open(f"{site}/{slug}/index.html", "w").write("x")
    if meta:
        json.dump(meta, open(f"{site}/{slug}/meta.json", "w"))
build_index(site)
idx = open(f"{site}/index.html").read()
assert idx.index('href="2026/"') < idx.index('href="2026-11/"') < idx.index('href="2026-10/"'), idx
assert "34,011" in idx and "A&amp;B" in idx and "in progress" in idx and "4 recaps" in idx
from design import year_badges
assert sorted(year_badges([("2026-11", {"badges": [["Night Owl", 250, "moon", 0], ["On Fire", 10, "flame", 1]]}),
                           ("2026-09", {"badges": [["Night Owl", 250, "moon", 2]]}), ("2026", {})])) == [["Night Owl", 250, "moon", 2], ["On Fire", 10, "flame", 1]]
assert 'aria-label="Headphone Regular, rank 3 of 8"' in idx and "HOMEBODY" in idx and re.search(r'id="bg\d+-2026"', idx)
assert "Achievements: Night Owl (gold), On Fire (silver)" in idx  # September's gold rolls up to the year
assert "Night Owl (gold)" in idx.split('href="2026-09/"')[1] and "On Fire (silver), Night Owl" in idx
# a year still in progress: a skeleton gift on the overview, no link, no numbers; its own page is the same gift
json.dump({"minutes": 34011, "artist": "A&B", "partial": True}, open(f"{site}/2026/meta.json", "w"))
build_index(site)
idx = open(f"{site}/index.html").read()
assert 'href="2026/"' not in idx and "34,011" not in idx and "A&amp;B" not in idx and "hero tease" in idx and "data-year=2026" in idx
json.dump({"minutes": 34011, "partial": True, "sealed": False}, open(f"{site}/2026/meta.json", "w"))  # unwrapped on 25 December
build_index(site)
assert 'href="2026/"' in open(f"{site}/index.html").read()
from design import tease_page
tp = tease_page(2026)
assert "2026 isn’t over yet" in tp and "class=gift" in tp and "<audio" not in tp and "Professional Peeker" in tp
print("index ok")
# backfill: which finished periods are missing, per REFRESH mode
import wrapped
from wrapped import missing
first, now = datetime(2025, 11, 15).timestamp(), datetime(2026, 2, 10)
site = tempfile.mkdtemp()
assert missing(site, first, "both", now) == [(2025, 11), (2025, 12), (2026, 1), (2025, None)]
assert missing(site, first, "yearly", now) == [(2025, None)]
os.makedirs(f"{site}/2025-12"); open(f"{site}/2025-12/index.html", "w").write("x")
assert missing(site, first, "monthly", now) == [(2025, 11), (2025, 12), (2026, 1)]  # no meta.json: rebuilt
open(f"{site}/2025-12/meta.json", "w").write('{"badges": null}')
assert missing(site, first, "monthly", now) == [(2025, 11), (2025, 12), (2026, 1)]  # older design: rebuilt
open(f"{site}/2025-12/meta.json", "w").write(json.dumps({"v": wrapped.DESIGN}))
assert missing(site, first, "monthly", now) == [(2025, 11), (2026, 1)]  # up to date: skipped
# whole flow on fake history: one recap per past month, artists from earlier months aren't "new"
hist = [{"ts": int(datetime(2025, 11, 3).timestamp()), "artist": "Old", "title": "a", "album": "x", "secs": 200},
        {"ts": int(datetime(2025, 12, 3).timestamp()), "artist": "Old", "title": "a", "album": "x", "secs": 200},
        {"ts": int(datetime(2025, 12, 4).timestamp()), "artist": "Fresh", "title": "b", "album": "y", "secs": 200}]
wrapped.history = lambda env, start, end, library=(): [dict(l) for l in hist if start <= l["ts"] <= end]
wrapped.CACHE = tempfile.mkdtemp()
site = tempfile.mkdtemp()
real_picture, wrapped.artist_picture = wrapped.artist_picture, lambda *a: None  # no network in tests
wrapped.backfill(lambda k: None, site, "monthly", [], None, seed=1)
built = sorted(x for x in os.listdir(site) if os.path.isdir(f"{site}/{x}"))
assert built == ["2025-11", "2025-12"], built  # months without listens get no recap
dec = open(f"{site}/2025-12/index.html").read()
assert "New to you in December 2025" in dec and "Your biggest find: <b>Fresh</b>" in dec, "Old was heard in November"
assert os.path.isfile(f"{site}/index.html")
calls = []
wrapped.history = lambda *a: calls.append(a) or []
wrapped.backfill(lambda k: None, site, "monthly", [], None)  # all built or known empty: no history fetch at all
assert not calls, calls
print("backfill ok")
# decorations are SVG images: they must be valid XML or the browser silently shows nothing
import re as _re, urllib.parse, xml.etree.ElementTree as ET
n = 0
for i in range(60):
    for uri in _re.findall(r'class="decor[^"]*" alt="" src="data:image/svg\+xml,([^"]+)"', render(s, 2026, seed=i)):
        ET.fromstring(urllib.parse.unquote(uri)); n += 1
assert n > 60, n
print("decor ok")
# a 200 with an empty body (ListenBrainz hiccup) is retried, not fatal
import http.server, threading
bodies = [b"", b'{"ok": 1}']
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = bodies.pop(0); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
wrapped.time.sleep = lambda s: None
assert wrapped.get(f"http://127.0.0.1:{srv.server_port}/") == {"ok": 1} and not bodies
srv.shutdown()
print("retry ok")
# top % listener
import json as _json
import wrapped
from wrapped import bucket, fans, top_share
# Radiohead on ListenBrainz in 2026: the top 9 listeners, 16,610 listeners, 626,007 listens
rh = [9993, 8347, 6000, 5200, 4400, 3900, 3500, 3200, 2980]
assert 7 <= top_share(rh[-1], rh[:4], 16610, 626007) * 16610 <= 20  # fitted on the top 4, the 9th lands near rank 9
assert top_share(10, rh, 16610, 626007) > top_share(500, rh, 16610, 626007) > top_share(5000, rh, 16610, 626007)
assert bucket(.0004) == .1 and bucket(.013) == 2 and bucket(.5) == 50 and bucket(.6) is None
stat = lambda frm, top, users: _json.dumps({"payload": {"from_ts": frm, "total_user_count": users, "total_listen_count": users * 40,
                                                        "listeners": [{"user_name": u, "listen_count": c} for u, c in top]}}).encode()
y0 = int(datetime(2025, 1, 1).timestamp())
calls = []
def fake_get(url, headers=None, raw=False):
    calls.append(url)
    if "musicbrainz" in url:
        return {"artists": [{"id": "mb-b", "name": "B", "score": 100}]}
    if "mb-a" in url:  # we're the 2nd biggest listener of A
        return stat(y0, [("x", 9000), ("Me", 4000), ("z", 3000)], 5000), ""
    if "mb-b" in url:
        return stat(y0, [("x", 900), ("y", 800), ("z", 700)], 3000), ""
    return b"", ""  # 204: no stats
wrapped.get, wrapped.time.sleep = fake_get, lambda s: None
art = [("A", 300), ("B", 200), ("C", 50), ("D", 3)]
ls = [{"artist": "A", "mbid": "mb-a"}, {"artist": "C", "mbid": "mb-c"}]
f = fans(2025, art, ls, "me", now=datetime(2026, 3, 1))
assert [r["artist"] for r in f] == ["A", "B"] and f[0]["rank"] == 2 and f[0]["top"] == .1 and f[1]["rank"] is None, f
assert all("range=year" in u for u in calls if "listenbrainz" in u) and not any("mb-d" in u or "D" in u for u in calls)  # D: under 10 plays
assert fans(2023, art, ls, now=datetime(2026, 3, 1)) is None  # ListenBrainz has no listener stats that old
y_old = int(datetime(2024, 1, 1).timestamp())
wrapped.get = lambda url, headers=None, raw=False: {"artists": []} if "musicbrainz" in url else (stat(y_old, [("x", 900)], 3000), "")  # still 2024's numbers on Jan 2
assert fans(2025, art, ls, now=datetime(2026, 1, 2)) == "pending" and fans(2025, art, ls, now=datetime(2026, 1, 25)) is None
yr = render({**s2, "fans": f}, 2025, seed=3)
assert "Top listener" in yr and "Top 0.1%" in yr and "#2</b> of 5,000" in yr and "top 50%" not in yr
assert "Top listener" not in render({**s2, "fans": "pending"}, 2025, seed=3) and "Top listener" not in render({**s2, "fans": f}, 2025, seed=3, month=5)
print("top listener ok")
# media: whole songs, smaller covers, nothing deleted
import os as _os, tempfile
from wrapped import fetch_media
song = b"\xff\xfb\x90\x00" * 1000
out = tempfile.mkdtemp()
_os.makedirs(f"{out}/media")
open(f"{out}/media/s1.mp3", "wb").write(song)  # already downloaded: reused, not fetched again
open(f"{out}/media/gone.mp3", "wb").write(b"a song no slide plays any more")
fetched = []
def media_get(url, headers=None, raw=False):
    fetched.append(url)
    return (song if "stream" in url else b"jpeg"), ("audio/mpeg" if "stream" in url else "image/jpeg")
wrapped.get = media_get
nd = lambda ep, **p: f"http://nd/{ep}?" + "&".join(f"{k}={v}" for k, v in sorted(p.items()))
m = fetch_media(nd, {"artist": {"id": "s1", "title": "T", "artist": "A"}, "track": {"id": "s2", "title": "U", "artist": "B"}}, out)
assert m["artist"] == {"title": "T", "artist": "A", "audio": "media/s1.mp3", "cover": "media/s1-300.jpg", "cover_lg": "media/s1-600.jpg"}, m["artist"]
assert m["track"]["audio"] == "media/s2.mp3" and m["track"]["cover_lg"] == "media/s2-600.jpg"
assert not any("stream" in u and "id=s1" in u for u in fetched) and any("size=300" in u for u in fetched) and any("size=600" in u for u in fetched)
assert _os.path.exists(f"{out}/media/gone.mp3")
print("media ok")
# serve.py: keep-alive, ranges, immutable media
import functools as _ft, http.client as _hc
from serve import Handler, Server
srv2 = Server(("127.0.0.1", 0), _ft.partial(Handler, directory=out))
threading.Thread(target=srv2.serve_forever, daemon=True).start()
open(f"{out}/index.html", "w").write("<p>hi</p>" * 100)
c = _hc.HTTPConnection("127.0.0.1", srv2.server_port, timeout=5)
c.request("GET", "/media/s1.mp3", headers={"Range": "bytes=0-99"}); r = c.getresponse(); body = r.read()
assert r.status == 206 and body == song[:100] and "immutable" in r.headers["Cache-Control"]
c.request("GET", "/media/s1.mp3", headers={"Range": f"bytes={len(song) + 5}-"}); r = c.getresponse(); r.read()
assert r.status == 416
c.request("GET", "/", headers={"Accept-Encoding": "gzip"}); r = c.getresponse(); r.read()  # the same connection, three requests in
assert r.status == 200 and r.headers["Content-Encoding"] == "gzip" and r.headers["Cache-Control"] == "no-cache" and r.version == 11
srv2.shutdown()
print("serve ok")
# listening soulmate
from wrapped import soulmate
def fake_get(url, headers=None, raw=False):
    if "similar-users" in url:
        return {"payload": [{"user_name": "bob", "similarity": .12}, {"user_name": "gvt", "similarity": .2}]}
    assert "/user/gvt/artists?range=year" in url, url
    return _json.dumps({"payload": {"from_ts": y0, "artists": [{"artist_name": "b"}, {"artist_name": "D"}, {"artist_name": "Z"}]}}).encode(), ""
wrapped.get = fake_get
sm = soulmate(2025, art, "me", now=datetime(2026, 3, 1))
assert sm == {"user": "gvt", "match": .2, "common": [["B", 200], ["D", 3]]}, sm
assert soulmate(2023, art, "me", now=datetime(2026, 3, 1)) is None and soulmate(2025, art, None) is None
yr = render({**s2, "soulmate": sm}, 2025, seed=3)
assert "Your listening soulmate" in yr and "20%</b> musical match" in yr and "on repeat" in yr
assert "on repeat" not in render({**s2, "soulmate": {**sm, "common": []}}, 2025, seed=3)
assert "Your listening soulmate" in render({**s2, "soulmate": sm}, 2025, seed=3, month=5)  # months too (and their Kindred Spirit)
urls = []
wrapped.get = lambda url, headers=None, raw=False: urls.append(url) or ({"payload": [{"user_name": "gvt", "similarity": .2}]} if "similar" in url else (b"", ""))
assert soulmate(2025, art, "me", now=datetime(2026, 1, 3), month=12)["common"] == [] and "range=month" in urls[-1]
assert soulmate(2025, art, "me", now=datetime(2026, 1, 3), month=10) is None
print("soulmate ok")
# Navidrome's own play history: token login, paged /api/scrobble, song ids looked up in the library
import importlib, json as _j
wrapped = importlib.reload(wrapped)  # undo the fake get above
class ND(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        assert _j.loads(self.rfile.read(int(self.headers["Content-Length"]))) == {"username": "u", "password": "p"}
        self.reply({"token": "T"})
    def do_GET(self):
        assert self.headers["x-nd-authorization"] == "Bearer T"
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        assert q["from"] == ["100"] and q["to"] == ["999"]
        a, b = int(q["_start"][0]), int(q["_end"][0])
        rows = [{"id": i, "mediaFileId": "s1" if i % 2 else "gone", "submissionTime": 100 + i} for i in range(7000)][a:b]
        self.reply(rows)
    def reply(self, o):
        b = _j.dumps(o).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), ND); threading.Thread(target=srv.serve_forever, daemon=True).start()
lib = [{"id": "s1", "artist": "A", "title": "t", "album": "x", "duration": 180}]
got = list(wrapped.nd_scrobbles(f"http://127.0.0.1:{srv.server_port}/", "u", "p", lib, 100, 999))
assert len(got) == 3500 and got[0] == {"ts": 101, "artist": "A", "title": "t", "album": "x", "secs": 180, "mbid": None}, got[:1]
srv.shutdown()
print("navidrome scrobbles ok")
# songs not in the library get length and genre from ListenBrainz's metadata, cached
wrapped.CACHE = tempfile.mkdtemp()
urls = []
wrapped.get = lambda url, *a, **k: urls.append(url) or {"r1": {"recording": {"length": 240000}, "tag": {"artist": [
    {"tag": "uk", "count": 9}, {"tag": "indie rock", "count": 5, "genre_mbid": "g"}, {"tag": "rock", "count": 3, "genre_mbid": "g"}]}}}
lib = [{"id": "s1", "artist": "A", "title": "t", "genre": "Indie Rock"}]
ls = [{"artist": "B", "title": "u", "secs": None, "rmbid": "r1"}, {"artist": "B", "title": "v", "secs": None, "rmbid": "r2"},
      {"artist": "A", "title": "t", "secs": None, "rmbid": "r3"}]  # in the library: left alone
wrapped.describe(ls, lib)
assert ls[0]["secs"] == 240 and ls[0]["genres"] == ["Indie Rock"], ls[0]  # library spelling
assert ls[1]["secs"] is None and "genres" not in ls[1] and "genres" not in ls[2]
assert len(urls) == 1 and "recording_mbids=r1,r2&" in urls[0], urls
wrapped.describe([dict(l, secs=None) for l in ls], lib)
assert len(urls) == 1, "misses are cached too"
print("metadata ok")
# a top artist with no library song gets their Wikidata picture
calls = []
def fake_get(url, headers=None, raw=False):
    calls.append(url)
    if "musicbrainz" in url:
        return {"relations": [{"type": "wikidata", "url": {"resource": "https://www.wikidata.org/wiki/Q1"}}]}
    if "wikidata" in url:
        return {"entities": {"Q1": {"claims": {"P18": [{"mainsnak": {"datavalue": {"value": "A b.jpg"}}}]}}}}
    return b"JPEG", "image/jpeg"
wrapped.get, wrapped.time.sleep = fake_get, lambda s: None
d = tempfile.mkdtemp()
rel = wrapped.artist_picture("Band", "m1", d)
assert rel.startswith("media/artist-") and open(f"{d}/{rel}", "rb").read() == b"JPEG"
assert calls[-1].endswith("Special:FilePath/A%20b.jpg?width=600"), calls
assert wrapped.artist_picture("Band", "m1", d) == rel and len(calls) == 3, "cached in the recap folder"
wrapped.get = lambda url, *a, **k: {"relations": []}
assert wrapped.artist_picture("Other", "m2", d) is None
print("artist picture ok")
# styling, contrast, payload & serve regressions
from design import Gen as _Gen, contrast as _contrast
for _seed in range(200):
    _g = _Gen(_seed)
    assert _contrast(_g.card["ink"], _g.card["accent"]) >= 4.5, f"seed {_seed} sticker contrast"
    assert _contrast(_g.card["poster_fill"], _g.card["bg"]) >= 3.0, f"seed {_seed} poster year contrast"
for _k in _Gen.CORNER + _Gen.BAND + ["motif"]:  # every decoration, everywhere it can go: valid XML and light enough to inline
    for _sp in (("top", "bottom") if _k in _Gen.BAND else ("tl", "br")):
        _g = _Gen(5)
        _uri = _g.decor(_k, "#223344", "#445566", "#ffee88", _sp)
        ET.fromstring(urllib.parse.unquote(_uri.split("svg+xml,")[1].split('"')[0]))
        assert len(_uri) < 14000, (_k, len(_uri))
_rad_g = _Gen(0)
_rad_g.chart_v = ["radial"]
_rad_html = _rad_g.chart([10, 40, 80, 60, 20], ["60s", "70s", "80s", "90s", "00s"], 0)
assert "class=rbase" in _rad_html and 'viewBox="-30 -30 260 260"' in _rad_html, _rad_html
_rk_g = _Gen(0)
for _lv in ("list", "podium", "tiles", "spines"):
    _rk_g.list_v = [_lv]
    _rk_html = _rk_g.ranks([("Two", 20), ("Three", 15), ("Four", 10), ("Five", 5)], 0, start=2)
    if _lv == "list":
        assert "counter-reset:n 1" in _rk_html, _rk_html
    elif _lv == "podium":
        assert "<b>2</b>" in _rk_html and "start=5" in _rk_html, _rk_html
    elif _lv == "tiles":
        assert "<b>2</b>" in _rk_html and "<b>5</b>" in _rk_html, _rk_html
    else:
        assert "<b>2</b><span>Two" in _rk_html and "<small>20</small>" in _rk_html, _rk_html
assert wrapped.sniff_image(b"\x89PNG\r\n\x1a\nrest") == (".png", "image/png")
assert wrapped.sniff_image(b"RIFF\x00\x00\x00\x00WEBP") == (".webp", "image/webp")
assert wrapped.sniff_image(b"\xff\xd8\xff") == (".jpg", "image/jpeg")
# negative artist picture lookups are cached too
_miss_calls = []
wrapped.get = lambda url, *a, **k: _miss_calls.append(url) or {"relations": []}
assert wrapped.artist_picture("NoPic", "m9", d) is None
assert wrapped.artist_picture("NoPic", "m9", d) is None and len(_miss_calls) == 1, "negative picture lookup cached"
# serve.py never marks 404 /media/ as immutable
srv3 = Server(("127.0.0.1", 0), _ft.partial(Handler, directory=out))
threading.Thread(target=srv3.serve_forever, daemon=True).start()
c3 = _hc.HTTPConnection("127.0.0.1", srv3.server_port, timeout=5)
c3.request("GET", "/media/missing.mp3"); r3 = c3.getresponse(); r3.read()
assert r3.status == 404 and "immutable" not in r3.headers["Cache-Control"], r3.headers["Cache-Control"]
srv3.shutdown()
print("regressions ok")
# badges: one of a kind. The rim spells out 64 bits of the fingerprint, so a different listener or seed is always a different badge
import re as _r
from design import MOTIFS, SEASONS, WORLD, YEAR_THEMES, card_badges, signature_stats
def _ticks(svg):  # read the number back off the drawing: long tick 1, short tick 0
    d = _r.search(r'class=code d="([^"]+)"', svg)[1]
    ln = [((float(a) - float(c)) ** 2 + (float(b) - float(e_)) ** 2) ** .5 for a, b, c, e_ in _r.findall(r"M([\d.]+),([\d.]+)L([\d.]+),([\d.]+)", d)]
    return "".join("1" if x > 1 else "0" for x in ln)
_st, _seen, _emb = signature_stats(s2, "2026"), set(), set()
for _i in range(400):  # same stats, same design seed, different listening history
    _g = _Gen(7, None, f"listener {_i}")
    _svg = _g.signature_body(_st)
    assert int(_ticks(_svg), 2) == int(_g.serial.replace("-", ""), 16), _i
    _seen.add(_r.sub(r"sg\d+", "", _svg)); _emb.add(_r.sub(r"bg\d+", "", _g.emblem_body(2, "Headphone Regular", "headphones")))
assert len(_seen) == len(_emb) == 400
assert len({_Gen(_i, None, "same listener").serial for _i in range(400)}) == 400
_l = [dict(l) for l in seq]
_dec = {"ts": int(datetime(2026, 12, 28).timestamp()), "artist": "A", "title": "x", "album": "", "secs": 200}
_p = lambda ls: compute([dict(l) for l in ls], lib2)["print"]
assert _p(_l) == _p(_l + [_dec]) != _p(_l[1:]) and _p([_dec])  # topping December up keeps the badge; other plays make another
# seasons: every month and both year parties have motifs that draw, and nothing else turns up
assert set(SEASONS) == set(range(1, 13)) and all(m in MOTIFS for _, _, ms in [*SEASONS.values(), *YEAR_THEMES] for m in ms)
for _m in range(1, 13):
    render(s2, 2026, seed=_m, month=_m)
assert not any(x in open(f).read().lower() for f in ("design.py", "wrapped.py", "scripts/demo_site.py") for x in ("hanuk", "hannuk"))
# origins: artists to countries, cached, slide shows them; interactive slides are there
wrapped.CACHE = tempfile.mkdtemp()
urls = []
wrapped.get = lambda url, *a, **k: urls.append(url) or [{"artist_mbid": "m-a", "area": "Japan"}, {"artist_mbid": "m-b", "area": "Scotland"}, {"artist_mbid": "m-c", "area": "Osaka"}]
_ls = [{"artist": "A", "mbid": "m-a"}] * 3 + [{"artist": "B", "mbid": "m-b"}] * 2 + [{"artist": "C", "mbid": "m-c"}]
_o = wrapped.origins(_ls)
assert _o["countries"] == [("JP", "Japan", 3, "A"), ("GB", "United Kingdom", 2, "B")] and _o["n"] == 2 and _o["known"] == 5 / 6, _o
assert wrapped.origins(_ls) == _o and len(urls) == 1, "cached"
wrapped.get = lambda *a, **k: {"artists": []}
assert wrapped.origins([{"artist": "Z"}]) is None
_pg = render({**s2, "origins": _o, "minutes": 5000}, 2026, seed=3)
assert all("z" in d and "h0M" not in d for d in _r.findall(r'<path class=(?:land|ct)[^>]* d="([^"]+)"', _pg)) and "class=land" in _pg, "map dots must be filled shapes: phones join zero-length strokes into streaks"
assert "Where your music comes from" in _pg and "data-c=JP" in _pg and "<b>60%</b>" in _pg
for _x in ('class="dial ix"', 'class="scratch ix"', 'class="rec ix"', 'class="chart ix"', 'class="sig ix"'):
    assert _x in _pg, _x
assert all(c in WORLD["names"] for c in WORLD["dots"]) and all(c in WORLD["dots"] for c in WORLD["alias"].values())
print("badges, seasons, origins ok")
