"""Make scratch/claim_bench_upload.zip: the files the Kaggle notebook needs, and nothing else.

    python3 eval/claim_bench/pack.py
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = ["interviewer/*.py", "eval/brain_check.py", "eval/claim_bench/*.py", "eval/claim_bench/claims.csv", "eval/claim_bench/tuning_ids.txt",
            "candidates/*/candidate.json", "candidates/*/resume.txt", "candidates/*/repos/*.bundle"]

target = ROOT / "scratch" / "claim_bench_upload.zip"
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    for path in sorted(p for pattern in PATTERNS for p in ROOT.glob(pattern)):
        z.write(path, path.relative_to(ROOT).as_posix())
    print("%s: %d files" % (target.name, len(z.namelist())))
