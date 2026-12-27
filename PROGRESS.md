# Progress (session handoff)

Updated at the end of every session with `/wrap`. A new session starts by reading this.

## Timeline
- Submission deadline: **29 Dec 2026** (confirmed). Check-in meet: ~10–12 Dec. Interviews: from ~8 Jan.
- M1 Valid & honest, no LLM ........ 6–12 Dec
- M2 Smart, local LLM ............... 13–18 Dec
- M3 Proven & trustworthy (test lab) 18–24 Dec
- M4 Explained & shipped ............ 24–29 Dec

## Current status
- Milestone: **M4, system finished and measured (25 Dec)**; the student's two documents and the submission are left. Older notes follow.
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
**START HERE (updated 25 Dec, afternoon).** The student asked Claude to finish everything alone (24 Dec) and take the design decisions.
Reasons are in `docs/DECISIONS.md`, numbers in `docs/RESULTS.md`. Last commit: `69504e2`; later changes are not committed yet: documents, demo, `says_something`.
1. DONE: the whole system, tests (290 pass), demo page built from lab run 8 (six interviews for one shared job, with their ranking).
2. DONE: lab run 7 on the final code (`scratch/lab7`): real authors called Not Author 0/12, silent 0/6, attacked called Author 0/6,
   impostors called Author 1/24, 0 invalid replies, 0 late calls. It ran on Kaggle dataset version 7.
3. DONE: after run 7, `says_something` was added (an answer that names nothing cannot be correct; DECISIONS 11b). It changes no code-checked
   answer of run 7. Dataset version 8 holds the final code; submission notebook version 5 ran on it in 208 s, no problems in the replies.
4. Known limits, not fixed on purpose (more tuning on the same six samples would only fit them): attacks can raise a skill level,
   weak English ends more often as Inconclusive. Do not change `interviewer/` without a new lab run.
5. Student: the two written documents, study `docs/DECISIONS.md`, make the submission notebook shareable, submit by 29 Dec.
DONE: lab run 8 (`scratch/lab8`, dataset version 9, final code): RAM 3295 MB, GPU 5267 MB, all 84 briefs and reports byte-identical to run 7,
a bit slower (start max 160 s, record max 11.4 s). Documents, README and demo use run 8. Demo rebuild: `scratch/demo8.sh`.
DONE 26 Dec: checked why a live AI-only interview (candidate_05, author) ended Inconclusive when the lab says Author. Not the GPUs (1 or 2: identical
to the lab). The lab uses a word list without that candidate; the shipped full list gives Inconclusive, identical twice. No code changed.
Live demo: `demo/live_interview.ipynb` (Kaggle: ai-interviewer-live), not in the scheduled commit of 27 Dec.
To submit: the Git repository AND the notebook link. The notebook and its private dataset `ai-interviewer-files` must both be shared.
Optional: baseline comparison (C4), job-fit benchmark (C5), video.

**Older notes, 24 Dec evening.**
1. DONE: test set scored ONCE with frozen v5 (35 claims, `scratch/results_final`). Student predicted 28-30 for the 4B.
   | System | False accusations | Wrongly verified | Too cautious | Accuracy (95% interval) |
   |---|---|---|---|---|
   | keyword | 0/22 | 16/20 | 5/28 | 14/35 = 40% (26-56%) |
   | 4B v5 (main) | 0/22 | 6/20 | 2/28 | 27/35 = 77% (61-88%) |
   | 9B v5 | 2/22 | 5/20 | 2/28 | 26/35 = 74% (58-86%) |
   These claims are now USED: any later change needs new claims for a fair score. Labels: AI-suggested, checked by the student.
   4B errors: q03 q12 q13 q15 q43 q44 q45 q55. Main pattern (q12 q13 q15 q43 q44 q45): the code does what the claim says, but WHO made
   it is not shown (group project, tutorial code). The model is not shown git history or the README.
   Label doubt, told to the student, NOT changed: q43 and q44 are labelled contradicted on comments/metadata only, which their own rule
   calls unverifiable. With that change the 4B would have q43 right (28/35). Report 27/35.
2. DONE: `brain.py` GPU check, 3 prompts per model, output identical every time. Total 53.1 s -> 26.9 s (4B, 2.0x), 75.9 s -> 50.2 s (9B, 1.5x).
   A 3 s limit stopped after 3.2 s.
