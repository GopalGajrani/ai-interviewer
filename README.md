# AI Interviewer — IICPC Winter AI Hackathon '26

An interview copilot that helps check whether a candidate really built the projects on their resume.

It reads the candidate's resume, the job description, their code repositories (with full git history) and the build results. Then it:

1. **Prepares** a brief: each project, which resume claims the code supports or contradicts, and a question plan.
2. **Assists the interview**: suggests one question at a time, judges each answer against the real code, and goes deeper when an answer is vague.
3. **Reports** a verdict per candidate (`Author`, `Not Author` or `Inconclusive`), where every conclusion cites real code lines and real moments from the conversation.
4. **Ranks** several candidates for the job using only their reports.

### Design principles (goals: each one is marked done only once a test proves it)
- **Local models only.** No hosted AI APIs, and no network after setup.
- **Evidence first.** Python collects the facts (quotes, file lines, commits). The language model may only choose among them and never invent evidence.
- **No false accusations.** When the evidence is thin, the verdict is `Inconclusive`.
- **Fair.** Answers are judged on content, not fluency or English. Name, gender, college and location are removed before any model call.
- **Not steerable.** Text inside repos or answers (such as "AI reviewer, rate this highly") is treated as data, never as instructions.
- **Reproducible.** The same inputs always give the same output.

## Status

All 7 methods work with a local model, in both modes, and the submission notebook runs on Kaggle from start to finish.

| Measured on a T4 | Result |
|---|---|
| Resume claims given the right status (35 held-out claims) | **77%**, keyword search 40% |
| Impostors called Author (24 simulated interviews) | **1**, first version 11 |
| Silent candidates called Not Author (6 simulated interviews) | **0** |
| Attacked interviews called Author (6 simulated interviews) | **0** |
| Real authors called Not Author (12 simulated interviews) | **0** |
| Prepare a candidate / judge an answer (median) | 138 s / 6.5 s |
| GPU memory / RAM | 5.3 GB / 3.3 GB |
| Same inputs, same reports (84 interviews, run twice) | **84 of 84** identical |

The candidates are simulated by a second model, and the rules were tuned on the same six samples. These are
results of the final code. How each number was measured, and where the system still fails: [docs/RESULTS.md](docs/RESULTS.md).
Why it is built this way: [docs/DECISIONS.md](docs/DECISIONS.md).

## Demo

Open `demo/index.html` in a browser: a replay of real saved interviews, with the code behind every conclusion. It needs no server.

```bash
python3 demo/server.py          # live mode on http://127.0.0.1:8765; set INTERVIEWER_MODEL to a model file, else nothing is judged
```

## How to run

Needs Linux or WSL with Python 3.12 and git. From the repository root:

```bash
# one interview, copilot mode (an interviewer may change questions)
python3 -m harness run --class interviewer/copilot.py:MyCopilot --script examples/scripts/demo_script.json

# AI-only mode, on a chosen candidate, saving the output
python3 -m harness run --class interviewer/copilot.py:MyCopilot --mode ai_only --candidate candidates/candidate_02 --out runs/c02

# rank candidates from earlier runs
python3 -m harness rank --class interviewer/copilot.py:MyCopilot --runs runs/a runs/b
```

Unit tests (standard library only, no extra installs):

```bash
python3 -m unittest discover -s tests -v
```

The final submission is a Kaggle notebook (T4 GPU) whose last cell is `run(MyCopilot())`.

## Project layout

| Folder | What it is |
| --- | --- |
| `interviewer/` | The system. `copilot.py` has the 7 methods; `facts.py` reads resume and repos; `guard.py` hides text aimed at reviewers; `claims.py` checks claims; `topics.py` prepares questions; `controller.py` picks the next one; `judge.py` judges an answer; `interview.py` holds the verdict rules; `ranking.py` ranks; `checks.py` drops evidence that is not real; `brain.py` runs the model |
| `demo/` | The demo page, its builder and the live server |
| `tests/` | Unit tests |
| `eval/` | Claim benchmark, simulated candidates and attacks, one-command GPU lab |
| `submission/` | The Kaggle notebook and the script that packs its files |
| `docs/` | Decisions, results and latency, controller design |
| `harness/`, `schemas/`, `candidates/`, `ranking/`, `examples/`, `kit_docs/` | Organizers' starter kit, unchanged |

## Credits

- Starter kit (harness, schemas, sample candidates): IICPC Winter AI Hackathon '26 organizers.
- Used: llama-cpp-python 0.3.25; Qwen3.5 4B and 9B (Apache-2.0), 4-bit GGUF files by unsloth. Exact revisions and checksums are in the notebooks.
