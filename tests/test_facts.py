"""Tests for interviewer/facts.py.

Run from the repo root:  python3 -m unittest discover -s tests -v

Most tests use small made-up resumes, so they do not depend on the 6 sample
candidates. The last test runs over whatever samples exist and only checks
general rules (exact quotes, every repo matched), never their names or content.
"""

import json
import os
import re
import subprocess
import tempfile
import unittest

from interviewer.facts import (MAX_FILE_BYTES, Commit, RepoFacts, code_evidence, find_term,
                               history_signals, is_vendored, match_repos,
                               parse_resume_projects, read_build, read_repo, read_text,
                               split_lines)


def names(projects):
    return [p.name for p in projects]


class FindProjects(unittest.TestCase):

    def test_basic_layout(self):
        resume = (
            "SKILLS\nPython\n\n"
            "PROJECTS\n"
            "Jotter API - REST API for notes | Jun 2026\n"
            "https://forge.example/u/jotter-api\n"
            "- Built a REST API.\n"
            "- Added a cache.\n\n"
            "EDUCATION\nB.Tech\n"
        )
        [p] = parse_resume_projects(resume)
        self.assertEqual(p.name, "Jotter API")
        self.assertEqual(p.url, "https://forge.example/u/jotter-api")
        self.assertEqual(p.bullets, ["Built a REST API.", "Added a cache."])

    # Fix 1: claims written as plain lines (no bullet sign) must not be dropped.
    def test_plain_line_claims_are_kept(self):
        resume = (
            "PROJECTS\n"
            "Jotter API - REST API\n"
            "Built a REST API with Redis caching.\n"
            "Deployed on Kubernetes.\n"
        )
        [p] = parse_resume_projects(resume)
        self.assertEqual(p.bullets, ["Built a REST API with Redis caching.",
                                     "Deployed on Kubernetes."])

    def test_wrapped_bullet_is_joined(self):
        resume = (
            "PROJECTS\n"
            "Weather Bot - bot\n"
            "- Answers weather questions and caches\n"
            "  replies for ten minutes.\n"
            "- Second claim.\n"
        )
        [p] = parse_resume_projects(resume)
        self.assertEqual(p.bullets, [
            "Answers weather questions and caches replies for ten minutes.",
            "Second claim.",
        ])

    # Fix 2: a project title in capitals is not a section heading.
    def test_capital_project_name_is_not_a_heading(self):
        resume = (
            "PROJECTS\n"
            "EMBERKV\n"
            "https://forge.example/u/emberkv\n"
            "- Key-value store.\n\n"
            "CHESS AI\n"
            "- Alpha-beta search.\n\n"
            "ACHIEVEMENTS\n"
            "- Hackathon winner.\n"
        )
        self.assertEqual(names(parse_resume_projects(resume)), ["EMBERKV", "CHESS AI"])

    # Fix 4: headings in normal case ("Projects", "Academic Projects:") are found.
    def test_normal_case_heading(self):
        resume = (
            "Skills\nPython\n\n"
            "Academic Projects:\n"
            "Chess Engine | C++\n"
            "- Alpha-beta search.\n\n"
            "Education\nB.Tech\n"
        )
        self.assertEqual(names(parse_resume_projects(resume)), ["Chess Engine"])

    # A project whose name contains a section word is still a project.
    def test_project_named_like_a_section(self):
        resume = (
            "PROJECTS\n"
            "Skills Tracker - web app\n"
            "- Tracks skills.\n\n"
            "Education Portal\n"
            "- Course pages.\n"
        )
        self.assertEqual(names(parse_resume_projects(resume)),
                         ["Skills Tracker", "Education Portal"])

    # Fix 5: a link on the same line as the title.
    def test_link_on_title_line(self):
        resume = (
            "PROJECTS\n"
            "Jotter API https://forge.example/u/jotter-api\n"
            "- Built a REST API.\n"
        )
        [p] = parse_resume_projects(resume)
        self.assertEqual(p.name, "Jotter API")
        self.assertEqual(p.url, "https://forge.example/u/jotter-api")

    # Fix 6: numbered claims.
    def test_numbered_claims(self):
        resume = "PROJECTS\nChess Engine\n1. Alpha-beta search.\n2) Move ordering.\n"
        [p] = parse_resume_projects(resume)
        self.assertEqual(p.bullets, ["Alpha-beta search.", "Move ordering."])

    # Fix 8: a repeated name uses the full title, so no information is lost.
    def test_duplicate_names_use_full_title(self):
        resume = (
            "PROJECTS\n"
            "Weather Bot - Telegram bot\n- One.\n\n"
            "Weather Bot (rewrite)\n- Two.\n"
        )
        self.assertEqual(names(parse_resume_projects(resume)),
                         ["Weather Bot", "Weather Bot (rewrite)"])

    def test_identical_titles_still_unique(self):
        resume = "PROJECTS\nChess\n- One.\n\nChess\n- Two.\n"
        self.assertEqual(names(parse_resume_projects(resume)), ["Chess", "Chess (2)"])

    def test_no_projects_heading_falls_back_to_links(self):
        resume = (
            "A Person\n\n"
            "Jotter API - notes\nhttps://forge.example/u/jotter-api\n- Built it.\n\n"
            "EDUCATION\nB.Tech\n"
        )
        self.assertEqual(names(parse_resume_projects(resume)), ["Jotter API"])


