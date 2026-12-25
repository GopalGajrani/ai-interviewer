"""The demo page with a live mode: interview a sample candidate with the real MyCopilot, in this process.

    python3 demo/server.py                                          # no model: claims stay unverifiable
    INTERVIEWER_MODEL=/path/model.gguf python3 demo/server.py       # with a local model

Then open http://127.0.0.1:8765. Standard library only, plus the organizers' harness helpers that
prepare a candidate and build the arguments of start().

It is for one person on this computer: it listens on 127.0.0.1 only, answers only requests that
address it by a local name (so another website cannot reach it through the browser), limits the size
of a request, and holds one session at a time.
"""
import argparse
import atexit
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build                                                                        # noqa: E402
from harness.candidate import load_candidate, prepare_run_folder, start_params      # noqa: E402
from harness.limits import INTERVIEW_MODES, MAX_QUESTIONS                           # noqa: E402

PORT = 8765
MAX_BODY = 64 * 1024
LOCAL_NAMES = ("127.0.0.1", "localhost")
PAGE = Path(__file__).with_name("index.html")
MODEL_VARIABLE = "INTERVIEWER_MODEL"


class Refused(Exception):
    """A request that cannot be served now. The text is shown to the user."""

    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def new_copilot():
    from interviewer.copilot import MyCopilot       # imported late: the page works even if this fails
    return MyCopilot()


def sample_candidates():
    found = []
    for folder in sorted((ROOT / "candidates").iterdir()) if (ROOT / "candidates").is_dir() else ():
        text = build.read_text(folder / "resume.txt")
        if text is not None and build.safe_name(folder.name):
            name = next((line.strip() for line in text.splitlines() if line.strip()), folder.name)
            found.append({"id": folder.name, "name": name})
    return found


def remove_folder(folder):
    def writable(action, path, _error):             # git makes its files read-only, which stops Windows
        os.chmod(path, stat.S_IWRITE)
        action(path)
    try:
        shutil.rmtree(folder, onerror=writable)
    except OSError:
        pass


class Live:
    """One interview. The copilot's methods all run on one worker thread, in the order of PROTOCOL.md."""

    def __init__(self, make_copilot=new_copilot):
        self.make_copilot = make_copilot
        self.lock = threading.Lock()                # guards the fields below, never held during a model call
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.copilot = self.folder = self.sources = None
        self.busy = False
        self._clear()

    def _clear(self):
        self.state, self.error, self.began, self.candidate = "idle", None, None, None
        self.calls, self.exhibits, self.record, self.pending = [], {}, None, None

    def close(self):
        if self.sources:
            self.sources.close()
        if self.folder:
            remove_folder(self.folder)
        self.sources = self.folder = None

    # ---------------------------------------------------------------- what the page sees
    def model(self):
        path = os.environ.get(MODEL_VARIABLE)
        if not path:
            return {"loaded": False, "message": "No language model is loaded, because %s is not set. Resume claims stay "
                                                "unverifiable, and nothing that needs a model is judged." % MODEL_VARIABLE}
        name = os.path.basename(path.replace("\\", "/"))
        brain = getattr(self.copilot, "brain", None)
        if brain is None:
            return {"loaded": False, "message": "The model %s will be loaded when the first interview starts." % name}
        if getattr(brain, "model", None) is None:
            return {"loaded": False, "message": "The model %s could not be loaded, so no language model is used. "
                                                "The reason is in the server's window." % name}
        return {"loaded": True, "message": "Local model in use: %s." % name}

    def snapshot(self):
        with self.lock:
            return {"state": self.state, "error": self.error, "run": self.record, "pending": self.pending,
                    "limit": MAX_QUESTIONS, "model": self.model(),
                    "elapsed": int(time.monotonic() - self.began) if self.state == "starting" else None}

    # ---------------------------------------------------------------- calling the copilot
    def _call(self, method, **params):
        began = time.monotonic()
        entry = {"method": method, "params": json.loads(json.dumps(params)), "result": None}
        reply = getattr(self.copilot, method)(**params)
        entry["result"] = json.loads(json.dumps(reply))     # like the harness: only JSON values, and a copy
        entry["seconds"] = round(time.monotonic() - began, 6)
        self.calls.append(entry)
        return entry["result"]

    def _update(self):
        transcript = {"candidate": self.candidate, "interview_mode": self.mode, "calls": self.calls}
        record = build.make_record("live", transcript, self.sources, known=self.exhibits)
        with self.lock:
            self.record = record

    def _fail(self, what, error):
        print("%s failed: %s: %s" % (what, type(error).__name__, error), file=sys.stderr)
        folders = [ROOT, Path.home()] + ([self.folder] if self.folder else [])
        with self.lock:
            self.state = "failed"
            self.error = build.Scrubber(folders)("%s failed (%s: %s)." % (what, type(error).__name__, error))

    def _claim(self, *states):
        """Mark the session busy, or refuse. Two requests at once would break the order of the calls."""
        with self.lock:
            if self.busy:
                raise Refused("The interviewer is still working on the last request.", 409)
            if self.state not in states:
                raise Refused("This is not possible now: the session is %s." % self.state, 409)
            self.busy = True

    def _release(self):
        with self.lock:
            self.busy = False

    def _do(self, what, task):
        """Run one step on the worker thread and wait for it."""
        def step():
            try:
                task()
                self._update()
            except Exception as error:
                self._fail(what, error)
        try:
            self.worker.submit(step).result()
        finally:
            self._release()

    # ---------------------------------------------------------------- the steps
    def start(self, candidate, mode):
        if mode not in INTERVIEW_MODES:
            raise Refused("The mode must be copilot or ai_only.")
        if candidate not in [c["id"] for c in sample_candidates()]:
            raise Refused("There is no such sample candidate.")
        self._claim("idle")
        with self.lock:
            self.state, self.began, self.candidate, self.mode = "starting", time.monotonic(), candidate, mode

        def begin():
            try:
                chosen = load_candidate(str(ROOT / "candidates" / candidate))
                self.folder = tempfile.mkdtemp(prefix="ai-interviewer-live-")
                data, _ = prepare_run_folder(chosen, self.folder)
                self.sources = build.Sources(self.folder, candidate)
                self.copilot = self.make_copilot()
                self._call("start", **start_params(chosen, data, mode))
                self._update()
                with self.lock:
                    self.state = "ready"
            except Exception as error:
                self._fail("Preparing the interview", error)
            finally:
                self._release()
        self.worker.submit(begin)

    def suggest(self):
        self._claim("ready")
        if self.pending or self._asked() >= MAX_QUESTIONS:
            return self._release()                          # already suggested: the page was reloaded, or clicked twice

        def task():
            self.pending = self._call("suggest")
        self._do("Suggesting a question", task)

    def turn(self, question, answer):
        question = " ".join(question.split())               # the protocol wants one line
        if not question:
            raise Refused("The question is empty.")
        self._claim("ready")
        problem = None
        if not self.pending:
            problem = "Ask for a suggestion first."
        elif self._asked() >= MAX_QUESTIONS:
            problem = "The limit of %d questions is reached." % MAX_QUESTIONS
        elif self.mode == "ai_only" and question != self.pending.get("question"):
            problem = "In AI-only mode the suggested question is asked as it is."
        if problem:
            self._release()
            raise Refused(problem, 409)

        def task():
            self._call("asked", question=question)
            self._call("record", candidate_answer=answer)
            self._call("notes")
            self.pending = None
        self._do("Judging the answer", task)

    def notes(self):
        self._claim("ready")
        self._do("Reading the notes", lambda: self._call("notes"))

    def report(self):
        self._claim("ready")

        def task():
            self._call("report")
            self.pending = None
            with self.lock:
                self.state = "finished"
        self._do("Writing the report", task)

    def reset(self):
        self._claim("idle", "ready", "finished", "failed")
        try:
            self.close()
            with self.lock:
                self._clear()
        finally:
            self._release()

    def _asked(self):
        return sum(c["method"] == "asked" for c in self.calls)


