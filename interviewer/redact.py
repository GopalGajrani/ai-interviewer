"""Hide the candidate's identity before any text reaches an LLM (plain rules, no model).

PS rule: judge content, not the person. So name, college, location and contact
details are replaced by typed placeholders ([NAME], [COLLEGE], [LOCATION], [EMAIL],
[PHONE], [LINK]) in any text we send to an LLM.

Two steps:
  1. collect_terms(...)  finds identity terms in data we already have: the resume's
     first line (name) and header line (location), the education section (college,
     its town), profile links (user names) and git commit authors.
  2. redact(text, terms) masks emails, phone numbers and links anywhere (regex),
     then replaces every known term: any case, whole word only, longest term first.
     Same input -> same output, and redacting twice changes nothing more.

Example:
    "Anjali from Kozhikode built emberkv"  ->  "[NAME] from [LOCATION] built emberkv"

Whole word here means "a whole token": a term inside an identifier such as a file
path or a repo name ("src/kozhikode/app.py", "kozhikode-metro") is NOT replaced,
because evidence must point at real repo names and paths.

Known limits (plain rules, decision R1):
  - Gender is NOT redacted: pronouns (he/she) are left as they are. Rewriting them
    would change quotes and can break meaning; the LLM prompt must instead tell the
    model to ignore gender.
  - Only names/places we can find are hidden. A college or town written somewhere
    other than the resume header or education section, a nickname, or a name part
    shorter than 3 letters is not caught.
  - A name part that is also a common word ("Will", "Rose") is replaced wherever it
    stands as a whole word, also in normal sentences.
  - A term glued to a word with "-" ("Pune-based") is kept, same as in identifiers.
  - Any 10-13 digit number is treated as a phone number.

Tests: tests/test_redact.py
"""

import re
from dataclasses import dataclass
from functools import lru_cache

try:                                    # run from the repo root (our tests)
    from interviewer.facts import _is_heading
except ImportError:                     # loaded by the harness
    from facts import _is_heading

MIN_PART = 3   # name parts shorter than this ("Al", "K.") are too risky to replace everywhere

# Words that mark an education line segment as an institution name.
INSTITUTION_WORDS = re.compile(
    r"\b(institute|institution|university|college|school|academy|polytechnic|"
    r"vidyalaya|vidyapeeth|vidyapith|vidya|niketan|mandir|gurukul|"
    r"iit|nit|iiit)\b", re.IGNORECASE)

# Lines at the very top that are a document title, not the person's name.
TITLE_LINES = {"resume", "cv", "curriculum vitae", "résumé", "bio-data", "biodata"}

# Link path parts that are not a user name: "linkedin.com/in/<user>".
GENERIC_PATH_PARTS = {"in", "u", "user", "users", "profile", "pub", "people", "@"}

# Last part of a "host.tld/" that is really a file name ("Node.js/Express" is not a link).
FILE_EXTENSIONS = {"js", "ts", "py", "md", "json", "java", "cpp", "hpp", "txt", "html",
                   "css", "go", "rs", "rb", "sh", "yml", "yaml", "c", "h", "cs", "kt",
                   "net", "jsx", "tsx", "toml", "cfg", "ini", "lock", "xml", "sql"}

# ---------------------------------------------------------------------------
# Step 2a: generic masking with regular expressions, anywhere in a text.
# ---------------------------------------------------------------------------
EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A link: "https://..." / "www...." or a bare "host.tld/path" like "github.com/someone".
LINK = re.compile(r"(?:https?://|www\.)\S+"
                  r"|(?<![\w./@-])[a-z0-9-]+(?:\.[a-z0-9-]+)*\.([a-z]{2,})/\S*", re.IGNORECASE)
# A phone number: an optional "+", then digits with spaces, dots, dashes or brackets.
# The digit count (10-13) is checked afterwards, so dates like "2024 - 2028" stay.
PHONE = re.compile(r"(?<![\w.+])\+?\(?\d[\d \t().-]{8,}\d(?![\w.])")
TRAILING = ".,;:)]'\""          # punctuation that ends a sentence, not a link


