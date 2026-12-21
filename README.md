# navidrome-wrapped

Your own year-in-music recap, built from your **ListenBrainz** and/or **Last.fm** history and your **Navidrome** server (or Navidrome's own play history alone). It's like Spotify Wrapped, but self-hosted.

**[Website and live demos](https://quinta0.github.io/navidrome-wrapped/)**: tap through a few generated recaps before you install.

![Five slides (minutes, top artist, where your music comes from, signature badge, summary card) from three generated designs](docs/screenshots.webp)

*Each row shows the same demo data rendered with a different design seed.*

- Animated full-screen slides: minutes listened, top artists, songs, albums, genres, new artists you discovered, peak month and hour, listening streaks, stats about your library, and (in year recaps) which top artist you're a top % listener of on ListenBrainz, plus your listening soulmate (your most similar ListenBrainz user and the artists you share)
- Slides Spotify doesn't make: guess your top artist before the reveal, your loyalty score, comebacks (artists back after a year or more away), who rose and who faded since last month or year, the median release year of what you played (time machine), your longest non-stop session (rabbit hole), the song you played on a loop, your favourite artist-to-artist segue, the song you binged for a week and dropped, and how much of it was lossless
- Every slide plays a matching song from your own Navidrome library
- Songs you streamed outside your library still count right: their length and genre come from MusicBrainz (via ListenBrainz), and a top artist you don't own gets their Wikidata picture
- **Slides you play with**: guess your minutes on a slider, guess your top artist, scratch off your song of the year, play higher or lower, spin a record as many times as you looped the song, and slide across any chart to read it
- **Where your music comes from**: a dot map of the countries your artists are from; tap one to fly there. Origins come from MusicBrainz (via ListenBrainz)
- **A badge nobody else has**: the year's signature badge is drawn from a fingerprint of what you played and when. The 64 ticks round its rim spell out its serial number, the rays are your weeks, the dots your hours, and its outline, colours and centre mark come from the fingerprint too. Drag it round or tap it to see the back. Your two rank badges (listening time, from Casual Listener to Never Takes Them Off, and how far you roamed, from Homebody to Interdimensional Traveller) are drawn from it as well, in the metal of the rank. Month recaps unlock 16 achievements (Night Owl, On Fire, Deep Diver, Kindred Spirit, Time Traveller and more) in seven tiers, bronze up to holographic
- **Dressed for the season**: every month has its own colours and motifs (hearts in February, bats and pumpkins in October), and the year's recap comes as a Christmas or a New Year's Eve party
- Before 25 December the year is a wrapped gift: poke it (or shake your phone), watch the hidden number flicker, and count down to the second
- **Generated design, unique every time**: each run builds its own design from a random seed: an OKLCH colour palette (always WCAG AA readable), typography from 40 bundled variable fonts, each set to a random point in its design space (weight, width, slant and custom axes such as 3D tilt, morph, bounce or optical softness) and with those axes animated, plus outline/extrude/echo/glow effects, generated entrance animations and easing curves, flat, screen-print style SVG scenes, generated sleeves for music without a cover, and for every slide which component variant shows the data (odometer, ring, echo or ticker numbers; letter-by-letter, highlighter or marquee headlines; podium, tiles, record spines or list rankings; bar, dot, line, radial or heat charts) and how it's laid out
- **Generated summary card**: six layouts (year band, banner, poster, vinyl, polaroid, big type), sixteen frame patterns, stickers and dividers. "Save image" renders that exact card to a PNG, so what you see is what you share
- Standard library only (no pip dependencies). The output is a static folder that works on its own (songs and covers are downloaded, so the page contains **no credentials** and you can share it safely)

## Self-host with Docker

```sh
curl -O https://raw.githubusercontent.com/Quinta0/navidrome-wrapped/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/Quinta0/navidrome-wrapped/main/.env.example
# fill in .env, then:
docker compose up -d
```

Open http://localhost:8080. The first build takes a while (it reads your whole listening history once for the new artists card). Then it builds a recap for every past month and year in your history, back to your first listen (months without listens are skipped). After that, each month's recap is released on the 25th (and topped up with the last days on the 1st), and the full-year recap unwraps on December 25 (topped up on January 1; see `REFRESH`). Open the page to pick one.

Or run it without compose:

```sh
docker run -d -p 8080:8080 --env-file .env -v ./data:/data ghcr.io/quinta0/navidrome-wrapped
```

### Unraid

1. **Settings → Docker**: make sure Docker is enabled.
2. Open the Unraid **Terminal** (`>_` icon, top right). Fetch the template and create the data folder with the right owner (otherwise Docker creates it as root and the container can't write to it):
   ```sh
   wget -O /boot/config/plugins/dockerMan/templates-user/my-navidrome-wrapped.xml https://raw.githubusercontent.com/Quinta0/navidrome-wrapped/main/unraid/navidrome-wrapped.xml
   mkdir -p /mnt/user/appdata/navidrome-wrapped && chown 99:100 /mnt/user/appdata/navidrome-wrapped
   ```
3. Open the **Docker** tab, click **Add Container** and pick **navidrome-wrapped** under **Template**.
4. Fill in `LB_USER` and/or `LASTFM_USER` + `LASTFM_KEY`, and/or the Navidrome fields (`ND_URL` is your Navidrome's LAN address, for example `http://192.168.1.10:4533`; if Navidrome runs on the same Unraid box, use the Unraid IP and Navidrome's host port). The template runs the container as `--user 99:100` and serves it on port `8085`. See the [configuration table](#configuration) for the rest.
5. Click **Apply**.
6. Click the container icon and choose **Logs**. The first build can take several minutes. The current month and year are ready when you see `listens -> /data/site/...` for both. Past months and years follow after that.
7. Open `http://<unraid-ip>:8085`, or click the icon and choose **WebUI**.

### TrueNAS SCALE (24.10 or later)

1. **Create a dataset.** Go to **Datasets**, select your pool, click **Add Dataset**, name it `navidrome-wrapped` and set **Dataset Preset** to `Apps`. This gives the `apps` user (UID 568) write access.
2. Go to **Apps → Discover Apps**. Open the **⋮** menu (top right) and choose **Install via YAML**.
3. Name it `navidrome-wrapped` and paste the YAML below. Fill in your values, and change `tank` to your pool name:
   ```yaml
   services:
     wrapped:
       image: ghcr.io/quinta0/navidrome-wrapped:latest
       user: "568:568"
       ports:
         - "8085:8080"
       volumes:
         - /mnt/tank/navidrome-wrapped:/data
       environment:
         LB_USER: ""
         LB_TOKEN: ""
         LASTFM_USER: ""
         LASTFM_KEY: ""
         ND_URL: "http://192.168.1.10:4533"
         ND_USER: ""
         ND_PASS: ""
       restart: unless-stopped
   ```
   Leave unused sources empty. You can also add `REFRESH` or `THEME_SEED` here.
4. Click **Save**. Wait for the app to show **Running**.
5. Open the app's **Logs**. The first build can take several minutes. The current month and year are ready when you see `listens -> /data/site/...` for both. Past months and years follow after that.
6. Open `http://<truenas-ip>:8085`.

On TrueNAS 24.04 or earlier, use **Custom App** instead and enter the same image, port, host path and environment variables in the form.

On either system, `ND_URL` only needs to be reachable from the container. Songs and covers are copied into the page, so your Navidrome doesn't have to be public. To share your recap, put port 8085 behind your reverse proxy (see [Sharing your recap](#sharing-your-recap)).

## Configuration

| Variable | |
|---|---|
| `LB_USER`, `LB_TOKEN` | ListenBrainz username; the token is optional |
| `LASTFM_USER`, `LASTFM_KEY` | Last.fm username + [API key](https://www.last.fm/api/account/create) |
| `ND_URL`, `ND_USER`, `ND_PASS` | Navidrome. A LAN address is fine, since the container fetches everything it needs. Navidrome builds from July 2026 on keep their own play history, which is used as a source too (merged with ListenBrainz/Last.fm without double counting), so Navidrome alone is enough |
| `REFRESH` | `both` (default), `monthly` or `yearly`. Monthly recaps cover one month, are released on its 25th and rebuilt with the rest of the month on the 1st; the yearly recap covers Jan 1 to Dec 31, unwraps on December 25 and is rebuilt on Jan 1. Rebuilds keep the same design. On startup, the month and year in progress are built too, then every past month/year that has listens but no recap yet |
| `THEME_SEED` | Keeps a look you like. Every run prints its seed (it's also in the page's `<meta name=generator>`); set this to reuse that design |

You need at least one of ListenBrainz, Last.fm, or a Navidrome server with play history (`/api/scrobble`). If you scrobble to more than one, duplicate plays are removed. Navidrome also provides song lengths, genres, library stats, the audio and the covers.

## Sharing your recap

Each person runs their own container, pointed at their own Navidrome server. To share yours:

- **Expose it:** put the container behind your reverse proxy (Caddy, Traefik, nginx, Cloudflare Tunnel...) and send the link. Anyone who has the link can listen to the songs in your recap.
- **Send it as a file:** zip `data/site/` and send it, or upload it to any static host. It works when opened from disk.
- **Just the card:** tap "Save image" on the last slide.

## Run without Docker

```sh
export LB_USER=... ND_URL=... ND_USER=... ND_PASS=...
python3 wrapped.py --year 2026 --out wrapped   # then open wrapped/index.html
python3 wrapped.py --year 2026 --month 11 --out wrapped-nov   # just November
```

Requires Python 3.12+. Run the tests with `python3 test_wrapped.py`.

## Notes

- Delete `data/cache/` after importing older history, so the new artists card is recomputed.
- The top listener slide compares your plays with each top artist's ListenBrainz listeners. It works with Last.fm-only setups too. ListenBrainz only publishes its top ~10 listeners per artist, so your percentage is an estimate (rounded to top 0.1/0.5/1/2/3/5/10...%) unless you're one of them. ListenBrainz keeps these stats for the current and previous year only, so older year recaps don't get this slide. On January 1 the Docker image retries every 6 hours until ListenBrainz has finished the year's stats.
- Songs are matched to your Navidrome library by artist and title. A slide has no audio if its song isn't in your library.
- Navidrome converts the audio to MP3 with ffmpeg, so ffmpeg must be available to your Navidrome server (the official image includes it).

## Checking that slides fit

`node scripts/check_slides.js chromium|firefox|webkit page.html...` (needs [Playwright](https://playwright.dev)) opens recaps at seven screen sizes, from a 320px phone to a laptop, and lists every slide that overflows or shrinks too far.

## Map

`world.json` is a dot map made from [Natural Earth](https://www.naturalearthdata.com) (public domain) by `scripts/fetch_map.py`.

## Fonts

`fonts/` contains variable fonts from Google Fonts, licensed under the [SIL Open Font License 1.1](https://openfontlicense.org) (each family's license is in `fonts/LICENSES/`). Each page embeds only the two fonts its design uses, so it works offline. To change the set, edit the lists in `scripts/fetch_fonts.py` and run it.

## License

Code: [GPL-3.0](LICENSE). Free to use, share and modify; modified versions must stay open under the same license. Bundled fonts: OFL-1.1 (see above).
