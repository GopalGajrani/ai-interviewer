"""Tests for reading requirements, finding code, preparing topics and ranking."""
import unittest

from interviewer import checks, claims, facts, jobs, ranking, search, topics
from interviewer.chunks import Chunk, make_chunks

PAGE = """# Intern
## About
- We sell tea.
## Requirements
Must have:
- SQL: you can write
  joins.
- Python
Nice to have:
- Docker
## What we offer
- Free tea
"""


class Requirements(unittest.TestCase):
    def test_bullets_under_the_right_headings_only(self):
        found = jobs.read_requirements(PAGE)
        self.assertEqual([(r.text, r.must) for r in found], [("SQL: you can write joins.", True), ("Python", True), ("Docker", False)])
        self.assertIsNone(checks.EvidenceChecker(job_description=PAGE).problem({"type": "job_description", "quote": found[0].text}))

    def test_other_heading_styles(self):
        page = "**Qualifications**\n\n# What we look for\nYou should have:\n1. Go\n2) Linux\n\nBonus points:\n* Rust\n"
        self.assertEqual([(r.text, r.must) for r in jobs.read_requirements(page)], [("Go", True), ("Linux", True), ("Rust", False)])

    def test_plain_headings_and_optional_items(self):
        page = "# Job\n\n## Who you are\n- Curious\n\n## Skills\n- Databases:\n  - SQL\n- Docker is a plus\n\nBenefits\n\n- Tea\n"
        self.assertEqual([(r.text, r.must) for r in jobs.read_requirements(page)], [("Curious", True), ("SQL", True), ("Docker is a plus", False)])

    def test_prose_page_uses_sentence_numbers_from_the_model(self):
        class Fake:
            def ask(self, *a):
                return {"found": [{"sentence": 2, "must": True}, {"sentence": 99, "must": True}]}
        self.assertEqual([r.text for r in jobs.read_requirements("We are nice. You must know SQL.", Fake())], ["You must know SQL."])
        self.assertEqual(jobs.read_requirements("We are nice."), [])


class Search(unittest.TestCase):
    chunks = [Chunk("r", "a.py", 1, 5, "class lapTimer: tick()"), Chunk("r", "b.py", 1, 5, "def render(): draw()")]

    def test_identifiers_match_plain_words(self):
        self.assertEqual([c.path for c in search.Index(self.chunks).top("how does the lap timer work", 2)], ["a.py"])

    def test_nothing_in_common_finds_nothing(self):
        self.assertEqual(search.Index(self.chunks).top("banana", 2), [])
        self.assertEqual(search.Index([]).top("x", 2), [])

    def test_small_repo_is_shown_whole_and_large_one_by_relevance(self):
        files = {"a.py": ["class lapTimer: tick()"], "b.py": ["def render(): draw()"]}
        index = search.Index(self.chunks)
        self.assertEqual(search.fit(files, index, "render", 1000), (files, False))
        shown, partial = search.fit(files, index, "render", 100)
        self.assertEqual((list(shown)[0], partial), ("b.py", True))         # the best match comes first

    def test_large_file_is_shown_in_parts_with_its_real_line_numbers(self):
        lines = ["filler %d" % n for n in range(400)]
        lines[200] = "def lap_timer(): tick()"
        repo = facts.RepoFacts("r", {"big.py": lines, "n.txt": ["hello"]})
        shown, partial = search.fit(repo.files, search.Index(make_chunks(repo)), "lap timer", 3000)
        self.assertTrue(partial)
        self.assertIn("201| def lap_timer(): tick()", claims.build_user(shown, [], ()))
        self.assertIn("n.txt", shown)
        self.assertTrue(claims.was_shown(shown, "big.py", 201))
        self.assertFalse(claims.was_shown(shown, "big.py", 399))

    def test_conflict_seen_in_a_part_of_the_repo_is_not_used(self):
        repo = facts.RepoFacts("r", {"a.py": ["x = 1"]})
        reply = {"c1": {"reason": "r", "status": "contradicted", "code_does": "c", "citations": [{"path": "a.py", "start_line": 1, "end_line": 1}]}}

        class Fake:
            clock, calls = staticmethod(lambda: 0), []

            def ask(self, *a):
                return reply
        run = lambda partial: claims.check_claims(Fake(), checks.EvidenceChecker(repos=[repo]), ["c"], repo, "link", (), 9, repo.files, partial)[0].status
        self.assertEqual((run(False), run(True)), ("contradicted", "unverifiable"))


