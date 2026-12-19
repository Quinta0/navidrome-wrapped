#!/usr/bin/env python3
"""Benchmark the stats pipeline on a large synthetic history: python3 scripts/bench.py [listens] [years]."""
import os, random, sys, tempfile, time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import wrapped  # noqa: E402
from design import render  # noqa: E402


def data(n, years, seed=1):
    r = random.Random(seed)
    artists = [f"Artist {i}" for i in range(3000)]
    t1 = int(datetime(datetime.now().year, datetime.now().month, 1).timestamp()) - 1
    t0 = t1 - years * 365 * 86400
    library = [{"id": f"s{i}", "artist": artists[i % len(artists)], "title": f"Song {i}", "duration": 200 + i % 120,
                "genre": ["Rock", "Pop;Indie", "Jazz", "Electronic;Ambient"][i % 4], "playCount": r.randint(0, 50),
                "year": 1960 + i % 65, "suffix": r.choice(["flac", "mp3"]), "bitRate": r.choice([320, 900])} for i in range(30000)]
    listens = []
    for _ in range(n):
        s = library[min(int(r.expovariate(.0005)), len(library) - 1)]
        listens.append({"ts": r.randint(t0, t1), "artist": s["artist"], "title": s["title"], "album": f"Album {s['id'][1:3]}",
                        "secs": r.choice([None, 210])})
    return wrapped.merge(listens), library


def timeit(label, fn, reps=3):
    best = min(_t(fn) for _ in range(reps))
    print(f"{label:<28} {best * 1000:9.1f} ms")
    return best


def _t(fn):
    t = time.perf_counter(); fn(); return time.perf_counter() - t


if __name__ == "__main__":
    n, years = int(sys.argv[1]) if len(sys.argv) > 1 else 200000, int(sys.argv[2]) if len(sys.argv) > 2 else 10
    listens, library = data(n, years)
    print(f"{len(listens)} listens over {years} years, {len(library)} library songs")
    y = datetime.fromtimestamp(listens[-1]["ts"]).year - 1
    start, end = wrapped.period_range(y)
    year = [dict(l) for l in listens if start <= l["ts"] <= end]
    prior = wrapped.past((l for l in listens if l["ts"] < start), wrapped.prev_start(y))
    timeit("compute (one year)", lambda: wrapped.compute([dict(l) for l in year], library, prior["last"], prior["prev"], start, end))
    timeit("merge (whole history)", lambda: wrapped.merge(listens))
    stats = wrapped.compute([dict(l) for l in year], library, prior["last"], prior["prev"], start, end)
    timeit("render (one recap)", lambda: render(stats, y, seed=1))
    # backfill with the page writing stubbed out: just the per-period slicing, past() and compute()
    real_build, real_history, real_cache = wrapped.build, wrapped.history, wrapped.CACHE
    wrapped.history = lambda env, a, b, library=(): [dict(l) for l in listens if a <= l["ts"] <= b]
    wrapped.build = lambda yy, m, inside, prior, lib, nd, out, seed=None: wrapped.compute(inside, lib, prior["last"], prior["prev"], *wrapped.period_range(yy, m))
    wrapped.build_index = lambda site: None
    def bf():
        wrapped.CACHE = tempfile.mkdtemp()
        sys.stdout, out = open(os.devnull, "w"), sys.stdout
        try:
            wrapped.backfill(lambda k: None, tempfile.mkdtemp(), "both", library, None, seed=1)
        finally:
            sys.stdout = out
    timeit("backfill (all periods)", bf, reps=1)