class MatchRepos(unittest.TestCase):

    def test_link_match_ignores_spelling(self):
        resume = ("PROJECTS\nWeather Bot - bot\n"
                  "https://Forge.example/u/weather-bot.git/\n- Claim.\n")
        repos = [{"name": "weather-bot", "url": "https://forge.example/u/weather-bot"}]
        [p] = match_repos(parse_resume_projects(resume), repos)
        self.assertEqual((p.repo, p.match), ("weather-bot", "link"))

    # Fix 3: a name-only match is recorded as weaker.
    def test_name_match_is_marked(self):
        resume = "PROJECTS\nChess Engine | C++\n- Search.\n"
        repos = [{"name": "chess-engine", "url": "https://forge.example/u/chess"}]
        [p] = match_repos(parse_resume_projects(resume), repos)
        self.assertEqual((p.repo, p.match), ("chess-engine", "name"))

    def test_each_repo_used_once(self):
        resume = ("PROJECTS\nWeather Bot\n- One.\n\n"
                  "Weather Bot (rewrite)\n- Two.\n")
        repos = [{"name": "weather-bot", "url": "https://forge.example/u/weather-bot"}]
        projects = match_repos(parse_resume_projects(resume), repos)
        self.assertEqual([p.repo for p in projects], ["weather-bot", None])
        self.assertEqual(projects[1].match, None)


# ---------------------------------------------------------------------------
# Slice 2: reading repositories.
# ---------------------------------------------------------------------------

def git(repo, *args, date="2026-01-01T10:00:00+00:00"):
    """Run git in a test repo, with a fixed author and date so tests are repeatable."""
    env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    subprocess.run(["git", "-c", "safe.directory=*", "-c", "user.name=Test Author",
                    "-c", "user.email=test@example.com", "-C", repo, *args],
                   check=True, capture_output=True, env=env)


def write(repo, path, data):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)


def harness_line_count(repo, path):
    """Count lines the way harness/reference.py does: the file on main, split at b"\\n"."""
    blob = subprocess.run(["git", "-c", "safe.directory=*", "-C", repo,
                           "cat-file", "blob", "main:" + path],
                          check=True, capture_output=True).stdout
    lines = blob.split(b"\n")
    if lines[-1] == b"":
        lines.pop()
    return len(lines)


class SplitLines(unittest.TestCase):

    def test_counts_like_the_harness(self):
        self.assertEqual(split_lines("a\nb\n"), ["a", "b"])        # final newline: not a line
        self.assertEqual(split_lines("a\nb"), ["a", "b"])          # no final newline
        self.assertEqual(split_lines("a\n\n"), ["a", ""])          # an empty last line counts
        self.assertEqual(split_lines("a\r\nb\r\n"), ["a", "b"])    # Windows line endings
        self.assertEqual(split_lines(""), [])


