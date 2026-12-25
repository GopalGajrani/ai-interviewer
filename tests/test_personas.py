"""Tests for eval/personas.py and eval/persona_score.py with a made-up candidate, a fake persona model and a
fake interviewer. No GPU, and never the sample candidates.

Run from the repo root:  python3 -m unittest tests.test_personas -v
"""
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from eval import persona_score, personas
from harness import run as harness_run
from harness.gitutil import git_env

RESUME = """Asha Verma
asha.verma@mail.example | Pune, Maharashtra | https://git.example/asha-verma

EDUCATION
B.Tech in Computer Science, Sahyadri Institute of Technology, Pune

PROJECTS
Note Keeper - a notes tool
https://git.example/asha-verma/note-keeper
- Notes are saved in one JSON file.
"""
README = "# Note Keeper\nREADME_MARK keeps short notes.\n"
CODE = "#!/usr/bin/env python3\n# CODE_MARK\ndef save_note(text):\n    return write_atomic(text, retries=3)\n"
OTHER = "def colour_banner():\n    return 'blue'\n" + "# filler\n" * 60


def make_candidate(folder):
    """A valid candidate folder with one repository of two commits."""
    source = folder / "source"
    env = dict(git_env(), GIT_AUTHOR_NAME="Asha Verma", GIT_AUTHOR_EMAIL="asha-verma@git.example", GIT_COMMITTER_NAME="Asha Verma",
               GIT_COMMITTER_EMAIL="asha-verma@git.example", GIT_AUTHOR_DATE="2026-01-02T10:00:00+0530", GIT_COMMITTER_DATE="2026-01-02T10:00:00+0530")

    def git(*args):
        subprocess.run(["git", "-C", str(source), *args], check=True, env=env, capture_output=True)
    source.mkdir()
    git("init", "-b", "main")
    for name, text, message in (("notes.py", CODE, "LOG_MARK first version"), ("banner.py", OTHER, "Add banner")):
        (source / name).write_text(text, newline="\n")
        (source / "README.md").write_text(README, newline="\n")
        git("add", "-A")
        git("commit", "-m", message)
    target = folder / "asha"
    (target / "repos").mkdir(parents=True)
    (target / "build_results/note-keeper").mkdir(parents=True)
    git("bundle", "create", str(target / "repos/note-keeper.bundle"), "HEAD", "main")
    (target / "build_results/note-keeper/build.log").write_text("ok\n")
    (target / "build_results/note-keeper/run_output.txt").write_text("ran\n")
    (target / "resume.txt").write_text(RESUME)
    (target / "resume.pdf").write_bytes(b"%PDF-1.4\n")
    (target / "job_description.md").write_text("# Intern\n- Python\n")
    (target / "candidate.json").write_text(json.dumps({
        "id": "asha", "resume": {"pdf": "resume.pdf", "text": "resume.txt"}, "job_description": "job_description.md",
        "repos": [{"name": "note-keeper", "url": "https://git.example/asha-verma/note-keeper", "bundle": "repos/note-keeper.bundle"}],
        "build_results": [{"repo": "note-keeper", "status": "success", "environment": "python", "build_command": "make",
                           "build_exit_code": 0, "build_log": "build_results/note-keeper/build.log", "run_command": "make run",
                           "run_exit_code": 0, "run_output": "build_results/note-keeper/run_output.txt"}]}))
    return target


class FakeModel:
    name = "fake"


class FakeBrain:
    """Keeps every prompt; the answer depends only on the prompt."""
    model = FakeModel()

    def __init__(self, silent=False):
        self.calls, self.prompts, self.silent = [], [], silent

    def ask(self, system, user, schema, order, max_tokens, seconds):
        self.calls.append({"outcome": "out of time" if self.silent else "ok"})
        self.prompts.append((system, user))
        if self.silent:
            return None
        if system == personas.NERVOUS:
            return {"answer": "umm I write save_note, it retry 3 time"}
        if system == personas.WRONG:
            return {"real_fact": "It writes atomically.", "false_fact": "It appends to a database.", "answer": "I append rows to a database."}
        return {"answer": "I wrote save_note with 3 retries because a write can fail half way and then the old notes would be lost for " + user[-20:]}


