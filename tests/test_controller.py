import unittest

from interviewer.controller import impact
from interviewer.state import Finding, InterviewState, ProjectState, RequirementState, Slot


def chatapp_notebook():
    """The student's exercise (14 Dec): ownership unclear, design unknown, understanding at level 2 with caching."""
    st = InterviewState()
    st.projects["ChatApp"] = ProjectState()
    st.areas["understanding"].highest_supported = 2
    st.areas["understanding"].demonstrated.add("caching")
    return st


Q1 = Slot("ChatApp", ("ev1",), frozenset({"understanding"}), 2, "caching")
Q2 = Slot("ChatApp", ("ev2",), frozenset({"ownership", "design_reasoning"}), 2, "service split")
Q3 = Slot("ChatApp", ("ev3",), frozenset({"understanding"}), 3, "performance")


class ChatAppExercise(unittest.TestCase):
    def test_q1_repeats_a_shown_competency_so_it_is_useless(self):
        self.assertEqual(impact(Q1, chatapp_notebook()), [])

    def test_q2_past_decision_gives_ownership_A_and_unknown_design_B(self):
        self.assertEqual(impact(Q2, chatapp_notebook()),
                         [("ownership", "ChatApp", "A"), ("design_reasoning", None, "B")])

    def test_q3_hypothetical_only_refines_a_known_level(self):
        self.assertEqual(impact(Q3, chatapp_notebook()), [("understanding", None, "C")])


class OwnershipRules(unittest.TestCase):
    def test_level_1_cannot_show_who_built_it(self):
        slot = Slot("ChatApp", ("e",), frozenset({"ownership"}), 1, "what it does")
        self.assertEqual(impact(slot, chatapp_notebook()), [])

    def test_settled_ownership_is_not_tier_A(self):
        st = chatapp_notebook()
        st.projects["ChatApp"].set_ownership("supported")
        self.assertNotIn("A", [t for *_, t in impact(Q2, st)])

    def test_fairness_probe_on_a_contradiction_is_tier_A(self):
        st = chatapp_notebook()
        st.projects["ChatApp"].set_ownership("contradiction_pending_probe")
        probe = Slot("ChatApp", ("e",), frozenset({"ownership"}), 1, "explain this", purpose="probe")
        self.assertEqual(impact(probe, st), [("ownership", "ChatApp", "A")])

    def test_unknown_project_gives_no_ownership_impact(self):
        slot = Slot("Other", ("e",), frozenset({"ownership"}), 2, "x")
        self.assertEqual(impact(slot, chatapp_notebook()), [])


class LevelsAndJobFit(unittest.TestCase):
    def test_same_level_new_competency_is_not_a_refinement(self):
        slot = Slot("ChatApp", ("e",), frozenset({"understanding"}), 2, "auth")
        self.assertEqual(impact(slot, chatapp_notebook()), [])

    def test_deeper_question_on_a_shown_topic_is_a_refinement(self):
        slot = Slot("ChatApp", ("e",), frozenset({"understanding"}), 3, "caching")
        self.assertEqual(impact(slot, chatapp_notebook()), [("understanding", None, "C")])

    def test_area_level_reached_elsewhere_blocks_same_depth(self):
        st = chatapp_notebook()
        st.areas["understanding"].highest_supported = 3          # level 3 reached via another topic
        same = Slot("ChatApp", ("e",), frozenset({"understanding"}), 3, "caching")
        deeper = Slot("ChatApp", ("e",), frozenset({"understanding"}), 4, "caching")
        self.assertEqual(impact(same, st), [])
        self.assertEqual(impact(deeper, st), [("understanding", None, "C")])


class NoEndlessDrilling(unittest.TestCase):
    def notebook_with_gap(self, level):
        st = chatapp_notebook()
        ev = st.add_evidence({"type": "answer", "turn": 3, "quote": "not sure why"})
        gap = Finding("gap", frozenset({"understanding"}), "ChatApp", "caching", (ev,), level=level, turn=3)
        st.areas["understanding"].gaps.append(st.add_finding(gap))
        return st

    def test_failed_topic_is_not_asked_again_at_that_level_or_deeper(self):
        st = self.notebook_with_gap(3)
        for level in (3, 4):
            other_lines = Slot("ChatApp", ("other",), frozenset({"understanding"}), level, "caching")
            self.assertEqual(impact(other_lines, st), [], level)

    def test_gap_on_one_topic_does_not_block_another(self):
        st = self.notebook_with_gap(3)
        slot = Slot("ChatApp", ("e",), frozenset({"understanding"}), 3, "performance")
        self.assertEqual(impact(slot, st), [("understanding", None, "C")])

    def test_gap_without_a_level_blocks_every_level(self):
        st = self.notebook_with_gap(None)
        slot = Slot("ChatApp", ("e",), frozenset({"understanding"}), 4, "caching")
        self.assertEqual(impact(slot, st), [])

    def test_untested_relevant_requirement_is_tier_B(self):
        st = chatapp_notebook()
        st.requirements["r1"] = RequirementState("Experience with REST APIs")
        st.requirements["r2"] = RequirementState("Kubernetes", relevant=False)
        st.requirements["r3"] = RequirementState("SQL", understood=2)
        slot = Slot("ChatApp", ("e",), frozenset(), 2, "api", requirements=frozenset({"r1", "r2", "r3"}))
        self.assertEqual(impact(slot, st), [("job_fit", "r1", "B")])

    def test_output_order_is_fixed(self):
        st = chatapp_notebook()
        st.requirements["r1"] = RequirementState("REST")
        slot = Slot("ChatApp", ("e",), frozenset({"ownership", "design_reasoning", "understanding"}), 3,
                    "service split", requirements=frozenset({"r1"}))
        self.assertEqual(impact(slot, st), [("ownership", "ChatApp", "A"), ("design_reasoning", None, "B"),
                                            ("job_fit", "r1", "B"), ("understanding", None, "C")])


if __name__ == "__main__":
    unittest.main()
