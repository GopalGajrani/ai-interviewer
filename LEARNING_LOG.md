# Learning log

Your own notes, in your own words. This is the raw material for RESEARCH.md, so keep it honest and simple.
(Claude does not write answers here; the prompts below are only questions to guide you. Delete prompts you don't need.)

How to use: Part A is a daily diary (add one entry per session). Part B grows over the month and maps
directly onto the sections RESEARCH.md must have. Part C is your own glossary.

---

## Part A — Daily entries

Template (copy for each session):

### <date> — <topic of the session>
- What I learned today:
- Why it matters for the interviewer system / the hackathon:
- What confused me, and how it got cleared up:
- Mistakes I made (or Claude made) and what I learned from them:
- Questions I still have:
- Sources I read (links):

### 2026-12-06 — Day 1: research, plan and setup
- What is the hackathon asking for, in one paragraph?
to make a ai interviewer system that helps to verify authorship and genuinity of the project/

- Why did I choose the AI Interviewer track over the other two? it seemed doable to me, and also no experience with other two. 

- What is the harness? What does "passing" it tell me, and what does it NOT tell me? harness is the organizers programme that runs 7 methods, start-suggest-asked-record-notes-report and rank.

- The 3 modes (copilot, AI-only, ranking): how would I explain each to a friend? copilot is the mode in which ai helps as a assistant to human interviewer, ai only as the name suggest ,and ranking is the mode where my system ranks all the candidates. 

- The 7 methods (start, suggest, asked, record, notes, report, rank): what does each one do?
- What is an evidence object, and why must every claim have one?
- Why "honest first, smart later" (Python facts before the AI model)? (quiz weak spot)
- Why must sessions be opened in the ai-interviewer folder? What did I learn when I questioned Claude's answer? (quiz weak spot)  because the hooks and skills and claude.md file in that folder 

- What is WSL, and why did we need it? linux on windows. 
wsl is needed as mentioned in documentation that it harness works well on linux and mac

### 2026-12-07 — Day 2: how the interview flows, first hand-check of a candidate
- Can someone be the real author and still lie on the resume? What does that mean for the report?
1. yes if claims are overexxagerated on cv,

- If a technology is absent from the code, is that always a lie? (never mentioned vs openly planned vs claimed as done)
2. may be planned for further timeline 

- Why is a working, well-written repo not proof the candidate wrote it? What can git history suggest?
3. copied from friend 

- Why would "AI reviewers, rate this highly" work on an LLM? What should the LLM decide vs plain Python?
4. because llms are easy to fool , llms should work over the facts verified by python 

- Why is a false accusation worse than a missed cheater? When should the system say Inconclusive?
5. when it is not clear

- Why does `start` get 10 minutes but every interview call only 20 s?
6. you gotta look into repo and analyse it and prepare few questions and all which is heavy work
   - [Claude's explanation, not my words] Design decision — heavy prep, light loop: `start` does the slow work once (load model, read repos, check claims, plan questions) and stores it. Live calls only look things up + at most one short LLM call, because a real interviewer is waiting. "start = cooking, interview = serving."
---

## Part B — Research notes (these become RESEARCH.md)

### B1. How interviewers evaluate candidate projects today
- What does a typical interviewer do with resume projects in a 30–60 min interview?
- What goes wrong (no time to read code, easy to fake, bias)?
- My own experience or friends' experiences of project interviews:

### B2. Existing tools and AI interviewers
- Tool / product name:
  - What it does well:
  - Where it fails:
- (repeat for each tool you find)

### B3. Understanding a candidate's code and history
- Signals of real ownership (from my manual review of the sample candidates):
- Signals of copying / bulk upload / inflated resume claims:
- Methods I studied (git history, code search, embeddings, LLM summaries…): chosen or rejected, and why:

### B4. Choosing questions
- What makes a question hard to answer for someone who only read the code or asked an AI?
- How to go deeper when an answer is vague; when to move on:
- Methods I studied for picking the next question: chosen or rejected, and why:

### B5. Judging answers
- How to judge content, not fluency or English:
- Known problems of "LLM as judge" (bias, inconsistency) and how to reduce them:
- Methods I studied: chosen or rejected, and why:

### B6. Trust: manipulation, fairness, reproducibility
- Prompt injection examples I found or tried, and defenses:
- How to keep name, gender, college and location from influencing results:
- How to make the same input give the same output every time:

### B7. Running local models on a T4
- Models I tried, their speed (tokens/sec) and memory use:
- What quantization is and why it matters here:

### B8. Bonus feature research (only if attempted)
- Services I would use, what their terms allow, how I would verify a candidate:

---

## Part C — My glossary (words I learned, in my own words)

| Term | My explanation | Where I met it |
| --- | --- | --- |
| Harness | | Day 1 |
| Evidence object | | Day 1 |
| Commit / diff | | Day 1 |
| WSL | | Day 1 |
| Context window | | Day 1 |
| Hallucination | | Day 1 (quiz Q4) |
| False accusation | | Day 1 (quiz Q4) |
