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
| A5 | Kaggle notebook skeleton (kit as a dataset, setup cells, last cell `run(MyCopilot())`) | ⬜ | B3 (model/runtime) | |
| A6 | README / PROGRESS upkeep | ongoing | — | |

## B, Collaborative (explain first, then Claude builds)
| Id | Task | Status | Depends on |
|---|---|---|---|
| B1 | State records in `state.py` (Evidence, Finding, Slot, AreaState, ProjectState, RequirementState, Policy, InterviewState) | ✅ accepted as a **draft** 14 Dec: trim parts C1 never reads, add what it misses (not committed) | — |
| B2 | Evidence verification: quotes exact (spaces ignored), code refs exist (`checks.py`) | ⬜ | B1 |
| B3 | Model integration: runtime + model choice, `brain.py` wrapper (temperature 0, cache, timeout → fallback) | ⬜ | concepts 3–10 |
| B4 | Structured LLM outputs: JSON schemas for claim check, judge, question wording | ⬜ | B3 |
| B5 | Evidence update in `record` (LLM output → verified findings → state) | ⬜ | B1, B2, B4 |
| B6 | Retrieval: pick code chunks for a claim or question (BM25 / embeddings) | ⬜ | A3 |

## C, Student-led (student decides the approach and rules; Claude challenges, then writes the code)
| Id | Task | Status | Depends on |
|---|---|---|---|
| C1 | Controller: `impact()`, `select()`, feasibility guard, stop reasons (+ scenario tests) | 🔄 slice 1 `impact()` ✅ (`controller.py`, 16 tests; depth rule + gap guard after review); next: `select()` | B1 ✅ |
| C2 | Authorship policies in code: ownership supported / contradicted, D1 aggregation, D2 corroboration | ⬜ | B1, B5 |
| C3 | Git ownership heuristics: which signals count, how they are declared | ⬜ | A2 |
| C4 | Reactive baseline + persona evaluation (metrics, comparison) | ⬜ | C1, M3 personas |
| C5 | `job_fit` requirement-extraction benchmark | ⬜ | B3 for the LLM contender |

## Decisions waiting for the student
| Id | Question | Claude's suggestion |
|---|---|---|

## Log
- 14 Dec: A/B/C mode adopted. A1–A3 started in parallel (independent files) and finished: 77 tests pass, all samples valid and deterministic.
- 14 Dec: B1 accepted by the student as a draft (trim/extend during C1).
- 14 Dec: R1 decided by the student: plain rules first, NER only if M3 tests measure leaks. A4 started.
- 14 Dec: A4 done: 104 tests pass.
- 14 Dec: C mode changed by the student: student gives concepts/rules, Claude writes all code. C1 slice 1 impact() done, 115 tests pass.
- 14 Dec: depth rule decided (student's idea, reviewed by an independent agent): deeper question on a shown topic = Tier C; failed topic not re-drilled. 119 tests pass.
