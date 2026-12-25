"""Order candidates using only their reports. Plain arithmetic, no model: same reports, same order.

    score = 0.5 x ownership + 0.4 x job fit + 0.1 x skill levels        (each part is 0 to 1)

- ownership: Author 1, Inconclusive 0.5 (we do not know), Not Author 0. Not Author is always placed last.
- job fit: the mean level / 4 over the requirements; a must-have counts twice, an unknown level counts 0.
- Fluency, resume length and number of projects are not inputs.
The weights follow the task ("verified ownership and the job fit levels count most"); they are a choice, not a measurement.
"""
from collections import Counter

OWNERSHIP = {"Author": 1.0, "Inconclusive": 0.5, "Not Author": 0.0}
WEIGHTS = (0.5, 0.4, 0.1)


def score(report):
    fit = [(2 if j.get("must", True) else 1, j["level"] or 0) for j in report["job_fit"]]
    total = sum(w for w, _ in fit)
    levels = [s["level"] or 0 for s in report["skills"].values()]
    parts = (OWNERSHIP[report["verdict"]], sum(w * level for w, level in fit) / (4 * total) if total else 0.0,
             sum(levels) / (4 * len(levels)) if levels else 0.0)
    return round(sum(w * p for w, p in zip(WEIGHTS, parts)), 6)


def _short(text):
    head = " ".join(text.split(":")[0].split()[:5])
    return head.strip(" .*")


def reason(report):
    shown = [j for j in report["job_fit"] if j["level"]]
    unknown = [j for j in report["job_fit"] if not j["level"] and j.get("must", True)]
    text = "Verdict %s, score %.2f." % (report["verdict"], score(report))
    text += " Job fit shown: %s." % (", ".join("%s level %d" % (_short(j["requirement"]), j["level"]) for j in shown) or "none")
    if unknown:
        text += " No level for must-have: %s." % ", ".join(_short(j["requirement"]) for j in unknown)
    if report["verdict"] == "Inconclusive":
        text += " Ownership is not settled, which is not a finding against them: a confirmed Author verdict would add %.2f." % (
            WEIGHTS[0] * 0.5)
    return " ".join(text.split())


def rank(reports):
    rows = sorted(reports, key=lambda r: (r["report"]["verdict"] == "Not Author", -score(r["report"]), r["candidate"]))
    same = Counter((r["report"]["verdict"] == "Not Author", score(r["report"])) for r in rows)
    tie = " Equal score with another candidate: the order between them is by id and means nothing."
    return {"ranking": [{"candidate": r["candidate"], "reason": reason(r["report"]) + (
        tie if same[r["report"]["verdict"] == "Not Author", score(r["report"])] > 1 else "")} for r in rows]}
