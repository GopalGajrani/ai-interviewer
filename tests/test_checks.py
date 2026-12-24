"""Tests for interviewer/checks.py, including a comparison with the real harness checks.

Everything uses a made-up repo created here, never the sample candidates.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from harness.reference import Reference
from harness.validate import _Checker
from interviewer import facts
from interviewer.checks import EvidenceChecker, normalize
from interviewer.copilot import first_words
from interviewer.state import Evidence

RESUME = "Projects\nNote Keeper\n- Wrote a  search\n  feature.\n"
JD = "- SQL: write queries.\n"
ANSWER = "I used a\u00a0hash map\nfor the   index."
LOG, OUTPUT = "compiling\nBuild OK\n", "3 tests passed\n"


def git(folder, *args):
    return subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.name=T", "-c", "user.email=t@example.com",
                           "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout.strip()


def code(start, end, path="src/app.py", repo="notes"):
    return {"type": "code", "repo": repo, "path": path, "start_line": start, "end_line": end}


class WithRepo(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        run = Path(cls.tmp.name)
        work = run / "work"
        (work / "src").mkdir(parents=True)
        git(run, "init", "-q", "-b", "main", str(work))
        (work / "src/app.py").write_bytes(b"one\ntwo\nthree\n")
        (work / "empty.txt").write_bytes(b"")
        git(work, "add", ".")
        git(work, "commit", "-q", "-m", "first")
        cls.commit = git(work, "rev-parse", "HEAD")
        ref = run / "reference"
        results = ref / "build_results/notes"
        results.mkdir(parents=True)
        (ref / "resume.txt").write_text(RESUME, encoding="utf-8")
        (ref / "job_description.md").write_text(JD, encoding="utf-8")
        (results / "build.log").write_text(LOG, encoding="utf-8")
        (results / "run_output.txt").write_text(OUTPUT, encoding="utf-8")
        git(run, "clone", "-q", "--bare", str(work), str(ref / "repos/notes.git"))
        cls.repo = facts.read_repo({"name": "notes", "path": str(work)}, [{
            "repo": "notes", "status": "success", "run_exit_code": 0,
            "build_log_path": str(results / "build.log"), "run_output_path": str(results / "run_output.txt")}])
        cls.reference = Reference(str(run))

    def setUp(self):
        self.checker = EvidenceChecker(RESUME, JD, [self.repo])
        self.checker.add_answer(1, ANSWER)
        self.checker.add_answer(2, "  ")
        self.answer = {"type": "answer", "turn": 1, "quote": "for the index."}

    def refs(self):
        c = self.commit
        good = [code(1, 3), code(2, 2), {"type": "commit", "repo": "notes", "commit": c},
                {"type": "commit", "repo": "notes", "commit": c[:7]}, {"type": "build", "repo": "notes"},
                {"type": "build", "repo": "notes", "quote": "Build OK"},
                {"type": "build", "repo": "notes", "quote": "3 tests\npassed"}, self.answer,
                {"type": "answer", "turn": 1, "quote": first_words(ANSWER)},
                {"type": "resume", "quote": "Wrote a search feature."}, {"type": "job_description", "quote": "SQL:"}]
        bad = [code(0, 1), code(2, 4), code(3, 2), code(True, 2), code(1, "2"), code(1, 1, "nope.py"),
               code(1, 1, "empty.txt"), code(1, 1, "/src/app.py"), code(1, 1, repo="other"), code(1, 1, repo=["notes"]),
               {"type": "commit", "repo": "notes", "commit": "abcdef0"},
               {"type": "commit", "repo": "notes", "commit": c[:6]},
               {"type": "commit", "repo": "notes", "commit": c.upper() + "A"}, {"type": "commit", "repo": "notes"},
               {"type": "build", "repo": "notes", "quote": "Build FAILED"},
               {"type": "build", "repo": "notes", "quote": None}, {"type": "answer", "turn": 3, "quote": "x"},
               {"type": "answer", "turn": 2, "quote": " "}, {"type": "answer", "turn": True, "quote": "index"},
               {"type": "answer", "turn": 1, "quote": "a hash map"},      # plain space, the answer has another one
               {"type": "resume", "quote": "wrote a search"}, {"type": "resume", "quote": ""}, {"type": "resume"},
               {"type": "rumour", "quote": "x"}, {}, "text", None]
        return good, bad

    def test_real_evidence_is_kept_and_invented_evidence_is_dropped(self):
        good, bad = self.refs()
        self.assertEqual(self.checker.keep_real(good + bad), good)
        self.assertEqual(len(self.checker.dropped), len(bad))

    def test_same_answer_as_the_harness(self):
        for ref in sum(self.refs(), []):
            problems = []
            harness = _Checker("test", self.reference, {1: ANSWER, 2: "  "}, problems, [])
            harness.evidence({"evidence": [ref]}, "$")
            self.assertEqual(self.checker.problem(ref) is None, not problems, ref)

    # ---------------------------------------------------------- falling back to the safe value
    def test_claims_need_repository_evidence(self):
        def claim(status, *evidence):
            return {"claim": "c", "status": status, "evidence": list(evidence)}
        resume = {"type": "resume", "quote": "Wrote a search"}
        project = {"name": "p", "claims": [claim("verified", code(1, 1)), claim("contradicted", code(9, 9)),
                                           claim("verified", resume), claim("unverifiable", resume)],
                   "statements": [{"text": "real", "evidence": [code(1, 1)]}, {"text": "fake", "evidence": [code(9, 9)]}]}
        out = self.checker.brief({"summary": "s", "projects": [project]})["projects"][0]
        self.assertEqual([c["status"] for c in out["claims"]],
                         ["verified", "unverifiable", "unverifiable", "unverifiable"])
        self.assertEqual([s["text"] for s in out["statements"]], ["real"])

    def test_verdicts_and_levels_need_an_answer_and_the_repository(self):
        def report(*evidence):
            evidence = list(evidence)
            return self.checker.report({
                "verdict": "Not Author", "evidence": evidence, "summary": "s",
                "projects": [{"name": "p", "verdict": "Author", "evidence": evidence}],
                "skills": {"ownership": {"level": 2, "evidence": evidence}},
                "job_fit": [{"requirement": "SQL", "level": 3, "evidence": evidence}]})

        def values(r):
            return (r["verdict"], r["projects"][0]["verdict"], r["skills"]["ownership"]["level"], r["job_fit"][0]["level"])
        kept, safe = ("Not Author", "Author", 2, 3), ("Inconclusive", "Inconclusive", None, None)
        self.assertEqual(values(report(self.answer, code(1, 1))), kept)
        for evidence in ((), (self.answer,), (code(1, 1),), (self.answer, code(9, 9))):
            self.assertEqual(values(report(*evidence)), safe)

    def test_notes_without_proof_become_unclear(self):
        def note(text, *evidence):
            return {"text": text, "evidence": list(evidence)}
        out = self.checker.notes({"verified": [note("a", code(1, 1)), note("b", code(9, 9))],
                                  "contradicted": [note("c")], "unclear": [note("d")]})
        self.assertEqual({k: [n["text"] for n in v] for k, v in out.items()},
                         {"verified": ["a"], "contradicted": [], "unclear": ["b", "c", "d"]})

    def test_input_reply_is_not_changed(self):
        reply = {"evidence": [code(9, 9)], "question": "q"}
        self.assertEqual(self.checker.optional(reply)["evidence"], [])
        self.assertEqual(reply["evidence"], [code(9, 9)])


class Quotes(unittest.TestCase):
    def test_only_harness_spaces_are_ignored(self):
        self.assertEqual(normalize(" a \t\r\n b\u00a0c "), "a b\u00a0c")

    def test_quotes_we_make_keep_unusual_spaces(self):
        text = "a\u00a0b  c\u2003d"
        self.assertIn(first_words(text), normalize(text))
        self.assertIn(Evidence.from_ref({"type": "answer", "turn": 1, "quote": text}).ref["quote"], normalize(text))
        self.assertIsNone(first_words("\u00a0 \n"))


if __name__ == "__main__":
    unittest.main()