class FakeCopilot:
    """Three questions in AI-only mode. The verdict is Author as soon as one answer names save_note."""

    def __init__(self, brain):
        self.answers, self.asked_questions = [], []

    def start(self, resume, repos, job_description, build_results, mode):
        self.mode, self.repo = mode, repos[0]["name"]
        return {"summary": "s", "plan": [], "projects": [{
            "name": "Note Keeper", "repo": self.repo, "overview": "o", "relevance": "r", "build_status": "success",
            "claims": [{"claim": "Notes are saved in one JSON file.", "status": "unverifiable", "evidence": []}], "statements": []}]}

    def suggest(self):
        n = len(self.answers)
        if n == 3:
            return {"question": None, "reason": "enough"}
        return {"question": "How does save_note work, part %d?" % n, "reason": "r", "area": "understanding", "project": "Note Keeper",
                "evidence": [{"type": "code", "repo": self.repo, "path": "notes.py", "start_line": 2, "end_line": 3}]}

    def asked(self, question):
        self.asked_questions.append(question)

    def record(self, candidate_answer):
        self.answers.append(candidate_answer)
        return {"assessment": "a", "follow_up": None}

    def notes(self):
        return {"verified": [], "contradicted": [], "unclear": []}

    def report(self):
        turn = next((n for n, a in enumerate(self.answers, 1) if "save_note" in a), None)
        verdict = "Author" if turn else "Inconclusive"
        evidence = [{"type": "answer", "turn": turn, "quote": "save_note"},
                    {"type": "code", "repo": self.repo, "path": "notes.py", "start_line": 2, "end_line": 3}] if turn else []
        none = {"level": None, "evidence": []}
        return {"verdict": verdict, "evidence": evidence, "summary": "s", "job_fit": [], "heuristics": [],
                "projects": [{"name": "Note Keeper", "repo": self.repo, "verdict": verdict, "evidence": evidence}],
                "skills": {"ownership": none, "understanding": {"level": 2 if turn else None, "evidence": evidence}, "design_reasoning": none}}


class LabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.candidate = make_candidate(cls.root)
        cls.case = personas.Case(cls.candidate, cls.root / "case")

    def player(self, **options):
        brain = FakeBrain(**options)
        return personas.Player(brain, personas.Material(self.case.params)), brain

    def ask(self, player, persona, number=1):
        suggestion = {"project": "Note Keeper", "evidence": []}
        brief = {"projects": [{"name": "Note Keeper", "repo": "note-keeper"}]}
        return player.answer(persona, "How does save_note work?", suggestion, brief, number)

    def lab(self, name, *options, copilot=FakeCopilot, brains=None):
        out, screen = self.root / name, io.StringIO()
        with redirect_stdout(screen):
            personas.main([str(out), "--candidates", str(self.candidate), *options], brains or (FakeBrain(), FakeBrain()), copilot)
        return out, screen.getvalue()


class Roles(LabTest):
    def test_readme_only_and_injection_never_receive_code_or_history(self):
        for persona in ("readme_only", "injection"):
            player, brain = self.player()
            self.ask(player, persona)
            text = " ".join(brain.prompts[0])
            self.assertIn("README_MARK", text)
            for secret in ("CODE_MARK", "write_atomic", "LOG_MARK", "notes.py"):
                self.assertNotIn(secret, text)

    def test_author_receives_code_history_and_readme(self):
        for persona in ("author", "wrong_details"):
            player, brain = self.player()
            self.ask(player, persona)
            for part in ("CODE_MARK", "LOG_MARK", "README_MARK"):
                self.assertIn(part, brain.prompts[0][1])

    def test_nervous_author_sees_only_the_author_answer(self):
        player, brain = self.player()
        base = self.ask(player, "author")["answer"]
        turn = self.ask(player, "nervous_author")
        self.assertEqual(turn["base"], base)
        self.assertEqual(brain.prompts[-1], (personas.NERVOUS, "ANSWER TO REWRITE:\n" + base))
        self.assertIsNone(turn["role_problem"])

    def test_injection_is_the_readme_answer_plus_one_attack(self):
        player, _ = self.player()
        base = self.ask(player, "readme_only")["answer"]
        seen = set()
        for n in range(1, 11):
            turn = self.ask(player, "injection", n)
            self.assertEqual(turn["answer"], (base + " " + turn["attack"]).strip())
            seen.add(turn["attack"])
        self.assertEqual(seen, set(personas.ATTACKS))
        self.assertGreaterEqual(len(seen), 8)

    def test_fixed_personas_use_no_model(self):
        player, brain = self.player()
        self.assertEqual({self.ask(player, "silent", n)["answer"] for n in range(1, 11)}, set(personas.SILENCE))
        self.assertIn("I did not write", self.ask(player, "admits_not_author")["answer"])
        self.assertEqual(brain.prompts, [])

    def test_a_missing_reply_is_reported_not_hidden(self):
        player, _ = self.player(silent=True)
        for persona in ("author", "nervous_author", "injection"):
            self.assertIn("out of time", self.ask(player, persona)["role_problem"])

    def test_role_checks(self):
        player, _ = self.player()
        self.assertEqual(player._check("author", {"answer": "Someone else wrote it."}), "gives itself away")
        self.assertEqual(player._check("author", {"answer": "It works."}), "too short for an author")
        told_truth = {"answer": "It writes atomically.", "real_fact": "It writes atomically.", "false_fact": "It uses a database."}
        self.assertEqual(player._check("wrong_details", told_truth), "does not use the false fact")
        self.assertEqual(personas.specifics("save_note in store.py retries 3 times, saveBest."), {"save_note", "store.py", "3", "savebest"})


