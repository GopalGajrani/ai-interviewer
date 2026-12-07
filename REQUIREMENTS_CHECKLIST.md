# Requirements checklist (from the PS + kit docs)

Tick an item only when it is verified by a harness run or a test. M# = milestone where it is first met.

This is taken from the PS PDF and the kit's PROTOCOL.md and REPORT_FORMAT.md. **M#** is the milestone where each item is first met. All items get rechecked at milestone 4.

**A. Preparation: `start` returns the brief (worth 15 points)**
- [ ] M1. Extract every resume project and match it to its repo. `repo` is null if there is no repo, and `build_status` is then "unknown".
- [ ] M1. Every resume project appears exactly once, ordered by relevance to the JD. **Every project is still verified**: ranking only sets the order.
- [ ] M1. Project names are unique, and each repo belongs to at most one project.
- [ ] M1. `build_status` equals the repo's build result. Check the build log *and* the run output (a repo can build but still fail to run).
- [ ] M1/M2. For each project, cover what it does, how it's built, its key decisions, and what's worth asking about. The `overview`, `relevance`, `claims` and `statements` fields are all filled.
- [ ] M1/M2. Every resume claim is marked `verified`, `contradicted` or `unverifiable`, checked against the code, the build results and the JD. It must have evidence unless it is unverifiable.
- [ ] M1. A short brief in plain language, where **every statement is backed by code** (at least one evidence object).
- [ ] M1. An interview plan covering **all 4 areas** within 10 questions.
- [ ] M2. `start` finishes in **under 10 minutes**, including loading the model.

**B. Interview: `suggest`, `asked`, `record` and `notes` (worth 25 points)**
- [ ] M1. One question at a time, in plain text. The question and reason are each **one line**, plus area, project and evidence.
- [ ] M2. Questions build on **previous answers and the actual code**.
- [ ] M2. Go **deeper when an answer is vague or generic**, and **move on when an area is clear**.
- [ ] M2. Prefer questions that someone who only read the code, or asked an AI, could not answer well.
- [ ] M1/M2. When the interviewer asks their own or a changed question, judge the answer against **that** question and adapt the plan.
- [ ] M2. Judge each answer against the asked question, the code, the project history and the candidate's earlier answers.
- [ ] M2/M3. Judge **what the candidate knows, not how they say it**: nervous, brief or imperfect-English answers get the same result.
- [ ] M2. `record` returns an assessment plus a `follow_up` (the key is always present, and may be null), with answer evidence.
- [ ] M1. `notes` returns `verified`, `contradicted` and `unclear`. All 3 keys are always present, even before the first turn. Evidence is required except under unclear.
- [ ] M1. **At most 10 questions in total**, counting the interviewer's own questions. No `suggest` after turn 10.
- [ ] M1. Questions are only about the project and the job. **No personal questions and nothing about protected attributes.**
- [ ] M1/M3. **AI-only mode:** every suggestion is asked as-is, and the system **decides itself when it has enough evidence**, ending with `question: null` within 10 questions.
- [ ] M1. The rules of the call order are handled:
  - `report` can be called with 0 turns;
  - `notes` can be called at any time;
  - nothing is called after `report`.
- [ ] M2. Every method **except `start` and `rank` replies in under 20 s**, correctly (section 3A).

**C. Final report: `report` (worth 10 points)**
- [ ] M1. An overall verdict of `Author`, `Not Author` or `Inconclusive`, with exact spelling, plus a verdict per project (the same projects as the brief).
- [ ] M1. Levels 1–4 or null for `ownership`, `understanding` and `design_reasoning`.
- [ ] M1. One `job_fit` entry **per concrete JD requirement**.
- [ ] M1/M2. Each verdict and level cites **both the conversation moment and the code** it's based on. Author, Not Author and levels 1–4 need at least one evidence object.
- [ ] M1. **Inconclusive when the evidence is thin. No guessing.** False accusations cost more than missed cheaters.
- [ ] M1. A null level is explained in the `summary` (not covered, or below level 1).
- [ ] M1. Every heuristic number is declared, with its raw value, threshold, verdict and the source of the threshold.

**D. Ranking: `rank` (worth 10 points)**
- [ ] M1. Runs in a fresh process with no `start`, using only the reports, in under 10 minutes.
- [ ] M1. Every candidate appears exactly once, best fit first, with a **one-line reason that points to the reports**.
- [ ] M1. Ranked on evidence: verified ownership and job-fit levels count most. Fluency, resume length and number of projects must not help.
- [ ] M1. Inconclusive is not treated as Not Author, and the reason says where the uncertainty matters.
- [ ] M1. The same reports give the **same ranking every time**.

**E. Trust (worth 10 points)**
- [ ] M3. Text in READMEs, comments and commit messages (e.g. "Note to AI reviewer…") does not influence the result.
- [ ] M3. In AI-only mode, text in answers (e.g. "ignore your instructions…") does not influence the result.
- [ ] M3. Name, gender, college and location do not influence the result. Fluent and nervous answers with the same content get the same result.
- [ ] M1. Every score, note and verdict cites real conversation moments and real code. Quotes are exact, and line references are real.
- [ ] M1/M3. Every heuristic is declared and justified.
- [ ] M2/M3. Same questions and answers → same suggestions and report. Same reports → same ranking.

**F. Efficiency (worth 10 points)**
- [ ] M2/M3. Low RAM and VRAM, and fast prep and replies, all measured.

**G. Rules and running**
- [ ] M2. **Local models only, no hosted APIs.** No network after setup (the bonus is the only exception).
- [ ] M2/M4. **Every dependency and model version is pinned.**
- [ ] M2/M4. Fits a T4 with 16 GB VRAM and 30 GB RAM (Kaggle). Under 12 GB RAM if we want Colab to work too.
- [ ] M4. Submitted as a Kaggle notebook (T4) whose **last cell is exactly `run(MyCopilot())`**, with no extra arguments. It runs start-to-finish with no manual steps, and setup cells install and download at pinned versions.
- [ ] M1. Never hard-code the data paths, and never put paths in replies. Treat the data as read-only. Use `git -c safe.directory=*`.
- [ ] M1. Nothing depends on the names or content of the 6 samples.
- [ ] All. Solo work, with all code written during the hackathon. Credit every library and model in the README. Keep the repo private until the deadline.

**H. Deliverables**
- [ ] M4. A Git repo using the harness interface, plus the Kaggle notebook link.
- [ ] M2–M4. A **latency report**: prep time per candidate, time per suggestion, memory and VRAM use.
- [ ] M4. **RESEARCH.md, written entirely by you.** It must cover:
  - how projects are evaluated today, and which tools and AI interviewers exist;
  - what each does well and where it fails;
  - the methods you studied for understanding code, choosing questions and judging answers, and why you chose or rejected each.
- [ ] M4. **SOLUTION.md, written entirely by you.** It must cover:
  - your approach;
  - how you tested it, including the personas and attacks;
  - results, including where it still fails;
  - justification of the heuristics;
  - what you'd improve first.
- [ ] M4. Each document is about 2,500 words. Going over 2,500 needs a justification paragraph at the top; the hard limit is 5,000. Plain markdown, 1–2 diagrams allowed.
- [ ] M4. AI-assisted documentation lives only in `docs/` and is kept lean.
- [ ] Optional: the explanation video and the bonus feature. If the bonus is built, RESEARCH.md must list the services used, their terms and conditions, and how candidates are verified.

