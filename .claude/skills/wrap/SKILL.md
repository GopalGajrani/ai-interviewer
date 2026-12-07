---
name: wrap
description: End-of-session handoff. Updates PROGRESS.md so the next session can continue without the old conversation (context management). Use when the user types /wrap or says they are stopping for the day.
---

# Wrap up the session

1. Run the harness check if code changed this session (all candidates that are practical, both modes) and note the result. If the harness cannot run here (no WSL), say so.
2. Update `PROGRESS.md`:
   - "Current status": milestone and step, what was done this session (short bullets, file names).
   - "Next step": the 1–3 concrete next actions, in order.
   - "Open questions / decisions": anything waiting on the student or on IICPC.
   - "Session log": one line with today's date and what happened.
   Keep PROGRESS.md short; replace outdated lines instead of piling up.
3. Tick items in `REQUIREMENTS_CHECKLIST.md` only if verified by a run or test this session.
4. Remind the student to add their own LEARNING_LOG.md / EXPERIMENTS.md entry (do not write it for them).
5. Show `git status` and offer to commit with a clear message (commit only if the student says yes).
6. Tell the student: next time, start a new session in the `ai-interviewer` folder; it will read CLAUDE.md and PROGRESS.md automatically.
