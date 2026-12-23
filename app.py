#!/usr/bin/env python3
"""Browser app for the transcript library. Runs only on this computer."""
import base64
import io
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import library as lib

PORT = int(os.environ.get("PORT") or 8765)
# Changes whenever the program files do, so an old copy left running can be spotted.
def code_version():
    return max(int((lib.HERE / f).stat().st_mtime) for f in ("app.py", "library.py"))


VERSION = code_version()
job = {"running": False}
job_lock = threading.Lock()
stop = threading.Event()


def start_job(sources):
    """Run imports one after another in the background. sources: [(url, kinds, limit)]"""
    with job_lock:
        if job["running"]:
            raise lib.LibraryError("An import is already running.")
        job.clear()
        job.update(running=True, phase="listing")
        stop.clear()

    def work():
        saved = 0
        try:
            for source, kinds, limit in sources:
                lib.run_import(source, kinds, limit, job, stop.is_set)
                saved += job["saved"]
                if stop.is_set():
                    break
            job["saved"] = saved
        except lib.LibraryError as e:
            job.update(phase="error", message=str(e))
        except Exception as e:
            job.update(phase="error", message="Unexpected problem: %r" % e)
        finally:
            job["running"] = False
    threading.Thread(target=work, daemon=True).start()


def api_get(path, q):
    if path == "/api/state":
        return dict(lib.overview(), job=dict(job), current=code_version() == VERSION, version=VERSION)
    if path == "/api/job":
        return dict(job)
    if path == "/api/search":
        return lib.search(q.get("q", ""), q.get("channel"), q.get("tag"), 40, max(0, int(q.get("offset", 0))))
    if path == "/api/video":
        v = lib.get_video(q.get("id", ""))
        return dict(v, markdown=lib.markdown(v), markdown_original=lib.markdown(v, True))


def make_bundle(b):
    """The ticked videos, or everything matching the current channel, tag and search."""
    ids = b.get("ids") or lib.matching_ids(b.get("q") or "", b.get("channel"), b.get("tag"))
    files, videos, skipped = lib.bundle(ids, 10 ** 12 if b.get("copy") else lib.PART_TOKENS)
    if not files:
        raise lib.LibraryError("None of these videos has a transcript.")
    out = {"videos": videos, "skipped": skipped, "parts": len(files), "tokens": sum(map(lib.tokens, files))}
    name = "%s transcripts %s" % (lib.safe_name(b.get("name") or "YouTube", 60), lib.date.today())
    if len(files) == 1:
        return dict(out, name=name + ".md", text=files[0])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, text in enumerate(files, 1):
            z.writestr("%s part %02d.md" % (name, i), text)
    return dict(out, name=name + ".zip", zip=base64.b64encode(buf.getvalue()).decode())


def api_post(path, b):
    if path == "/api/import":
        lib.parse_source(b["source"])   # reject bad links straight away
        limit = b.get("limit")
        start_job([(b["source"], b.get("kinds") or ["videos"], max(1, int(limit)) if limit else None)])
    elif path == "/api/update":
        chans = [c for c in lib.overview()["channels"] if c["kinds"] and b.get("channel") in (None, c["id"])]
        if not chans:
            raise lib.LibraryError("Import a whole channel first, then this fetches its new videos.")
        start_job([(c["url"], c["kinds"].split(","), c["max_videos"]) for c in chans])
    elif path == "/api/refetch":
        if job["running"]:
            raise lib.LibraryError("Wait for the import to finish first.")
        lib.get_video(b["id"])   # must already be in the library
        lib.fetch_video(b["id"])
    elif path == "/api/summary":
        return {"summary": lib.summarize(b["id"])}
    elif path == "/api/clean":
        return {"kept": lib.clean_up(b["id"])}
    elif path == "/api/bundle":
        return make_bundle(b)
    elif path == "/api/stop":
        stop.set()
    elif path == "/api/meta":
        lib.set_meta(b["id"], b.get("tags"), b.get("note"))
    elif path == "/api/export":
        folder, n = lib.export(b.get("channel"), b.get("tag"))
        return {"folder": folder, "files": n}
    elif path == "/api/remove":
        if job["running"]:
            raise lib.LibraryError("Wait for the import to finish first.")
        lib.remove_channel(b["channel"])
    else:
        return None
    return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def handle_api(self, fn, *args):
        # Only this computer's own page may talk to the app, not other websites.
        hosts = {"%s:%d" % (h, self.server.server_port) for h in ("localhost", "127.0.0.1")}
        origin = self.headers.get("Origin")
        if self.headers.get("Host") not in hosts or (origin and origin.split("://")[-1] not in hosts):
            return self.reply(403, {"error": "Not allowed."})
        try:
            out = fn(*args)
            self.reply(200 if out is not None else 404, out if out is not None else {"error": "Not found"})
        except lib.LibraryError as e:
            self.reply(400, {"error": str(e), "setup": isinstance(e, lib.NeedsSetup)})
        except (KeyError, ValueError, TypeError) as e:
            self.reply(400, {"error": "Bad request: %r" % e})

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            return self.reply(200, (lib.HERE / "index.html").read_bytes(), "text/html")
        self.handle_api(api_get, u.path, dict(urllib.parse.parse_qsl(u.query)))

    def do_POST(self):
        if self.headers.get("Content-Type") != "application/json":
            return self.reply(415, {"error": "Send JSON."})
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.handle_api(lambda: self.quit() if self.path == "/api/quit" else api_post(self.path, json.loads(body or b"{}")))

    def quit(self):
        if job["running"]:
            raise lib.LibraryError("An import is running.")
        threading.Thread(target=self.server.shutdown, daemon=True).start()
        return {"ok": True}

    def log_message(self, *a):
        pass


def call(path, body=None):
    req = urllib.request.Request("http://localhost:%d%s" % (PORT, path),
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def open_server():
    """Start the server, replacing an outdated copy that is still running. None if one is in use."""
    try:
        return ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        pass
    try:
        if call("/api/state").get("version") == VERSION:
            return None
        call("/api/quit", {})
    except (OSError, ValueError):   # busy importing, or too old to know how to quit
        print("An older copy of the library is still running. Close its Terminal window, then open this again.")
        return None
    for _ in range(20):
        time.sleep(0.25)
        try:
            return ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        except OSError:
            pass
    return None


if __name__ == "__main__":
    lib.init()
    lib.backup()
    address = "http://localhost:%d" % PORT
    server = open_server()
    if not server:
        print("The library is already open at " + address)
        if "--no-browser" not in sys.argv:
            webbrowser.open(address)
        sys.exit()
    print("Transcript Library is running at %s\nKeep this window open. Press Control-C to quit." % address)
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nClosed.")
    server.server_close()
