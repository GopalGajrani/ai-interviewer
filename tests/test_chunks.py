"""Tests for interviewer/chunks.py.

Run from the repo root:  python3 -m unittest discover -s tests -v

All tests use small made-up repos, so they do not depend on the sample candidates.
"""

import unittest

from interviewer.chunks import (OVERLAP_LINES, WINDOW_LINES, Chunk, evidence_ref,
                                make_chunks, numbered)
from interviewer.facts import RepoFacts


def lines(n, prefix="line"):
    """n made-up lines: "line 1", "line 2", ... so each line shows its own number."""
    return [f"{prefix} {i}" for i in range(1, n + 1)]


def spans(chunks):
    return [(c.path, c.start_line, c.end_line) for c in chunks]


class MakeChunks(unittest.TestCase):

    def test_short_file_is_one_chunk(self):
        repo = RepoFacts(name="demo", files={"app.py": lines(5)})
        [c] = make_chunks(repo)
        self.assertEqual((c.repo, c.path, c.start_line, c.end_line), ("demo", "app.py", 1, 5))
        self.assertEqual(c.text, "line 1\nline 2\nline 3\nline 4\nline 5")

    def test_file_exactly_one_window_is_one_chunk(self):
        repo = RepoFacts(name="demo", files={"app.py": lines(10)})
        self.assertEqual(spans(make_chunks(repo, window=10, overlap=3)), [("app.py", 1, 10)])

    def test_long_file_windows_overlap_and_end_at_last_line(self):
        # window 10, overlap 3 -> step 7: 1-10, 8-17, 15-24, 22-25
        repo = RepoFacts(name="demo", files={"app.py": lines(25)})
        chunks = make_chunks(repo, window=10, overlap=3)
        self.assertEqual(spans(chunks), [("app.py", 1, 10), ("app.py", 8, 17),
                                         ("app.py", 15, 24), ("app.py", 22, 25)])
        for before, after in zip(chunks, chunks[1:]):
            self.assertEqual(before.end_line - after.start_line + 1, 3)
        # Every chunk's text is exactly its own lines.
        for c in chunks:
            self.assertEqual(c.text.split("\n"), lines(25)[c.start_line - 1:c.end_line])

    def test_default_window_and_overlap(self):
        repo = RepoFacts(name="demo", files={"app.py": lines(100)})
        chunks = make_chunks(repo)
        self.assertEqual(chunks[0].end_line, WINDOW_LINES)
        self.assertEqual(chunks[1].start_line, WINDOW_LINES - OVERLAP_LINES + 1)
        self.assertEqual(chunks[-1].end_line, 100)
        self.assertTrue(all(c.end_line <= 100 for c in chunks))

    def test_one_line_past_the_window_gives_a_last_chunk_ending_at_the_end(self):
        repo = RepoFacts(name="demo", files={"app.py": lines(11)})
        self.assertEqual(spans(make_chunks(repo, window=10, overlap=3)),
                         [("app.py", 1, 10), ("app.py", 8, 11)])

    def test_vendored_and_generated_files_are_skipped(self):
        repo = RepoFacts(name="demo", files={
            "src/app.py": lines(3),
            "node_modules/lib/index.js": lines(3),
            "static/app.min.js": lines(3),
            "package-lock.json": lines(3),
        })
        self.assertEqual([c.path for c in make_chunks(repo)], ["src/app.py"])

    def test_empty_file_is_skipped(self):
        repo = RepoFacts(name="demo", files={"empty.py": [], "app.py": lines(2)})
        self.assertEqual([c.path for c in make_chunks(repo)], ["app.py"])

    def test_blank_lines_keep_their_line_numbers(self):
        repo = RepoFacts(name="demo", files={"app.py": ["a", "", "c"]})
        [c] = make_chunks(repo)
        self.assertEqual(numbered(c), "1| a\n2| \n3| c")

    def test_order_is_deterministic(self):
        files = {"b.py": lines(15), "a/z.py": lines(3), "a.py": lines(15)}
        first = make_chunks(RepoFacts(name="demo", files=files), window=10, overlap=2)
        reversed_files = dict(reversed(list(files.items())))
        second = make_chunks(RepoFacts(name="demo", files=reversed_files), window=10, overlap=2)
        self.assertEqual(first, second)
        self.assertEqual(spans(first), [("a.py", 1, 10), ("a.py", 9, 15),
                                        ("a/z.py", 1, 3),
                                        ("b.py", 1, 10), ("b.py", 9, 15)])

    def test_bad_window_settings_are_refused(self):
        repo = RepoFacts(name="demo", files={"app.py": lines(5)})
        for window, overlap in [(0, 0), (10, 10), (10, -1)]:
            with self.assertRaises(ValueError):
                make_chunks(repo, window=window, overlap=overlap)

    def test_absolute_paths_never_appear(self):
        repo = RepoFacts(name="demo", files={"/home/x/app.py": lines(2),
                                             "C:/x/app.py": lines(2), "ok.py": lines(2)})
        self.assertEqual([c.path for c in make_chunks(repo)], ["ok.py"])


class Numbered(unittest.TestCase):

    def test_line_numbers_match_the_real_lines(self):
        repo = RepoFacts(name="demo", files={"app.py": lines(25)})
        for c in make_chunks(repo, window=10, overlap=3):
            for row in numbered(c).split("\n"):
                number, _bar, code = row.partition("| ")
                # "line N" must sit next to the number N.
                self.assertEqual(code, f"line {int(number)}")

    def test_format_example(self):
        c = Chunk("demo", "app.py", 9, 10, "x = 1\ny = 2")
        self.assertEqual(numbered(c), " 9| x = 1\n10| y = 2")


class EvidenceRef(unittest.TestCase):

    def test_shape_matches_report_format(self):
        repo = RepoFacts(name="demo", files={"src/app.py": lines(25)})
        last = make_chunks(repo, window=10, overlap=3)[-1]
        self.assertEqual(evidence_ref(last), {"type": "code", "repo": "demo",
                                              "path": "src/app.py",
                                              "start_line": 22, "end_line": 25})


if __name__ == "__main__":
    unittest.main()
