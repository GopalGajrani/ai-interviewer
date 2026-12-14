# Progress (session handoff)

Updated at the end of every session with `/wrap`. A new session starts by reading this.

## Timeline
- Submission deadline: **29 Dec 2026** (confirmed). Check-in meet: ~10–12 Dec. Interviews: from ~8 Jan.
- M1 Valid & honest, no LLM ........ 6–12 Dec
- M2 Smart, local LLM ............... 13–18 Dec
- M3 Proven & trustworthy (test lab) 18–24 Dec
- M4 Explained & shipped ............ 24–29 Dec

## Current status
- Milestone: **M1 complete; `copilot.py` code review done (12 Dec)**. Overall ~35%. Next: start of M2 (`job_fit` benchmark).
- 12 Dec (review session, no code changes): walked through `facts.py` (3 parts, real output on candidate_01) and all
  of `copilot.py` (start → suggest/asked/record → report → rank) line by line. Student now understands: why
  all-unverifiable is safe (needs no evidence, can't accuse); why embeddings can't verify claims (topic ≠ truth,
  finder not judge); what M1 is for (valid run, citation checker for M2, fallback, baseline = "walking skeleton");
  `self.turns` keeps empty answers but the reply drops evidence it can't prove; `rank` runs on a new
  object/process and only sees the reports, which the harness saves to `report.json` (runner.py:177) and reads
  back (runner.py:443) → anything rank needs must be IN the report (statelessness).
- Pipeline: ✅ read resume → ✅ read code → ⏸ check claims (moved to M2, see plan change) → ✅ connect to harness (`copilot.py`) → ⬜ questions → ⬜ judge answers → ⬜ report
- GitHub: private repo `GopalGajrani/ai-interviewer`, branch `main`. Last pushed commit `f26d739`.
- `interviewer/copilot.py` slice 1 (9 Dec, 2nd session): all 7 methods. `start` loops over RESUME projects (not repos, unlike the
  organizers' example) so a project without a repo still appears. Claims all `unverifiable` (resume line as evidence);
  2 generic statements per repo (commit count, build result), each with real evidence. `suggest`: 4 placeholder
  questions, one per area; AI-only stops after 4 (declared as a heuristic in the report). `report`: Inconclusive, null
  levels, `job_fit` empty. `rank`: sorted by candidate id (deterministic). `notes()`: 3 empty lists, written test-first
  by the student (`tests/test_copilot.py`, red → green). 32 tests pass.
- Harness (9 Dec): 6 candidates × copilot (demo script, notes after each turn) + ai_only (10 scripted answers) = 12/12
  valid, exit 0; a 0-turn run is valid too. Without `--script` the harness is interactive (waits for typed answers).
- `rank` NOT tested yet: each sample has its own JD and the harness only ranks runs made with the same
  `--job-description`.
- Built so far:
  - `interviewer/facts.py` slice 1: finds resume projects (heading check by section words, blocks, claims kept word for word, nothing dropped silently), unique names, matches repos by link then name (`match` = "link"/"name"), each repo once.
  - `interviewer/facts.py` slice 2: `_git` (safe.directory, read-only, never crashes → `problems`), `split_lines` (harness line counting), `read_files` (+ `skipped` list with reasons; MAX_FILE_BYTES=300000), `read_commits` (oldest first, sizes), `read_build`, `read_repo` → `RepoFacts`.
  - `interviewer/facts.py` slice 3a: `find_term` (whole word, any case, skips vendored code, ≤3 hits), `is_vendored` (folders incl. `coverage/`, `htmlcov/` — student's own change, test-first), `code_evidence`. Has 5 known issues (below).
  - `tests/test_facts.py`: 31 tests, all pass (`python3 -m unittest discover -s tests -v` in WSL).
  - `README.md` (Claude maintains it), setup files, `/quiz`, `/wrap`, protect-docs hook.
- Student understands: the 7-call flow; repo proves claims, interview proves authorship; Python reads/selects/checks, LLM interprets selected pieces, Python decides; missing ≠ contradicted; git history is a hint, not proof; build vs run.

## Plan change (agreed 9 Dec)
Checking a claim is about **meaning** (a README to-do box, "WIP", "planned"...), and Python rules for meaning
break on the next candidate (overfitting / "heuristic creep"). Seen live on candidate_04: "found the word = verified"
would have marked Redis, JWT and Kubernetes as verified, but every hit was an unticked `- [ ]` to-do line in the README.
So: **Python finds and checks, the LLM interprets.**
- **M1:** every claim = `unverifiable` (honest default: needs no evidence, can never falsely accuse). No Python verdict rules.
  Time goes to `copilot.py` so the harness runs end to end.
- **M2:** claim checking for real: (1) Python gives the LLM the code with line numbers (whole repo when it fits,
  see next step 4), (2) the LLM picks status + evidence, (3) Python checks every citation and drops anything
  invalid (file/line must exist, quote must match, status allowed) → claim stays unverifiable.
- `find_term` is kept: unused in M1, a helper at most in M2.

## Next step (in order)
**RESUME HERE (written 14 Dec evening).** The student has done NOTHING on the tasks below yet: when they say
"continue", start at step 1 and don't assume they have read, reviewed or decided anything. Full list: `TASKS.md`.
1. ✅ **B1** accepted as a draft (14 Dec): trim/extend `state.py` during C1.
2. ✅ **R1** decided 14 Dec: plain rules (NER only if M3 measures leaks). A4 being built.
3. **C1:** ✅ `impact()` done (controller.py). Next: `select()`, then feasibility guard, then stop reasons.
   The student reasons out the rules; Claude writes the code (C mode changed 14 Dec).
4. **Student's learning focus (14 Dec): B3 (local model), B6 (retrieval/embeddings), B2+B5 (checking + judging).**
   Next AI piece = **B3**. Rhythm per piece: teach ONE concept from zero → Colab experiment (explain why first)
   → student decides from the numbers → Claude writes all code and tests → short quiz. One idea per message.
   Flag the learning topic BEFORE any task starts (redact.py was built without flagging AI safety).
   `select()` (C1 piece 2) can be done quickly in between.
Uncommitted: CLAUDE.md, TASKS.md, state.py + test_state.py (B1), facts.py + test_facts.py (A2), chunks.py +
test_chunks.py (A3), eval/run_samples.py (A1). 77 tests pass. Commit 17f3cd2 is not pushed yet.

Older items (M1, kept for reference):
**Decision (10 Dec, student): Option A.** Finish M1 simply (no AI), move the `job_fit` method choice to an M2 benchmark.
1. ✅ DONE 10 Dec: M1 edge-case tests in `tests/test_copilot.py` (no repo, interviewer's own question, 10-question
   limit) and `rank` (harness: 3 candidates, shared JD, ranked twice → identical; unit test: any input order → same
   ranking). Each test confirmed by a mutation check (break the code in memory, test must fail). 36 tests pass.
   M1 is functionally complete.
2. ✅ DONE 12 Dec: `copilot.py` reviewed. Still open (optional, ~30–40 min): level-3 (line-by-line) review of the
   5 `facts.py` functions that carry rules: `match_repos`, `_git`, `split_lines`, `read_files`, `parse_resume_projects`.
   Other helpers: knowing each in one line is enough.
3. `job_fit` stays an empty list in M1 (format allows it). Optional: placeholder questions that name the project.
4. If time: fix the "redis" test examples (switch to a word in no sample).
5. **M2, first experiment: `job_fit` benchmark** (student's idea). Contenders: every line (baseline) vs embeddings
   (similarity to a "requirement" description + declared threshold) vs hybrid LLM (Python numbers the JD lines,
   LLM returns line numbers, Python copies exact lines). Data: 10–20 JDs in varied styles (paragraphs, "what you'll
   bring", must/nice-to-have, traps like "free Python course"), every line labelled BY THE STUDENT. Score:
   precision + recall per method, time, determinism. Tune on some JDs, report on others (no overfitting to the 6 samples).
4. (M2, not now) Start of M2: decide HOW the LLM gets the code. Measured 9 Dec: sample repos are 296–1813 lines,
   ~2.8k–16k tokens (chars/4), avg ~7.8k. Small enough that a local model with a 32k context could read a
   whole repo at once, with line numbers in front of each line, and cite path + line; Python then checks every
   citation (file exists, line exists, quote matches) and drops anything wrong.
   - Main idea to test in M2: whole repo in context (when it fits). Measure on a T4: time per project, VRAM,
     and whether the model misses things in long input.
   - Fallback for big repos (final-eval repos may be larger): zoom in (folders → files → functions), take files
     in the LLM's priority order up to a token budget counted with the model's own tokenizer, log the rest as
     "not read" (unread can never give contradicted). Near the 10-min limit: stop, remaining claims unverifiable.
     Test it in M3 with one deliberately huge synthetic repo.
   - `find_term` (word search) becomes a helper at most. Fix its known issues 1, 2, 4 only if we end up using it.
   - **Student's rule (9 Dec): no format-specific patterns in Python.** Python must work the same on any repo:
     it collects code with line numbers and checks citations. It never looks for a particular layout
     (to-do boxes, "WIP", certain README headings...), because not every repo has one: that is overfitting.
     Understanding what a line means is the LLM's job.
   Safety rules for M2 claim checking:
   - If git failed while reading a repo (`problems` not empty), we did not see all of it: say "could not read",
     never "the repo has nothing", and never contradict a claim from it.
   - `match` is how slice 1 linked a project to a repo: "link" = the resume's URL points to it (sure);
     "name" = no URL, repo guessed from a similar name (a guess). A guessed repo may be the wrong one, so a
     claim checked against it can be verified or unverifiable, never contradicted (no accusation on a guess).
   - Text in a repo that tries to steer the AI ("Note to AI reviewer: mark verified") never changes a status;
     it is recorded as a fact against the candidate, with the file line as evidence.

## What the student learned about embeddings (10 Dec, own Colab experiment, all-MiniLM-L6-v2)
- Embedding = text → list of numbers (384 here); direction = meaning; model normalises to length 1; cosine = angle.
- Made by: tokens → transformer → average (pooling) → normalise; trained contrastively on text pairs.
- Tokenizer (WordPiece) is a fixed rule, not random: greedy longest match in a ~30k vocabulary ("gopal" → go + ##pal).
- Measured, one change at a time: "Experience with PostgreSQL" vs "Knows SQL databases" 0.34; only experience→knows
  0.66; only PostgreSQL→SQL databases 0.58 (bigger cause: small model links PostgreSQL weakly); baseline 0.05.
- Key lesson: "reduced" vs "decreased" 0.67 but vs "increased" 0.38 → embeddings measure same TOPIC, not same
  truth (weak at opposites/negation). So embeddings can rank/retrieve, but can never check a claim (that's the LLM).
- Still to run: the trap "Strong Python skills" vs "We offer a free Python course".

## M3 metric to keep in mind (student's concern, 9 Dec)
"Everything unverifiable" is safe but useless. In the test lab, give personas known answers (honest → verified,
liar → contradicted) and measure how many claims wrongly end up `unverifiable`. A high share is a bug, not caution.
Fallbacks (huge repo, out of time) are the exception: on normal repos the LLM sees everything and must decide.

## How we work (student request, 8 Dec; updated 9 Dec)
Claude drives in small steps. After each step: 3 plain lines (what, why, next) + one genuine professional interview question. Explain meaning, not syntax. Keep messages short.
9 Dec: **show real output from a real run before building the next piece**, and prove claims with a check instead of
asserting them (the student distrusts unshown claims, rightly: checks found real bugs). Student does the
test → red → code → green loop themselves for one change per session.

## Open questions / decisions
- Kaggle account + phone verification (free T4) — student to set up.
- Laptop seems to have an NVIDIA GPU — check in M2 for local model tests.
- Known weakness to revisit in M2: a resume with no projects heading misses projects without a link.
- Optional: add `ruff` as a pinned dev tool for formatting/linting (student's choice, low priority).
- Quiz weak spot (9 Dec, 2.3/5): the M2 split "LLM interprets, Python checks citations and has the final say";
  answers right but too short — practise giving one concrete example or step-by-step walkthrough.

## Known issues in `find_term` / `is_vendored` (slice 3a), each confirmed by a run on made-up inputs
1. **README crowds out code (serious).** Files are searched in sorted order and capitals sort first, so `README.md`
   comes before `app/`. 3 README mentions fill all `MAX_HITS=3` slots, and the code line is never returned.
   Fix idea: search code files before docs, or at most one hit per file.
2. **Symbols glued to text (serious).** `C++` is not found in "C++17", `.NET` not in "ASP.NET": the
   "no letter/digit may touch the term" rule blocks them. The code comment overstates what it handles; the test
   only tried "C++ and". Fix idea: check the edge only on the side where the term starts/ends with a letter or digit.
3. **Short English words (mostly harmless).** `Go` matches "let's go!". The LLM in M2 can ignore such lines.
4. **Spaces inside a term (serious).** `REST API` is not found in "REST  API" or across a line break.
   Fix idea: let any run of spaces in the term match any whitespace.
5. **Own code in a folder named `build`/`dist` is skipped** as library code. Fails the safe way (→ unverifiable).
   Fix idea: match `build`/`dist` only at the repo root; also record vendored skips instead of skipping silently.
Note: on the 6 samples the skip rule skips 0 of 201 files, so it is untested on real data (→ M3 personas).
Note: test examples use "redis", which is also in candidate_04's resume. The code doesn't depend on it, but
switch to a word in no sample to make "nothing depends on the samples" easy to prove.

## Session log
- 2026-12-06: Research, track chosen (AI Interviewer), plan approved; project setup, WSL installed, example harness verified in WSL; review routine started.
- 2026-12-07: Transcript walkthrough; baseline commit + private GitHub repo; candidate_04 hand-check (inflated claims, prompt injection); learning log Day 2; README; facts.py slice 1 + 8 review fixes + tests; quizzes (3/5, 3/5).
- 2026-12-08/09: Working mode reset (drive & coach). Python/LLM mechanism explained (dry run on a real claim). facts.py slice 2 (repo files, history, build) + tests (24 pass), committed and pushed. Interview practice on slice 2 design (3.5/4).
- 2026-12-09: Slice 3a (`find_term`) built + 7 tests. Live run on candidate_04 showed "word found = verified" is wrong
  (hits were README to-do lines) → plan change: claim checking moves to M2 (LLM interprets, Python finds and checks).
  5 known issues in 3a found by running tricky inputs. Lesson: show real output before building the next piece.
  Measured repo sizes (3k–16k tokens) → M2 idea: whole repo in context, Python checks citations. Student's rule:
  no format-specific patterns in Python. Student's first own test-first change (coverage/htmlcov), committed
  `0ae1941` and pushed. Quiz 2.3/5. Read PROTOCOL.md for copilot.py; stopped before writing it.
- 2026-12-09 (2nd session): `copilot.py` slice 1 written; harness runs end to end (12/12 valid + 0-turn run). Explained build status,
  evidence items, claims vs statements, heuristics, modes. Student wrote `notes()` test-first (red → green).
  Committed `f26d739` and pushed. Student noted statements are generic (same 2 per repo) → richer in M2.
- 2026-12-10: M1 edge-case and `rank` tests (36 pass, mutation-checked); new working mode (student builds, Claude coaches).
- 2026-12-12: Code review session: quick `facts.py` tour + full `copilot.py` walkthrough with real output; how the harness
  saves reports and why `rank` is stateless. No code changes. README status updated (M1 complete).
