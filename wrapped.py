#!/usr/bin/env python3
"""Music Wrapped from ListenBrainz + Last.fm + Navidrome. Stdlib only.

Config via env vars (each source optional, set at least one of LB/Last.fm):
  LB_USER, LB_TOKEN (optional)          ListenBrainz
  LASTFM_USER, LASTFM_KEY               Last.fm (key: https://www.last.fm/api/account/create)
  ND_URL, ND_USER, ND_PASS              Navidrome (its own play history, durations, genres, library stats, slide audio)

Usage: python3 wrapped.py [--year 2026] [--month 11] [--out wrapped]
Output is a self-contained folder (index.html + media/) - zip it or put it on any static host to share.
"""
import argparse, base64, hashlib, heapq, http.client, json, math, os, secrets, sys, time, urllib.parse, urllib.request
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timedelta
from statistics import NormalDist

from design import WORLD, Gen, achievements, card_badges, index_page, render, signature_stats, tease_page

UA = "music-wrapped/1.0"
DEFAULT_SECS = 210  # fallback track length when no source knows it
CACHE = "cache"


def get(url, headers=None, raw=False):
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return (r.read(), r.headers.get("Content-Type", "")) if raw else json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(int(e.headers.get("X-RateLimit-Reset-In") or 2 ** attempt))
                continue
            raise
        except (ValueError, OSError, http.client.HTTPException) as e:  # empty/garbled body, dropped connection, timeout
            if attempt == 4:
                raise
            print(f"  retrying {url.split('?')[0]}: {e!r}", file=sys.stderr)
            time.sleep(2 ** attempt)


def write_atomic(path, data, mode="w"):
    """Write via a sibling temp file and os.replace so crashes never leave a truncated JSON/HTML file."""
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, mode) as f:
        f.write(data)
    os.replace(tmp, path)


def read_json(path, default=None):
    with open(path) as f:
        return json.load(f)


