# Shared task list (M2, v1 of the interview controller)

Categories (CLAUDE.md, "How to work with the student"):
**A** autonomous: Claude builds and reports · **B** collaborative: Claude explains first, builds after OK ·
**C** student-led: the student decides the approach and rules, Claude challenges and then writes the code.

Status: ⬜ todo · 🔄 in progress · 👀 waiting for student · ✅ done · ⛔ blocked

## A, Autonomous (Claude)
| Id | Task | Status | Depends on | Notes |
|---|---|---|---|---|
| A1 | `eval/run_samples.py`: run all samples × both modes through the harness, check validity, run twice and diff the outputs (determinism) | ✅ 14 Dec (not committed) | — | 24/24 runs valid, both passes identical; rechecked on final code: 12/12 valid. ~6 min with `--twice` |
| A2 | Git-history raw signals in `facts.py` (commit sizes, active days, first/last date, author count): **numbers only, no thresholds** | ✅ 14 Dec (not committed) | — | `history_signals()`, 9 tests; author names never returned; thresholds and meaning are C3 |
| A3 | Code chunker `interviewer/chunks.py`: files → line-window chunks with exact line numbers, a numbered text view for prompts | ✅ 14 Dec (not committed) | — | 40-line windows, 10 overlap (tunable, to be measured); 14 tests; sample repos → 46 chunks each, line numbers checked against git |
| A4 | Redaction utility (identity from the resume header, emails/phones/URLs) | ✅ 14 Dec (not committed) | R1 ✅ plain rules | `redact.py`, 27 tests; 0 leftover identity terms on the 6 samples; gender not redacted (prompt must say ignore it); not wired into copilot yet |
| A5 | Kaggle notebook skeleton (kit as a dataset, setup cells, last cell `run(MyCopilot())`) | ✅ 23 Dec skeleton | B3 (model/runtime) | `submission/ai_interviewer.ipynb` + `pack.py`; runs without a model until `MODEL` is chosen; interview and ranking tested locally and on Kaggle |
| A6 | README / PROGRESS upkeep | ongoing | — | |

## B, Collaborative (explain first, then Claude builds)
| Id | Task | Status | Depends on |
|---|---|---|---|
| B1 | State records in `state.py` (Evidence, Finding, Slot, AreaState, ProjectState, RequirementState, Policy, InterviewState) | ✅ accepted as a **draft** 14 Dec: trim parts C1 never reads, add what it misses (not committed) | — |
| B2 | Evidence verification: quotes exact (spaces ignored), code refs exist (`checks.py`) | ✅ 23 Dec | B1 |
| B3 | Model integration: runtime + model choice, `brain.py` wrapper (temperature 0, cache, timeout → fallback) | ✅ 24 Dec, 4B with prompt v5 (frozen) | concepts 3–10 |
| B4 | Structured LLM outputs: JSON schemas for claim check, judge, question wording | ✅ 25 Dec | B3 |
| B5 | Evidence update in `record` (LLM output → verified findings → state) | ✅ 25 Dec | B1, B2, B4 |
| B6 | Retrieval: pick code chunks for a claim or question (BM25 / embeddings) | ✅ 25 Dec | A3 |
| B7 | Real claim checker (M2), must include: a repo that was only partly read (`skipped`, git problems) or matched only by a similar name (`match` = "name") → `unverifiable`. The benchmark does not cover this | ✅ 25 Dec | B2, B3, B4 |
| B8 | Later: a contradicted or unverifiable claim becomes a neutral interview question citing the evidence; it never rejects anyone by itself | ✅ 25 Dec | B7, C1 |

## C, Student-led (student decides the approach and rules; Claude challenges, then writes the code)
| Id | Task | Status | Depends on |
|---|---|---|---|
| C1 | Controller: `impact()`, `select()`, feasibility guard, stop reasons (+ scenario tests) | ✅ 25 Dec | B1 ✅ |
| C2 | Authorship policies in code: ownership supported / contradicted, D1 aggregation, D2 corroboration | ✅ 25 Dec | B1, B5 |
| C3 | Git ownership heuristics: which signals count, how they are declared | ✅ 25 Dec | A2 |
| C4 | Reactive baseline + persona evaluation (metrics, comparison) | ⬜ | C1, M3 personas |
| C5 | `job_fit` requirement-extraction benchmark | ⬜ | B3 for the LLM contender |

## Decisions waiting for the student
| Id | Question | Claude's suggestion |
|---|---|---|

## Log
- 25 Dec: lab run 7 on the final code (after run 6 showed all silent candidates called Not Author, now 0/6). Then one rule added (an answer that names nothing cannot be correct). Demo and documents updated. 290 tests pass. Lab run 8 on the final code: same results as run 7, RAM measured (3.3 GB).
- 25 Dec: Claude finished C1-C3, B4-B8, A5 and the persona lab alone, as the student asked. Open: C4 baseline comparison, C5 job-fit benchmark.
- 24 Dec: real claim checker built and connected (B7). 175 tests pass, 6 candidates x 2 modes valid and identical twice; GPU run prepared.
- 24 Dec: test set scored once (4B v5 27/35, 0/22 false accusations; keyword 14/35). `brain.py` confirmed on GPU: identical output, 2.0x faster in total (4B).
- 24 Dec: v3/v5 scored on the tuning set (v5: both models 26/27, 0 false accusations). Student froze v5 and chose the 4B as main model. Final test run prepared.
- 23 Dec: `brain.py` built (B3): time limit, saved replies, safe None on any failure, faster JSON writing loop. Tested with a fake model only; GPU check prepared.
- 23 Dec: B2 done: `checks.py` is the last gate for every reply; agrees with the harness on 38 real and fake examples. Levels and Author/Not Author need an answer AND repository evidence (organizers' rule), else null/Inconclusive. Fixed: unusual spaces in an answer made our quote invalid. A5 skeleton done.
- 22 Dec: benchmark 1 built: Qwen3.5 4B vs 9B (Q4_K_M, llama-cpp-python 0.3.25), 62 claims (42 real + 20 written by Claude), 127 tests pass. Run on a Kaggle T4 the same day.
- 22 Dec: student decided when a claim may be called false (rules in PROGRESS.md). New prompt, documentation check, tuning/test split, new score order. 135 tests pass. New prompt run 23 Dec: both models 25/27 on the tuning set.
- 23 Dec: prompt versions v3 (documentation hidden) and v4 (named conflict, full reason) built for an ablation on the tuning claims. 140 tests pass. Waiting for the Kaggle run.
- 14 Dec: A/B/C mode adopted. A1–A3 started in parallel (independent files) and finished: 77 tests pass, all samples valid and deterministic.
- 14 Dec: B1 accepted by the student as a draft (trim/extend during C1).
- 14 Dec: R1 decided by the student: plain rules first, NER only if M3 tests measure leaks. A4 started.
- 14 Dec: A4 done: 104 tests pass.
- 14 Dec: C mode changed by the student: student gives concepts/rules, Claude writes all code. C1 slice 1 impact() done, 115 tests pass.
- 14 Dec: depth rule decided (student's idea, reviewed by an independent agent): deeper question on a shown topic = Tier C; failed topic not re-drilled. 119 tests pass.
