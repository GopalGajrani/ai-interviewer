"""Tests for interviewer/state.py.

Run from the repo root:  python3 -m unittest tests.test_state -v

All refs are made up; nothing depends on the sample candidates.
"""

import unittest

from interviewer.state import evidence_id


class EvidenceIdTest(unittest.TestCase):

    def test_key_order_does_not_matter(self):
        a = {"type": "code", "repo": "notes-app", "path": "src/store.py", "start_line": 40, "end_line": 52}
        b = {"end_line": 52, "start_line": 40, "path": "src/store.py", "repo": "notes-app", "type": "code"}
        self.assertEqual(evidence_id(a), evidence_id(b))

    def test_extra_spaces_in_quote_do_not_matter(self):
        # The harness ignores differences in spaces and line breaks in quotes, so we must too.
        a = {"type": "answer", "turn": 3, "quote": "update() moves the raft by speed"}
        b = {"type": "answer", "turn": 3, "quote": "  update()  moves the\nraft by   speed "}
        self.assertEqual(evidence_id(a), evidence_id(b))

    def test_same_quote_in_another_turn_is_a_different_fact(self):
        # The same words said in two turns are two separate answers: two pieces of evidence.
        a = {"type": "answer", "turn": 3, "quote": "I used a fixed timestep"}
        b = {"type": "answer", "turn": 5, "quote": "I used a fixed timestep"}
        self.assertNotEqual(evidence_id(a), evidence_id(b))

    def test_different_lines_are_different_facts(self):
        a = {"type": "code", "repo": "notes-app", "path": "src/store.py", "start_line": 40, "end_line": 52}
        b = {"type": "code", "repo": "notes-app", "path": "src/store.py", "start_line": 41, "end_line": 52}
        self.assertNotEqual(evidence_id(a), evidence_id(b))

    def test_same_quote_from_different_sources_is_different(self):
        # The same sentence in the resume and in an answer are different facts.
        a = {"type": "resume", "quote": "Built a REST API"}
        b = {"type": "job_description", "quote": "Built a REST API"}
        self.assertNotEqual(evidence_id(a), evidence_id(b))

    def test_id_is_readable_short_and_stable(self):
        ref = {"type": "commit", "repo": "notes-app", "commit": "a" * 40}
        first = evidence_id(ref)
        self.assertTrue(first.startswith("commit:"))      # the kind stays readable
        self.assertLessEqual(len(first), 30)              # short enough to log and compare
        self.assertEqual(first, evidence_id(dict(ref)))   # same input, same output


if __name__ == "__main__":
    unittest.main()
