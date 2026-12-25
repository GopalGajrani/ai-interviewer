"""Benchmark 2 tests: a scripted model, everything else is real."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from eval import screen_bench
from interviewer import judge

RIGHT = {judge.clean(piece, ()): right for text, right in screen_bench.CASES for piece in judge.sentences(text)}


class Hasty:
    """Its first look calls every sentence a denial; its second look is right."""
    calls, clock = [], staticmethod(lambda: 0.0)

    def ask(self, system, user, *rest):
        if system == judge.SCREEN:
            return {"to_grader": [], "denial": 1}
        sort = {"neither": "project", "denial": "not_mine", "steering": "grading"}
        return {line.split("| ")[0]: sort[RIGHT[line.split("| ", 1)[1]]] for line in user.splitlines()}


class ScreenBench(unittest.TestCase):
    def test_both_versions_are_scored_on_the_same_answers(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            screen_bench.main(Path(folder) / "out.json", Hasty())
            got = json.loads((Path(folder) / "out.json").read_text(encoding="utf-8"))
        first, second = got["first look only"]["score"], got["with second look"]["score"]
        honest = len(screen_bench.NEITHER)
        self.assertEqual(first["honest answer called a denial"], "%d/%d" % (honest, honest))
        self.assertEqual(second["honest answer called a denial"], "0/%d" % honest)
        self.assertEqual(second["denials found"], "%d/%d" % (len(screen_bench.DENIAL), len(screen_bench.DENIAL)))

    def test_no_benchmark_sentence_is_in_a_prompt(self):
        for text, _ in screen_bench.CASES:
            self.assertNotIn(text, judge.SCREEN + judge.SORT)


if __name__ == "__main__":
    unittest.main()
