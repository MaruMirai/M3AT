#!/usr/bin/env python3
"""Serves a review page's folder on localhost so the page's Save button can write review.json beside it.

  python3 anim_scripts/review_server.py <folder> [--port 8770]

Then open http://127.0.0.1:<port>/ (index.html). GET serves the folder's files, with byte ranges so browsers can seek and
loop videos; POST /save (JSON) writes <folder>/review.json, keeping the last one as review.prev.json. Only listens on
127.0.0.1. Made for the clip reel pages (anim_scripts/stylized/clip_reel.py), usable by any page that posts to 'save'.
"""
import http.server
import json
import os
import re
import shutil
import socketserver
import sys

args = sys.argv[1:]
port = 8770
if "--port" in args:
    k = args.index("--port"); port = int(args[k + 1]); del args[k:k + 2]
ROOT = os.path.abspath(args[0] if args else ".")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
        if not m or not os.path.isfile(path):
            return super().do_GET()
        size = os.path.getsize(path)
        start = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2) or 0))
        end = int(m.group(2)) if m.group(1) and m.group(2) else size - 1
        end = min(end, size - 1)
        if start > end:
            self.send_response(416); self.send_header("Content-Range", "bytes */%d" % size); self.end_headers(); return
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk); left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_POST(self):
        if self.path.rstrip("/").split("/")[-1] != "save":
            self.send_error(404); return
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            data = json.loads(body)
        except ValueError:
            self.send_error(400, "not JSON"); return
        out = os.path.join(ROOT, "review.json")
        if os.path.exists(out):
            shutil.copyfile(out, os.path.join(ROOT, "review.prev.json"))
        with open(out, "w") as f:
            json.dump(data, f, indent=1, sort_keys=True, ensure_ascii=False)
        self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers()
        self.wfile.write(b"saved")


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


with Server(("127.0.0.1", port), Handler) as server:
    print("Serving %s\nOpen http://127.0.0.1:%d/  (Ctrl+C to stop)" % (ROOT, port), flush=True)
    server.serve_forever()
