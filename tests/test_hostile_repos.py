"""start() and a short interview on repositories made to break the reader. Real git, real harness checks, no model."""
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from interviewer import claims, facts
from interviewer.copilot import MyCopilot


def git(folder, *args, data=None):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=T\x1fQ", "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True, input=data)


class HostileRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.repo = self.folder / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "assets.js").write_text("var data=" + "aa.bb." * 30000, encoding="utf-8")
        (self.repo / "a\nb.py").write_text("def save():\n    return 1\n" * 20, encoding="utf-8")
        (self.repo / "bad.txt").write_bytes(b"\xff\xfe\x80 text")
        (self.repo / "empty.py").write_text("")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first \x1e message \x1f end")
        (self.repo / "bad.txt").write_text("more")
        git(self.repo, "commit", "-q", "-am", "second")

    def start(self, copilot):
        resume, page, log = (self.folder / n for n in ("resume.txt", "jd.md", "build.log"))
        resume.write_text("Asha Rao\n\nPROJECTS\nNote Tool\nhttps://git.example/x/repo\n- Saves notes.\n", encoding="utf-8")
        page.write_text("## Requirements\n- Python\n", encoding="utf-8")
        log.write_text("ok", encoding="utf-8")
        return copilot.start({"text_path": str(resume)}, [{"name": "repo", "url": "https://git.example/x/repo", "path": str(self.repo)}],
                             {"path": str(page)}, [{"repo": "repo", "status": "success", "build_command": "make", "build_exit_code": 0,
                                                    "build_log_path": str(log), "run_exit_code": 0, "run_output_path": None}], "copilot")

    def test_strange_commits_are_read(self):
        commits, problems = facts.read_commits(str(self.repo))
        self.assertEqual((len(commits), problems), (2, []))
        self.assertEqual(commits[0].files, 4)

    def test_whole_interview_survives_and_questions_stay_on_one_line(self):
        copilot = MyCopilot()
        brief = self.start(copilot)
        self.assertEqual(brief["projects"][0]["build_status"], "success")
        for _ in range(10):
            reply = copilot.suggest()
            if reply["question"] is None:
                break
            self.assertNotIn("\n", reply["question"] + reply["reason"])
            copilot.asked(reply["question"])
            self.assertTrue(copilot.record("aa.bb. data save")["assessment"].strip())
        self.assertEqual(copilot.report()["verdict"], "Inconclusive")

    def test_a_project_that_cannot_be_prepared_does_not_end_the_run(self):
        copilot = MyCopilot()
        real = copilot._prepare

        def broken(p, repo, *rest):
            if repo is not None:
                raise RuntimeError("strange repository")
            return real(p, repo, *rest)
        copilot._prepare = broken
        project = self.start(copilot)["projects"][0]
        self.assertEqual((project["repo"], project["build_status"], project["claims"][0]["status"]), ("repo", "success", "unverifiable"))
        self.assertEqual(copilot.report()["projects"][0]["repo"], "repo")

    def test_long_lines_are_redacted_quickly(self):
        began = time.perf_counter()
        for text in ("aa.bb." * 10000, "1. 0. " * 10000, "a" * 60000):
            claims.numbered([text] * 5, ())
        self.assertLess(time.perf_counter() - began, 2)


if __name__ == "__main__":
    unittest.main()
