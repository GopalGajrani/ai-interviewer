"""Tests for interviewer/state.py.

Run from the repo root:  python3 -m unittest tests.test_state -v

All refs are made up; nothing depends on the sample candidates.
"""

import dataclasses
import unittest

from interviewer.state import (
    evidence_id, Evidence, Finding, InterviewState, Policy, RequirementState, Slot,
)

CODE = {"type": "code", "repo": "notes-app", "path": "src/store.py", "start_line": 40, "end_line": 52}
ANSWER = {"type": "answer", "turn": 1, "quote": "notes are appended, never rewritten"}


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



def _finding(state, **changes):
    """A valid 'demonstrates' finding citing CODE and ANSWER (stored in state first)."""
    ids = (state.add_evidence(CODE), state.add_evidence(ANSWER))
    args = dict(type="demonstrates", areas=frozenset({"understanding", "design_reasoning"}),
                project="Notes App", competency="append-only storage", evidence_ids=ids, level=3, turn=1)
    args.update(changes)
    return Finding(**args)


def _slot(**changes):
    args = dict(project="Notes App", target_evidence_ids=(evidence_id(CODE),),
                areas=frozenset({"understanding"}), level=2, competency="append-only storage")
    args.update(changes)
    return Slot(**args)


class StateTest(unittest.TestCase):

    def test_same_fact_is_stored_once(self):
        st = InterviewState()
        first = st.add_evidence(CODE)
        again = st.add_evidence(dict(reversed(list(CODE.items()))))   # same fact, other key order
        self.assertEqual(first, again)
        self.assertEqual(len(st.evidence), 1)

    def test_one_answer_for_two_areas_is_one_piece_of_evidence(self):
        # The design's point 3: shared evidence must not look like independent corroboration.
        st = InterviewState()
        st.add_finding(_finding(st))
        self.assertEqual(len(st.evidence), 2)            # one code range + one answer, not one per area

    def test_facts_cannot_be_changed(self):
        ev = Evidence.from_ref(CODE)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            ev.id = "code:other"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            Policy().max_questions = 20

    def test_invalid_finding_is_rejected(self):
        st = InterviewState()
        for bad in (dict(level=5), dict(areas=frozenset({"charisma"})), dict(type="guess"),
                    dict(level=None), dict(evidence_ids=())):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _finding(st, **bad)

    def test_finding_must_cite_stored_evidence(self):
        st = InterviewState()
        made_up = Finding(type="gap", areas=frozenset({"understanding"}), project="Notes App",
                          competency="x", evidence_ids=("code:000000000000",), level=2)
        with self.assertRaises(ValueError):
            st.add_finding(made_up)

    def test_same_slot_is_created_once(self):
        st = InterviewState()
        st.add_slot(_slot())
        st.add_slot(_slot(seed_wording="different draft wording, same target"))
        self.assertEqual(len(st.slots), 1)

    def test_open_slots_order_does_not_depend_on_insertion(self):
        a, b = _slot(level=2), _slot(level=3)
        st1, st2 = InterviewState(), InterviewState()
        st1.add_slot(a); st1.add_slot(b)
        st2.add_slot(_slot(level=3)); st2.add_slot(_slot(level=2))
        self.assertEqual([s.id for s in st1.open_slots()], [s.id for s in st2.open_slots()])

    def test_asked_slots_are_not_open(self):
        st = InterviewState()
        sid = st.add_slot(_slot())
        st.slots[sid].status = "asked"
        self.assertEqual(st.open_slots(), [])

    def test_untested_areas_start_with_all_four(self):
        st = InterviewState()
        self.assertEqual(st.untested_areas(), {"ownership", "understanding", "design_reasoning", "job_fit"})

    def test_job_fit_counts_as_tested_after_a_weak_answer(self):
        # Tested means asked, not passed: otherwise the coverage guard would keep forcing job_fit.
        st = InterviewState()
        st.requirements["r1"] = RequirementState(text="Writes SQL queries", tested=True)   # asked, nothing shown
        self.assertNotIn("job_fit", st.untested_areas())

    def test_policy_defaults_are_the_agreed_decisions_and_invalid_ones_fail(self):
        p = Policy()
        self.assertEqual((p.max_questions, p.verdict_aggregation, p.no_repo_projects, p.author_corroboration),
                         (10, "conservative", "excluded", "one_strong_or_two_weak"))
        with self.assertRaises(ValueError):
            Policy(max_questions=11)                 # PS limit
        with self.assertRaises(ValueError):
            Policy(verdict_aggregation="majority")

    def test_slot_with_requirement_covers_job_fit(self):
        s = _slot(requirements=frozenset({"r1"}))
        self.assertEqual(s.covers(), {"understanding", "job_fit"})


if __name__ == "__main__":
    unittest.main()