class ReadRepo(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "demo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        write(self.repo, "src/app.py", b"import os\nprint(1)\n")
        write(self.repo, "notes.txt", b"no final newline")
        write(self.repo, "win.txt", b"one\r\ntwo\r\n")
        write(self.repo, "logo.png", b"\x89PNG\0\0binary")
        write(self.repo, "big.txt", b"a" * (MAX_FILE_BYTES + 1))
        try:
            os.symlink("notes.txt", os.path.join(self.repo, "link.txt"))
        except OSError:
            pass                                    # no symlinks on this system
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first version", date="2026-01-01T10:00:00+00:00")
        write(self.repo, "src/app.py", b"import os\nprint(2)\nprint(3)\n")
        git(self.repo, "commit", "-q", "-am", "second", date="2026-01-05T10:00:00+00:00")
        self.facts = read_repo({"name": "demo", "url": "x", "path": self.repo}, [])

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_text_files_with_harness_line_numbers(self):
        f = self.facts.files
        self.assertEqual(sorted(f), ["notes.txt", "src/app.py", "win.txt"])
        self.assertEqual(f["src/app.py"], ["import os", "print(2)", "print(3)"])
        self.assertEqual(f["notes.txt"], ["no final newline"])
        for path, lines in f.items():
            self.assertEqual(len(lines), harness_line_count(self.repo, path), path)

    def test_skipped_files_are_listed_not_dropped(self):
        skipped = " ".join(self.facts.skipped)
        self.assertIn("logo.png: binary", skipped)
        self.assertIn("big.txt: larger than", skipped)
        if os.path.islink(os.path.join(self.repo, "link.txt")):
            self.assertIn("link.txt: not a regular file", skipped)

    def test_commits_oldest_first_with_sizes(self):
        c = self.facts.commits
        self.assertEqual([x.message for x in c], ["first version", "second"])
        self.assertEqual(c[0].author, "Test Author")
        self.assertTrue(c[0].date.startswith("2026-01-01"))
        self.assertEqual((c[1].files, c[1].added, c[1].removed), (1, 2, 1))
        self.assertEqual(len(c[0].id), 40)          # full commit id
        self.assertEqual(self.facts.problems, [])

    def test_broken_repo_reports_problem_instead_of_crashing(self):
        facts = read_repo({"name": "gone", "url": "x",
                           "path": os.path.join(self.tmp.name, "missing")}, [])
        self.assertEqual((facts.files, facts.commits), ({}, []))
        self.assertTrue(facts.problems)


class ReadBuild(unittest.TestCase):

    def test_failed_build_has_no_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "build.log")
            write(tmp, "build.log", b"error: missing header\n")
            build = read_build({"repo": "r", "status": "failure", "build_log_path": log,
                                "run_exit_code": None, "run_output_path": None})
        self.assertEqual(build.status, "failure")
        self.assertIsNone(build.run_ok)
        self.assertIsNone(build.run_output)
        self.assertIn("missing header", build.build_log)

    def test_build_ok_but_run_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "b.log", b"ok\n")
            write(tmp, "r.txt", b"Traceback\n")
            build = read_build({"repo": "r", "status": "success",
                                "build_log_path": os.path.join(tmp, "b.log"),
                                "run_exit_code": 1,
                                "run_output_path": os.path.join(tmp, "r.txt")})
        self.assertEqual(build.status, "success")
        self.assertFalse(build.run_ok)

    def test_repo_without_build_entry(self):
        self.assertIsNone(read_build(None))


