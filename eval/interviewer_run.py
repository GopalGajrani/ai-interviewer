"""Run the whole interviewer on every sample candidate in one process, and show what the model did.

    INTERVIEWER_MODEL=model.gguf python3 eval/interviewer_run.py OUT_FOLDER

Writes the harness output of each run, plus claims.json (every claim result) and calls.json (every
model call). The screen shows only totals, timings and validity.
"""
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness import run                                 # noqa: E402
from interviewer.copilot import MyCopilot               # noqa: E402


def main(out, brain=None):
    out, rows, good = Path(out), [], True
    all_calls = []
    for candidate in sorted(p for p in (ROOT / "candidates").iterdir() if p.is_dir()):
        copilot = MyCopilot(brain)
        result = run(copilot, candidate=str(candidate), out_dir=str(out / candidate.name),
                     script=str(ROOT / "examples/scripts/demo_script.json"))
        brain = copilot.brain
        calls = brain.calls[len(all_calls):]
        all_calls += calls
        found = [dict(asdict(r), candidate=candidate.name, repo=p.repo.name if p.repo else None) for p in copilot.projects for r in p.claims]
        rows += found
        transcript = json.loads((out / candidate.name / "transcript.json").read_text(encoding="utf-8"))
        start = next(c for c in transcript["calls"] if c["method"] == "start")
        good = good and result.exit_code == 0
        print("SUMMARY %s exit %s | start %s s | model calls %s | claims %s" % (
            candidate.name, result.exit_code, start.get("seconds", start.get("latency_seconds")),
            [(c["outcome"], c["seconds"], c["tokens_in"], c["tokens_out"]) for c in calls],
            dict(Counter(r["status"] for r in found))), flush=True)
    (out / "claims.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    (out / "calls.json").write_text(json.dumps(all_calls, indent=1), encoding="utf-8")
    (out / "replies.json").write_text(json.dumps(brain.saved), encoding="utf-8")       # what the model wrote, word for word
    if brain.model and brain.calls:                     # ask everything about the first candidate again, without saved replies
        brain.saved.clear()
        first = sorted(p for p in out.iterdir() if p.is_dir())[0]
        run(MyCopilot(brain), candidate=str(ROOT / "candidates" / first.name), out_dir=str(out / "again"),
            script=str(ROOT / "examples/scripts/demo_script.json"))
        same = (first / "brief.json").read_bytes() == (out / "again" / "brief.json").read_bytes()
        good = good and same
        print("SUMMARY same brief twice:", same)
    print("RESULT:", "all runs valid" if good else "SOMETHING FAILED", "| model:", brain.model.name if brain.model else "none")


if __name__ == "__main__":
    main(sys.argv[1])
