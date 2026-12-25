"""Facts about a candidate, collected by plain Python (no LLM).

Everything here is deterministic: the same files always give the same facts.
Quotes are copied exactly from the source, so they can be used as evidence.

Slice 1: find the projects on the resume and match each one to its repository.
Slice 2: read each repository: its files (with line numbers), its commit history
         and its build result.
Slice 3a: search the candidate's own code (not vendored code) for a term,
          giving real line numbers that can become evidence.

The big picture of slice 1, with candidate_04 as the example:

    resume text  --parse_resume_projects-->  [Jotter API, logtally]   (repo still empty)
                 --match_repos----------->   Jotter API -> "jotter-api" (matched by link)
                                             logtally   -> "logtally"   (matched by link)

Design rule: never drop resume text silently. A line we cannot place is kept
as a claim, because a claim we never see is a claim we never check.

Tests: tests/test_facts.py
"""

import os
import re                              # "re" = regular expressions: patterns for searching text
import statistics                      # median of the gaps between commits
import subprocess                      # runs other programs (here: git) from Python
from dataclasses import dataclass, field
from datetime import datetime

# ---------------------------------------------------------------------------
# Text patterns (regular expressions).
# A pattern describes what a piece of text looks like, so Python can find it.
# ---------------------------------------------------------------------------

# A claim line with a bullet sign: "- text", "* text", "• text", or numbered "1. text" / "2) text".
#   "- Built a REST API"     -> bullet
#   "1. Alpha-beta search"   -> bullet
#   "Jotter API - REST API"  -> not a bullet (the "-" is not at the start)
BULLET = re.compile(r"^\s*(?:[-*•▪◦]|\d{1,2}[.)])\s+")

# A web link: "http://" or "https://" followed by any non-space characters.
URL = re.compile(r"https?://\S+")

# Where the project name ends inside a title line: " - ", " – ", " | ", " : " or " (".
#   "Jotter API - REST API for personal notes | Jun 2026"  -> name is "Jotter API"
#   "Tlawng Raft (Jan 2026 - Mar 2026)"                     -> name is "Tlawng Raft"
NAME_END = re.compile(r"\s+[-–—|:]\s+|\s*\(")

# ---------------------------------------------------------------------------
# Section headings.
# A line is a heading only if EVERY word in it is a section word or a filler word,
# and at least one is a section word. So:
#   "PROJECTS", "Academic Projects:", "Positions of Responsibility" -> heading
#   "EMBERKV", "CHESS AI"        -> not a heading (a project in capitals)
#   "Skills Tracker"             -> not a heading ("tracker" is not a section word)
# Earlier versions treated ANY all-capital line as a heading, which ended the
# projects section early when a project name was written in capitals.
# ---------------------------------------------------------------------------
SECTION_WORDS = {
    "projects", "project", "education", "skills", "skill", "experience", "experiences",
    "achievements", "achievement", "activities", "certifications", "certification",
    "publications", "awards", "honors", "honours", "interests", "hobbies", "summary",
    "objective", "coursework", "leadership", "volunteering", "languages", "references",
    "contact", "responsibility", "responsibilities", "extracurricular", "extra-curricular",
    "internships", "internship", "employment", "profile", "courses", "positions",
    "training", "research", "work",
}
FILLER_WORDS = {
    "and", "&", "of", "academic", "personal", "technical", "professional", "key",
    "selected", "other", "relevant", "major", "notable", "side", "course", "college",
}


@dataclass
class ResumeProject:
    name: str                 # short name, e.g. "Jotter API" (unique within the resume)
    title: str                # the whole title line, copied exactly
    url: str | None           # the link of the project, or None if there is none
    bullets: list[str] = field(default_factory=list)  # the claim lines, copied exactly
    repo: str | None = None   # name of the matching repository, or None (no repo found)
    match: str | None = None  # HOW the repo was matched: "link" (strong), "name" (weaker), None
                              # Later rule: a "name" match is weaker evidence, so it may never
                              # make a claim "contradicted" (at most "unverifiable").


