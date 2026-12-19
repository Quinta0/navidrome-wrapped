#!/bin/sh
# REFRESH=monthly: each month's recap is released on its 25th, then rebuilt on the 1st with the last days added.
# REFRESH=yearly:  the year's recap (Jan 1 - Dec 31) unwraps on December 25, then is rebuilt on Jan 1.
# REFRESH=both (default): both. A rebuild keeps the recap's design (its seed in meta.json).
# On startup it builds the periods in progress so the page isn't empty, then any past ones still missing.
# Each recap goes to /data/site/2026 or /data/site/2026-11; /data/site/index.html lists them.
mode=${REFRESH:-both}
mkdir -p /data/site
python /app/wrapped.py --index /data/site  # so / shows "being built" during the first build

build() {  # build YEAR [MONTH], retrying every 15 minutes until it works
  dir=/data/site/$1${2:+-$(printf %02d "$2")}
  until python /app/wrapped.py --year "$1" ${2:+--month "$2"} --out "$dir"; do
    echo "generation failed, retrying in 15 minutes"; sleep 900
  done
  python /app/wrapped.py --index /data/site
}

fans_retry() {  # YEAR: its top listener slide waits until ListenBrainz rolls its year stats over (usually a day or two into January)
  while grep -qs '"fans": "pending"' "/data/site/$1/meta.json"; do  # wrapped.py stops writing pending 20 days after the year
    sleep 21600
    REFRESH=$mode python /app/wrapped.py --backfill /data/site && python /app/wrapped.py --index /data/site
  done
}

(
  y=$(date +%Y); m=$(date +%m); m=${m#0}
  [ "$mode" != yearly ] && build "$y" "$m"
  [ "$mode" != monthly ] && build "$y"
  # past months/years that have no recap yet; one pass over the history, skipped quickly once all exist
  REFRESH=$mode python /app/wrapped.py --backfill /data/site || echo "backfill failed, it retries on the next restart"
  python /app/wrapped.py --index /data/site
  fans_retry $((y - 1)) &
  while true; do
    sleep "$(python -c '
import datetime as dt
n = dt.datetime.now()
nxt = dt.datetime(n.year + n.month // 12, n.month % 12 + 1, 1, 0, 5)  # the 1st, or the 25th if that comes first
if n < dt.datetime(n.year, n.month, 25, 0, 5): nxt = dt.datetime(n.year, n.month, 25, 0, 5)
print(int((nxt - n).total_seconds()))')"
    y=$(date +%Y); m=$(date +%m); m=${m#0}
    if [ "$(date +%d)" = 25 ]; then  # release this month's recap, and the year's on December 25
      [ "$mode" != yearly ] && build "$y" "$m"
      [ "$mode" != monthly ] && [ "$m" = 12 ] && build "$y"
    elif [ "$(date +%d)" = 01 ]; then  # the 1st: finish the month (and year) that just ended
      py=$y pm=$((m - 1)); [ "$pm" = 0 ] && py=$((y - 1)) pm=12
      [ "$mode" != yearly ] && build "$py" "$pm"
      if [ "$mode" != monthly ] && [ "$m" = 1 ]; then build "$py"; fans_retry "$py" & fi
    fi
  done
) &
exec python /app/serve.py
