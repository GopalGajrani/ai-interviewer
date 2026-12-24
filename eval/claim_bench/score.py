"""Score benchmark 1 against the student's labels.

    python3 eval/claim_bench/score.py results/*.json           # tuning set
    python3 eval/claim_bench/score.py --test results/*.json    # test set: only once it is fully labelled

Compares each model (no checks, citation check, citation + documentation check) to two baselines:
  all-unverifiable (what M1 does today) and keyword search (most claim words appear in the repo).
Tuning claims (tuning_ids.txt) may guide changes. After the test set is scored, the prompt must not change.
"""
import argparse
import json
import math
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402

LABEL_NOTE = "Labels were suggested by an AI, then checked against the code by the student."
FEW = 10                # below this many labels, say that a class is too small to judge
KEYWORD_SHARE = 0.6     # baseline setting, chosen before seeing any result


def wilson(hits, n):
    """95% interval for a share: how far off a small sample could be."""
    if not n:
        return 0.0, 0.0
    z, p = 1.96, hits / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def metrics(labels, predicted):
    """labels and predicted: {claim id: status}. Only labelled claims with a prediction count."""
    ids = [i for i in labels if i in predicted]
    right = sum(labels[i] == predicted[i] for i in ids)
    innocent = [i for i in ids if labels[i] != "contradicted"]
    unproven = [i for i in ids if labels[i] != "verified"]
    decidable = [i for i in ids if labels[i] != "unverifiable"]
    return {
        "n": len(ids), "right": right, "accuracy": right / len(ids) if ids else 0.0, "interval": wilson(right, len(ids)),
        "false_accusations": (sum(predicted[i] == "contradicted" for i in innocent), len(innocent)),
        "wrongly_verified": (sum(predicted[i] == "verified" for i in unproven), len(unproven)),
        "too_cautious": (sum(predicted[i] == "unverifiable" for i in decidable), len(decidable)),
    }


def keyword_baseline(claims):
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        for (candidate, repo, _), group in bench.groups(claims).items():
            files, _ = bench.load_repo(candidate, repo, tmp)
            words = set(re.findall(r"[a-z0-9]+", "\n".join("\n".join(v) for v in files.values()).lower()))
            for c in group:
                wanted = {w for w in re.findall(r"[a-z0-9]+", c["claim"].lower()) if len(w) >= 4}
                share = len(wanted & words) / len(wanted) if wanted else 0
                out[c["id"]] = "verified" if share >= KEYWORD_SHARE else "unverifiable"
    return out


def split(claims, test):
    """The chosen half of the claims. The test half stays locked until all of it is labelled."""
    tuning = bench.tuning_ids()
    chosen = [c for c in claims if (c["id"] not in tuning) == test]
    missing = sum(not c["label"].strip() for c in chosen)
    if test and missing:
        sys.exit("Test set locked: %d of %d claims still need a label." % (missing, len(chosen)))
    return [c for c in chosen if c["label"].strip()]


def predictions(result):
    """Recomputed from the saved answers, so results made before the documentation check work too."""
    rows = result["claims"]
    named = {r["id"]: r.get("conflict_named", True) for r in rows}
    return [("no checks", {r["id"]: r["raw_status"] for r in rows}),
            ("citation check", {r["id"]: bench.decide(r["raw_status"], r["citations"], docs_check=False, named=named[r["id"]]) for r in rows}),
            ("citation + docs check", {r["id"]: bench.decide(r["raw_status"], r["citations"], named=named[r["id"]]) for r in rows})]


def label(result):
    return "%s %s" % (result["name"], result.get("version", "(before v3)"))


def docs_changes(result, labels):
    """Every scored answer that the documentation check changes: (id, label, before, after, effect, files)."""
    _, (_, before), (_, after) = predictions(result)
    out = []
    for r in result["claims"]:
        i = r["id"]
        if i in labels and before[i] != after[i]:
            effect = ("helped" if after[i] == labels[i] else
                      "hurt" if before[i] == labels[i] else "still wrong")
            out.append((i, labels[i], before[i], after[i], effect, sorted({c["path"] for c in r["citations"]})))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="+")
    parser.add_argument("--test", action="store_true", help="score the test set instead of the tuning set")
    args = parser.parse_args(argv)
    claims = bench.read_claims()
    labels = {c["id"]: c["label"].strip().lower() for c in split(claims, args.test)}
    wrong = {i: v for i, v in labels.items() if v not in bench.STATUSES}
    if wrong:
        sys.exit("Labels must be verified, contradicted or unverifiable. Fix: %s" % wrong)
    if not labels:
        sys.exit("No labels yet: fill in the label column of claims.csv first.")
    results = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.results]
    frozen = bench.VERSIONS[bench.FROZEN].prompt_id
    if args.test and any(r.get("prompt_id") != frozen for r in results):
        sys.exit("The test set is only for the frozen version, %s." % bench.FROZEN)
    table = [("all-unverifiable", {c["id"]: "unverifiable" for c in claims}), ("keyword", keyword_baseline(claims))]
    for result in results:
        table += [(label(result) + ", " + stage, predicted) for stage, predicted in predictions(result)]

    counts = {s: sum(v == s for v in labels.values()) for s in bench.STATUSES}
    print("%s set, %d labelled claims: %s" % ("TEST" if args.test else "TUNING", len(labels),
                                             ", ".join("%d %s" % (n, s) for s, n in counts.items())))
    print("Note: " + LABEL_NOTE)
    for status, n in counts.items():
        if n < FEW:
            print("Note: only %d labelled %s, too few to draw conclusions about that class." % (n, status))
    print("\n| System | False accusations | Wrongly verified | Too cautious | Accuracy | 95% interval |\n|---|---|---|---|---|---|")
    for name, predicted in table:
        m = metrics(labels, predicted)
        print("| %s | %d/%d | %d/%d | %d/%d | %.0f%% (%d/%d) | %.0f-%.0f%% |" % (
            (name,) + m["false_accusations"] + m["wrongly_verified"] + m["too_cautious"]
            + (100 * m["accuracy"], m["right"], m["n"], 100 * m["interval"][0], 100 * m["interval"][1])))
    print("\nAnswers changed by the documentation check:")
    for result in results:
        changes = docs_changes(result, labels)
        print("%s, prompt %s: %d" % (label(result), result.get("prompt_id", "v1, before 22 Dec rules"), len(changes)))
        for i, truth, before, after, effect, files in changes:
            print("  %s  label %s: %s -> %s  [%s]  cited %s" % (i, truth, before, after, effect, ", ".join(files)))


if __name__ == "__main__":
    main()
