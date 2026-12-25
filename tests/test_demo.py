"""The demo page and its server: untrusted text stays text, citations show the real lines, nothing private leaks."""
import contextlib
import http.client
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "demo"))
import build            # noqa: E402
import server           # noqa: E402

HOSTILE = "</script><script>alert(1)</script><!-- <img src=x onerror=alert(2)> & \u2028 \u202e \ud800 {{DATA}} \\1"
SOURCE = "".join("line %d\n" % n for n in range(1, 21))


class Scripts(HTMLParser):
    """The script blocks a browser would see, and every other tag."""

    def __init__(self, page):
        super().__init__()
        self.scripts, self.tags, self.inside = [], [], None
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag == "script":
            self.inside = [dict(attrs), ""]

    def handle_data(self, data):
        if self.inside:
            self.inside[1] += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.scripts.append(self.inside)
            self.inside = None


def page_data(page):
    return json.loads(next(text for attrs, text in Scripts(page).scripts if attrs.get("id") == "data"))


def git(folder, *args):
    subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.name=A B", "-c", "user.email=secret@mail.example",
                    "-c", "core.autocrlf=false", "-C", str(folder)] + list(args), check=True, capture_output=True)


def code(start, end, path="src/a.py", repo="proj"):
    return {"type": "code", "repo": repo, "path": path, "start_line": start, "end_line": end}


class PageTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name) / "deep" / "runs" / "one"
        repo = self.run_dir / "data" / "repos" / "proj"
        (repo / "src").mkdir(parents=True)
        (repo / "src" / "a.py").write_bytes(SOURCE.encode())
        (repo / "bad.txt").write_bytes(b"</script><!--\n")
        git(repo, "init", "-b", "main")
        git(repo, "add", ".")
        git(repo, "commit", "-m", "first </script>")
        (self.run_dir / "data" / "resume.txt").write_text("Some One\n- a claim\n", encoding="utf-8")

    def write(self, name, value):
        (self.run_dir / (name + ".json")).write_text(json.dumps(value), encoding="utf-8")

    def brief(self, *evidence, claim="a claim"):
        return {"summary": "s", "plan": [], "projects": [{
            "name": "P", "repo": "proj", "overview": "o", "relevance": "r", "build_status": "unknown", "statements": [],
            "claims": [{"claim": claim, "status": "verified", "evidence": list(evidence)}]}]}

    def make(self, *args):
        out = Path(self.tmp.name) / "page.html"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            build.main([str(self.run_dir), "--out", str(out)] + list(args))
        return out.read_text(encoding="utf-8")

    def test_hostile_text_cannot_leave_the_data_block(self):
        self.write("brief", self.brief(code(1, 1, "bad.txt"), claim=HOSTILE))
        page = self.make("--note", HOSTILE)
        scripts = Scripts(page).scripts
        self.assertEqual([a["id"] for a, _ in scripts], ["data", "app"])
        for bad in ("<", ">", "&"):
            self.assertNotIn(bad, scripts[0][1])
        run = page_data(page)["runs"][0]
        self.assertEqual(run["brief"]["projects"][0]["claims"][0]["claim"], HOSTILE.replace("\u202e", "[U+202E]"))
        self.assertEqual(run["exhibits"][build.evidence_key(code(1, 1, "bad.txt"))]["lines"], ["</script><!--"])

    def test_page_script_never_writes_html(self):
        script = Scripts(build.render(build.page_data([]))).scripts[1][1]
        for name in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(name, script)

    def test_page_loads_nothing_from_outside(self):
        page = build.render(build.page_data([]))
        for tag, attrs in Scripts(page).tags:
            for name in ("src", "href"):
                self.assertRegex(attrs.get(name) or "#", r"^(#|data:)", tag)
        self.assertNotIn("@import", page)
        self.assertNotRegex(page, r"url\(")
        self.assertIn("default-src 'none'", page)

    def test_code_citation_embeds_the_real_lines_with_context(self):
        self.write("brief", self.brief(code(10, 11), code(1, 2), code(19, 20)))
        found = page_data(self.make())["runs"][0]["exhibits"]
        lines = SOURCE.splitlines()
        for (start, end), first, last in (((10, 11), 7, 14), ((1, 2), 1, 5), ((19, 20), 16, 20)):
            x = found[build.evidence_key(code(start, end))]
            self.assertEqual((x["first"], x["lines"]), (first, lines[first - 1:last]))

    def test_citation_that_does_not_exist_is_reported_as_missing(self):
        bad = [code(20, 21), code(0, 1), code(1, 1, "nope.py"), code(1, 1, "../../x"), code(1, 1, repo="../proj"),
               {"type": "commit", "repo": "proj", "commit": "--output=x"}, {"type": "commit", "repo": "proj", "commit": "abcdef1"}]
        self.write("brief", self.brief(*bad))
        found = page_data(self.make())["runs"][0]["exhibits"]
        self.assertEqual(len(found), len(bad))
        for x in found.values():
            self.assertEqual(list(x), ["missing"])

    def test_commit_shows_no_mail_address(self):
        head = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(self.run_dir / "data/repos/proj"), "rev-parse", "main"],
                              capture_output=True, text=True, check=True).stdout.strip()
        e = {"type": "commit", "repo": "proj", "commit": head[:8]}
        self.write("brief", self.brief(e))
        page = self.make()
        x = page_data(page)["runs"][0]["exhibits"][build.evidence_key(e)]
        self.assertEqual((x["id"], x["author"], x["message"], x["file_count"]), (head, "A B", "first </script>", 2))
        self.assertNotIn("secret@mail.example", page)

    def test_no_local_folder_in_the_page(self):
        folder = str(self.run_dir.resolve())
        secrets = [f + tail for f in build.path_forms(folder) | build.path_forms(ROOT) for tail in ("", "/data/resume.txt")]
        self.write("transcript", {"candidate": "someone", "failure": {"message": " | ".join(secrets)}, "calls": [
            {"method": "start", "params": {"resume": {"text_path": folder + "/data/resume.txt"}}, "result": self.brief(), "seconds": 1}]})
        text = json.dumps(page_data(self.make("--note", " ".join(secrets))))
        for secret in build.path_forms(folder) | build.path_forms(ROOT):
            self.assertNotIn(json.dumps(secret)[1:-1].lower(), text.lower())
        self.assertNotIn("text_path", text)

    def test_missing_pieces_stay_missing(self):
        self.write("report", {"verdict": "Inconclusive", "evidence": [], "summary": "s", "projects": [], "job_fit": [],
                              "heuristics": [], "skills": {}})
        data = page_data(self.make("--metrics", str(Path(self.tmp.name) / "none.json")))
        run = data["runs"][0]
        self.assertEqual((data["ranking"], data["metrics"], run["brief"], run["turns"], run["has_transcript"]), (None, [], None, [], False))

    def test_wrong_folder_is_refused(self):
        with self.assertRaises(SystemExit):
            build.load_run(Path(self.tmp.name) / "nowhere")
        with self.assertRaises(SystemExit):
            build.load_run(self.tmp.name)

    def test_turns_keep_the_question_that_was_asked(self):
        calls = [{"method": "notes", "result": {"verified": []}}, {"method": "suggest", "result": {"question": "A?", "reason": "r"}},
                 {"method": "asked", "params": {"question": "B?"}, "result": {}},
                 {"method": "record", "params": {"candidate_answer": ""}, "result": {"assessment": "x"}, "seconds": 2},
                 {"method": "suggest", "result": {"question": None, "reason": "done"}}]
        first, turns, waiting = build.read_turns(calls)
        self.assertEqual(first, {"verified": []})
        self.assertEqual((turns[0]["question"], turns[0]["suggestion"]["question"], turns[0]["answer"], turns[0]["notes"]), ("B?", "A?", "", None))
        self.assertEqual(waiting["reason"], "done")

    def test_sample_run_of_the_kit_uses_the_candidate_bundles(self):
        run = build.load_run(ROOT / "examples" / "sample_run")
        shown = [x for key, x in run["exhibits"].items() if key.startswith("code|")]
        self.assertTrue(shown and all(x.get("lines") for x in shown))
        self.assertEqual(len(run["turns"]), 3)

    def test_metrics_file_has_the_agreed_fields(self):
        rows = json.loads(build.METRICS.read_text(encoding="utf-8"))
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        for row in rows:
            self.assertLessEqual({"id", "label", "value", "baseline", "n", "conditions", "source"}, set(row))


class FakeCopilot:
    fail = None

    def __init__(self):
        self.order = []

    def _reply(self, name, value):
        self.order.append(name)
        if self.fail == name:
            raise ValueError("broken in %s" % ROOT)
        return value

    def start(self, resume, repos, job_description, build_results, mode):
        return self._reply("start", {"summary": resume["text_path"], "projects": [], "plan": []})

    def suggest(self):
        return self._reply("suggest", {"question": "What?", "reason": "r"})

    def asked(self, question):
        return self._reply("asked", None)

    def record(self, candidate_answer):
        return self._reply("record", {"assessment": "ok", "follow_up": None})

    def notes(self):
        return self._reply("notes", {"verified": [], "contradicted": [], "unclear": []})

    def report(self):
        return self._reply("report", {"verdict": "Inconclusive", "evidence": [], "summary": "s"})