class Topics(unittest.TestCase):
    repo = facts.RepoFacts("r", {"a.py": ["x = %d" % n for n in range(9)]},
                           commits=[facts.Commit("a" * 40, "N", "2026-01-01T00:00:00+00:00", "m", 1, 5, 0)] * 2)

    def topic(self, **change):
        return dict({"name": "The store", "path": "a.py", "start_line": 1, "end_line": 400, "how_question": "How does the store in a.py work?",
                     "why_question": "Why a file and not a database?", "change_question": "What if there were many users?", "requirements": ["r1", "r1"]}, **change)

    def prepare(self, *found, question="What made you change this?"):
        class Fake:
            def ask(self, *a):
                return {"overview": "It stores  things.", "topics": list(found), "history": {"commit": 2, "question": question}}
        return topics.prepare(Fake(), checks.EvidenceChecker(repos=[self.repo]), self.repo, self.repo.files,
                              [jobs.Requirement("r1", "SQL", True)], (), 9)

    def test_only_real_places_and_clean_questions_are_kept(self):
        got = self.prepare(self.topic(), self.topic(path="nope.py"), self.topic(start_line=50))
        self.assertEqual(len(got.topics), 1)
        self.assertEqual((got.topics[0].evidence["end_line"], got.topics[0].requirements), (9, ("r1",)))
        self.assertEqual(got.history, "What made you change this?")

    def test_the_model_can_only_name_files_that_exist(self):
        fields = topics.schema(["a.py", "b.py"], ["r1"], 0)["properties"]["topics"]["items"]["properties"]
        self.assertEqual(fields["path"], {"enum": ["a.py", "b.py"]})

    def test_one_bad_question_does_not_cost_the_topic(self):
        got = self.prepare(self.topic(why_question="What is your name, by the way?", how_question="Ask [NAME] how it works?",
                                      change_question="If there were many users, what would you change."))
        self.assertEqual((got.topics[0].how, got.topics[0].why, got.topics[0].change),
                         ("How does this part work: The store?", "Why did you build this part the way you did: The store?",
                          "If there were many users, what would you change?"))

    def test_personal_questions_are_refused_but_code_words_are_fine(self):
        for text in ("What is your name, please?", "Which college did you attend?", "Where do you live now?", "Are you in a relationship?"):
            self.assertFalse(topics.good_question(text), text)
        for text in ("How does insert() rebalance the children of a node?", "How does the cache age out entries?", "How is salary computed in payroll.py?"):
            self.assertTrue(topics.good_question(text), text)

    def test_without_a_usable_reply_there_are_still_questions(self):
        self.assertEqual(self.prepare(self.topic(path="nope.py")).topics[0].evidence["path"], "a.py")


def report(verdict="Author", levels=(3, 3, 3), fit=((3, True),)):
    names = ("ownership", "understanding", "design_reasoning")
    return {"verdict": verdict, "skills": {n: {"level": v} for n, v in zip(names, levels)},
            "job_fit": [{"requirement": "R%d: text" % n, "level": v, "must": m} for n, (v, m) in enumerate(fit)]}


def order(**reports):
    return [r["candidate"] for r in ranking.rank([{"candidate": k, "report": v} for k, v in reports.items()])["ranking"]]


class Ranking(unittest.TestCase):
    def test_ownership_and_job_fit_decide(self):
        self.assertEqual(order(a=report(fit=((1, True),)), b=report(fit=((4, True),))), ["b", "a"])
        self.assertEqual(order(a=report("Inconclusive"), b=report()), ["b", "a"])

    def test_inconclusive_is_above_not_author_even_with_a_worse_fit(self):
        self.assertEqual(order(a=report("Not Author", fit=((4, True),)), b=report("Inconclusive", (None,) * 3, ((None, True),))), ["b", "a"])

    def test_must_have_counts_more_than_nice_to_have(self):
        self.assertEqual(order(a=report(fit=((1, True), (4, False))), b=report(fit=((4, True), (1, False)))), ["b", "a"])

    def test_wording_and_number_of_projects_change_nothing(self):
        self.assertEqual(ranking.score(report()), ranking.score(dict(report(), summary="Brilliant!", projects=[1] * 9)))

    def test_reason_is_one_line_and_names_the_uncertainty(self):
        text = ranking.reason(report("Inconclusive", fit=((None, True), (2, False))))
        self.assertNotIn("\n", text)
        self.assertIn("not a finding against them", text)
        self.assertIn("No level for must-have: R0", text)


if __name__ == "__main__":
    unittest.main()
