"""Static server for /data/site: byte ranges (iOS Safari won't play audio without them, seeking needs them),
cached media, revalidated pages. ponytail: stdlib server, fine for a personal recap; put a reverse proxy in front for TLS."""
import email.utils, functools, gzip, http.server, io, os, re, sys


class Handler(http.server.SimpleHTTPRequestHandler):
    # keep-alive: a recap is a page plus a song and a cover per slide, and HTTP/1.0 opened a new connection for each one.
    # Every response must then say where it ends: files and errors carry a Content-Length, 304s have no body.
    protocol_version = "HTTP/1.1"
    timeout = 30  # an idle keep-alive connection gives its thread back

    def send_response(self, code, message=None):
        self._status_code = code
        super().send_response(code, message)

    def end_headers(self):
        # media/ files are named by song id (and size) and never rewritten, only replaced under a new name; pages are
        # rebuilt in place, so browsers revalidate them. Never cache 404/error responses for missing media.
        ok = getattr(self, "_status_code", 200) < 400
        self.send_header("Cache-Control", "max-age=31536000, immutable" if ok and "/media/" in self.path else "no-cache")
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def send_head(self):
        if "gzip" in self.headers.get("Accept-Encoding", "") and not self.headers.get("Range"):
            gz = self.send_gzip()
            if gz is not False:  # None: answered with a 304, nothing more to send
                return gz
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        path = self.translate_path(self.path)
        if not m or not any(m.groups()) or not os.path.isfile(path):
            return super().send_head()
        size, (a, b) = os.path.getsize(path), m.groups()
        start, end = (int(a), min(int(b or size - 1), size - 1)) if a else (max(0, size - int(b)), size - 1)
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        f = open(path, "rb")
        f.seek(start)
        if end < size - 1:  # a bounded slice; open-ended ranges (what browsers send for audio) stream from the file
            body = f.read(end - start + 1)
            f.close()
            f = io.BytesIO(body)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        return f

    def send_gzip(self):
        """Pages, overviews and meta.json gzipped (a recap page shrinks ~60%: fonts, SVG and markup compress well).
        False for anything else, which the plain handler serves as before."""
        path = self.translate_path(self.path)
        if os.path.isdir(path) and self.path.split("?")[0].endswith("/"):
            path = os.path.join(path, "index.html")
        if not path.endswith(GZIP_TYPES) or not os.path.isfile(path):
            return False
        st = os.stat(path)
        ims = self.headers.get("If-Modified-Since")
        try:
            if ims and int(st.st_mtime) <= email.utils.parsedate_to_datetime(ims).timestamp():
                self.send_response(304)
                self.end_headers()
                return None
        except (TypeError, ValueError, IndexError, OverflowError):
            pass
        body = gzipped(path, st.st_mtime_ns, st.st_size)
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
        self.end_headers()
        return io.BytesIO(body)


GZIP_TYPES = (".html", ".json", ".css", ".js", ".svg")


@functools.lru_cache(maxsize=64)
def gzipped(path, mtime_ns, size):
    """Compressed once per version of a file: pages are rebuilt in place, so the mtime and size key the cache."""
    with open(path, "rb") as f:
        return gzip.compress(f.read(), 6)


class Server(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # browsers drop audio requests once they've buffered enough: normal, not worth a traceback in the logs
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)


if __name__ == "__main__":
    root = os.environ.get("SITE", "/data/site")
    Server(("", int(os.environ.get("PORT", 8080))), functools.partial(Handler, directory=root)).serve_forever()