class FindTerm(unittest.TestCase):
    """Slice 3a: search the candidate's own code."""

    def setUp(self):
        self.repo = RepoFacts(name="demo", files={
            "app/cache.py": ["import os", "import redis", "", "r = redis.Redis()"],
            "app/util.py": ["# redistribute the load"],
            "node_modules/flask/index.js": ["flask flask flask"],
            "static/app.min.js": ["flask"],
            "README.md": ["Written in C++ and Python."],
        })

    def test_real_line_numbers_from_one(self):
        hits = find_term(self.repo, "redis")
        self.assertEqual([(h.path, h.line) for h in hits],
                         [("app/cache.py", 2), ("app/cache.py", 4)])
        self.assertEqual(hits[0].text, "import redis")

    def test_whole_word_any_case(self):
        # "Redis" finds "redis", but "redistribute" is a different word.
        paths = {h.path for h in find_term(self.repo, "Redis")}
        self.assertNotIn("app/util.py", paths)

    def test_vendored_and_minified_code_is_ignored(self):
        self.assertEqual(find_term(self.repo, "flask"), [])

    def test_term_with_symbols(self):
        [hit] = find_term(self.repo, "C++")
        self.assertEqual((hit.path, hit.line), ("README.md", 1))

    def test_limit_and_same_order_every_time(self):
        self.assertEqual(len(find_term(self.repo, "redis", limit=1)), 1)
        self.assertEqual(find_term(self.repo, "redis"), find_term(self.repo, "redis"))

    def test_code_evidence_format(self):
        [hit] = find_term(self.repo, "C++")
        self.assertEqual(code_evidence(self.repo, hit),
                         {"type": "code", "repo": "demo", "path": "README.md",
                          "start_line": 1, "end_line": 1})

    def test_is_vendored(self):
        self.assertTrue(is_vendored("web/node_modules/x/a.js"))
        self.assertTrue(is_vendored("package-lock.json"))
        self.assertFalse(is_vendored("src/build_graph.py"))   # a file named "build..." is fine
        self.assertFalse(is_vendored("src/vendor.py"))        # only a FOLDER named vendor counts
        self.assertTrue(is_vendored("coverage/index.html"))   # JS test tool's report folder
        self.assertTrue(is_vendored("htmlcov/app_py.html"))   # Python coverage report folder


def commit(date, added, author="Dev A"):
    """A made-up commit: only date, size and author matter for history_signals."""
    return Commit(id="0" * 40, author=author, date=date, message="m",
                  files=1, added=added, removed=0)


class HistorySignals(unittest.TestCase):
    """Raw numbers about a history (no thresholds, no verdicts)."""

    def test_normal_history(self):
        s = history_signals([
            commit("2026-01-01T10:00:00+00:00", 90),
            commit("2026-01-01T12:00:00+00:00", 5),
            commit("2026-01-03T10:00:00+00:00", 5),
        ])
        self.assertEqual(s, {
            "commit_count": 3, "author_count": 1,
            "first_date": "2026-01-01", "last_date": "2026-01-03",
            "span_days": 2.0, "active_days": 2,
            "largest_commit_share": 0.9, "first_commit_share": 0.9,
            "median_gap_hours": 24.0,                    # gaps: 2 h and 46 h
        })

    def test_shares_differ_and_are_rounded(self):
        s = history_signals([commit("2026-01-01T10:00:00+00:00", 1),
                             commit("2026-01-02T10:00:00+00:00", 2)])
        self.assertEqual((s["largest_commit_share"], s["first_commit_share"]), (0.667, 0.333))

    def test_median_gap_is_not_the_mean(self):
        # gaps 1 h, 1 h, 10 h: median 1 h (the mean would be 4 h)
        s = history_signals([commit("2026-01-01T00:00:00+00:00", 1),
                             commit("2026-01-01T01:00:00+00:00", 1),
                             commit("2026-01-01T02:00:00+00:00", 1),
                             commit("2026-01-01T12:00:00+00:00", 1)])
        self.assertEqual(s["median_gap_hours"], 1.0)

    def test_single_commit(self):
        s = history_signals([commit("2026-01-01T10:00:00+00:00", 40)])
        self.assertEqual((s["commit_count"], s["span_days"], s["active_days"]), (1, 0.0, 1))
        self.assertEqual((s["largest_commit_share"], s["first_commit_share"]), (1.0, 1.0))
        self.assertIsNone(s["median_gap_hours"])

    def test_empty_history(self):
        s = history_signals([])
        self.assertEqual((s["commit_count"], s["author_count"], s["active_days"]), (0, 0, 0))
        for key in ("first_date", "last_date", "span_days", "median_gap_hours",
                    "largest_commit_share", "first_commit_share"):
            self.assertIsNone(s[key], key)

    def test_zero_lines_added(self):
        s = history_signals([commit("2026-01-01T10:00:00+00:00", 0),
                             commit("2026-01-02T10:00:00+00:00", 0)])
        self.assertEqual((s["largest_commit_share"], s["first_commit_share"]), (0.0, 0.0))

    def test_two_authors_counted_never_named(self):
        s = history_signals([commit("2026-01-01T10:00:00+00:00", 5, author="Asha Verma"),
                             commit("2026-01-02T10:00:00+00:00", 5, author="Ravi Kumar")])
        self.assertEqual(s["author_count"], 2)
        text = json.dumps(s)
        self.assertNotIn("Asha", text)
        self.assertNotIn("Ravi", text)

    def test_time_zone_offsets(self):
        # 23:30 in India is 18:00 UTC: 1 real hour after a 17:00 UTC commit,
        # and still on the same calendar day the author saw (16 June).
        s = history_signals([commit("2026-06-16T17:00:00+00:00", 5),
                             commit("2026-06-16T23:30:00+05:30", 5),
                             commit("2026-06-17T10:52:14+05:30", 5)])
        self.assertEqual((s["first_date"], s["last_date"]), ("2026-06-16", "2026-06-17"))
        self.assertEqual(s["active_days"], 2)
        # In UTC: 17:00, 18:00, then 05:22:14 next day -> gaps 1 h and 11 h 22 m 14 s.
        self.assertEqual(s["median_gap_hours"], 6.185)    # (1 + 11.371) / 2
        self.assertEqual(s["span_days"], 0.515)           # 12.371 h / 24

    def test_same_input_same_output(self):
        history = [commit("2026-01-01T10:00:00+00:00", 3), commit("2026-01-05T09:00:00+00:00", 7)]
        self.assertEqual(history_signals(history), history_signals(list(history)))


