import http.server
import json
import os
import socketserver
import subprocess
import threading
import time

DEBOUNCE_SECONDS = 15 * 60
STATE_FILE = "/data/.last_wake"
LOG_FILE = "/data/wake.log"
LOCK = threading.Lock()


def log(msg):
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}\n"
    with open(LOG_FILE, "a") as f:
        f.write(line)
    print(line, end="", flush=True)


def last_wake():
    try:
        with open(STATE_FILE) as f:
            return float(f.read().strip())
    except (FileNotFoundError, ValueError):
        return 0.0


def run_kaggle_up():
    log("kaggle-up: starting")
    try:
        proc = subprocess.run(
            ["/data/kaggle-up"],
            cwd="/data",
            capture_output=True,
            text=True,
            timeout=1800,
        )
        log(f"kaggle-up: exit={proc.returncode}")
        if proc.stdout:
            log("kaggle-up stdout tail: " + proc.stdout[-2000:])
        if proc.stderr:
            log("kaggle-up stderr tail: " + proc.stderr[-2000:])
    except Exception as e:
        log(f"kaggle-up: exception {e!r}")


class Handler(http.server.BaseHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/wake":
            self._json(404, {"error": "not found"})
            return
        with LOCK:
            now = time.time()
            elapsed = now - last_wake()
            if elapsed < DEBOUNCE_SECONDS:
                log(f"wake: debounced ({elapsed:.0f}s since last, < {DEBOUNCE_SECONDS}s)")
                self._json(200, {"status": "debounced", "seconds_since_last": elapsed})
                return
            with open(STATE_FILE, "w") as f:
                f.write(str(now))
            log("wake: triggering kaggle-up in background")
            threading.Thread(target=run_kaggle_up, daemon=True).start()
            self._json(200, {"status": "triggered"})

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"status": "ok"})
            return
        if self.path == "/status":
            now = time.time()
            lw = last_wake()
            self._json(
                200,
                {
                    "last_wake_ts": lw,
                    "seconds_since_last_wake": (now - lw) if lw else None,
                    "debounce_seconds": DEBOUNCE_SECONDS,
                },
            )
            return
        self._json(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        log("http: " + (fmt % args))


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    os.makedirs("/data", exist_ok=True)
    log(f"kaggle-waker: listening on 0.0.0.0:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
