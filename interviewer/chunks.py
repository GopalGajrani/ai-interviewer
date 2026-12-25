"""Split a repo's files into small line windows ("chunks").

Why: a whole repo does not fit into an LLM prompt, and retrieval works best on
small pieces. Each chunk keeps the REAL line numbers of its file (counted exactly
like the harness, see facts.split_lines), so anything the LLM picks can be turned
into a valid code evidence object without inventing line numbers.
"""

from dataclasses import dataclass

try:                                    # run from the repo root (our tests)
    from interviewer.facts import is_vendored
except ImportError:                     # loaded by the harness
    from facts import is_vendored

# Tunable, NOT measured yet: these are starting guesses. They must be measured
# later (retrieval quality and prompt size vs. latency) and changed if needed.
WINDOW_LINES = 40    # lines per chunk
OVERLAP_LINES = 10   # lines shared by two neighbouring chunks, so code that sits
                     # on a window border is still seen whole in one chunk


@dataclass(frozen=True)
class Chunk:
    repo: str          # repo name used in evidence, e.g. "jotter-api"
    path: str          # file path inside the repo (never an absolute folder path)
    start_line: int    # first line, counted from 1 like the harness
    end_line: int      # last line, inclusive
    text: str          # the lines start_line..end_line joined with "\n"


def _is_repo_relative(path):
    # Paths from facts.read_files come from git and are always relative.
    # This guard makes sure no folder of the machine can leak into a prompt.
    return bool(path) and not path.startswith(("/", "\\")) and ":" not in path.split("/")[0]


def _windows(line_count, window, overlap):
    """(start, end) pairs, 1-based and inclusive, that cover lines 1..line_count."""
    step = window - overlap
    start = 1
    while True:
        end = min(start + window - 1, line_count)
        yield start, end
        if end == line_count:   # the last window ends exactly at the last line
            return
        start += step


def make_chunks(repo_facts, window=WINDOW_LINES, overlap=OVERLAP_LINES):
    """All chunks of the candidate's own files, sorted by path, then start line.

    Skipped: vendored or generated files (facts.is_vendored), empty files, and
    any path that is not repo-relative. Same repo in -> same chunks out.
    """
    if window < 1 or not 0 <= overlap < window:
        raise ValueError("need window >= 1 and 0 <= overlap < window")
    chunks = []
    for path in sorted(repo_facts.files):
        lines = repo_facts.files[path]
        if not lines or is_vendored(path) or not _is_repo_relative(path):
            continue
        for start, end in _windows(len(lines), window, overlap):
            text = "\n".join(lines[start - 1:end])   # line 1 = index 0
            chunks.append(Chunk(repo_facts.name, path, start, end, text))
    return chunks


def numbered(chunk):
    """The chunk with its real line numbers, e.g. "40| code", so an LLM can cite lines."""
    lines = chunk.text.split("\n")
    width = len(str(chunk.end_line))   # right-align so the code columns line up
    return "\n".join(f"{number:>{width}}| {line}"
                     for number, line in enumerate(lines, start=chunk.start_line))


def evidence_ref(chunk):
    """The chunk as a code evidence object (format: kit_docs/REPORT_FORMAT.md)."""
    return {"type": "code", "repo": chunk.repo, "path": chunk.path,
            "start_line": chunk.start_line, "end_line": chunk.end_line}
