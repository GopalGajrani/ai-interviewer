"""Interview controller: decides what is worth asking next (design: docs/INTERVIEW_CONTROLLER.md, section 3).

Slice 1: impact(). The tiers come from what an answer could change in the report, not from the area name:
  A  could change a project's ownership verdict (or resolve a verified contradiction with the fairness probe)
  B  could turn an area or a relevant job requirement from "nothing known" into a level
  C  could raise a level we already have (also a deeper question on a topic already shown: the report keeps one
     level per area, so a deeper answer changes it just as much as a new topic would)
  [] (no impact) can't change the report: same or lower level than reached, or a topic that already failed at
     that depth (no endless drilling). Depth vs breadth needs no extra rule: select() takes A before B before C,
     so deeper questions come only once nothing important is left (student's idea + independent review, 14 Dec).
"""

OWNERSHIP_MIN_LEVEL = 2      # level 1 ("what is it?") can be answered from the README, so it can't show who built it


def impact(slot, state):
    """What this slot's answer could change, as a sorted list of (decision, target, tier).

    decision is an area name or "job_fit"; target is the project (ownership), the requirement id (job_fit),
    or None (a skill area, which is reported once for the whole candidate).
    """
    out = set()

    project = state.projects.get(slot.project)
    if project is not None:
        if slot.purpose == "probe" and project.ownership == "contradiction_pending_probe":
            out.add(("ownership", slot.project, "A"))
        elif ("ownership" in slot.areas and project.ownership == "unresolved"
              and slot.level >= OWNERSHIP_MIN_LEVEL):
            out.add(("ownership", slot.project, "A"))

    for area in slot.areas - {"ownership", "job_fit"}:
        known = state.areas[area]
        if _failed_before(slot, known, state):
            continue                                         # already failed at this depth: don't keep drilling
        if known.highest_supported is None:
            out.add((area, None, "B"))
        elif slot.level > known.highest_supported:
            out.add((area, None, "C"))

    for req_id in slot.requirements:
        req = state.requirements.get(req_id)
        if req is not None and req.relevant and req.understood is None:
            out.add(("job_fit", req_id, "B"))

    return sorted(out, key=lambda d: (d[2], d[0], d[1] or ""))


def _failed_before(slot, area_state, state):
    """True if a gap was recorded for this competency at the slot's level or below (a gap with no level blocks all)."""
    for finding_id in area_state.gaps:
        gap = state.findings.get(finding_id)
        if gap is not None and gap.competency == slot.competency and (gap.level or 1) <= slot.level:
            return True
    return False


# ------------------------------------------------------------------ choosing the next question

def fewest_slots(areas, slots):
    """How many of these slots are needed to touch all areas (greedy); areas nobody can touch are ignored."""
    left, count = set(areas), 0
    while left:
        best = max(slots, key=lambda s: (len(s.covers() & left), s.id), default=None)
        if best is None or not best.covers() & left:
            break
        left -= best.covers()
        count += 1
    return count


def select(state, order, share):
    """(slot, None) for the next question, or (None, stop reason). Same state, same choice.

    order: slot id -> position in the plan (projects by relevance, topics by importance); below 0 means
           a resume claim that the code conflicts with, which comes first among equally important questions.
    share: how many questions one project may take before the others get their turn.

    1. A conflict is always given one chance to be explained before anything else.
    2. A vague answer gets one more specific try, unless an untested area would then be missed.
    3. Then the question that can change the most important decision (tier A, then B, then C).
    """
    remaining = state.remaining_questions()
    if remaining <= 0:
        return None, "budget_exhausted"
    found = [(s, impact(s, state)) for s in state.open_slots()]
    found = [(s, i) for s, i in found if i or s.purpose != "explore"]
    probes = [s for s, _ in found if s.purpose == "probe"]
    if probes:
        return min(probes, key=lambda s: (order[s.id], s.id)), None
    explore = [(s, i) for s, i in found if s.purpose == "explore"]
    untested = state.untested_areas()
    tight = fewest_slots(untested, [s for s, _ in explore]) >= remaining
    retry = [s for s, _ in found if s.purpose == "gap_followup"]
    if retry and not tight:
        return min(retry, key=lambda s: (order[s.id], s.id)), None
    if not explore:
        return None, "no_productive_question" if _unsettled(state) else "sufficient"
    if tight:
        explore = [(s, i) for s, i in explore if s.covers() & untested] or explore
    asked = {name: sum(1 for t in state.turns if t["project"] == name) for name in state.projects}

    def key(item):
        slot, gains = item
        return (asked.get(slot.project, 0) >= share, min(t for *_, t in gains), order[slot.id] >= 0,
                -len(slot.covers() & untested),
                -len(gains), order[slot.id], slot.id)
    slot, gains = min(explore, key=key)
    if not _unsettled(state) and all(t == "C" for *_, t in impact_all(explore)):
        return slot, "sufficient"           # AI-only mode stops here; a human interviewer may go on
    return slot, None


def impact_all(items):
    return [gain for _, gains in items for gain in gains]


def _unsettled(state):
    return (any(p.repo and p.ownership in ("unresolved", "contradiction_pending_probe") for p in state.projects.values())
            or any(a.highest_supported is None for name, a in state.areas.items() if name != "ownership"))