def sniff_image(data):
    """(ext, mime) from image magic bytes; falls back to jpeg."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp", "image/webp"
    if data.startswith(b"GIF8"):
        return ".gif", "image/gif"
    return ".jpg", "image/jpeg"


def key(artist, title=""):
    return (artist or "").strip().lower(), (title or "").strip().lower()


# ---------- sources: each yields dicts {ts, artist, title, album, secs?} ----------

def listenbrainz(user, token, start, end):
    hdr = {"Authorization": f"Token {token}"} if token else {}
    max_ts, seen = end, set()
    while True:
        q = urllib.parse.urlencode({"max_ts": max_ts, "count": 1000})  # API forbids min_ts+max_ts together
        listens = get(f"https://api.listenbrainz.org/1/user/{urllib.parse.quote(user)}/listens?{q}", hdr)["payload"]["listens"]
        if not listens:
            return
        for l in listens:
            m = l["track_metadata"]
            sig = (l["listened_at"], m.get("artist_name"), m.get("track_name"))
            if sig in seen:
                continue
            seen.add(sig)
            info = m.get("additional_info") or {}
            ms = info.get("duration_ms") or (info.get("duration") or 0) * 1000
            ids = (m.get("mbid_mapping") or {}).get("artist_mbids") or info.get("artist_mbids") or []
            yield {"ts": l["listened_at"], "artist": m.get("artist_name"), "title": m.get("track_name"),
                   "album": m.get("release_name"), "secs": ms / 1000 if ms else None,
                   "rmbid": (m.get("mbid_mapping") or {}).get("recording_mbid") or info.get("recording_mbid"),
                   "mbid": ids[0] if len(ids) == 1 else None}  # collaborations have several: no single artist to rank against
        nxt = listens[-1]["listened_at"]
        if nxt >= max_ts:  # guard against a full page all at the exact same timestamp
            return
        max_ts = nxt
        if max_ts < start:
            return
        print(f"  listenbrainz: {datetime.fromtimestamp(max_ts):%Y-%m-%d}", file=sys.stderr)


def lastfm(user, api_key, start, end):
    page, pages = 1, 1
    while page <= pages:
        q = urllib.parse.urlencode({"method": "user.getrecenttracks", "user": user, "api_key": api_key,
                                    "from": start, "to": end, "limit": 200, "page": page, "format": "json"})
        rt = get(f"https://ws.audioscrobbler.com/2.0/?{q}")["recenttracks"]
        pages = int(rt["@attr"]["totalPages"])
        tracks = rt["track"] if isinstance(rt["track"], list) else [rt["track"]]
        for t in tracks:
            if "date" not in t:  # now playing
                continue
            yield {"ts": int(t["date"]["uts"]), "artist": t["artist"]["#text"], "title": t["name"],
                   "album": t["album"]["#text"], "secs": None, "rmbid": t.get("mbid") or None}
        print(f"  last.fm: page {page}/{pages}", file=sys.stderr)
        page += 1


def nd_scrobbles(base, user, pw, library, start, end):
    """Plays Navidrome logged itself (its /api/scrobble Native API, July 2026 on). Each row is a song id, looked up in library."""
    req = urllib.request.Request(f"{base.rstrip('/')}/auth/login", json.dumps({"username": user, "password": pw}).encode(),
                                 {"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        hdr = {"x-nd-authorization": f"Bearer {json.load(r)['token']}"}
    by_id, off, n = library_index(library)["by_id"], 0, 5000
    while True:
        q = urllib.parse.urlencode({"from": start, "to": end, "_sort": "submission_time", "_order": "ASC", "_start": off, "_end": off + n})
        rows = get(f"{base.rstrip('/')}/api/scrobble?{q}", hdr)
        for r in rows:
            s = by_id.get(r["mediaFileId"])  # ponytail: plays of songs since deleted are dropped, /api/song could resolve them
            if s:
                yield {"ts": r["submissionTime"], "artist": s.get("artist"), "title": s.get("title"),
                       "album": s.get("album"), "secs": s.get("duration"), "mbid": None}
        if len(rows) < n:
            return
        off += n
        print(f"  navidrome: {datetime.fromtimestamp(rows[-1]['submissionTime']):%Y-%m-%d}", file=sys.stderr)


def subsonic(base, user, pw):
    """Returns url(endpoint, **params) with token auth."""
    def url(ep, **params):
        salt = secrets.token_hex(6)
        q = {"u": user, "t": hashlib.md5((pw + salt).encode()).hexdigest(), "s": salt,
             "v": "1.16.1", "c": "wrapped", "f": "json", **params}
        return f"{base.rstrip('/')}/rest/{ep}?{urllib.parse.urlencode(q)}"
    return url


def navidrome(nd):
    """Whole library via search3 with empty query (Navidrome supports it)."""
    songs, off = [], 0
    while True:
        r = get(nd("search3", query="", songCount=500, songOffset=off, artistCount=0, albumCount=0))["subsonic-response"]
        if r["status"] != "ok":
            raise SystemExit(f"navidrome: {r.get('error')}")
        batch = r.get("searchResult3", {}).get("song", [])
        songs += batch
        if len(batch) < 500:
            return songs
        off += 500


def past(listens_before, prev_start):
    """What came before a period: {"last": {artist key: last listen ts}, "prev": {artist key: [name, plays since prev_start]}}."""
    last, prev = {}, {}
    for l in listens_before:
        k = key(l["artist"])[0]
        last[k] = max(last.get(k, 0), l["ts"])
        if l["ts"] >= prev_start and l["artist"]:
            prev.setdefault(k, [l["artist"], 0])[1] += 1
    return {"last": last, "prev": prev}


def pasts(listens, periods):
    """{(start, prev_start): past(listens before start, prev_start)} for each (start, prev_start), from one pass over sorted listens
    instead of one pass per period."""
    out, last, i, ts = {}, {}, 0, lambda l: l["ts"]
    for start, prev_start in sorted(set(periods)):
        for l in listens[i:(j := bisect_left(listens, start, i, key=ts))]:
            last[key(l["artist"])[0]] = l["ts"]  # sorted: the latest listen so far is the last one
        i = j
        out[start, prev_start] = {"last": dict(last), "prev": past(listens[bisect_left(listens, prev_start, 0, i, key=ts):i], prev_start)["prev"]}
    return out


def past_cached(name, fetch, prev_start):
    """past() of fetch()'s listens, cached: the past doesn't change (delete cache/ after big imports)."""
    path = os.path.join(CACHE, f"past-{name}.json")
    if os.path.exists(path):
        return read_json(path)
    p = past(fetch(), prev_start)
    os.makedirs(CACHE, exist_ok=True)
    write_atomic(path, json.dumps(p))
    return p


def fetch_media(nd, songs, out, large=("artist", "track", "album", "summary")):
    """Download each slide's song (mp3 transcode) and its cover into out/media. Covers are 300px (a blurred backdrop and
    a thumbnail); the slides in large also get a 600px one, for the summary card's image export and the overview."""
    os.makedirs(os.path.join(out, "media"), exist_ok=True)
    media = {}
    for slide, song in songs.items():
        if not song:
            continue
        m = {"title": song.get("title"), "artist": song.get("artist")}
        sid, art = song["id"], song.get("coverArt") or song["id"]
        jobs = [("audio", f"media/{sid}.mp3", "stream", {"id": sid, "format": "mp3", "maxBitRate": 128}),
                ("cover", f"media/{sid}-300.jpg", "getCoverArt", {"id": art, "size": 300})]
        if slide in large:
            jobs.append(("cover_lg", f"media/{sid}-600.jpg", "getCoverArt", {"id": art, "size": 600}))
        for kind, path, ep, params in jobs:
            full = os.path.join(out, path)
            if not os.path.exists(full):
                try:
                    data, ctype = get(nd(ep, **params), raw=True)
                except Exception as ex:
                    print(f"  skip {kind} for {m['title']}: {ex}", file=sys.stderr)
                    continue
                if not ctype.startswith(("audio", "image")):  # subsonic returns errors as JSON with 200
                    print(f"  skip {kind} for {m['title']}: {data[:120]!r}", file=sys.stderr)
                    continue
                write_atomic(full, data, "wb")
            m[kind] = path
        media[slide] = m
        print(f"  media: {slide} -> {m['title']}", file=sys.stderr)
    return media


# ---------- stats ----------

def merge(*sources):
    """Combine sources, drop cross-scrobbles (same track within 2 min)."""
    out, last = [], {}
    for s in sorted((s for src in sources for s in src), key=lambda s: s["ts"]):
        k = key(s["artist"], s["title"])
        if k in last and s["ts"] - last[k] < 120:
            continue
        last[k] = s["ts"]
        out.append(s)
    return out


def longest_streak(days):
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best, prev = max(best, run), d
    return best


def genres_of(song):
    return [g.strip() for g in ((song or {}).get("genre") or "").split(";") if g.strip()]


LOSSLESS = {"flac", "wav", "aiff", "aif", "ape", "wv", "dsf", "dff", "alac"}
GAP = 30 * 60  # silence longer than this (after a song ends) starts a new session