class ServerTest(unittest.TestCase):

    def setUp(self):
        self.copilot = FakeCopilot()
        self.server = server.make_server(0, server.Live(lambda: self.copilot))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.live.close)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, headers=None):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
            link.request(method, path, data, dict({"Content-Type": "application/json"} if data is not None else {}, **(headers or {})))
            reply = link.getresponse()
            text = reply.read().decode()
            return reply.status, json.loads(text) if "json" in reply.getheader("Content-Type") else text
        finally:
            link.close()

    def begin(self, mode="copilot"):
        self.assertEqual(self.ask("POST", "/api/start", {"candidate": "candidate_01", "mode": mode})[0], 200)
        for _ in range(600):
            state = self.ask("GET", "/api/session")[1]
            if state["state"] != "starting":
                return state
            time.sleep(0.1)
        self.fail("start did not end")

    def test_listens_on_this_computer_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_other_names_and_origins_are_rejected(self):
        for headers in ({"Host": "evil.example"}, {"Host": "evil.example:%d" % self.port}, {"Host": "127.0.0.1.evil.example:%d" % self.port},
                        {"Host": "127.0.0.1:1"}, {"Origin": "http://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}):
            for method, path, body in (("GET", "/", None), ("GET", "/api/session", None), ("POST", "/api/reset", {})):
                self.assertEqual(self.ask(method, path, body, headers)[0], 403, headers)
        self.assertEqual(self.ask("GET", "/api/status", headers={"Host": "localhost:%d" % self.port})[0], 200)
        self.assertEqual(self.ask("GET", "/api/status", headers={"Origin": "http://127.0.0.1:%d" % self.port})[0], 200)

    def test_bad_requests_are_rejected(self):
        self.assertEqual(self.ask("POST", "/api/reset", b"{}", {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.ask("POST", "/api/reset", b"[]")[0], 400)
        self.assertEqual(self.ask("POST", "/api/reset", b"{")[0], 400)
        self.assertEqual(self.ask("POST", "/api/start", {"candidate": "../..", "mode": "copilot"})[0], 400)
        self.assertEqual(self.ask("GET", "/../README.md")[0], 404)
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)      # refused from its length alone
        link.putrequest("POST", "/api/turn")
        link.putheader("Content-Type", "application/json")
        link.putheader("Content-Length", str(server.MAX_BODY + 1))
        link.endheaders()
        self.assertEqual(link.getresponse().status, 413)
        link.close()

    def test_one_interview_in_protocol_order(self):
        state = self.begin()
        self.assertEqual(state["state"], "ready")
        self.assertNotIn(self.server.live.folder.replace("\\", "/"), json.dumps(state).replace("\\\\", "/"))
        self.assertEqual(self.ask("POST", "/api/turn", {"question": "Too early?", "answer": ""})[0], 409)
        self.ask("POST", "/api/suggest", {})
        self.ask("POST", "/api/suggest", {})                    # a second click asks nothing new
        code, state = self.ask("POST", "/api/turn", {"question": "Own\nquestion?", "answer": HOSTILE.replace("\ud800", "")})
        self.assertEqual((code, state["run"]["turns"][0]["question"]), (200, "Own question?"))
        code, state = self.ask("POST", "/api/report", {})
        self.assertEqual((state["state"], state["run"]["report"]["verdict"]), ("finished", "Inconclusive"))
        self.assertEqual(self.copilot.order, ["start", "suggest", "asked", "record", "notes", "report"])
        self.assertEqual(self.ask("POST", "/api/notes", {})[0], 409)
        self.assertEqual(self.ask("POST", "/api/reset", {})[1]["state"], "idle")

    def test_ai_only_mode_keeps_the_suggested_question(self):
        self.begin("ai_only")
        self.ask("POST", "/api/suggest", {})
        self.assertEqual(self.ask("POST", "/api/turn", {"question": "Mine?", "answer": "a"})[0], 409)
        self.assertEqual(self.ask("POST", "/api/turn", {"question": "What?", "answer": "a"})[0], 200)

    def test_failure_is_shown_without_folders(self):
        self.copilot.fail = "start"
        state = self.begin()
        self.assertEqual(state["state"], "failed")
        self.assertIn("ValueError", state["error"])
        self.assertNotIn(str(ROOT), state["error"])
        self.assertEqual(self.ask("POST", "/api/reset", {})[1]["state"], "idle")

    def test_says_plainly_that_no_model_is_loaded(self):
        with unittest.mock.patch.dict("os.environ"):
            server.os.environ.pop(server.MODEL_VARIABLE, None)
            self.assertIn("No language model is loaded", self.ask("GET", "/api/status")[1]["model"]["message"])


if __name__ == "__main__":
    unittest.main()
