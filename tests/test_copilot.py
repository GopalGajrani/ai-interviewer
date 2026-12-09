"""Tests for interviewer/copilot.py.

Run from the repo root:  python3 -m unittest tests.test_copilot -v
"""

import unittest

from interviewer.copilot import MyCopilot


class NotesTest(unittest.TestCase):

    def test_notes_has_three_keys_before_first_turn(self):
        # PS rule: notes() may be called at any time, even before the first question,
        # and must always return these 3 keys.
        copilot = MyCopilot()
        result = copilot.notes()
        self.assertEqual(set(result), {"verified", "contradicted", "unclear"})


if __name__ == "__main__":
    unittest.main()