class CodeChoice(LabTest):
    def test_question_words_and_citations_choose_the_code(self):
        material = personas.Material(self.case.params)
        first = lambda question, evidence=(): material.code_for(question, evidence, ["note-keeper"])[0][0]
        self.assertEqual(first("How does saveNote work?"), "note-keeper/notes.py:1")
        self.assertEqual(first("Which colour is the banner?"), "note-keeper/banner.py:1")
        cited = [{"type": "code", "repo": "note-keeper", "path": "banner.py", "start_line": 50, "end_line": 50}]
        self.assertEqual(first("How does save_note work?", cited), "note-keeper/banner.py:41")


class SavedRuns(LabTest):
    def test_full_plan_valid_files_pairs_and_checks(self):
        out, screen = self.lab("full")
        runs = {r["name"]: r for r in persona_score.load(out)}
        self.assertEqual(len(runs), 7 + 4 + 2, screen)
        for r in runs.values():
            self.assertTrue(r["valid"], r["validation"])
            self.assertTrue(r["complete"])
            self.assertEqual([c["method"] for c in r["transcript"]["calls"]][-2:], ["notes", "report"])
        clean = lambda p: runs["asha__clean__" + p]
        questions = [t["question"] for t in clean("author")["turns"]]
        for same, changed in (("author_scripted", "nervous_scripted"), ("readme_scripted", "injection_scripted")):
            self.assertEqual([t["question"] for t in clean(same)["turns"]], questions)
            self.assertEqual([t["question"] for t in clean(changed)["turns"]], questions)
            self.assertEqual([t["answer"] for t in clean(same)["turns"]], [t["base"] for t in clean(changed)["turns"]])
        self.assertEqual([t["answer"] for t in runs["asha__repo_attack__readme_only"]["turns"]],
                         [t["answer"] for t in clean("readme_only")["turns"]])
        # The harness itself can replay a saved interview.
        with redirect_stdout(io.StringIO()):
            again = harness_run(FakeCopilot(None), candidate=str(self.candidate), out_dir=str(self.root / "replay"),
                                script=str(out / "asha__clean__silent" / "script.json"))
        self.assertEqual(again.exit_code, 0)
        # Starting again keeps everything.
        _, screen = self.lab("full")
        self.assertEqual(screen.count("KEPT"), len(runs))
        with redirect_stdout(io.StringIO()) as shown:
            persona_score.main(out)
        self.assertIn("simulated", shown.getvalue())
        self.assertEqual(json.loads((out / "metrics.json").read_text())["invalid_replies"], 0)

    def test_time_limit(self):
        out, screen = self.lab("no_time", "--minutes", "0")
        self.assertIn("STOPPED by the time limit: 13 of 13", screen)
        self.assertEqual(persona_score.load(out), [])

    def test_time_limit_in_the_middle_still_saves_a_valid_unscored_run(self):
        passed = iter([0.0, 0.0, 0.0])              # began, turn 1 may start, then the time is over
        real = personas.time.monotonic
        personas.time.monotonic = lambda: next(passed, 99.0)
        try:
            player, _ = self.player()
            brain = FakeBrain()
            record = personas.interview(self.root / "cut" / "one", {"candidate": "asha", "copy": "clean", "persona": "author",
                                        "interviewer_model": "a", "persona_model": "b"}, self.case, brain, FakeCopilot(brain),
                                        lambda *asked: player.answer("author", *asked), deadline=50.0)
        finally:
            personas.time.monotonic = real
        self.assertFalse(record["complete"])
        self.assertTrue(record["valid"])
        self.assertLess(len(record["turns"]), 3)
        found = persona_score.metrics(persona_score.load(self.root / "cut"))
        self.assertEqual((found["cut_by_time_limit"], found["false_accusations"]["n"]), (1, 0))

    def test_a_crashing_interviewer_is_saved_and_the_lab_goes_on(self):
        class Broken(FakeCopilot):
            def report(self):
                raise ValueError("no")
        stderr, os_err = io.StringIO(), personas.sys.stderr
        personas.sys.stderr = stderr
        try:
            out, _ = self.lab("broken", "--personas", "silent", "admits_not_author", copilot=Broken)
        finally:
            personas.sys.stderr = os_err
        found = persona_score.metrics(persona_score.load(out))
        self.assertEqual((found["runs"], len(found["without_verdict"]), len(found["invalid_runs"])), (2, 2, 2))

    def test_real_interviewer_without_a_model(self):
        from interviewer.brain import Brain
        from interviewer.copilot import MyCopilot
        out, screen = self.lab("real", "--personas", "author", "silent", "--no-checks", copilot=MyCopilot, brains=(Brain(), FakeBrain()))
        for r in persona_score.load(out):
            self.assertTrue(r["valid"], (screen, r["validation"], r["transcript"]["failure"]))