def _mask_link(m):
    if m.group(1) and m.group(1).lower() in FILE_EXTENSIONS:
        return m.group(0)                          # "Node.js/Express": a name, not a link
    link = m.group(0)
    core = link.rstrip(TRAILING)
    return "[LINK]" + link[len(core):]             # keep the full stop after a link


def _mask_phone(m):
    digits = sum(ch.isdigit() for ch in m.group(0))
    return "[PHONE]" if 10 <= digits <= 13 else m.group(0)


def mask_contacts(text):
    """Emails -> [EMAIL], links -> [LINK], phone numbers -> [PHONE]. Order matters:
    an email contains a host name, so it is masked before links."""
    text = EMAIL.sub("[EMAIL]", text)
    text = LINK.sub(_mask_link, text)
    return PHONE.sub(_mask_phone, text)


# ---------------------------------------------------------------------------
# Step 1: collect identity terms.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Term:
    text: str   # what to find, e.g. "Kozhikode"
    kind: str   # placeholder word: "NAME", "COLLEGE", "LOCATION", "EMAIL", "PHONE", "LINK"


# When the same text is found as two kinds, the first kind in this list wins.
KIND_ORDER = ("NAME", "EMAIL", "PHONE", "LINK", "COLLEGE", "LOCATION")


def _clean(text):
    """Trim spaces and edge punctuation: ' Aizawl (2024)' -> 'Aizawl'."""
    text = re.sub(r"\([^)]*\)", " ", text)          # drop "(2024 - 2028)", "(expected)"
    return " ".join(text.split()).strip(" .,;:|-–—•·")


def _segments(line):
    """Split a header or education line at | • · , ; and spaced dashes."""
    line = re.sub(r"\([^)]*\)", " ", line)          # "(2023 - 2027)" must not be split
    return [_clean(s) for s in re.split(r"[|•·,;]|\s[-–—]\s", line) if _clean(s)]


def _is_place(segment):
    """1-3 capitalised words, no digits: 'Aizawl', 'Tamil Nadu'. Not 'B.Tech in CSE'."""
    words = segment.split()
    return (1 <= len(words) <= 3 and not re.search(r"\d", segment)
            and all(w[:1].isupper() for w in words))


def _has_contact(segment):
    return bool("@" in segment or LINK.search(segment) or PHONE.search(segment))


def _name_terms(name):
    """The full name and each part of at least MIN_PART letters."""
    terms = [Term(name, "NAME")]
    for part in re.split(r"[\s._-]+", name):
        part = part.strip(".,'")
        if len(part) >= MIN_PART:
            terms.append(Term(part, "NAME"))
    return terms


def resume_name(resume_text):
    """The name at the top of the resume, or None."""
    return _name_from_resume(resume_text.splitlines())


def _name_from_resume(lines):
    """The name is the first non-empty line (or its part before '|'), if it looks like one."""
    for line in lines:
        text = line.strip()
        if not text or text.lower().strip(":") in TITLE_LINES:
            continue
        name = _clean(re.split(r"[|•·,]", mask_contacts(text))[0])
        name = re.sub(r"^name\s*:\s*", "", name, flags=re.IGNORECASE)
        words = name.split()
        if 1 <= len(words) <= 5 and not re.search(r"[\d\[\]@/]", name):
            return name
        return None
    return None


def _section(lines, word):
    """Lines under the heading that contains `word`, up to the next heading."""
    out, inside = [], False
    for line in lines:
        if _is_heading(line):
            if inside:
                break
            inside = word in line.lower()
        elif inside:
            out.append(line)
    return out


def handle_from_link(url):
    """The user name in a profile or repo link: 'github.com/some-one/repo' -> 'some-one'."""
    url = re.sub(r"^(?:https?://)?(?:www\.)?", "", url.strip())
    parts = [p for p in url.split("/")[1:] if p and p.lower() not in GENERIC_PATH_PARTS]
    if not parts:
        return None
    handle = parts[0].lstrip("@").rstrip(TRAILING)
    return handle if len(handle) >= MIN_PART else None


