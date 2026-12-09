# Progress (session handoff)

Updated at the end of every session with `/wrap`. A new session starts by reading this.

## Timeline
- Submission deadline: **29 Dec 2026** (confirmed). Check-in meet: ~10–12 Dec. Interviews: from ~8 Jan.
- M1 Valid & honest, no LLM ........ 6–12 Dec
- M2 Smart, local LLM ............... 13–18 Dec
- M3 Proven & trustworthy (test lab) 18–24 Dec
- M4 Explained & shipped ............ 24–29 Dec

## Current status
- Milestone: **M1, step 3 (`facts.py`): slices 1 and 2 done**, slice 3 next. Overall ~22%. M1 is tight: 3 steps left by 12 Dec.
- Pipeline: ✅ read resume → ✅ read code → ⬜ check claims → ⬜ connect to harness (`copilot.py`) → ⬜ questions → ⬜ judge answers → ⬜ report
- GitHub: private repo `GopalGajrani/ai-interviewer`, branch `main`, everything pushed. Last commit `03accb3`.
- Built so far:
  - `interviewer/facts.py` slice 1: finds resume projects (heading check by section words, blocks, claims kept word for word, nothing dropped silently), unique names, matches repos by link then name (`match` = "link"/"name"), each repo once.
  - `interviewer/facts.py` slice 2: `_git` (safe.directory, read-only, never crashes → `problems`), `split_lines` (harness line counting), `read_files` (+ `skipped` list with reasons; MAX_FILE_BYTES=300000), `read_commits` (oldest first, sizes), `read_build`, `read_repo` → `RepoFacts`.
  - `tests/test_facts.py`: 24 tests, all pass (`python3 -m unittest discover -s tests -v` in WSL).
  - `README.md` (Claude maintains it), setup files, `/quiz`, `/wrap`, protect-docs hook.
- Harness cannot run our system yet (no `copilot.py`). Organizers' example still passes (`runs/wsl-*`).
- Student understands: the 7-call flow; repo proves claims, interview proves authorship; Python reads/selects/checks, LLM interprets selected pieces, Python decides; missing ≠ contradicted; git history is a hint, not proof; build vs run.

## Next step (in order)
1. **Slice 3: check claims** (verified / contradicted / unverifiable) in `facts.py`, Python-only pass. Rules to build in and test:
   - missing keyword → unverifiable (never contradicted); contradicted needs positive evidence (README "not started/TODO", code doing something else, numbers that disagree, e.g. "95% coverage" vs few tests);
   - a repo with `problems` → unknown, never "empty"; a `match="name"` repo can never give contradicted;
   - ignore vendored/generated code when searching (`node_modules/`, `vendor/`, `dist/`, `*.min.js`);
   - detect prompt-injection text (comments, README, commit messages) as a fact against the candidate, with evidence.
2. Connect to the harness: `interviewer/copilot.py` with the 7 methods, `start` returning a valid brief from facts.py; run all 6 candidates in copilot and ai_only.
3. Simple rule-based questions + report (no LLM) to finish M1.

## How we work (student request, 8 Dec)
Claude drives in small steps. After each step: 3 plain lines (what, why, next) + one genuine professional interview question. Explain meaning, not syntax. Keep messages short.

## Open questions / decisions
- Kaggle account + phone verification (free T4) — student to set up.
- Laptop seems to have an NVIDIA GPU — check in M2 for local model tests.
- Known weakness to revisit in M2: a resume with no projects heading misses projects without a link.

## Session log
- 2026-12-06: Research, track chosen (AI Interviewer), plan approved; project setup, WSL installed, example harness verified in WSL; review routine started.
- 2026-12-07: Transcript walkthrough; baseline commit + private GitHub repo; candidate_04 hand-check (inflated claims, prompt injection); learning log Day 2; README; facts.py slice 1 + 8 review fixes + tests; quizzes (3/5, 3/5).
- 2026-12-08/09: Working mode reset (drive & coach). Python/LLM mechanism explained (dry run on a real claim). facts.py slice 2 (repo files, history, build) + tests (24 pass), committed and pushed. Interview practice on slice 2 design (3.5/4).
