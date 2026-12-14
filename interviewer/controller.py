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
