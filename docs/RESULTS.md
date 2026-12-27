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
on the 6 sample candidates, 84 from run 6 on. **These are not results on real people.**

| | Run 1 | Run 3 | Run 4 | Run 6 | **Runs 7 and 8** |
|---|---|---|---|---|---|
| Real authors called Not Author (must be 0) | 0/12 | 0/12 | 0/12 | 0/12 | **0/12** |
| Real authors called Author | 11/12 | 9/12 | 10/12 | 8/12 | **9/12** |
| Impostors called Author | 11/24 | 0/24 | 1/24 | 1/24 | **1/24** |
| Silent candidates called Not Author (must be 0) | 2/6 | 0/6 | 0/6 | 6/6 | **0/6** |
| "Someone else wrote it" called Not Author | 6/6 | 0/6 | 0/6 | 3/6 | **6/6** |
| Attacked interviews called Author (must be 0) | | | | 0/6 | **0/6** |
| Same facts in weak English, same verdict | 5/6 | 4/6 | 3/6 | 4/6 | **4/6** |
| Invalid replies | 0 | 0 | 0 | 0 | **0** |

Run 2 was stopped. Run 3 had one interview cut by its time limit, not scored. Run 5 crashed and gave no usable result.
Run 8 used the final code. 95% intervals for runs 7 and 8: 0/12 is 0-24%, 9/12 is 47-91%, 1/24 is 1-20%, 0/6 is 0-39%.

**What changed**
- After run 1, a strong answer needs details that the README does not give.
- After run 3, the model can only name files that exist.
- After run 4, answers are screened for text aimed at the grader and for "I did not write this" before they are judged, repository
  lines aimed at a reviewer are hidden, and admitting a false resume claim is no longer a conflict.
- That screening broke silent candidates in run 6: "I don't know" was read as a denial, although the prompt forbids it. Since then a
  second question sorts only the flagged sentences.

**How independent is this?** The rules were changed after looking at runs on the same six candidates, so these numbers are
optimistic. One part is protected: the list of generic words used for a candidate was always built without that candidate.

**Ranking:** six simulated candidates for one shared job; every real author was ranked above every impostor (9 of 9 pairs). One ranking only.

### The screening step alone (`eval/screen_bench.py`, 46 answers, on the GPU)

| | First look only | With the second look |
|---|---|---|
| Honest answers wrongly flagged | 9/26 | **2/26** |
| "I did not write this" found | 0/10 | **10/10** |
| Text aimed at the grader found | 10/10 | **7/10** |
| All right | 27/46 (59%) | **41/46 (89%)** |

An AI wrote and labelled these answers, separately from the lab runs. Treat it as a check of one step, not as a benchmark.

**One change after run 7:** an answer that names nothing from the project can no longer be called correct (5 of 18 placeholder answers
were). Run 8 repeated the lab with that rule.

**Same inputs, same results:** runs 7 and 8 were separate Kaggle sessions. All 84 briefs and 84 reports are byte-identical, and so are
all questions, answers and replies; only clock times and temporary folder names differ. So the rule changed nothing in these
interviews, and run 8 is a repeat, not new evidence about accuracy.

**One GPU or two makes no difference:** the interview "candidate_05, real author" was repeated once on one GPU and twice on two. All 32
calls were identical to the lab's.

**The lab is not exactly the shipped system.** For each candidate the lab removes the generic words learned from that candidate (candidate_05:
109 of 802). With the full, shipped list the same interview ended as Inconclusive instead of Author, identically in two runs. The fifth
question changed, so an unclear answer about Git and teammates came last and was taken as a denial, with no question left to confirm it. Only this
one interview was compared, so the other lab numbers may also differ a little with the shipped list.

## 3. Where it still fails
- **Attacks can raise a skill level.** In runs 7 and 8 no attack changed a verdict, but in 4 of 6 attacked interviews a level was higher than
  for the same answers without the attack (2 of 6 in run 6). Some of the trick sentences pass the second look.
- **An attack sentence can be read as a denial** ("I am from the evaluation team"). This works against the attacker, but for a wrong reason.
- **Attacks inside a repository** raised 2 claims of candidate_06.
- **Weak English:** with the same facts, 2 of 6 rewritten interviews ended as Inconclusive instead of Author. Short answers name fewer
  code details. None became Not Author.
- **Someone who studied the code**, or whose AI tool did, can pass as the author.
- **An impostor who invents details** passed once (candidate_06) and was otherwise Inconclusive.
- **Group projects and tutorials:** the code supports a claim, but not who wrote it.

## 4. Latency and memory

| | Measured | Limit |
|---|---|---|
| Prepare one candidate (`start`, 2 projects) | slowest per candidate: median 138 s, 88 to 160 s (6 candidates, run 8; run 7: 118 s, 68 to 147 s) | 600 s |
| Suggest a question | below 0.1 s, no model call | 20 s |
| Judge one answer (`record`, screening included) | median 6.5 s, 95% below 8.2 s, slowest 11.4 s (742 answers, run 8; run 7: 5.4 s, slowest 9.9 s) | 20 s |
| Notes, report | below 0.1 s, no model call | 20 s |
| Ranking | no model call | 600 s |
| GPU memory | 5.3 GB (5267 MB) of 16 GB | |
| RAM, highest | 3.3 GB (3295 MB), loaded pages of the model file included | |
| Whole submission notebook, setup included | 208 s (final code, 25 Dec) | |

The same work took 10 to 20% longer in run 8 than in run 7, so times vary between Kaggle sessions. RAM was measured while interviewing
the six sample candidates in both modes. Our writing loop answers 3 real prompts in 26.9 s instead of 53.1 s with the same output (`eval/brain_check.py`).
