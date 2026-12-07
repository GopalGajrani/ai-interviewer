# Progress (session handoff)

Updated at the end of every session with `/wrap`. A new session starts by reading this.

## Timeline
- Submission deadline: **29 Dec 2026** (confirmed by student). Check-in meet: ~10–12 Dec. Interviews: from ~8 Jan.
- M1 Valid & honest, no LLM ........ 6–12 Dec
- M2 Smart, local LLM ............... 13–18 Dec
- M3 Proven & trustworthy (test lab) 18–24 Dec
- M4 Explained & shipped ............ 24–29 Dec

## Current status
- Milestone: **M1, step 1 (setup) done** → next is step 2. Overall ~8%.
- Setup in place:
  - `ai-interviewer/` with the organizers' kit (unchanged), git initialised, **no commits yet**.
  - Our files: CLAUDE.md, REQUIREMENTS_CHECKLIST.md (56 items), PROGRESS.md, LEARNING_LOG.md, EXPERIMENTS.md, docs/REVIEW_CHECKLIST.md, .gitignore, `/quiz` + `/wrap` skills, hook blocking AI edits to RESEARCH.md/SOLUTION.md (8/8 tests passed).
  - WSL Ubuntu-24.04 (Python 3.12.3, git 2.43.0). Organizers' example passes in WSL in copilot, ai_only and rank modes (`runs/wsl-*`).
- Student has reviewed: protect_docs.py (walkthrough done). Remaining review: the other 10 files in the first-commit list.

## Next step (in order)
1. Student finishes reviewing the 11 setup files (docs/REVIEW_CHECKLIST.md), then says "reviewed, commit" → first commit (baseline so diffs work).
2. Walk through `runs/wsl-copilot/transcript.json` together: how the 7 methods talk (start → suggest → asked → record → notes → report).
3. M1 step 2: "be the interviewer by hand" on candidate_04 (clone its 2 bundles; check resume claims — Redis, JWT, Kubernetes, 95% coverage — against code and git history). Student writes notes in LEARNING_LOG.md.

## Open questions / decisions
- Private GitHub repo: create later (needs student's go-ahead and `gh` login).
- Kaggle account + phone verification (free T4) — student to set up.
- Laptop seems to have an NVIDIA GPU (NVIDIA App present) — check in M2 for local model tests.

## Session log
- 2026-12-06: Research, track chosen (AI Interviewer), plan approved; project setup, WSL installed, example harness verified in WSL; review routine started.