def page_bytes():
    if PAGE.is_file():
        return PAGE.read_bytes()
    return build.render(build.page_data([], None, build.read_json(build.METRICS))).encode("utf-8")


def make_server(port=PORT, live=None):
    live = live or Live()

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "demo", ""
        timeout = 30                                        # a client that stops sending does not hold a thread

        def log_message(self, form, *values):
            pass                                            # answers are private: no request log

        def _send(self, code, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=True).encode("ascii")
            self.send_response(code)
            for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))),
                                ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                                ("X-Frame-Options", "DENY"), ("Cross-Origin-Resource-Policy", "same-origin")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _is_local(self):
            port = self.server.server_address[1]
            allowed = {"%s:%d" % (name, port) for name in LOCAL_NAMES}
            if self.headers.get_all("Host", []) not in [[a] for a in allowed]:
                return False                                # another name that leads here: DNS rebinding
            origin = self.headers.get("Origin")
            if origin is not None and origin not in {"http://" + a for a in allowed}:
                return False
            return self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")

        def _answer(self, action):
            self.close_connection = True
            if not self._is_local():
                return self._send(403, {"error": "Only this computer may use the demo server."})
            try:
                action()
            except Refused as refused:
                self._send(refused.code, {"error": str(refused)})
            except (ConnectionError, TimeoutError):
                pass
            except Exception as error:
                print("Request failed: %s: %s" % (type(error).__name__, error), file=sys.stderr)
                self._send(500, {"error": "The server had a problem. The reason is in its window."})

        def do_GET(self):
            self._answer(self._get)

        def do_POST(self):
            self._answer(self._post)

        def _get(self):
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                self._send(200, page_bytes(), "text/html")
            elif path == "/api/status":
                self._send(200, {"live": True, "candidates": sample_candidates(), "model": live.model()})
            elif path == "/api/session":
                self._send(200, live.snapshot())
            else:
                self._send(404, {"error": "There is nothing at this address."})

        def _body(self):
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                raise Refused("The request must be JSON.", 415)
            size = self.headers.get("Content-Length", "")
            if not (size.isascii() and size.isdigit()):
                raise Refused("The request has no length.", 411)
            if int(size) > MAX_BODY:
                raise Refused("The request is too large. The limit is %d KB." % (MAX_BODY // 1024), 413)
            try:
                body = json.loads(self.rfile.read(int(size)).decode("utf-8"))
            except (ValueError, RecursionError):
                raise Refused("The request is not valid JSON.")
            if not isinstance(body, dict):
                raise Refused("The request must be a JSON object.")
            return body

        def _post(self):
            path, body = urlsplit(self.path).path, self._body()

            def text(name):
                if not isinstance(body.get(name), str):
                    raise Refused("The field %s must be text." % name)
                return body[name]
            if path == "/api/start":
                live.start(text("candidate"), text("mode"))
            elif path == "/api/turn":
                live.turn(text("question"), text("answer"))
            elif path in ("/api/suggest", "/api/notes", "/api/report", "/api/reset"):
                getattr(live, path.rsplit("/", 1)[1])()
            else:
                raise Refused("There is nothing at this address.", 404)
            self._send(200, live.snapshot())

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.live = live
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the demo page with a live interview, on this computer only.")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    server = make_server(args.port)
    atexit.register(server.live.close)
    print("Open http://127.0.0.1:%d (Ctrl+C stops the server)" % server.server_address[1])
    print(server.live.model()["message"], flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