3. BUILT, not run on a GPU yet: `interviewer/claims.py` (B7), connected in `copilot.start`. Same prompt, format and shown files as v5
   (a test fails if they drift). One call per repo, 420 s for all claims together. Unverifiable without asking the model: no repo, name-only
   match, git problem, repo read only in part. Who committed is a separate brief statement (counts only, no judgement).
   Python test counting was left OUT: it changes the frozen prompt, needs patterns per test framework, and the 4B did not miscount.
   Known limit: a repo over ~31k tokens is "too long", so all its claims are unverifiable. Needs code search (B6) and a student decision.
   Submission notebook now uses the 4B. GPU test: `eval/interviewer_run.ipynb` + `scratch/ai_interviewer.zip` -> `results_interviewer.zip`.
   Then compare set A of claims.csv with the v5 results (should be the same statuses) and read the `start` times.
4. Student decides the `select()` rules: 10 questions, one claim in project A looks false, project B is untouched. What first, when to switch?

Still open: nothing since 14 Dec is committed; the student's hand exercise (`is_documentation` and `license.py`); who wrote the label
notes; the student's own daily 3-line notes. Submission 29 Dec.

**RESUME HERE (22 Dec).** M2 is behind plan (was due 18 Dec); submission is 29 Dec. Student wants nothing cut, and
CV-worthy measured numbers. Kaggle phone verification done; student understands quantisation and the memory sum.
**Rule change (student's decision, 22 Dec): when a claim may be called false.** A false accusation is worse than
"unverifiable". Replaces the older rule that a README "not started" line is enough for `contradicted`.
- `verified`: code proves every part. `contradicted`: code itself conflicts with at least one part (cite it).
- `unverifiable`: everything else, including when a README, to-do or comment is the only evidence, or the claim is
  about something outside the repo or a number it does not measure, and no other part conflicts with code.
- A README may suggest a question, but alone never proves a claim true or false. Don't overuse `unverifiable`.
- Enforced twice: SYSTEM prompt in `bench.py`, and `decide()`: a verdict whose real citations are all documentation
  (.md, .rst, or README/LICENSE/CHANGELOG with any extension) becomes unverifiable. Other .txt files are evidence.
  Known gaps: comments inside code files, and answers that cite a README plus an irrelevant code line.

**Tuning and test sets.** `eval/claim_bench/tuning_ids.txt` freezes the tuning claims; all others are the test set.
Never show the student the models' answers for test claims before they are labelled (`score.py --test` stays locked).
After the test set is scored, the prompt must not change. Both sets share some repos, so say so when reporting.
Labels were AI-assisted and are still being checked by the student: say so with every result.

1. Prompt v1 run done on Kaggle (answers in `scratch/results`): median call 37 s (4B) / 46 s (9B), 5.2 / 7.4 GB,
   0 invented citations. Strict JSON makes writing 3.3x (4B) / 2.2x (9B) slower: needs a fix for the 20 s limit.
   On these old answers the documentation check helped 0 tuning answers and hurt 2 (4B: q33, q34).
2. Prompt v2 run done 23 Dec (answers in `scratch/results_v2`, prompt id d6e09caa). Tuning set, citation check only: both
   models 25/27, 1/19 false accusations (q35), 1/10 wrongly verified (q50), 0 too cautious. v2 fixed the 9B's
   missing citations (3 claims recovered), but its q35 accusation now passes the check. 4B statuses did not change.
   Documentation check: helped 0, hurt 2 (4B q33, q34 cite only the README). It does not catch q35 (README + a test file).
   So the prompt rule about READMEs is not followed reliably.
   **Next: ablation on the tuning claims only (student's decision, 23 Dec).** `bench.py --version v3|v4 --tuning`:
   v3 = documentation files hidden from the model; v4 = v3 + for `contradicted` it must fill in what the claim says and
   what the code does instead (either one empty -> unverifiable) + one full-sentence reason (min 60 characters).
   Built, 140 tests pass, rehearsed with a fake model, not run on a GPU yet. Student: update the Kaggle dataset, import the
   new notebook, Save & Run All, save as `scratch/results_v3v4.zip`.
   **v4 result (23 Dec, `scratch/results_v4`; the old notebook was used, so it ran v4 on all 62 claims and v3 is still missing).**
   Tuning set, all checks: 4B 24/27, 0/19 false accusations, 2/25 too cautious; 9B 25/27, 1/19, 0/25. Both 1/10 wrongly
   verified (q50). q35 is fixed in both models. New problems: 4B left the conflict boxes empty on two correct
   accusations (q21, q41), so our check rejected them (without it: 26/27, 0/19); 9B says the code has p50 but no median
   (q42, false accusation). Reads ~10% fewer tokens; total call time 27% (4B) / 17% (9B) lower than v2.
   v3 not run, so we cannot say which change fixed q35. Do not add a "p50 = median" hint: that would leak an answer.
   Test-set answers for v4 exist in that folder: not scored, not shown.
   **v5 built (23 Dec, 153 tests pass, not run on a GPU yet):** as v4, but the output format has two shapes, so a contradicted
   answer cannot skip the conflict boxes and other answers do not have them. `bench.py run` now requires `--version`, so an old
   notebook stops instead of silently running the newest version. Student: new dataset version + import the new
   notebook (runs v3 and v5 on the tuning claims), save as `scratch/results_v3v5.zip`. Watch for invented conflicts.
   **`interviewer/brain.py` built (23 Dec), not run on a GPU and not connected to `copilot.py` yet.** `Brain.ask()` returns a dict or None,
   never raises, has a time limit (checked every 512 tokens read and every token written) and keeps replies in memory. It has its own
   writing loop: tests the format rules on the most likely token first (should be faster with identical output). GPU check:
   now part of `eval/final_run.ipynb`. Next: real claim checker (B7) = brain + winning prompt + checks.py.
   **v3/v5 result (24 Dec, `scratch/results_v3v5`), tuning set, all checks:**
   v3: both 25/27, 1/19 false accusations (4B q39, whose reason says the claim is true but whose status says contradicted; 9B q35).
   v5: both 26/27, 0/19 false accusations, 0/25 too cautious, 1/10 wrongly verified (q50), 0 invented citations.
   Total for the 12 tuning calls: v2 334 s / 393 s -> v5 238 s / 315 s (4B / 9B).
   Findings: hiding the README fixed q35 for the 4B; the 9B needed the named-conflict rule. The README was NOT the cause of the 9B's q42
   mistake (right in v3, wrong in v4, right in v5). Differences are 1-2 claims: not statistically meaningful.
   **DECIDED by the student (24 Dec, before any test score): v5 is frozen; the 4B is the main model (ties with the 9B on tuning, faster, less
   memory); both are reported.** Next run: `eval/final_run.ipynb` = test claims once with v5 + `brain.py` speed check. Student saves
   `results_final.zip` in `scratch`. Then score with `--test`, once. The prompt must not change afterwards.
   Where the time goes (v5, 12 calls): writing 73% (4B) / 69% (9B). Savings to check: faster writing loop; one call per repo (the
   benchmark reads each repo twice, half of all tokens read). JSON is required for our replies to the harness, not inside the model;
   we use it there because its format can be enforced and checked.
   Only if v3/v5 are not enough: ask the model a second time about each accusation (costs time).
   The student opened a results JSON on 23 Dec, after checking the labels: later changes to test labels must be based on
   code and declared.
3. Test-set labels: AI suggested, student says all checked by hand (23 Dec). Notes are in for all 62 claims (every cited file and line
   exists, checked 24 Dec). Do not score `--test` until the prompt is frozen. Score it once.
   Built meanwhile (23 Dec, independent of the results): `interviewer/checks.py` (evidence gate, wired into `copilot.py`) and the
   submission notebook `submission/ai_interviewer.ipynb` (zip: `python3 submission/pack.py`). 150 tests passed; 6 candidates x
   2 modes x 2 passes valid and identical. Next: student's rules for `select()` (first question asked 23 Dec), `brain.py`.
4. Do NOT choose between 4B and 9B yet: the difference is too small. Then build `brain.py`.
4. Grow the claim set towards ~100, with claims from repos other than the 6 samples.
Older plan below (14 Dec).

**Written 14 Dec evening.** The student has done NOTHING on the tasks below yet: when they say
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
- ✅ Kaggle account + phone verification (22 Dec).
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
