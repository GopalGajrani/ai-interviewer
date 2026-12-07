---
name: quiz
description: Quiz the student on the code and concepts from this session, interview-style, so they can defend their work in the IICPC interview. Use when the user types /quiz or asks to be tested.
---

# Quiz

Goal: check the student truly understands what was built, the way an IICPC interviewer would.

1. Look at what changed this session (`git diff`, `git status`, recently edited files in `interviewer/`, and PROGRESS.md). If the user named a file or topic in the arguments, focus on that.
2. Ask **5 questions, one at a time**. Wait for each answer before asking the next. Mix:
   - 1 "what does this do" (level 1),
   - 2 "how does it work / walk me through this function" (level 2),
   - 1 "why did we choose this over an alternative" (level 3, trade-off),
   - 1 "how would you change it if ..." (level 4, new constraint), tied to a PS requirement or limit.
   Point to concrete files and line numbers.
3. After each answer: say what was right, what was missing, and give the short correct explanation in simple language. Judge content, not English.
4. At the end: a score out of 5, the 1–2 weakest spots, and one thing to re-read. Suggest the student adds the weak spot to LEARNING_LOG.md in their own words (do not write it for them).
