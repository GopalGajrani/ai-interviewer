"""Regression run: every sample candidate x both modes, plus an optional determinism check.

Usage (from the repo root, inside WSL):
    python3 eval/run_samples.py                  # one pass
    python3 eval/run_samples.py --twice          # two passes + compare outputs
    python3 eval/run_samples.py --label mytest   # choose the output folder name

What it does:
  1. Finds every folder under candidates/ (no names are hard-coded).
  2. Runs the harness for each one in two modes:
       copilot  with examples/scripts/demo_script.json
       ai_only  with a generated script of 10 placeholder answers (question null = ask the suggestion)
  3. Reads each run's validation.json and prints valid / exit code / number of problems.
  4. With --twice, runs everything again into <label>-2 and compares brief.json, report.json,
     notes.json and the suggest replies in transcript.json (times are ignored).
  Exit code is 1 if any run is invalid / non-zero, or if any determinism difference is found.

Outputs go to runs/samples/<label>/<candidate>_<mode> (runs/ is git-ignored).
"""
import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLASS = "interviewer/copilot.py:MyCopilot"
DEMO_SCRIPT = ROOT / "examples" / "scripts" / "demo_script.json"
PARALLEL_RUNS = 4      # set to 1 when timing, or once a GPU model is used
COMPARED_FILES = ["brief.json", "report.json", "notes.json"]


def ai_only_script(folder):
    """Write a 10-turn script (the protocol maximum) for ai_only runs and return its path."""
    turns = [{"question": None, "answer": f"Placeholder answer {i}."} for i in range(1, 11)]
    path = folder / "ai_only_script.json"
    path.write_text(json.dumps({"notes_after_each_turn": True, "turns": turns}, indent=2))
    return path


def run_all(label):
    """Run every candidate in both modes; return a list of result dicts."""
    base = ROOT / "runs" / "samples" / label
    base.mkdir(parents=True, exist_ok=True)
    scripts = {"copilot": DEMO_SCRIPT, "ai_only": ai_only_script(base)}
    candidates = sorted(p for p in (ROOT / "candidates").iterdir() if p.is_dir())

    def run_one(job):
        cand, mode, script = job
        out = base / f"{cand.name}_{mode}"
        cmd = [sys.executable, "-m", "harness", "run", "--class", CLASS,
               "--candidate", str(cand), "--mode", mode, "--script", str(script), "--out", str(out)]
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        seconds = time.time() - t0
        val = load(out / "validation.json") or {}
        print(f"  ran {out.name:28} exit={proc.returncode} ({seconds:.1f}s)", flush=True)
        return {"name": out.name, "out": out, "exit": proc.returncode,
                "valid": val.get("valid"), "problems": len(val.get("problems", [])),
                "warnings": len(val.get("warnings", [])), "seconds": seconds}

    jobs = [(cand, mode, script) for cand in candidates for mode, script in scripts.items()]
    with ThreadPoolExecutor(PARALLEL_RUNS) as pool:
        return list(pool.map(run_one, jobs))            # results keep the order of jobs


def load(path):
    """Read a JSON file, or None if it does not exist."""
    return json.loads(path.read_text()) if path.exists() else None


def suggestions(run_dir):
    """The replies to every suggest call, in order (no params, no times)."""
    transcript = load(run_dir / "transcript.json") or {"calls": []}
    return [c.get("result") for c in transcript["calls"] if c["method"] == "suggest"]


def compare(run_a, run_b):
    """Return a list of the outputs that differ between two run folders."""
    diffs = [f for f in COMPARED_FILES if load(run_a / f) != load(run_b / f)]
    if suggestions(run_a) != suggestions(run_b):
        diffs.append("suggestions")
    return diffs


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--twice", action="store_true", help="run twice and compare outputs")
    parser.add_argument("--label", default=time.strftime("%Y%m%d-%H%M%S"), help="output folder name")
    args = parser.parse_args()

    print(f"Pass 1 -> runs/samples/{args.label}")
    first = run_all(args.label)
    second = None
    if args.twice:
        print(f"Pass 2 -> runs/samples/{args.label}-2")
        second = {r["name"]: r for r in run_all(args.label + "-2")}

    failed = False
    print(f"\n{'run':28} {'valid':6} {'exit':4} {'probs':5} {'warns':5} {'secs':>5}  determinism")
    for r in first:
        bad = r["valid"] is not True or r["exit"] != 0
        det = "-"
        if second is not None:
            r2 = second[r["name"]]
            bad = bad or r2["valid"] is not True or r2["exit"] != 0
            diffs = compare(r["out"], r2["out"])
            det = "same" if not diffs else "DIFF: " + ", ".join(diffs)
            failed = failed or bool(diffs)
        failed = failed or bad
        print(f"{r['name']:28} {str(r['valid']):6} {r['exit']:<4} {r['problems']:<5} "
              f"{r['warnings']:<5} {r['seconds']:5.1f}  {det}")
    print("\nRESULT:", "FAIL" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
