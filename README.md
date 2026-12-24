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

Work in progress. Milestone 1 of 4 (a valid and honest system with no language model) is complete;
milestone 2 (a local language model) is next.

- Done: `interviewer/facts.py` reads the resume projects, matches them to repos, and reads each repo's files,
  history and build result; a search helper finds terms in the candidate's own code (not vendored code).
- Done: `interviewer/copilot.py` (slice 1), all 7 methods. The harness runs end to end on all 6 samples in both
  modes with valid replies, and `rank` gives the same order for the same reports. Without a model, every claim is `unverifiable`
  and the report is `Inconclusive` for now: nothing is judged yet, so any other answer would be a guess.
- 175 unit tests pass (`python3 -m unittest discover -s tests`).
- Every evidence object is checked before a reply leaves the system (`checks.py`).
- Claim checking with a local language model (`interviewer/claims.py`) is connected; its first GPU run inside the interviewer
  is still to come. On 35 held-out claims the method scored 27/35 with 0 of 22 false accusations; a keyword baseline scored 14/35
  (labels suggested by an AI, then checked by the author).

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
| `interviewer/` | Our system (in progress). `facts.py`: finds resume projects, matches them to repos, and reads each repo (files, commit history, build result) |
| `tests/` | Unit tests for our system |
| `eval/` | Our test lab: claim-checking benchmark, sample runner; synthetic candidates planned |
| `submission/` | The Kaggle notebook and the script that packs its files |
| `docs/` | Short architecture notes |
| `harness/`, `schemas/`, `candidates/`, `ranking/`, `examples/`, `kit_docs/` | Organizers' starter kit, unchanged |

## Credits

- Starter kit (harness, schemas, sample candidates): IICPC Winter AI Hackathon '26 organizers.
- Used in the benchmark: llama-cpp-python 0.3.25; Qwen3.5 4B and 9B (Apache-2.0), 4-bit GGUF files by unsloth. Exact revisions and checksums are in the notebooks.
