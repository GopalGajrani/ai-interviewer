"""Facts about a candidate, collected by plain Python (no LLM).

Everything here is deterministic: the same files always give the same facts.
Quotes are copied exactly from the source, so they can be used as evidence.

Slice 1: find the projects on the resume and match each one to its repository.

The big picture of this slice, with candidate_04 as the example:

    resume text  --parse_resume_projects-->  [Jotter API, logtally]   (repo still empty)
                 --match_repos----------->   Jotter API -> "jotter-api" (matched by link)
                                             logtally   -> "logtally"   (matched by link)

Design rule: never drop resume text silently. A line we cannot place is kept
as a claim, because a claim we never see is a claim we never check.

Tests: tests/test_facts.py
"""

import re                              # "re" = regular expressions: patterns for searching text
from dataclasses import dataclass, field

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


if __name__ == "__main__":
    # Dev check only (never used by the real system). It runs WITHOUT the harness,
    # so it reads the sample's candidate.json itself.
    #   Run from the repo root:  python3 -m interviewer.facts candidates/candidate_04
    import json
    import os
    import sys

    folder = sys.argv[1]
    meta = json.loads(read_text(os.path.join(folder, "candidate.json")))
    resume = read_text(os.path.join(folder, meta["resume"]["text"]))
    for p in match_repos(parse_resume_projects(resume), meta["repos"]):
        print(f"{p.name!r:28} repo={p.repo!r:20} match={p.match!r:7} claims={len(p.bullets)}")