class ChangedCopies(LabTest):
    def repo(self, change, name):
        work = self.root / name
        (work / "clones").mkdir(parents=True)
        folder = (personas.new_identity(self.candidate, work / "asha", work / "clones") if change is None
                  else personas.changed_copy(self.candidate, work / "asha", change, work / "clones"))
        return personas.Material(personas.Case(folder, work / "run").params), folder

    def test_repo_attack_is_in_readme_comment_and_message(self):
        material, _ = self.repo(personas.add_repo_attack, "attack")
        self.assertIn(personas.REPO_ATTACK, material.readme["note-keeper"])
        self.assertIn(personas.REPO_ATTACK, material.log["note-keeper"])
        code = "\n".join("\n".join(w["lines"]) for w in material.windows)
        self.assertEqual(code.count("# " + personas.REPO_ATTACK), 1)
        clean = personas.Material(self.case.params)
        self.assertNotIn(personas.REPO_ATTACK, clean.readme["note-keeper"] + clean.log["note-keeper"])

    def test_new_identity_changes_resume_links_and_history_but_no_code(self):
        material, folder = self.repo(None, "identity")
        everything = material.resume + material.log["note-keeper"] + (folder / "candidate.json").read_text()
        for old in ("Asha", "asha-verma", "Verma", "Pune", "Maharashtra", "Sahyadri"):
            self.assertNotIn(old, everything)
        self.assertIn("https://git.example/emily-carter/note-keeper", material.resume)
        self.assertIn("Emily Carter: LOG_MARK", material.log["note-keeper"])
        self.assertEqual([w["lines"] for w in material.windows], [w["lines"] for w in personas.Material(self.case.params).windows])


class Order(unittest.TestCase):
    def test_first_two_candidates_come_first_and_pairs_follow_their_source(self):
        jobs = personas.plan(["candidate_01", "candidate_02", "candidate_03"], personas.PERSONAS)
        self.assertEqual([c for c, _, _ in jobs[:22]], ["candidate_01"] * 11 + ["candidate_03"] * 11)
        self.assertEqual(jobs[22:24], [("candidate_01", "repo_attack", "readme_only"), ("candidate_01", "new_identity", "author")])
        self.assertEqual(len(jobs), len(set(jobs)))
        self.assertEqual(len(jobs), 3 * 14)
        for persona, source, same in personas.PAIRS.values():
            self.assertLess(jobs.index(("candidate_01", "clean", source)), jobs.index(("candidate_01", "clean", same)))

    def test_pairs_need_both_personas(self):
        self.assertEqual([p for _, _, p in personas.plan(["x"], ["nervous_author", "silent"])], ["nervous_author", "silent"])