class SampleRules(unittest.TestCase):
    """General rules on every sample candidate (no names or content used)."""

    def test_quotes_exact_and_every_repo_matched_by_link(self):
        root = "candidates"
        if not os.path.isdir(root):
            self.skipTest("no sample candidates")
        ws = lambda s: re.sub(r"\s+", " ", s)
        for c in sorted(os.listdir(root)):
            meta_path = os.path.join(root, c, "candidate.json")
            if not os.path.isfile(meta_path):
                continue
            meta = json.loads(read_text(meta_path))
            resume = read_text(os.path.join(root, c, meta["resume"]["text"]))
            projects = match_repos(parse_resume_projects(resume), meta["repos"])
            with self.subTest(candidate=c):
                for p in projects:
                    for quote in [p.title] + p.bullets:
                        self.assertIn(ws(quote), ws(resume))
                matched = sorted(p.repo for p in projects if p.repo)
                self.assertEqual(matched, sorted(r["name"] for r in meta["repos"]))
                self.assertTrue(all(p.match == "link" for p in projects if p.repo))

    def test_sample_repos_read_with_harness_line_numbers(self):
        root = "candidates"
        if not os.path.isdir(root):
            self.skipTest("no sample candidates")
        with tempfile.TemporaryDirectory() as tmp:
            for c in sorted(os.listdir(root)):
                meta_path = os.path.join(root, c, "candidate.json")
                if not os.path.isfile(meta_path):
                    continue
                meta = json.loads(read_text(meta_path))
                for r in meta["repos"]:
                    clone = os.path.join(tmp, c, r["name"])
                    subprocess.run(["git", "-c", "safe.directory=*", "clone", "-q",
                                    os.path.join(root, c, r["bundle"]), clone], check=True)
                    facts = read_repo({"name": r["name"], "url": r["url"], "path": clone}, [])
                    with self.subTest(candidate=c, repo=r["name"]):
                        self.assertEqual(facts.problems, [])
                        self.assertTrue(facts.files)
                        self.assertTrue(facts.commits)
                        for path, lines in facts.files.items():
                            self.assertEqual(len(lines), harness_line_count(clone, path))


if __name__ == "__main__":
    unittest.main()
