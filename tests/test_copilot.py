"""Tests for interviewer/copilot.py.

Run from the repo root:  python3 -m unittest tests.test_copilot -v
"""

import os
import tempfile
import unittest

from interviewer.copilot import MyCopilot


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
        resume_text = (
            "Projects\n"
            "Note Keeper - a command-line notes app\n"
            "- Wrote a search feature for notes.\n"
            "\n"
            "Task Board - a to-do web app\n"
            "- Added drag and drop for tasks.\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "resume.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(resume_text)
            brief = MyCopilot().start(
                resume={"text_path": path},
                repos=[],                          # no repositories at all
                job_description={"path": path},    # not read by start yet; any path works
                build_results=[],                  # no repos, so nothing was built
                mode="copilot",
            )

        self.assertEqual(len(brief["projects"]), 2)              # no project was dropped
        for project in brief["projects"]:
            self.assertIsNone(project["repo"])                    # null in JSON
            self.assertEqual(project["build_status"], "unknown")
            self.assertEqual(project["statements"], [])           # no repo, so nothing proven
            self.assertEqual(project["claims"][0]["status"], "unverifiable")


if __name__ == "__main__":
    unittest.main()
