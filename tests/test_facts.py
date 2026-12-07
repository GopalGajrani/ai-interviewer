"""Tests for interviewer/facts.py.

Run from the repo root:  python3 -m unittest discover -s tests -v

Most tests use small made-up resumes, so they do not depend on the 6 sample
candidates. The last test runs over whatever samples exist and only checks
general rules (exact quotes, every repo matched), never their names or content.
"""

import json
import os
import re
import unittest

from interviewer.facts import match_repos, parse_resume_projects, read_text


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


if __name__ == "__main__":
    unittest.main()
