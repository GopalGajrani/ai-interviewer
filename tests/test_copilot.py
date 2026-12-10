"""Tests for interviewer/copilot.py.

Run from the repo root:  python3 -m unittest tests.test_copilot -v

The tests use a small made-up resume (no repos), never the sample candidates.
"""

import os
import tempfile
import unittest

from interviewer.copilot import MyCopilot

# A made-up resume with 2 projects and no links, so no project can be matched to a repo.
FAKE_RESUME = (
    "Projects\n"
    "Note Keeper - a command-line notes app\n"
    "- Wrote a search feature for notes.\n"
    "\n"
    "Task Board - a to-do web app\n"
    "- Added drag and drop for tasks.\n"
)


def start_fake(copilot, mode="copilot"):
    """Run start() on FAKE_RESUME with no repos; return the brief.

    The resume is written to a temporary folder that is deleted afterwards, so the
    test never touches the sample candidates. start() reads the resume inside the
    `with` block, so the file only needs to exist while start() runs.
    """
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "resume.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(FAKE_RESUME)
        return copilot.start(
            resume={"text_path": path},
            repos=[],                          # no repositories at all
            job_description={"path": path},    # not read by start yet; any path works
            build_results=[],                  # no repos, so nothing was built
            mode=mode,
        )


class NotesTest(unittest.TestCase):

    def test_notes_has_three_keys_before_first_turn(self):
        # PS rule: notes() may be called at any time, even before the first question,
        # and must always return these 3 keys.
        copilot = MyCopilot()
        result = copilot.notes()
        self.assertEqual(set(result), {"verified", "contradicted", "unclear"})


class StartTest(unittest.TestCase):

    def test_projects_without_repo_are_kept_with_null_repo(self):
        # PS rule: every resume project appears once; repo is null when it has no repository,
        # and build_status is then "unknown". Regression guard: looping over repos instead of
        # resume projects (as the organizers' example does) would silently drop these projects.
        brief = start_fake(MyCopilot())

        self.assertEqual(len(brief["projects"]), 2)              # no project was dropped
        for project in brief["projects"]:
            self.assertIsNone(project["repo"])                    # null in JSON
            self.assertEqual(project["build_status"], "unknown")
            self.assertEqual(project["statements"], [])           # no repo, so nothing proven
            self.assertEqual(project["claims"][0]["status"], "unverifiable")


class InterviewTest(unittest.TestCase):

    def test_answer_is_stored_with_the_question_actually_asked(self):
        # PS rule: the interviewer may ask their own question; the answer must be judged
        # against THAT question, not our suggestion. The harness cannot see this (no reply
        # shows the stored question yet), so only a test can catch a mix-up.
        copilot = MyCopilot()
        start_fake(copilot)
        suggested = copilot.suggest()["question"]
        own = "How does the search feature in Note Keeper work?"
        self.assertNotEqual(own, suggested)            # make sure the test really differs

        copilot.asked(own)
        copilot.record("It uses a simple word match over the note text.")

        self.assertEqual(copilot.turns[0]["question"], own)

    def test_no_suggestion_after_ten_questions(self):
        # PS rule: at most 10 questions per interview; no suggestion after turn 10.
        # Copilot mode is the one that can reach 10 (AI-only stops earlier by itself).
        copilot = MyCopilot()
        start_fake(copilot, mode="copilot")
        for turn in range(1, 11):
            suggestion = copilot.suggest()
            self.assertIsNotNone(suggestion["question"], "turn %d should still get a question" % turn)
            copilot.asked(suggestion["question"])
            copilot.record("Answer %d." % turn)

        self.assertIsNone(copilot.suggest()["question"])   # turn 11: nothing more to suggest


class RankTest(unittest.TestCase):

    def test_same_reports_in_any_order_give_same_ranking(self):
        # PS rule: the same reports give the same ranking every time. rank() runs on a NEW
        # object without start(), and must not depend on the order the reports arrive in.
        report = {"verdict": "Inconclusive"}            # rank only needs the reports it is given
        reports = [{"candidate": "cand_b", "report": report},
                   {"candidate": "cand_a", "report": report},
                   {"candidate": "cand_c", "report": report}]

        first = MyCopilot().rank({"path": "unused"}, reports)
        second = MyCopilot().rank({"path": "unused"}, list(reversed(reports)))

        self.assertEqual(first, second)
        ids = [entry["candidate"] for entry in first["ranking"]]
        self.assertEqual(sorted(ids), ["cand_a", "cand_b", "cand_c"])   # each candidate exactly once


if __name__ == "__main__":
    unittest.main()
