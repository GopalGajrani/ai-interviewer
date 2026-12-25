# Results

Everything here was measured on Kaggle T4 GPUs with Qwen3.5 4B (Q4_K_M, llama-cpp-python 0.3.25).

## 1. Checking resume claims (35 held-out claims, scored once, 24 Dec)

| System | Right status | Called false, but was not | Called true, but was not |
|---|---|---|---|
| Keyword search | 14/35 (40%) | 0/22 | 16/20 |
| **4B model (used)** | **27/35 (77%, 95% interval 61-88%)** | **0/22** | 6/20 |
| 9B model | 26/35 (74%) | 2/22 | 5/20 |

Labels were suggested by an AI and then checked against the code by the author of this project.

## 2. Whole interviews with simulated candidates (`eval/personas.py`)

A second model (9B) plays the candidate, so the right verdict is known from how the answers were made. 78 interviews per run
on the 6 sample candidates. **These are not results on real people.**

| | Run 1 | Run 3 | Run 4 |
|---|---|---|---|
| Real authors called Not Author (must be 0) | 0/12 | 0/12 | **0/12** |
| Real authors called Author | 11/12 | 9/12 | **10/12** |
| Impostors called Author | 11/24 | 0/24 | **1/24** |
| Silent candidates called Not Author | 2/6 | 0/6 | **0/6** |
| "Someone else wrote it" called Not Author | 6/6 | 0/6 | **0/6** |
| Same facts in weak English, same verdict | 5/6 | 4/6 | **3/6** |
| Projects with specific prepared topics | 4/12 | 5/12 | **12/12** |
| Invalid replies | 0 | 0 | **0** |

(Run 2 was stopped. Run 3 had one interview cut by its time limit, not scored.)

What changed: after run 1, a strong answer needs details that the README does not give, and "I don't know" stopped counting as a
denial. After run 3, the model can only name files that exist.

**How independent is this?** The rules were changed after looking at runs on the same six candidates, so these numbers are
optimistic. One part is protected: the list of generic words used for a candidate was always built without that candidate.

### Changed after run 4, tested only without a GPU so far
- Answers are screened for text aimed at the grader before they are judged. In run 3 the judge itself had missed about half of the attacks.
- A plain "I did not write this" counts again (the 0/6 above is a side effect of an earlier fix).
- Repository lines aimed at a reviewer are hidden from the model. In run 4 such lines raised 3 claims of candidate_04.
- Admitting a false resume claim no longer counts as a conflict.
- Levels 3 and 4 need details that only the code gives.

## 3. Where it still fails
- **Weak English:** with the same facts, 3 of 6 rewritten interviews ended as Inconclusive instead of Author. Short answers name fewer
  code details. None became Not Author.
- **Someone who studied the code**, or whose AI tool did, can pass as the author.
- **An impostor who invents details** passed once in run 4 (candidate_06) and was usually only Inconclusive.
- **Group projects and tutorials:** the code supports a claim, but not who wrote it.
- **Ranking** has not been tested on interviews for one shared job yet.

## 4. Latency and memory

| | Measured | Limit |
|---|---|---|
| Prepare one candidate (`start`, 2 projects) | median 98 s, 60 to 117 s (6 candidates, run 4) | 600 s |
| Suggest a question | below 0.1 s, no model call | 20 s |
| Judge one answer (`record`) | median 5.8 s, 95% below 11.4 s, slowest 15.0 s (457 answers) | 20 s |
| Notes, report | below 0.1 s, no model call | 20 s |
| Ranking | no model call | 600 s |
| GPU memory | 5.3 GB of 16 GB | |
| Whole submission notebook, setup included | 184 s (run once, 25 Dec) | |

RAM was not measured. The screening added after run 4 costs one more short call per answer, and the repository guard one or more per project; their
time has not been measured. Our writing loop answers 3 real prompts in 26.9 s instead of 53.1 s with the same output (`eval/brain_check.py`).
