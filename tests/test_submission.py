"""The submission notebook: the last cell is what the organizers require, and it runs start to finish."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "submission"))
from pack import FOLDERS  # noqa: E402
CELLS = ["".join(c["source"]) for c in json.loads((ROOT / "submission/ai_interviewer.ipynb").read_text(encoding="utf-8"))["cells"]
         if c["cell_type"] == "code"]


def run_notebook(folder, inputs, **env):
    """All code cells in one new Python process, with `inputs` standing in for /kaggle/input."""
    script = Path(folder) / "notebook.py"
    code = "\n".join(CELLS)
    assert code.count('MODEL = "qwen3.5-4b"') == 1
    code = code.replace('MODEL = "qwen3.5-4b"', "MODEL = None")         # no GPU and no download in tests
    script.write_text(code.replace('"/kaggle/input"', repr(str(inputs)))
                      .replace("run(MyCopilot())", "result = run(MyCopilot()); sys.exit(result.exit_code)"), encoding="utf-8")
    clean = {k: v for k, v in os.environ.items() if not k.startswith("HARNESS_")}
    return subprocess.run([sys.executable, str(script)], cwd=folder, env=dict(clean, **env), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True)


class Notebook(unittest.TestCase):

    def test_last_cell_is_exactly_the_required_one(self):
        self.assertEqual(CELLS[-1], "from harness import run\nrun(MyCopilot())")

    def test_interviews_then_ranking(self):
        with tempfile.TemporaryDirectory() as tmp:
            inputs = Path(tmp) / "input"
            dataset = inputs / "my-dataset"                     # any dataset name must work
            for folder in FOLDERS:                              # the same folders pack.py uploads
                (dataset / folder).parent.mkdir(parents=True, exist_ok=True)
                (dataset / folder).symlink_to(ROOT / folder)
            jd = str(ROOT / "ranking/job_description.md")
            runs = []
            for candidate in sorted((ROOT / "candidates").iterdir())[:2]:
                runs.append(str(Path(tmp) / candidate.name))
                done = run_notebook(tmp, inputs, HARNESS_CANDIDATE=str(candidate),
                                    HARNESS_OUT=runs[-1], HARNESS_JOB_DESCRIPTION=jd)
                self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])
                self.assertTrue(json.loads((Path(runs[-1]) / "validation.json").read_text())["valid"])
            done = run_notebook(tmp, inputs, HARNESS_RANK_RUNS=":".join(runs),
                                HARNESS_OUT=str(Path(tmp) / "rank"))
            self.assertEqual(done.returncode, 0, done.stdout[-2000:] + done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
