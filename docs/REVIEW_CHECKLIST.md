# Review checklist

Use this every time Claude creates or changes a file. Nothing is "done" until you have reviewed it.
A commit means: "I checked this and I own it."

## 1. See what changed
- In the app: ask Claude "show me the diff" (red = removed lines, green = added lines).
- Or in a terminal, from the `ai-interviewer` folder:
  - `git status` — which files changed
  - `git diff` — the changes line by line (`git diff <file>` for one file)
- New files do not appear in `git diff` until added; open them directly (click the link in Claude's message).

## 2. Ask these 5 questions
1. **Can I explain it?** What each part does and *why*. If not: ask Claude to explain, or run `/quiz`.
2. **Does it follow the PS?** Check against `REQUIREMENTS_CHECKLIST.md` (limits, evidence rules, no hosted APIs, max 10 questions, no personal questions).
3. **Does it depend on the 6 sample candidates?** It must not: no sample names, repo names or file contents in the logic. The final evaluation uses new candidates.
4. **Anything hard-coded?** Fixed paths, magic numbers without a stated reason (every threshold must be declared and justified in the report's `heuristics`).
5. **Does the harness still pass?** All sample candidates, copilot and AI-only, plus `rank`: exit code 0, no evidence warnings.

## 3. How carefully, by file type
| Type | Examples | Review |
| --- | --- | --- |
| Rule files (steer every session) | `CLAUDE.md`, `.claude/settings.json`, `.claude/hooks/*`, `.claude/skills/*` | Carefully, every time they change |
| System code | `interviewer/*.py`, `eval/*.py` | Every change, line by line |
| Tracking files | `PROGRESS.md`, `REQUIREMENTS_CHECKLIST.md` | Quick skim: is it true? |
| Your own writing | `LEARNING_LOG.md`, `EXPERIMENTS.md`, `RESEARCH.md`, `SOLUTION.md` | Written by you, not Claude |
| Organizers' kit | `harness/`, `schemas/`, `candidates/`, `ranking/`, `examples/`, `kit_docs/` | No review; never modified |

## 4. Then decide
- **Good** → commit with a clear message (`git add <files>` then `git commit -m "..."`).
- **Not sure** → ask Claude to explain, or change one thing yourself to test your understanding.
- **Bad** → `git restore <file>` (back to the last commit) or tell Claude what to fix.
