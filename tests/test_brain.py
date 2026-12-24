"""Tests for interviewer/brain.py. A fake model writes one character per token, and a fake clock
moves only when the model works, so time limits are tested without waiting."""
import io
import os
import unittest
from contextlib import redirect_stderr
from unittest import mock

try:
    import numpy as np
except ImportError:                 # numpy comes with the model runtime; everything else needs only Python
    np = None

from interviewer import brain
from interviewer.brain import Brain

SCHEMA = {"type": "object"}


class FakeModel:
    name = "fake"

    def __init__(self, reply='{"a": 1}', read_s=0.0, write_s=0.0, fail=None):
        self.reply, self.read_s, self.write_s, self.fail = reply, read_s, write_s, fail
        self.time, self.begun, self.open = 0.0, 0, False

    def prompt(self, system, user):
        return list(system + user)

    def begin(self, schema, order):
        self.begun, self.open, self.position = self.begun + 1, True, 0

    def read(self, tokens):
        if self.fail:
            raise self.fail
        self.time += self.write_s if len(tokens) == 1 else self.read_s

    def next(self):
        if self.position == len(self.reply):
            return None
        self.position += 1
        return self.reply[self.position - 1]

    def text(self, tokens):
        return "".join(tokens)

    def end(self):
        self.open = False


def ask(model, user="question", max_tokens=100, seconds=10, b=None):
    b = b or Brain(model, clock=lambda: model.time)
    return b.ask("rules ", user, SCHEMA, ["a"], max_tokens, seconds), b


class Asking(unittest.TestCase):
    def outcome(self, model, **options):
        reply, b = ask(model, **options)
        self.assertFalse(model.open, "the format rules were not released")
        return reply, b.calls[-1]["outcome"]

    def test_a_good_reply_is_a_dict(self):
        self.assertEqual(self.outcome(FakeModel()), ({"a": 1}, "ok"))

    def test_no_model_gives_none(self):
        b = Brain()
        self.assertIsNone(b.ask("s", "u", SCHEMA, [], 10, 10))
        self.assertEqual(b.calls[0]["outcome"], "no model")

    def test_every_failure_gives_none_and_a_reason(self):
        self.assertEqual(self.outcome(FakeModel('{"a": ')), (None, "unreadable"))
        self.assertEqual(self.outcome(FakeModel(), max_tokens=7), (None, "cut off"))
        self.assertEqual(self.outcome(FakeModel(), max_tokens=8), ({"a": 1}, "ok"))
        self.assertEqual(self.outcome(FakeModel(fail=RuntimeError("gpu"))), (None, "error: RuntimeError"))
        self.assertEqual(self.outcome(FakeModel(), user="x" * brain.CONTEXT_TOKENS), (None, "too long"))

    def test_time_limit_while_reading_and_while_writing(self):
        model = FakeModel(read_s=1.0)
        self.assertEqual(self.outcome(model, user="x" * brain.READ_CHUNK * 9, seconds=3), (None, "out of time"))
        self.assertLessEqual(model.time, 4)                     # at most one chunk late
        model = FakeModel(write_s=1.0)
        self.assertEqual(self.outcome(model, seconds=3), (None, "out of time"))
        self.assertLessEqual(model.time, 4)

    def test_same_question_is_answered_once_and_the_copy_is_safe(self):
        model = FakeModel()
        first, b = ask(model)
        first["a"] = "changed by the caller"
        self.assertEqual(ask(model, b=b)[0], {"a": 1})
        self.assertEqual((model.begun, b.calls[-1]["outcome"]), (1, "saved"))
        ask(model, user="another", b=b)
        self.assertEqual(model.begun, 2)

    def test_a_failure_is_not_saved(self):
        model = FakeModel(write_s=1.0)
        _, b = ask(model, seconds=3)
        self.assertEqual(ask(model, seconds=60, b=b)[0], {"a": 1})


class Loading(unittest.TestCase):
    def test_without_a_model_file_the_system_still_works(self):
        with mock.patch.dict(os.environ):
            os.environ.pop(brain.MODEL_VARIABLE, None)
            self.assertIsNone(Brain.from_env().model)

    def test_a_loading_error_is_reported_but_does_not_crash(self):
        shown = io.StringIO()
        with mock.patch.dict(os.environ, {brain.MODEL_VARIABLE: "/secret/path.gguf"}), \
                mock.patch.object(brain, "LocalModel", side_effect=OSError("/secret/path.gguf")), redirect_stderr(shown):
            self.assertIsNone(Brain.from_env().model)
        self.assertIn("could not be loaded", shown.getvalue())
        self.assertNotIn("secret", shown.getvalue())


@unittest.skipIf(np is None, "numpy is not installed")
class ChoosingATokenTest(unittest.TestCase):
    def test_same_choice_as_checking_every_token(self):
        rng = np.random.default_rng(0)
        for size in (5, 1000):
            for share in (0.9, 0.05, 0.002, 0.0):
                scores = rng.integers(0, 50, size).astype(np.float32)       # many equal scores
                ok = rng.random(size) < share
                expected = int(np.argmax(np.where(ok, scores, -np.inf))) if ok.any() else None
                self.assertEqual(brain.best_allowed(scores, lambda ids: [bool(ok[i]) for i in ids]), expected)

    def test_one_check_is_enough_when_the_favourite_is_allowed(self):
        asked = []

        def allowed(ids):
            asked.append(len(ids))
            return [True] * len(ids)
        self.assertEqual(brain.best_allowed(np.array([1.0, 3.0, 2.0]), allowed), 1)
        self.assertEqual(asked, [1])


if __name__ == "__main__":
    unittest.main()