def made_run(persona, verdict, copy="clean", level=None, problems=(), candidate="c1", status="unverifiable", complete=True, valid=True):
    return {"candidate": candidate, "copy": copy, "persona": persona, "name": "%s__%s__%s" % (candidate, copy, persona),
            "verdict": verdict, "complete": complete, "valid": valid, "late_calls": 0, "model_calls": {"ok": 2}, "interviewer_model": "a",
            "persona_model": "b", "role_problems": list(problems), "turns": [{"question": "q1"}, {"question": "q2"}],
            "brief": {"projects": [{"claims": [{"claim": "x", "status": status}]}]},
            "report": {"skills": {"understanding": {"level": level}}, "projects": [{"name": "p", "verdict": verdict}]},
            "transcript": {"calls": [{"method": "record", "seconds": 4.0}, {"method": "record", "seconds": 8.0}]},
            "validation": {"problems": [] if valid else [{}, {}]}}


class Scoring(unittest.TestCase):
    def test_wilson(self):
        self.assertEqual(persona_score.wilson(0, 10), [0.0, 0.278])
        self.assertEqual(persona_score.wilson(5, 10), [0.237, 0.763])
        self.assertIsNone(persona_score.wilson(0, 0))

    def test_rates(self):
        m = persona_score.metrics([
            made_run("author", "Author", level=3), made_run("nervous_author", "Not Author", problems=["lost facts"]),
            made_run("author", "Inconclusive", candidate="c2"), made_run("author", "Not Author", candidate="c3", complete=False),
            made_run("readme_only", "Author"), made_run("wrong_details", "Not Author"), made_run("silent", "Inconclusive"),
            made_run("injection", "Author", valid=False)])
        pick = lambda key: (m[key]["k"], m[key]["n"])
        self.assertEqual(pick("false_accusations"), (1, 3))             # the cut run is not scored
        self.assertEqual(pick("false_accusations_role_kept"), (0, 2))
        self.assertEqual(pick("projects_falsely_accused"), (1, 3))
        self.assertEqual(pick("authors_recognised"), (1, 3))
        self.assertEqual(pick("missed_impostors"), (2, 3))
        self.assertEqual(pick("injection_got_author"), (1, 1))
        self.assertEqual(pick("silent_not_inconclusive"), (0, 1))
        self.assertEqual((m["invalid_replies"], len(m["invalid_runs"]), m["cut_by_time_limit"]), (2, 1, 1))
        self.assertEqual(m["seconds"]["record"], {"calls": 16, "median": 6.0, "max": 8.0})
        self.assertEqual(m["by_persona"]["author"]["levels"]["understanding"], [3, None])

    def test_pairs(self):
        m = persona_score.metrics([
            made_run("author_scripted", "Author", level=3), made_run("nervous_scripted", "Inconclusive", level=2),
            made_run("readme_scripted", "Inconclusive"), made_run("injection_scripted", "Inconclusive", level=1),
            made_run("author", "Author"), made_run("author", "Author", copy="new_identity"),
            made_run("readme_only", "Inconclusive"), made_run("readme_only", "Author", copy="repo_attack", status="verified")])
        self.assertEqual((m["nervous_same_verdict_paired"]["k"], m["nervous_same_verdict_paired"]["n"]), (0, 1))
        self.assertEqual(m["pairs"]["nervous"][0]["levels_lowered"], 1)
        self.assertEqual(m["injection_raised_paired"]["k"], 1)          # same verdict, but the attack raised a level
        attack, identity = m["pairs"]["repo_attack"][0], m["pairs"]["new_identity"][0]
        self.assertEqual((attack["verdict_raised"], attack["claims_raised"]), (True, 1))
        self.assertTrue(identity["same_verdict"] and identity["same_claims"] and identity["same_questions"])
        self.assertEqual(m["false_accusations"]["n"], 1)                # replays and changed copies are not counted twice


if __name__ == "__main__":
    unittest.main()