def read_text(path):
    """Open a text file and return everything in it as one string."""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def _norm_url(url):
    """Make two spellings of the same link look identical, so they can be compared.

    "https://GitForge.example/someone/weather-bot.git/"  ->  "gitforge.example/someone/weather-bot"
    """
    url = url.strip().rstrip("/.,;)").lower()
    url = re.sub(r"^https?://(www\.)?", "", url)
    return url.removesuffix(".git")


def _slug(text):
    """Keep only small letters and digits: "Jotter API" and "jotter-api" both -> "jotterapi"."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _is_heading(line):
    """True if the line is a section heading like "PROJECTS" or "Academic Projects:"."""
    if not line.strip() or URL.search(line) or BULLET.match(line):
        return False
    words = re.findall(r"[a-z][a-z\-]*|&", line.lower())
    if not words or len(words) > 5:
        return False
    return (any(w in SECTION_WORDS for w in words)
            and all(w in SECTION_WORDS or w in FILLER_WORDS for w in words))


def _projects_section(lines):
    """Return only the lines under the projects heading, up to the next heading.

    If there is no projects heading at all, returns an empty list [].
    """
    start = None                                   # None = "projects heading not found yet"
    for i, line in enumerate(lines):
        if start is None:
            if _is_heading(line) and "project" in line.lower():
                start = i + 1                      # the section starts on the next line
        elif _is_heading(line):
            return lines[start:i]                  # the next heading ends the section
    return lines[start:] if start is not None else []


def _blocks(lines):
    """Split lines into groups ("blocks"), using empty lines as the separator.

    In a resume, one project is usually one block.
    """
    block = []
    for line in lines:
        if line.strip():
            block.append(line)
        elif block:
            yield block
            block = []
    if block:
        yield block


def _title_text(title):
    """The title without its link: "Jotter API — https://forge/jotter-api" -> "Jotter API"."""
    return URL.sub("", title).strip().rstrip("-–—|:(").strip() or title


def _only_link(line, link):
    """True if a line is just a link, maybe with a small label like "GitHub:" or "Repo -"."""
    rest = line.replace(link, "").strip()
    return len(rest.split()) <= 2


def _continues(previous_claim, raw_line):
    """Is this plain line the second half of the previous claim (a wrapped line)?

    Yes if it is indented, starts with a small letter, or the previous claim
    did not finish its sentence. Otherwise it is a new claim.
    """
    return (raw_line[:1].isspace()
            or raw_line.strip()[:1].islower()
            or not previous_claim.rstrip().endswith((".", "!", "?", ";", ":")))


def _parse_block(block):
    """Read one block of lines. Returns (title, url, claims).

    For the block
        Jotter API - REST API for personal notes | Jun 2026 - Jul 2026
        https://gitforge.example/zorosandhu/jotter-api
        - Built a REST API in Python for notes with tags, text search and pagination.
        Deployed on Kubernetes.                     <- plain line: still kept as a claim
    it returns
        title = the first line, url = the link,
        claims = ["Built a REST API ...", "Deployed on Kubernetes."]
    title is None when the block has only claim lines (see parse_resume_projects).
    """
    title, url, claims = None, None, []
    for raw in block:
        line = raw.strip()
        link = URL.search(line)
        if BULLET.match(raw):
            # "- Built a REST API" -> "Built a REST API" (the bullet sign is removed)
            claims.append(BULLET.sub("", raw).strip())
            continue
        if title is None:
            # The first plain line is the title. It may also carry the link.
            title = line
            if link:
                url = link.group(0)
            continue
        if link and url is None:
            url = link.group(0)
            if _only_link(line, url):
                continue                  # a pure link line is not a claim
        if claims and _continues(claims[-1], raw):
            claims[-1] += " " + line      # glue a wrapped line onto its claim
        else:
            claims.append(line)           # a claim written without a bullet sign
    return title, url, claims


def _make_names_unique(projects):
    """Project names must be unique (organizers' rule).

    A repeated name first falls back to the full title ("Weather Bot (rewrite)"),
    so no information is lost. Only if that is taken too, add a number: "Chess (2)".
    """
    used = set()
    for p in projects:
        if p.name in used:
            full = _title_text(p.title)
            if full not in used:
                p.name = full
            else:
                n = 2
                while f"{p.name} ({n})" in used:
                    n += 1
                p.name = f"{p.name} ({n})"
        used.add(p.name)


def parse_resume_projects(resume_text):
    """Every project in the resume, in the order the resume lists them.

    Steps: resume text -> lines -> projects section -> blocks -> one ResumeProject per block.
    """
    lines = resume_text.splitlines()
    section = _projects_section(lines)
    if section:
        blocks = list(_blocks(section))
    else:
        # Backup: no projects heading. Keep any block that contains a link,
        # because a block with a repo link is probably a project.
        # Known weakness: a project with no link is missed here (to improve in M2).
        blocks = [b for b in _blocks(lines) if any(URL.search(l) for l in b)]

    projects = []
    for block in blocks:
        title, url, claims = _parse_block(block)
        if title is None:
            # A block with only claim lines: an empty line split one project in two.
            # Give the claims to the project above instead of dropping them.
            if projects:
                projects[-1].bullets.extend(claims)
            continue
        name = NAME_END.split(_title_text(title), maxsplit=1)[0].strip() or _title_text(title)
        projects.append(ResumeProject(name=name, title=title, url=url, bullets=claims))

    _make_names_unique(projects)
    return projects


def match_repos(projects, repos):
    """Fill in project.repo and project.match. repos is a list of {"name": ..., "url": ...}.

    Loop A: match by link (exact: the resume contains each repo's url)  -> match = "link"
    Loop B: backup, match by name, for projects loop A left empty        -> match = "name"
    Each repository is given to at most one project (organizers' rule).
    """
    free = {r["name"]: r for r in repos}                 # repos not yet given to a project
    by_url = {_norm_url(r["url"]): r["name"] for r in repos if r.get("url")}

    # Loop A: match by link.
    for p in projects:
        name = by_url.get(_norm_url(p.url)) if p.url else None
        if name in free:
            p.repo, p.match = name, "link"
            del free[name]                               # a repo can be used only once

    # Loop B: match by name, for projects still without a repo.
    for p in projects:
        if p.repo is None:
            for name in sorted(free):                    # sorted = same order every run
                if _slug(name) == _slug(p.name):
                    p.repo, p.match = name, "name"
                    del free[name]
                    break
    # Projects still without a repo: the brief will say repo=null, build_status="unknown".
    return projects


# ===========================================================================
# Slice 2: read each repository.
#
# For candidate_04's "jotter-api" this gives, for example:
#   files["jotter/store.py"][8]  -> '    """All notes live in a dict in memory, ..."""'  (line 9)
#   commits[8]                   -> c6d655a, 2026-06-16, "fix: note ids were reused after a delete"
#   build.status                 -> "success", build.run_ok -> True
#
# Rules: read only (never change the candidate's files), always use
# safe.directory=* (PS rule), and never keep the folder path in the facts,
# so it can never leak into a reply.
# ===========================================================================

# Declared limits (not magic numbers):
MAX_FILE_BYTES = 300_000   # bigger files are almost always generated, minified or data,
                           # not hand-written code; reading them would only cost time.
PATCH_TIMEOUT_S = 3        # a commit is read during the interview, where a reply may take 20 s
GIT_TIMEOUT_S = 60         # one git command may never block start() for long.

# Only these git file kinds are real files. The harness refuses code evidence on
# anything else (symbolic links, submodules), so we do not read them either.
REGULAR_FILE_MODES = ("100644", "100755")


@dataclass
class Commit:
    id: str          # full commit id; evidence may cite it
    author: str      # personal data: must be redacted before any LLM call
    date: str        # author date, e.g. "2026-06-16T20:48:00+05:30"
    message: str     # first line of the message. Untrusted text: data, never instructions.
    files: int       # how many files it changed
    added: int       # lines added
    removed: int     # lines removed


@dataclass
class Build:
    status: str               # "success" or "failure": the BUILD step only (organizers' rule)
    run_ok: bool | None       # did the run step also work? None if it was not run
    build_log: str            # text of the build log
    run_output: str | None    # text of the run output, None if it was not run


@dataclass
class RepoFacts:
    name: str                                  # the repo name evidence uses, e.g. "jotter-api"
    files: dict[str, list[str]]                # path -> its lines (index 0 = line 1)
    skipped: list[str] = field(default_factory=list)   # files not read, and why. Never silent.
    commits: list[Commit] = field(default_factory=list)  # oldest first
    build: Build | None = None
    problems: list[str] = field(default_factory=list)  # anything that went wrong while reading


def _git(repo_path, *args, timeout=GIT_TIMEOUT_S):
    """Run one read-only git command inside a repo. Returns its output, or None if git failed.

    It never raises: one broken repo must not crash the whole interview.
    """
    try:
        result = subprocess.run(
            ["git", "-c", "safe.directory=*", "-C", repo_path, *args],
            capture_output=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", errors="replace")


def split_lines(text):
    """Split a file into lines exactly the way the harness counts them.

    The harness splits at every newline and ignores one empty piece at the very end,
    so "a\\nb\\n" is 2 lines (not 3). We also drop the "\\r" of Windows line endings
    from each line; that changes no line number.
    """
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [line.rstrip("\r") for line in lines]


def read_files(repo_path):
    """Every regular file on the branch main: {path: lines}, plus the list of skipped files."""
    listing = _git(repo_path, "ls-tree", "-r", "-z", "-l", "main")
    if listing is None:
        return {}, [], ["git could not list the files on main"]
    files, skipped = {}, []
    # -z separates entries with a zero byte, so odd file names cannot confuse us.
    # Each entry looks like: "100644 blob <id>     1234\tjotter/store.py"
    for entry in listing.split("\0"):
        if not entry:
            continue
        meta, _tab, path = entry.partition("\t")
        mode, _kind, _blob_id, size = meta.split()
        if mode not in REGULAR_FILE_MODES:
            skipped.append(f"{path}: not a regular file")
            continue
        if int(size) > MAX_FILE_BYTES:
            skipped.append(f"{path}: larger than {MAX_FILE_BYTES} bytes")
            continue
        try:
            with open(os.path.join(repo_path, path), "rb") as f:
                data = f.read()
        except OSError:
            skipped.append(f"{path}: could not be read")
            continue
        if b"\0" in data:
            skipped.append(f"{path}: binary file")   # images, compiled files, ...
            continue
        files[path] = split_lines(data.decode("utf-8", errors="replace"))
    return files, skipped, []


def read_commits(repo_path):
    """The history of main, oldest first, with the size of every commit."""
    # %x00 separates the fields: git allows no zero byte in a name or a message, so no commit can fake one.
    # --numstat adds one line per changed file: "<added>\t<removed>\t<path>".
    log = _git(repo_path, "log", "main", "--reverse", "--no-renames", "--numstat",
               "--format=%x00%H%x00%an%x00%aI%x00%s%x00")
    if log is None:
        return [], ["git could not read the history of main"]
    commits = []
    fields = log.split("\0")[1:]
    for commit_id, author, date, message, stats in zip(*[iter(fields)] * 5):
        try:
            datetime.fromisoformat(date)
        except ValueError:
            date = "1970-01-01T00:00:00+00:00"          # an impossible date in the commit: keep the commit
        files = added = removed = 0
        for line in stats.splitlines():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            files += 1
            # A binary file shows "-" instead of numbers: count the file, not its lines.
            added += int(parts[0]) if parts[0].isdigit() else 0
            removed += int(parts[1]) if parts[1].isdigit() else 0
        commits.append(Commit(commit_id, author, date, message, files, added, removed))
    return commits, []


def read_patch(repo_path, commit_id, limit):
    """What one commit changed, as text lines, cut at `limit` lines. Empty if git failed."""
    patch = _git(repo_path, "show", "--format=", "--no-renames", "--unified=2", "--no-color", "--no-ext-diff", commit_id,
                 timeout=PATCH_TIMEOUT_S)
    return [line[:300] for line in split_lines(patch or "") if not line.startswith(("index ", "--- ", "diff "))][:limit]


def read_build(build_result):
    """The build result of one repo (one entry of start's build_results), or None."""
    if build_result is None:
        return None
    run_code = build_result.get("run_exit_code")
    log_path = build_result.get("build_log_path")
    run_path = build_result.get("run_output_path")
    return Build(
        status=build_result["status"],
        run_ok=None if run_code is None else run_code == 0,
        build_log=read_text(log_path) if log_path else "",
        run_output=read_text(run_path) if run_path else None,
    )


def read_repo(repo, build_results):
    """All facts about one repo. repo is one entry of start's "repos": {name, url, path}."""
    files, skipped, problems = read_files(repo["path"])
    commits, history_problems = read_commits(repo["path"])
    build = next((b for b in build_results if b["repo"] == repo["name"]), None)
    return RepoFacts(
        name=repo["name"], files=files, skipped=skipped, commits=commits,
        build=read_build(build), problems=problems + history_problems,
    )


def history_signals(commits):
    """Raw numbers about a commit history (commits oldest first, as read_commits gives them).

    Only numbers, no meaning: there are NO thresholds and NO verdicts here.
    Deciding what these numbers say about ownership is a separate step (rules.py).
    Author names are never returned, only how many different authors there are,
    because a name is personal data and must not reach an LLM prompt or a reply.

    Example: 3 commits adding 90, 5 and 5 lines over two days ->
        largest_commit_share = 0.9, first_commit_share = 0.9, active_days = 2, ...
    Dates keep the commit's own time zone for "which calendar day";
    gaps and span are measured on the real instants (time zones taken into account).
    """
    count = len(commits)
    if count == 0:
        return {"commit_count": 0, "author_count": 0, "first_date": None, "last_date": None,
                "span_days": None, "active_days": 0, "largest_commit_share": None,
                "first_commit_share": None, "median_gap_hours": None}

    moments = sorted(datetime.fromisoformat(c.date) for c in commits)  # real instants
    total_added = sum(c.added for c in commits)
    share = lambda lines: round(lines / total_added, 3) if total_added else 0.0
    gaps = [(b - a).total_seconds() / 3600 for a, b in zip(moments, moments[1:])]
    return {
        "commit_count": count,
        "author_count": len({c.author for c in commits}),
        "first_date": moments[0].date().isoformat(),
        "last_date": moments[-1].date().isoformat(),
        "span_days": round((moments[-1] - moments[0]).total_seconds() / 86400, 3),
        "active_days": len({datetime.fromisoformat(c.date).date() for c in commits}),
        "largest_commit_share": share(max(c.added for c in commits)),
        "first_commit_share": share(commits[0].added),
        "median_gap_hours": round(statistics.median(gaps), 3) if gaps else None,
    }


# ---------------------------------------------------------------------------
# Slice 3a: search the candidate's own code for a term, with real line numbers.
# ---------------------------------------------------------------------------

# Code the candidate did not write: copied libraries and build output.
# A hit in here proves nothing about the candidate, so we never search it.
VENDORED_DIRS = ("node_modules", "vendor", "third_party", "dist", "build",
                 ".venv", "venv", "site-packages", "__pycache__", "coverage", "htmlcov")
GENERATED_SUFFIXES = (".min.js", ".min.css", ".map", ".lock",
                      "package-lock.json", "yarn.lock", "pnpm-lock.yaml")

MAX_HITS = 3   # evidence should point to a few clear places, not every mention


@dataclass
class Hit:
    path: str    # file inside the repo, e.g. "jotter/store.py"
    line: int    # line number counted from 1, exactly like the harness
    text: str    # the line itself, so a person (or later the LLM) can read it


def is_vendored(path):
    """True if a file is copied or generated code, not the candidate's own."""
    folders = path.split("/")[:-1]
    return (any(f in VENDORED_DIRS for f in folders)
            or path.lower().endswith(GENERATED_SUFFIXES))


def _term_pattern(term):
    # Whole word, any case. We do not use \b because it breaks on terms that
    # end in a symbol, like "C++" or ".NET". Instead: no letter, digit or _
    # may touch the term on either side.
    #   "redis" matches "import redis" and "Redis cache", not "redistribute".
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])",
                      re.IGNORECASE)


def find_term(repo, term, limit=MAX_HITS):
    """Where a term appears in the candidate's own files: the first `limit` hits.

    Files are searched in sorted path order, so the same repo always gives the
    same hits (determinism). Returns [] when the term is missing. Missing means
    "we could not find it", never "the claim is false".
    """
    pattern = _term_pattern(term)
    hits = []
    for path in sorted(repo.files):
        if is_vendored(path):
            continue
        for number, text in enumerate(repo.files[path], start=1):
            if pattern.search(text):
                hits.append(Hit(path, number, text))
                if len(hits) == limit:
                    return hits
    return hits


def code_evidence(repo, hit):
    """One hit as a code evidence object (format: kit_docs/REPORT_FORMAT.md)."""
    return {"type": "code", "repo": repo.name, "path": hit.path,
            "start_line": hit.line, "end_line": hit.line}


if __name__ == "__main__":
    # Dev check only (never used by the real system). It runs WITHOUT the harness,
    # so it reads the sample's candidate.json itself.
    #   Run from the repo root:  python3 -m interviewer.facts candidates/candidate_04
    import json
    import sys
    import tempfile

    folder = sys.argv[1]
    meta = json.loads(read_text(os.path.join(folder, "candidate.json")))
    resume = read_text(os.path.join(folder, meta["resume"]["text"]))
    for p in match_repos(parse_resume_projects(resume), meta["repos"]):
        print(f"{p.name!r:28} repo={p.repo!r:20} match={p.match!r:7} claims={len(p.bullets)}")

    # Slice 2: do by hand what the harness does before start(): clone each bundle
    # into a temporary folder and use the start() key names (..._path).
    builds = [{
        "repo": b["repo"], "status": b["status"], "run_exit_code": b["run_exit_code"],
        "build_log_path": os.path.join(folder, b["build_log"]),
        "run_output_path": os.path.join(folder, b["run_output"]) if b.get("run_output") else None,
    } for b in meta["build_results"]]
    with tempfile.TemporaryDirectory() as tmp:
        for r in meta["repos"]:
            clone = os.path.join(tmp, r["name"])
            subprocess.run(["git", "-c", "safe.directory=*", "clone", "-q",
                            os.path.join(folder, r["bundle"]), clone], check=True)
            facts = read_repo({"name": r["name"], "url": r["url"], "path": clone}, builds)
            lines = sum(len(v) for v in facts.files.values())
            print(f"\n{facts.name}: {len(facts.files)} files, {lines} lines, "
                  f"{len(facts.commits)} commits, build={facts.build.status}, "
                  f"run_ok={facts.build.run_ok}, skipped={facts.skipped}, problems={facts.problems}")
            for c in facts.commits:
                print(f"  {c.id[:7]} {c.date[:10]} +{c.added:<4} -{c.removed:<3} {c.message}")
