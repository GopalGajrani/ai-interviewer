"""Tests for interviewer/redact.py.

Run from the repo root:  python3 -m unittest discover -s tests -v

All people, colleges, places and links here are made up. Nothing depends on the
sample candidates.
"""

import unittest

from interviewer.redact import (Term, collect_terms, handle_from_link, mask_contacts,
                                redact)

RESUME = """Meera Rose Iyer
Thrissur, Kerala | meera.iyer@mail.example | +91 98470 12345 | https://forge.example/meera-codes

EDUCATION
B.Tech in Computer Science, Periyar Lake Institute of Technology, Munnar (2023 - 2027)
Class XII, St. Alder Higher Secondary School, Thrissur | 2023 | 91%

PROJECTS
Chennai Metro Planner - route search | Jan 2026
https://forge.example/meera-codes/metro-planner
- Built a route planner in Python with Dijkstra.
"""


def kinds(terms):
    return {t.text: t.kind for t in terms}


class CollectTermsTest(unittest.TestCase):
    def setUp(self):
        self.terms = kinds(collect_terms(RESUME, ["https://forge.example/meera-codes/metro-planner"],
                                         ["Meera Iyer", "mi@laptop.example"]))

    def test_name_and_parts(self):
        self.assertEqual(self.terms["Meera Rose Iyer"], "NAME")
        for part in ("Meera", "Rose", "Iyer"):
            self.assertEqual(self.terms[part], "NAME")

    def test_short_name_parts_skipped(self):
        terms = kinds(collect_terms("Al K. Ng\n\nEDUCATION\n"))
        self.assertIn("Al K. Ng", terms)
        self.assertNotIn("Al", terms)
        self.assertNotIn("Ng", terms)

    def test_location_from_header(self):
        self.assertEqual(self.terms["Thrissur"], "LOCATION")
        self.assertEqual(self.terms["Kerala"], "LOCATION")

    def test_college_and_its_town(self):
        self.assertEqual(self.terms["Periyar Lake Institute of Technology"], "COLLEGE")
        self.assertEqual(self.terms["St. Alder Higher Secondary School"], "COLLEGE")
        self.assertEqual(self.terms["Munnar"], "LOCATION")
        self.assertNotIn("B.Tech in Computer Science", self.terms)   # the degree is not identity

    def test_school_without_school_word(self):
        terms = kinds(collect_terms("Ann Roy\n\nEDUCATION\nClass X, Shanti Vidya Mandir, Ooty | 2021\n"))
        self.assertEqual(terms["Shanti Vidya Mandir"], "COLLEGE")
        self.assertEqual(terms["Ooty"], "LOCATION")

    def test_contacts_and_handle(self):
        self.assertEqual(self.terms["meera.iyer@mail.example"], "EMAIL")
        self.assertEqual(self.terms["meera-codes"], "NAME")
        self.assertIn("PHONE", self.terms.values())

    def test_git_authors(self):
        self.assertEqual(self.terms["Meera Iyer"], "NAME")
        self.assertEqual(self.terms["mi@laptop.example"], "EMAIL")

    def test_project_city_not_collected(self):
        # A project named after a city is not the candidate's location.
        self.assertNotIn("Chennai", self.terms)

    def test_title_line_skipped(self):
        terms = kinds(collect_terms("RESUME\nRavi Teja Kumar\n"))
        self.assertEqual(terms.get("Ravi Teja Kumar"), "NAME")

    def test_deterministic(self):
        self.assertEqual(collect_terms(RESUME), collect_terms(RESUME))

    def test_handle_from_link(self):
        self.assertEqual(handle_from_link("https://www.linkedin.example/in/jo-dsouza/"), "jo-dsouza")
        self.assertEqual(handle_from_link("forge.example/ab"), None)    # too short
        self.assertEqual(handle_from_link("https://forge.example"), None)