def sequence(listens):
    """Stats that only the order of listens gives: loop, longest session, segue, fling. listens sorted by ts."""
    out = {"loop": None, "session": None, "segue": None, "fling": None}
    if not listens:
        return out
    k = lambda l: key(l["artist"], l["title"])
    near = lambda a, b: b["ts"] - a["ts"] <= GAP + (a["secs"] or DEFAULT_SECS)
    best, run = (0, None), 1
    for i in range(1, len(listens) + 1):  # longest run of one song back to back, in one sitting
        if i < len(listens) and k(listens[i]) == k(listens[i - 1]) and near(listens[i - 1], listens[i]):
            run += 1
            continue
        if run > best[0]:
            best = (run, listens[i - 1])
        run = 1
    if best[0] >= 3:
        l = best[1]
        out["loop"] = {"title": l["title"], "artist": l["artist"], "n": best[0], "when": l["when"]}
    sessions, cur, segues = [], [listens[0]], Counter()
    for a, b in zip(listens, listens[1:]):
        if not near(a, b):
            sessions.append(cur)
            cur = []
        elif a["artist"] and b["artist"] and key(a["artist"]) != key(b["artist"]):
            segues[(a["artist"], b["artist"])] += 1
        cur.append(b)
    sessions.append(cur)
    ses = max(sessions, key=lambda x: x[-1]["ts"] - x[0]["ts"])
    path = list(dict.fromkeys(l["artist"] for l in ses if l["artist"]))
    if len(ses) >= 5:
        out["session"] = {"start": ses[0]["when"], "end": datetime.fromtimestamp(ses[-1]["ts"] + (ses[-1]["secs"] or DEFAULT_SECS)),
                          "plays": len(ses), "path": path, "ids": {id(l) for l in ses}}
    top_segue = segues.most_common(1)[0] if segues else None
    if top_segue and top_segue[1] >= 3:
        out["segue"] = top_segue
    end, plays = listens[-1]["ts"], {}
    for l in listens:
        plays.setdefault(k(l), []).append(l)
    # a fling: at least 5 plays all inside one week, then nothing for the last 2+ weeks of the period
    flings = [p for p in plays.values() if len(p) >= 5 and p[-1]["ts"] - p[0]["ts"] <= 7 * 86400 and end - p[-1]["ts"] >= 14 * 86400]
    if flings:
        p = max(flings, key=len)
        out["fling"] = {"title": p[0]["title"], "artist": p[0]["artist"], "n": len(p), "start": p[0]["when"], "end": p[-1]["when"]}
    return out


_LIB = (None, None)


def library_index(library):
    """Lookups and stats over the library, built once per library list: backfill reuses one library for every period."""
    global _LIB
    if _LIB[0] is not library:  # holding a reference keeps the identity check sound
        _LIB = (library, {"by_key": {key(s.get("artist"), s.get("title")): s for s in library},
                          "by_id": {s["id"]: s for s in library},
                          "genres": {g.lower(): g for s in library for g in genres_of(s)},
                          "top": heapq.nlargest(5, library, key=lambda s: s.get("playCount", 0)),
                          "starred": sum(1 for s in library if s.get("starred")),
                          "never": sum(1 for s in library if not s.get("playCount"))})
    return _LIB[1]


def describe(listens, library):
    """Length and genre, from ListenBrainz's MusicBrainz metadata, for listens of songs not in the library: 100 recordings a
    request, cached in cache/lb-meta.json for good (recordings don't change length). Genre: the artist's most voted genre tag,
    spelled like the library's genre if it has it."""
    idx = library_index(library)
    todo = [l for l in listens if l.get("rmbid") and key(l["artist"], l["title"]) not in idx["by_key"]]
    path = os.path.join(CACHE, "lb-meta.json")
    meta = read_json(path) if os.path.exists(path) else {}
    need = sorted({l["rmbid"] for l in todo} - meta.keys())
    for i in range(0, len(need), 100):
        try:
            got = get(f"{LB_API}/metadata/recording/?" + urllib.parse.urlencode({"recording_mbids": ",".join(need[i:i + 100]), "inc": "artist tag"}, safe=","))  # encoded commas get a 502
        except Exception as ex:  # slides fall back to the default length and library genres
            print(f"  metadata: skip: {ex!r}", file=sys.stderr)
            break
        for r in need[i:i + 100]:
            m = got.get(r) or {}
            tags = [t for t in (m.get("tag") or {}).get("artist") or [] if t.get("genre_mbid")]
            meta[r] = [(m.get("recording") or {}).get("length"), max(tags, key=lambda t: t["count"])["tag"] if tags else None]
        print(f"  metadata: {min(i + 100, len(need))}/{len(need)} recordings", file=sys.stderr)
    if need:
        os.makedirs(CACHE, exist_ok=True)
        write_atomic(path, json.dumps(meta))
    for l in todo:
        ms, g = meta.get(l["rmbid"], (None, None))
        l["secs"] = l["secs"] or (ms and ms / 1000)
        if g:
            l["genres"] = [idx["genres"].get(g.lower()) or g.title()]


def fingerprint(listens):
    """Hash of who played what, when: no two people share one. A December recap comes out on the 25th and is topped up later, so
    a year is hashed without its December (if it has anything else) and a rebuild keeps the badge people already shared."""
    settled = [l for l in listens if l["when"].month < 12] or listens
    return hashlib.sha256("\n".join(f"{l['ts']}|{'|'.join(key(l['artist'], l['title']))}" for l in settled).encode()).hexdigest()


