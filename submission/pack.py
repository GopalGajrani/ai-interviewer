"""Make scratch/ai_interviewer.zip: the project files the submission notebook needs.

    python3 submission/pack.py
Upload the zip to Kaggle as a private dataset and add it to submission/ai_interviewer.ipynb.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ["interviewer", "harness", "candidates", "examples/scripts", "ranking"]
EXTRA = ["eval/interviewer_run.py", "eval/personas.py", "eval/persona_score.py", "eval/generic_words_without.json", "eval/gpu_lab.py", "eval/screen_bench.py"]   # only for our own GPU tests

if __name__ == "__main__":
    target = ROOT / "scratch" / "ai_interviewer.zip"
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for folder in FOLDERS:
            for path in sorted((ROOT / folder).rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts:
                    z.write(path, path.relative_to(ROOT).as_posix())
        for name in EXTRA:
            z.write(ROOT / name, name)
        print("%s: %d files" % (target.name, len(z.namelist())))