class MaskContactsTest(unittest.TestCase):
    def test_email(self):
        self.assertEqual(mask_contacts("mail me: a.b+x@host.example."), "mail me: [EMAIL].")

    def test_links(self):
        self.assertEqual(mask_contacts("see https://forge.example/x/y."), "see [LINK].")
        self.assertEqual(mask_contacts("at github.example/someone now"), "at [LINK] now")
        self.assertEqual(mask_contacts("used Node.js/Express"), "used Node.js/Express")

    def test_phone(self):
        self.assertEqual(mask_contacts("call +91 98470 12345"), "call [PHONE]")
        self.assertEqual(mask_contacts("(555) 123-4567 ok"), "[PHONE] ok")

    def test_dates_and_numbers_stay(self):
        text = "2023 - 2027 (expected) | CGPA 8.1 / 10 | 2026-06-16 | 86.2% | id 4f9a1c2"
        self.assertEqual(mask_contacts(text), text)


class RedactTest(unittest.TestCase):
    TERMS = (Term("Meera Rose Iyer", "NAME"), Term("Meera", "NAME"), Term("Rose", "NAME"),
             Term("Iyer", "NAME"), Term("Thrissur", "LOCATION"),
             Term("Thrissur Institute of Technology", "COLLEGE"), Term("Link", "NAME"))

    def test_full_name_is_one_placeholder(self):
        self.assertEqual(redact("By Meera Rose Iyer.", self.TERMS), "By [NAME].")

    def test_longest_first(self):
        # The college must win over the town inside it.
        self.assertEqual(redact("Studied at Thrissur Institute of Technology", self.TERMS),
                         "Studied at [COLLEGE]")

    def test_case_insensitive(self):
        self.assertEqual(redact("MEERA and meera and Meera", self.TERMS),
                         "[NAME] and [NAME] and [NAME]")

    def test_name_across_line_break(self):
        self.assertEqual(redact("Meera Rose\nIyer", self.TERMS), "[NAME]")

    def test_common_word_whole_word_only(self):
        self.assertEqual(redact("prose, roses and Roseville", self.TERMS),
                         "prose, roses and Roseville")

    def test_identifiers_kept(self):
        text = "see src/thrissur/app.py, thrissur-bus and thrissur.py and thrissur_map"
        self.assertEqual(redact(text, self.TERMS), text)

    def test_sentence_punctuation_still_redacted(self):
        self.assertEqual(redact("I live in Thrissur. (Thrissur)", self.TERMS),
                         "I live in [LOCATION]. ([LOCATION])")

    def test_project_city_untouched(self):
        text = "Chennai Metro Planner finds routes"
        self.assertEqual(redact(text, self.TERMS), text)

    def test_nothing_to_redact_stays_identical(self):
        text = "Built a REST API in Python with tests.\n  def add(a, b): return a + b\n"
        self.assertEqual(redact(text, self.TERMS), text)
        self.assertEqual(redact(text), text)

    def test_idempotent(self):
        text = "Meera (meera@x.example, https://f.example/meera) from Thrissur; Link here."
        once = redact(text, self.TERMS)
        self.assertEqual(redact(once, self.TERMS), once)
        self.assertNotIn("[[", once)

    def test_deterministic_any_term_order(self):
        text = "Meera Rose Iyer of Thrissur Institute of Technology"
        self.assertEqual(redact(text, self.TERMS), redact(text, tuple(reversed(self.TERMS))))

    def test_end_to_end(self):
        terms = collect_terms(RESUME, authors=["Meera Iyer"])
        out = redact(RESUME, terms)
        for leaked in ("Meera", "Iyer", "Thrissur", "Kerala", "Periyar", "Munnar", "@", "98470",
                       "meera-codes"):
            self.assertNotIn(leaked.lower(), out.lower())
        self.assertIn("Chennai Metro Planner", out)       # project content kept
        self.assertIn("Dijkstra", out)


if __name__ == "__main__":
    unittest.main()
