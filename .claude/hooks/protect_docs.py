"""PreToolUse hook: stop Claude from writing RESEARCH.md or SOLUTION.md.

The problem statement forbids any AI drafting, rewriting or editing of these two
files. Reading them is allowed. Exit code 2 blocks the tool call and shows the
message to Claude. The student's own edits in an editor are not affected.
"""
import json
import re
import sys

PROTECTED = re.compile(r"(?i)(^|[\\/\s\"'=])(RESEARCH|SOLUTION)\.md\b")
# Shell patterns that write, move or delete files.
WRITES = re.compile(
    r"(?i)(>|\btee\b|\bsed\s+-i|\bperl\s+-[a-z]*i|\bmv\b|\bcp\b|\brm\b|\btouch\b|\btruncate\b|"
    r"set-content|add-content|out-file|new-item|remove-item|move-item|copy-item|clear-content|"
    r"\bopen\(|write_text|\.write\()"
)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {}) or {}
    blocked = False
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        blocked = bool(PROTECTED.search(" " + path))
    elif tool in ("Bash", "PowerShell"):
        command = str(inp.get("command") or "")
        blocked = bool(PROTECTED.search(" " + command)) and bool(WRITES.search(command))
    if blocked:
        sys.stderr.write(
            "Blocked: RESEARCH.md and SOLUTION.md must be written by the student alone "
            "(IICPC rule: no AI drafting or editing). Answer their question in chat instead.\n"
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