def compute(listens, library, last=None, prev=None, start=None, end=None):
    """last: {artist key: last listen ts before the period}, prev: {artist key: [name, plays]} in the previous period
    (both from past()), start/end: the period's first and last second (comebacks, and the pace of one still running)."""
    last, prev = last or {}, prev or {}
    idx = library_index(library)
    lib = idx["by_key"]
    secs, genres = 0, Counter()
    for l in listens:
        l["song"] = lib.get(key(l["artist"], l["title"]))
        l["when"] = datetime.fromtimestamp(l["ts"])
        secs += l["secs"] or (l["song"] or {}).get("duration") or DEFAULT_SECS
        genres.update(genres_of(l["song"]) or l.get("genres", ()))
    days = Counter(l["when"].date() for l in listens)
    artists = Counter(l["artist"] for l in listens if l["artist"])
    tracks = Counter((l["title"], l["artist"]) for l in listens if l["title"])
    albums = Counter((l["album"], l["artist"]) for l in listens if l["album"])
    akey = {a: key(a)[0] for a in artists}
    new = [(a, n) for a, n in artists.most_common() if akey[a] not in last]
    seq = sequence(listens)
    first_ts = {}
    for l in listens:
        first_ts.setdefault(key(l["artist"])[0], l["ts"])
    start = start or (listens[0]["ts"] if listens else 0)
    # comeback: heard before, then over a year of silence before this period
    back = sorted(((a, n, (first_ts[akey[a]] - last[akey[a]]) / 86400) for a, n in artists.most_common()
                   if akey[a] in last and start - last[akey[a]] >= 365 * 86400), key=lambda x: -x[1])
    cur = {akey[a]: (a, n) for a, n in artists.items()}
    rising = sorted(((a, prev[k][1], n) for k, (a, n) in cur.items() if k in prev and n > prev[k][1]), key=lambda x: x[1] - x[2])
    fading = sorted(((nm, p, cur.get(k, (0, 0))[1]) for k, (nm, p) in prev.items() if p > cur.get(k, (0, 0))[1]), key=lambda x: x[2] - x[1])
    years = sorted(int(l["song"]["year"]) for l in listens if l["song"] and l["song"].get("year"))
    fmts = Counter((l["song"].get("suffix") or "?").lower() for l in listens if l["song"])
    rates = [l["song"]["bitRate"] for l in listens if l["song"] and l["song"].get("bitRate")]
    by_month = Counter(l["when"].month for l in listens)
    by_hour = Counter(l["when"].hour for l in listens)
    months, hours = [by_month[m] for m in range(1, 13)], [by_hour[h] for h in range(24)]
    by_day = Counter(l["when"].weekday() for l in listens)
    by_week = Counter(min(51, (l["when"].timetuple().tm_yday - 1) // 7) for l in listens)
    top_day = days.most_common(1)[0] if days else None
    lib_top, by_id = idx["top"], idx["by_id"]
    known = [l for l in listens if l["song"]]

    def pick(pred=None):
        """Most-played library song among listens matching pred."""
        c = Counter(l["song"]["id"] for l in known if pred is None or pred(l))
        return by_id[c.most_common(1)[0][0]] if c else None

    first = lambda c: c.most_common(1)[0][0] if c else None
    # hoisted out of the pick() predicates below, which run once per listen
    top_album, top_genre = first(albums), first(genres)
    mid_decade = years[len(years) // 2] // 10 if years else None
    ses_ids = seq["session"]["ids"] if seq["session"] else ()
    top_artist, second = (artists.most_common(2) + [(None, 0)] * 2)[:2]
    peak_m, peak_h = months.index(max(months)) + 1, hours.index(max(hours))
    songs = {
        "intro": pick(), "track": pick(), "summary": pick(), "minutes": pick(),
        "artist": pick(lambda l: l["artist"] == top_artist[0]),
        "album": pick(lambda l: (l["album"], l["artist"]) == top_album),
        "explore": pick(lambda l: l["artist"] == second[0]),
        "new": pick(lambda l: new and l["artist"] == new[0][0]),
        "genre": pick(lambda l: top_genre in genres_of(l["song"])),
        "month": pick(lambda l: l["when"].month == peak_m),
        "hour": pick(lambda l: l["when"].hour == peak_h),
        "streak": pick(lambda l: top_day and l["when"].date() == top_day[0]),
        "library": lib_top[0] if lib_top and lib_top[0].get("playCount") else None, "badges": pick(),
        "guess": pick(), "dial": pick(), "versus": pick(lambda l: l["artist"] == second[0]),
        "signature": by_id.get(first(Counter(sid for sid, _ in {(l["song"]["id"], l["when"].date()) for l in listens if l["song"]}))),  # played on the most days
        "loyalty": pick(lambda l: l["artist"] == top_artist[0]),
        "comeback": pick(lambda l: back and l["artist"] == back[0][0]),
        "rising": pick(lambda l: rising and l["artist"] == rising[0][0]),
        "decade": pick(lambda l: years and (l["song"].get("year") or 0) // 10 == mid_decade),
        "session": pick(lambda l: id(l) in ses_ids),
        "loop": pick(lambda l: seq["loop"] and (l["title"], l["artist"]) == (seq["loop"]["title"], seq["loop"]["artist"])),
        "segue": pick(lambda l: seq["segue"] and l["artist"] == seq["segue"][0][1]),
        "fling": pick(lambda l: seq["fling"] and (l["title"], l["artist"]) == (seq["fling"]["title"], seq["fling"]["artist"])),
        "audio": pick(lambda l: (l["song"].get("suffix") or "").lower() in LOSSLESS),
    }
    top5 = sum(n for _, n in artists.most_common(5))
    return {
        "plays": len(listens), "minutes": round(secs / 60),
        "artists": artists.most_common(10), "tracks": tracks.most_common(10), "albums": albums.most_common(10),
        "n_artists": len(artists), "n_tracks": len(tracks), "n_albums": len(albums),
        "new": new[:10], "n_new": len(new), "genres": genres.most_common(8), "n_genres": len(genres),
        "months": months, "hours": hours, "peak_month": peak_m, "peak_hour": peak_h,
        "weekdays": [by_day[d] for d in range(7)],
        "streak": longest_streak(days), "active_days": len(days), "top_day": top_day,
        "lib_songs": len(library), "lib_starred": idx["starred"],
        "lib_top": lib_top, "never_played": idx["never"],
        "songs": songs, **seq, "print": fingerprint(listens),
        "weeks": [by_week[w] for w in range(max(by_week, default=0) + 1)],
        "loyalty": top5 / len(listens) if listens else 0,
        "comebacks": back[:6], "rising": rising[:5], "fading": fading[:5],
        "years": years, "median_year": years[len(years) // 2] if years else None,
        "formats": fmts.most_common(5), "lossless": sum(n for f, n in fmts.items() if f in LOSSLESS) / max(1, sum(fmts.values())),
        "bitrate": round(sum(rates) / len(rates)) if rates else None,
        # plays vs the previous period, at this period's pace if it isn't over yet (plays, not minutes: both sides count the same way)
        "trend": (len(listens) / min(1, max(.05, (time.time() - start) / (end - start))) / prev_plays - 1
                  if (prev_plays := sum(n for _, n in prev.values())) and end else None),
    }


# ---------- top % listener: how you rank among each top artist's ListenBrainz listeners ----------

LB_API = "https://api.listenbrainz.org/1"
BUCKETS = (.1, .5, 1, 2, 3, 5, 10, 15, 20, 25, 30, 40, 50)  # "top X%", rounded up to one of these: the estimate isn't finer


def top_share(plays, top, users, total):
    """Estimated fraction of an artist's listeners who played them more than `plays` times. ListenBrainz only names the
    top ~10 listeners, so model plays per listener as lognormal (close to what it is): mean pinned to total/users, spread
    fitted so its largest order statistics match the top listeners' counts. Checked against real artists: it places a
    listener it wasn't fitted on within about 2x of their true rank, even out in the far tail."""
    nd, m = NormalDist(), total / users
    z = [nd.inv_cdf(1 - (k + .5) / users) for k in range(len(top))]
    err = lambda s: sum((math.log(c) - (math.log(m) - s * s / 2) - s * zk) ** 2 for c, zk in zip(top, z))
    s = min((i / 50 for i in range(5, 250)), key=err)
    return 1 - nd.cdf((math.log(plays) - math.log(m) + s * s / 2) / s)


def bucket(share):
    """0.013 -> 2 (top 2%); None past the last bucket (top 60% isn't worth a slide)."""
    return next((b for b in BUCKETS if share * 100 <= b), None)


_MB_LAST = 0.0


def _mb_wait():
    """Respect MusicBrainz's 1 req/s rate limit without sleeping unconditionally before the first request."""
    global _MB_LAST
    gap = 1.1 - (time.monotonic() - _MB_LAST)
    if _MB_LAST and gap > 0:
        time.sleep(gap)
    _MB_LAST = time.monotonic()


def mb_artist(name):
    """MusicBrainz id of an artist by exact name, cached (including misses). 1 request/s, per MB's rules."""
    cache_path = os.path.join(CACHE, "mb-artists.json")
    ckey = key(name)[0]
    cache = read_json(cache_path) if os.path.exists(cache_path) else {}
    if ckey in cache:
        return cache[ckey]
    q = urllib.parse.urlencode({"query": f'artist:"{name}"', "fmt": "json", "limit": 3})
    _mb_wait()
    hits = get(f"https://musicbrainz.org/ws/2/artist/?{q}").get("artists", [])
    hit = next((a["id"] for a in hits if a.get("score") == 100 and a["name"].lower() == ckey), None)
    cache[ckey] = hit
    os.makedirs(CACHE, exist_ok=True)
    write_atomic(cache_path, json.dumps(cache))
    return hit


def country_of(area):
    """ISO code of a MusicBrainz area name: a country, or a UK nation. None for cities and the like."""
    a = (area or "").lower()
    return WORLD["alias"].get(a) or next((c for c, n in WORLD["names"].items() if n.lower() == a), None)


def origins(listens, lookups=25):
    """Where the artists you played come from: {"countries": [(code, name, plays, top artist)], "n", "plays" (that we could place),
    "known" (their share)}, most played first. From ListenBrainz's artist metadata, 50 artists a request, cached in cache/areas.json.
    Listens without an artist id (Last.fm, Navidrome) need a name search at 1/s, so only the `lookups` most played ones get it."""
    plays, names, ids = Counter(), {}, {}
    for l in listens:
        if l["artist"]:
            k = key(l["artist"])[0]
            plays[k] += 1
            names.setdefault(k, l["artist"])
            if l.get("mbid"):
                ids.setdefault(k, l["mbid"])
    path = os.path.join(CACHE, "areas.json")
    areas = read_json(path) if os.path.exists(path) else {}
    old = len(areas)
    try:
        for k in [k for k, _ in plays.most_common() if k not in ids][:lookups]:
            if mbid := mb_artist(names[k]):
                ids[k] = mbid
        need = sorted(set(ids.values()) - areas.keys())
        for i in range(0, len(need), 50):
            got = get(f"{LB_API}/metadata/artist/?" + urllib.parse.urlencode({"artist_mbids": ",".join(need[i:i + 50])}, safe=","))
            areas.update({m: None for m in need[i:i + 50]})  # unknown ones too: asked once
            areas.update({a["artist_mbid"]: country_of(a.get("area")) for a in got if a.get("artist_mbid")})
    except Exception as ex:  # a slide isn't worth failing the build over: use what's cached
        print(f"  origins: {ex!r}", file=sys.stderr)
    if len(areas) > old:
        os.makedirs(CACHE, exist_ok=True)
        write_atomic(path, json.dumps(areas))
    return by_country(plays, names, {k: areas.get(m) for k, m in ids.items()})


def by_country(plays, names, code):
    per, lead = Counter(), {}
    for k, n in plays.most_common():
        if c := code.get(k):
            per[c] += n
            lead.setdefault(c, names[k])
    placed = sum(per.values())
    if not placed:
        return None
    return {"countries": [(c, WORLD["names"][c], n, lead[c]) for c, n in per.most_common()], "n": len(per), "plays": placed, "known": placed / sum(plays.values())}


def artist_picture(name, mbid, out):
    """media/artist-<hash>.<ext>: the artist's Wikidata picture (MusicBrainz -> Wikidata P18 -> Wikimedia Commons, 600px),
    for a top artist with no song in the library to take a cover from. Caches negative results too."""
    h = hashlib.md5(key(name)[0].encode()).hexdigest()[:8]  # per artist: a rebuild may have a new top artist
    mdir = os.path.join(out, "media")
    if os.path.isdir(mdir):
        for fn in os.listdir(mdir):
            if fn.startswith(f"artist-{h}.") and not fn.endswith(".none"):
                return f"media/{fn}"
    miss_path = os.path.join(CACHE, f"artist-pic-miss-{h}")
    if os.path.exists(miss_path):
        return None
    try:
        mbid = mbid or mb_artist(name)
        if not mbid:
            os.makedirs(CACHE, exist_ok=True)
            write_atomic(miss_path, "")
            return None
        _mb_wait()
        rels = get(f"https://musicbrainz.org/ws/2/artist/{mbid}?inc=url-rels&fmt=json").get("relations") or []
        q = next((r["url"]["resource"].rsplit("/", 1)[1] for r in rels if r["type"] == "wikidata"), None)
        p18 = q and get(f"https://www.wikidata.org/wiki/Special:EntityData/{q}.json")["entities"][q]["claims"].get("P18")
        if not p18:
            os.makedirs(CACHE, exist_ok=True)
            write_atomic(miss_path, "")
            return None
        data, ctype = get("https://commons.wikimedia.org/wiki/Special:FilePath/"
                          + urllib.parse.quote(p18[0]["mainsnak"]["datavalue"]["value"]) + "?width=600", raw=True)
    except Exception as ex:  # a picture isn't worth failing the build over
        print(f"  artist picture: skip {name}: {ex!r}", file=sys.stderr)
        return None
    if not ctype.startswith("image"):
        return None
    ext, _ = sniff_image(data)
    rel = f"media/artist-{h}{ext}"
    os.makedirs(mdir, exist_ok=True)
    write_atomic(os.path.join(out, rel), data, "wb")
    return rel


def fans(year, artists, listens, lb_user=None, now=None):
    """Where you rank among the listeners of your top artists that year, on ListenBrainz: the artist you rank highest for,
    then the rest. ListenBrainz keeps these stats for this year and last year only, so older years get None. "pending" when
    the year just ended and ListenBrainz hasn't rolled its stats over yet (a rebuild in a few days gets them)."""
    now = now or datetime.now()
    rng = {now.year: "this_year", now.year - 1: "year"}.get(year)
    if not rng:
        return None
    start, end = period_range(year)
    ids = {}
    for l in listens:
        if l.get("mbid"):
            ids.setdefault(key(l["artist"])[0], l["mbid"])
    rows, stale = [], False
    for name, plays in artists[:8]:
        if plays < 10:  # sorted: everyone after has fewer
            break
        try:
            mbid = ids.get(key(name)[0]) or mb_artist(name)
            body = mbid and get(f"{LB_API}/stats/artist/{mbid}/listeners?range={rng}", raw=True)[0]
            if not body:  # 204: ListenBrainz has no stats for this artist
                continue
            p = json.loads(body)["payload"]
        except Exception as ex:  # a slide isn't worth failing the build over
            print(f"  top listener: skip {name}: {ex!r}", file=sys.stderr)
            continue
        if p["from_ts"] < start - 2 * 86400:  # still last year's numbers (2 days: local time vs UTC)
            stale = True
            continue
        users, top = p.get("total_user_count") or 0, [x["listen_count"] for x in p.get("listeners") or [] if x["listen_count"]]
        if users < 50 or not top:  # top 2% of 12 people says nothing
            continue
        names = [x["user_name"].lower() for x in p["listeners"]]
        rank = names.index(lb_user.lower()) + 1 if lb_user and lb_user.lower() in names else None
        share = rank / users if rank else top_share(plays, top, users, p["total_listen_count"])
        if (b := bucket(share)) is not None:
            rows.append({"artist": name, "plays": plays, "share": share, "top": b, "rank": rank, "users": users,
                         "mean": p["total_listen_count"] / users})
    if not rows:
        return "pending" if stale and (now - datetime.fromtimestamp(end)).days < 20 else None  # then give up, well before Feb 1
    return sorted(rows, key=lambda r: r["share"])


def soulmate(year, artists, lb_user, now=None, month=None):
    """Your most similar ListenBrainz user and the top artists you share that year (or month). ListenBrainz only has today's
    similar users, so this is for this and the last year (month) only."""
    now = now or datetime.now()
    if month:
        pm = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
        rng = {(now.year, now.month): "this_month", pm: "month"}.get((year, month))
    else:
        rng = {now.year: "this_year", now.year - 1: "year"}.get(year)
    if not (rng and lb_user):
        return None
    try:
        sim = get(f"{LB_API}/user/{urllib.parse.quote(lb_user)}/similar-users").get("payload") or []
        if not sim:
            return None
        best = max(sim, key=lambda u: u["similarity"])
        body = get(f"{LB_API}/stats/user/{urllib.parse.quote(best['user_name'])}/artists?range={rng}&count=100", raw=True)[0]
        p = json.loads(body)["payload"] if body else {}
    except Exception as ex:  # a slide isn't worth failing the build over
        print(f"  soulmate: skip: {ex!r}", file=sys.stderr)
        return None
    theirs = {key(a["artist_name"])[0] for a in p.get("artists") or []} if p.get("from_ts", 0) >= period_range(year, month)[0] - 2 * 86400 else set()
    return {"user": best["user_name"], "match": best["similarity"], "common": [[a, n] for a, n in artists if key(a)[0] in theirs][:5]}


def build_index(site):
    """site/index.html: a card for every site/<period>/ that has a page, from the meta.json written next to it."""
    recaps = []
    for x in os.listdir(site):
        if os.path.isfile(os.path.join(site, x, "index.html")):
            try:
                recaps.append((x, read_json(os.path.join(site, x, "meta.json"))))
            except (OSError, ValueError):  # recaps built before meta.json existed still get a plain card
                recaps.append((x, {}))
    write_atomic(os.path.join(site, "index.html"), index_page(recaps))


def period_range(year, month=None):
    """(first, last) unix second of a year, or of one month of it."""
    first = datetime(year, month or 1, 1)
    after = datetime(year + (month or 12) // 12, (month or 12) % 12 + 1, 1)
    return int(first.timestamp()), int(after.timestamp()) - 1


def prev_start(year, month=None):
    """First second of the period before this one (the month or year before)."""
    return period_range(*((year - (month == 1), (month - 2) % 12 + 1) if month else (year - 1,)))[0]


def slug(year, month=None):
    return f"{year}-{month:02d}" if month else str(year)


def history(env, start, end, library=()):
    """Listens in [start, end] from every configured source, cross-scrobbles merged."""
    sources = []
    if env("ND_URL") and library:
        try:
            sources.append(list(nd_scrobbles(env("ND_URL"), env("ND_USER"), env("ND_PASS"), library, start, end)))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            print("navidrome: no play history API (needs a July 2026 or newer build), skipping it", file=sys.stderr)
    if env("LB_USER"):
        sources.append(list(listenbrainz(env("LB_USER"), env("LB_TOKEN"), start, end)))
    if env("LASTFM_USER") and env("LASTFM_KEY"):
        sources.append(list(lastfm(env("LASTFM_USER"), env("LASTFM_KEY"), max(1, start), end)))
    if not sources:
        sys.exit("No listens source: set LB_USER and/or LASTFM_USER + LASTFM_KEY, or ND_URL with a Navidrome that has /api/scrobble")
    return [l for l in merge(*sources) if start <= l["ts"] <= end]


DESIGN = 2  # bump when the page design changes: backfill rebuilds every past recap made by an older one, keeping its seed


def build(year, month, listens, prior, library, nd, out, seed=None):
    """Write one recap (index.html, media/, meta.json) to out. prior: past() of the listens before it."""
    start, end = period_range(year, month)
    describe(listens, library)
    stats = compute(listens, library, prior["last"], prior["prev"], start, end)
    os.makedirs(out, exist_ok=True)
    wrapped_up = not month and time.time() < datetime(year, 12, 25).timestamp()  # a closed gift until 25 December: no stats page, no audio
    def song_by(artist):  # your most played library song by an artist
        c = Counter(l["song"]["id"] for l in listens if l["song"] and l["artist"] == artist)
        return library_index(library)["by_id"][c.most_common(1)[0][0]] if c else None
    if listens and not wrapped_up:
        stats["origins"] = origins(listens)
        if stats["origins"]:  # the slide plays the top country's top artist
            stats["songs"]["region"] = song_by(stats["origins"]["countries"][0][3])
    if not month and listens and not wrapped_up:
        stats["fans"] = fans(year, stats["artists"], listens, os.environ.get("LB_USER"))
        if isinstance(stats["fans"], list):  # the slide plays the artist you rank highest for
            stats["songs"]["fans"] = song_by(stats["fans"][0]["artist"])
    if listens and not wrapped_up:  # months too: it feeds their Kindred Spirit badge
        stats["soulmate"] = soulmate(year, stats["artists"], os.environ.get("LB_USER"), month=month)
        if stats["soulmate"]:  # the top shared artist in your library, else your top song
            stats["songs"]["soulmate"] = next(filter(None, (song_by(a) for a, _ in stats["soulmate"]["common"])), stats["songs"]["track"])
    media = fetch_media(nd, stats["songs"], out) if nd and listens and not wrapped_up else {}
    if listens and not wrapped_up and stats["artists"] and not (media.get("artist") or {}).get("cover"):
        top = stats["artists"][0][0]
        pic = artist_picture(top, next((l["mbid"] for l in listens if l["artist"] == top and l.get("mbid")), None), out)
        if pic:  # the slide's backdrop, the card's art and the overview's cover
            media["artist"] = {**media.get("artist", {}), "cover": pic, "cover_lg": pic}
    big = lambda k: (media.get(k) or {}).get("cover_lg") or (media.get(k) or {}).get("cover")
    cover = big("artist") or big("summary")
    if cover:  # inline so the canvas export isn't blocked as cross-origin on file://
        with open(os.path.join(out, cover), "rb") as f:
            raw = f.read()
        _, mime = sniff_image(raw)
        media["card_art"] = f"data:{mime};base64," + base64.b64encode(raw).decode()
    seed = int(seed) if seed is not None else secrets.randbits(64)
    write_atomic(os.path.join(out, "index.html"), tease_page(year) if wrapped_up else render(stats, year, media, seed, month))
    a_col, b_col = (g := Gen(seed, month)).palette[0]
    top = lambda k: stats[k][0][0] if stats[k] else None
    meta = {"minutes": stats["minutes"], "plays": stats["plays"], "artist": top("artists"), "a": a_col, "b": b_col, "p": g.pops[0], "fg": g.fg,
            "print": stats["print"], "sig": signature_stats(stats, str(year)) if not month and listens and not wrapped_up else None,
            "cover": cover, "partial": end > time.time(), "sealed": wrapped_up, "seed": seed,
            # a month's badges for its overview card; the year's card rolls them up from these
            "badges": [[n, hue, ic, tier] for n, hue, ic, tier, _ in achievements(stats)] if month and listens else None,
            "ranks": card_badges(stats) if not month and listens else None, "v": DESIGN,
            "fans": "pending" if stats.get("fans") == "pending" else None}  # the year's rank emblems for its card
    write_atomic(os.path.join(out, "meta.json"), json.dumps(meta))
    print(f"{len(listens)} listens -> {out}/index.html (design seed {seed}, set THEME_SEED to keep it)")


def built_meta(site, y, m):
    """meta.json of an up-to-date recap in site, else None (not built, or built by an older DESIGN)."""
    try:
        meta = read_json(os.path.join(site, slug(y, m), "meta.json"))
    except (OSError, ValueError):
        return None
    if meta.get("fans") == "pending":  # ListenBrainz hadn't rolled its year stats over yet: rebuild for the top listener slide
        return None
    return meta if meta.get("v") == DESIGN and os.path.isfile(os.path.join(site, slug(y, m), "index.html")) else None


def missing(site, first_ts, mode, now=None, empty=()):
    """Finished periods since the first listen with no up-to-date recap in site yet. mode: monthly, yearly or both (REFRESH).
    empty: slugs known to have no listens (gaps in the history), which never get a recap."""
    now, d = now or datetime.now(), datetime.fromtimestamp(first_ts)
    out = []
    if mode != "yearly":
        y, m = d.year, d.month
        while (y, m) < (now.year, now.month):
            out.append((y, m))
            y, m = y + m // 12, m % 12 + 1
    if mode != "monthly":
        out += [(y, None) for y in range(d.year, now.year)]
    return [p for p in out if slug(*p) not in empty and not built_meta(site, *p)]


def backfill(env, site, mode, library, nd, seed=None):
    """Recaps for every finished month/year before now, from one pass over the whole history."""
    # first listen + months/years without listens; the past doesn't change (delete cache/ after big imports)
    path = os.path.join(CACHE, "backfill.json")
    seen = read_json(path) if os.path.exists(path) else None
    if seen and not missing(site, seen["first"], mode, empty=set(seen["empty"])):
        return print("backfill: every past recap is already built")
    now = datetime.now()
    listens = history(env, 0, int(datetime(now.year, now.month, 1).timestamp()) - 1, library)
    if not listens:
        return print("backfill: no listens before this month")
    todo, empty = [], []
    ts = lambda l: l["ts"]  # listens are sorted (merge()), so each period is one slice
    for y, m in missing(site, listens[0]["ts"], mode):
        start, end = period_range(y, m)
        inside = listens[bisect_left(listens, start, key=ts):bisect_right(listens, end, key=ts)]
        (todo if inside else empty).append((y, m, start, inside))
    priors = pasts(listens, [(start, prev_start(y, m)) for y, m, start, _ in todo])
    os.makedirs(CACHE, exist_ok=True)
    write_atomic(path, json.dumps({"first": listens[0]["ts"], "empty": [slug(y, m) for y, m, *_ in empty]}))
    print(f"backfill: building {len(todo)} past recaps" + (f", skipping {len(empty)} without listens" if empty else ""))
    for y, m, start, inside in todo:
        try:  # an outdated recap keeps its design when rebuilt
            old = read_json(os.path.join(site, slug(y, m), "meta.json")).get("seed")
        except (OSError, ValueError):
            old = None
        prior = priors[start, prev_start(y, m)]
        build(y, m, inside, prior, library, nd, os.path.join(site, slug(y, m)), seed if seed is not None else old)
        build_index(site)  # each one shows up on the overview as soon as it's done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=int(os.environ.get("YEAR") or datetime.now().year))
    ap.add_argument("--month", type=int, choices=range(1, 13), help="recap just this month instead of the whole year")
    ap.add_argument("--out", default="wrapped", help="output folder")
    ap.add_argument("--index", metavar="SITE", help="only rebuild SITE/index.html, the overview of the recaps in SITE/*/")
    ap.add_argument("--backfill", metavar="SITE", help="build every finished month/year (per REFRESH) missing from SITE/")
    ap.add_argument("--seed", type=int, default=os.environ.get("THEME_SEED") or None, help="reuse a previous design")
    a = ap.parse_args()
    if a.index:
        return build_index(a.index)
    env = os.environ.get
    if not (env("LB_USER") or (env("LASTFM_USER") and env("LASTFM_KEY")) or env("ND_URL")):
        sys.exit("Set LB_USER and/or LASTFM_USER + LASTFM_KEY, and/or ND_URL (Navidrome's own play history)")
    # Navidrome first: a bad ND_URL should fail in seconds, not after minutes of history paging
    if env("ND_URL") and not (env("ND_USER") and env("ND_PASS")):
        sys.exit("ND_URL is set but ND_USER or ND_PASS is missing")
    nd = subsonic(env("ND_URL"), env("ND_USER"), env("ND_PASS")) if env("ND_URL") else None
    try:
        library = navidrome(nd) if nd else []
    except urllib.error.URLError as ex:
        sys.exit(f"Can't reach Navidrome at {env('ND_URL')}: {getattr(ex, 'reason', ex)}\n"
                 "In Docker, localhost is the container itself: use the server's LAN IP and Navidrome's host port.")
    if not nd:
        print("ND_URL not set: no slide audio, covers, durations or genres", file=sys.stderr)
    if a.backfill:
        return backfill(env, a.backfill, env("REFRESH") or "both", library, nd, a.seed)
    start, end = period_range(a.year, a.month)
    period = slug(a.year, a.month)
    # everything before the period, all sources merged so cross-scrobbles don't double the previous period's plays
    lb, fm = env("LB_USER"), env("LASTFM_USER") and env("LASTFM_KEY") and env("LASTFM_USER")
    name = f"{'lb-' + lb + '-' if lb else ''}{'lastfm-' + fm + '-' if fm else ''}{'nd-' + env('ND_USER') + '-' if nd else ''}{period}"
    prior = past_cached(name, lambda: history(env, 0, start - 1, library), prev_start(a.year, a.month))
    try:  # a rebuild (the 1st of the month finishing what the 25th released) keeps its design
        old = read_json(os.path.join(a.out, "meta.json")).get("seed")
    except (OSError, ValueError):
        old = None
    build(a.year, a.month, history(env, start, end, library), prior, library, nd, a.out, a.seed if a.seed is not None else old)


if __name__ == "__main__":
    main()