def collect_terms(resume_text, repo_urls=(), authors=()):
    """All identity terms we can find, as a sorted tuple of Term (deterministic).

    resume_text: the plain-text resume.
    repo_urls:   the "url" of each repo given to start (they hold the user name).
    authors:     git author names (or emails) of the commits, e.g. [c.author for c in commits].
    """
    lines = resume_text.splitlines()
    terms = []

    name = _name_from_resume(lines)
    if name:
        terms += _name_terms(name)

    # Header: the lines before the first heading. Contacts are found by regex;
    # a remaining short segment of capitalised words is the location.
    header = []
    for line in lines:
        if _is_heading(line):
            break
        header.append(line)
    for line in header:
        for seg in _segments(line):
            if seg == name or _has_contact(seg):
                continue
            if _is_place(seg):
                terms.append(Term(seg, "LOCATION"))

    # Contacts anywhere in the resume, and the user names inside links.
    for m in EMAIL.finditer(resume_text):
        terms.append(Term(m.group(0), "EMAIL"))
    for m in PHONE.finditer(resume_text):
        if 10 <= sum(ch.isdigit() for ch in m.group(0)) <= 13:
            terms.append(Term(m.group(0).strip(), "PHONE"))
    links = [m.group(0).rstrip(TRAILING) for m in LINK.finditer(resume_text)
             if not (m.group(1) and m.group(1).lower() in FILE_EXTENSIONS)]
    for link in links:
        terms.append(Term(link, "LINK"))
    for link in list(links) + list(repo_urls):
        handle = handle_from_link(link)
        if handle:
            terms.append(Term(handle, "NAME"))

    # Education: a segment with an institution word is a college;
    # place-like segments after it on the same line are its town.
    for line in _section(lines, "education"):
        segs = _segments(line)
        for i, seg in enumerate(segs):
            if INSTITUTION_WORDS.search(seg):
                terms.append(Term(seg, "COLLEGE"))
                for after in segs[i + 1:]:
                    if _is_place(after) and not INSTITUTION_WORDS.search(after):
                        terms.append(Term(after, "LOCATION"))

    # Git authors: a name (and its parts) or an email.
    for author in authors:
        author = (author or "").strip()
        if not author:
            continue
        terms += [Term(author, "EMAIL")] if "@" in author else _name_terms(author)

    # Keep one kind per text (case-insensitive), then sort for a stable order.
    best = {}
    for t in terms:
        key = t.text.lower()
        if len(t.text) < MIN_PART:
            continue
        if key not in best or KIND_ORDER.index(t.kind) < KIND_ORDER.index(best[key].kind):
            best[key] = t
    return tuple(sorted(best.values(), key=lambda t: (t.text.lower(), t.kind)))


# ---------------------------------------------------------------------------
# Step 2b: replace the known terms.
# ---------------------------------------------------------------------------
# A term counts only as a whole token: no letter, digit or _ next to it, and not part
# of a path or identifier (no "/", "\", or ".word"/"-word" glued to it). "[" and "]"
# are excluded too, so a placeholder like [LINK] is never matched again (idempotent).
BEFORE = r"(?<![\w/\\\[])(?<!\w[.-])"
AFTER = r"(?![\w/\\\]])(?![.-]\w)"


@lru_cache(maxsize=64)
def _pattern(terms):
    """One regex for all terms, longest first, so 'Anjali Nambiar' wins over 'Anjali'."""
    ordered = sorted({t.text for t in terms}, key=lambda s: (-len(s), s.lower()))
    if not ordered:
        return None, {}
    # Any run of spaces/newlines inside a term may differ in the text.
    alts = [r"\s+".join(re.escape(w) for w in s.split()) for s in ordered]
    pattern = re.compile(BEFORE + "(?:" + "|".join(alts) + ")" + AFTER, re.IGNORECASE)
    kinds = {" ".join(t.text.lower().split()): t.kind for t in terms}
    return pattern, kinds


def redact(text, terms=()):
    """Mask contacts, then replace each known term by its placeholder, e.g. [NAME]."""
    text = mask_contacts(text)
    pattern, kinds = _pattern(tuple(terms))
    if pattern is None:
        return text
    return pattern.sub(lambda m: f"[{kinds[' '.join(m.group(0).lower().split())]}]", text)
