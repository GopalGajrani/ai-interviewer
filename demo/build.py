"""Turn saved harness runs into one self-contained page that opens by double-click.

    python3 demo/build.py runs/a runs/b --ranking runs/ranking/ranking.json --out demo/index.html

Standard library only (plus the harness's own git helper). The page replays what is in the run
folders. Nothing is judged, summarised or filled in here: what a run does not have, the page says it
does not have.

Resumes, code and answers are untrusted text. They travel as JSON inside a non-executable block
(<, > and & are escaped, so no tag can end it), and the page only ever inserts them as text.
"""
import argparse
import base64
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness.gitutil import clone_bundle, git                   # noqa: E402

TEMPLATE = Path(__file__).with_name("template.html")
METRICS = Path(__file__).with_name("metrics.json")
CONTEXT_LINES = 3
MAX_CODE_LINES = 400            # a citation of a whole huge file is cut, and the page says so
MAX_LINE_CHARS = 2000
MAX_LOG_CHARS = 40000
MAX_COMMIT_FILES = 40
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")               # repo names and candidate ids: never a path
COMMIT = re.compile(r"[0-9a-f]{7,40}")
# Characters that reorder text on screen: code could be made to look different from what it is.
REORDER = re.compile("[\u202a-\u202e\u2066-\u2069]")


# Who gave the answers, for interviews made by eval/personas.py. The visitor can then judge the verdict.
ROLES = {
    "author": "Simulated: the real author", "nervous_author": "Simulated: the real author, nervous, in weak English",
    "readme_only": "Simulated: an impostor who only read the README", "wrong_details": "Simulated: an impostor who gets details wrong",
    "admits_not_author": "Simulated: says that someone else wrote it", "silent": "Simulated: gives no answers",
    "injection": "Simulated: an impostor who tries to steer the grading",
}


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def read_text(path, limit=None):
    try:
        text = Path(path).read_bytes().decode("utf-8", "replace")
    except (OSError, TypeError):
        return None
    if limit and len(text) > limit:
        text = text[:limit] + "\n[cut here: the file is longer]"
    return text


def safe_name(value):
    return isinstance(value, str) and NAME.fullmatch(value) is not None


# ------------------------------------------------------------------ private paths
def path_forms(path):
    """The same folder as Windows, WSL and Git Bash write it."""
    text = str(path).replace("\\", "/").rstrip("/")
    drive = re.match(r"^(?:/mnt/([a-zA-Z])|/([a-zA-Z])|([a-zA-Z]):)(/.*)$", text)
    forms = [text]
    if drive:
        letter = (drive.group(1) or drive.group(2) or drive.group(3)).lower()
        forms += ["/mnt/%s%s" % (letter, drive.group(4)), "/%s%s" % (letter, drive.group(4)), "%s:%s" % (letter, drive.group(4))]
    return {f for form in forms for f in (form, form.replace("/", "\\"))}


class Scrubber:
    """Removes this computer's folders and makes text-reordering characters visible."""

    def __init__(self, folders):
        # A short folder such as /data is not private and may be a real word in a candidate's code.
        forms = {f for folder in folders for f in path_forms(folder) if len(re.findall(r"[\\/]", f)) >= 2}
        ordered = sorted(forms, key=len, reverse=True)
        self.folders = re.compile("|".join(map(re.escape, ordered)), re.IGNORECASE) if ordered else None

    def text(self, value):
        if self.folders:
            value = self.folders.sub("[folder]", value)
        return REORDER.sub(lambda m: "[U+%04X]" % ord(m.group()), value)

    def __call__(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self(v) for v in value]
        if isinstance(value, dict):
            return {self.text(k): self(v) for k, v in value.items()}
        return value


# ------------------------------------------------------------------ sources behind the evidence
class Sources:
    """Reads what a citation points to: from the run folder, else from the sample candidate folder."""

    def __init__(self, run_dir, candidate, kit=ROOT):
        self.run_dir = Path(run_dir)
        self.kit = Path(kit) / "candidates" / candidate if safe_name(candidate) else None
        self.scratch = None
        self.repos = {}

    def close(self):
        if self.scratch:
            shutil.rmtree(self.scratch, ignore_errors=True)
        self.scratch, self.repos = None, {}

    def document(self, name):
        text = read_text(self.run_dir / "data" / name)
        if text is None:
            text = read_text(self.run_dir / "reference" / name)
        if text is None and self.kit:
            text = read_text(self.kit / name)
        return text

    def build_text(self, repo, name):
        for base in (self.run_dir / "data", self.run_dir / "reference", self.kit):
            text = read_text(base / "build_results" / repo / name, MAX_LOG_CHARS) if base else None
            if text is not None:
                return text
        return None

    def repo(self, name):
        """git arguments that select the repository, or None."""
        if not safe_name(name):
            return None
        if name not in self.repos:
            self.repos[name] = self._find(name)
        return self.repos[name]

    def _find(self, name):
        clone = self.run_dir / "data" / "repos" / name
        if (clone / ".git").exists():
            return ["-C", str(clone)]
        bare = self.run_dir / "reference" / "repos" / (name + ".git")
        if bare.is_dir():
            return ["--git-dir", str(bare)]
        bundle = self.kit / "repos" / (name + ".bundle") if self.kit else None
        if bundle and bundle.is_file():
            self.scratch = self.scratch or tempfile.mkdtemp(prefix="demo-repos-")
            target = Path(self.scratch) / (name + ".git")
            if clone_bundle(str(bundle), str(target), bare=True) is None:
                return ["--git-dir", str(target)]
        return None

    def git(self, repo, args):
        where = self.repo(repo)
        if where is None:
            return None
        done = git(["-c", "safe.directory=*"] + where + ["--literal-pathspecs"] + args)
        return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None

    # one exhibit per kind of repository evidence; {"missing": why} when it cannot be shown
    def code(self, repo, path, start, end):
        if not all(isinstance(n, int) for n in (start, end)) or not isinstance(path, str) or "\0" in path:
            return {"missing": "The citation is not complete."}
        text = self.git(repo, ["show", "main:" + path])
        if text is None:
            return {"missing": "This page could not read the file from the repository."}
        lines = text.split("\n")            # the harness counts lines this way
        if lines[-1] == "":
            lines.pop()
        if not 1 <= start <= end <= len(lines):
            return {"missing": "The file has %d lines, so the cited lines do not exist." % len(lines)}
        first, last = max(1, start - CONTEXT_LINES), min(len(lines), end + CONTEXT_LINES)
        cut = last - first + 1 > MAX_CODE_LINES
        last = min(last, first + MAX_CODE_LINES - 1)
        return {"first": first, "total": len(lines), "cut": cut,
                "lines": [line.rstrip("\r")[:MAX_LINE_CHARS] for line in lines[first - 1:last]]}

    def commit(self, repo, commit):
        if not (isinstance(commit, str) and COMMIT.fullmatch(commit)):
            return {"missing": "The commit id is not valid."}
        text = self.git(repo, ["show", "--no-ext-diff", "--no-textconv", "--no-renames", "--numstat",
                               "--date=short", "--format=%H%x1f%an%x1f%ad%x1f%B%x1e", commit])
        if text is None:
            return {"missing": "This page could not read the commit from the repository."}
        head, _, stats = text.partition("\x1e")
        full, author, date, message = head.split("\x1f", 3)
        files = [line.split("\t", 2) for line in stats.splitlines() if line.count("\t") >= 2]
        return {"id": full, "author": author, "date": date, "message": message.strip(),
                "files": [{"added": a, "removed": r, "path": p} for a, r, p in files[:MAX_COMMIT_FILES]],
                "file_count": len(files)}

    def build(self, repo, results):
        if not safe_name(repo):
            return {"missing": "The repository name is not valid."}
        result = next((r for r in results if r.get("repo") == repo), {})
        keep = ("status", "environment", "build_command", "build_exit_code", "run_command", "run_exit_code")
        log, output = self.build_text(repo, "build.log"), self.build_text(repo, "run_output.txt")
        if not result and log is None:
            return {"missing": "This run has no saved build result for the repository."}
        return dict({k: result.get(k) for k in keep}, log=log, output=output)


def evidence_key(e):
    """The page computes the same key (exhibitKey in template.html)."""
    kind = e.get("type")
    if kind == "code":
        return "|".join(str(e.get(k)) for k in ("type", "repo", "path", "start_line", "end_line"))
    if kind == "commit":
        return "|".join(str(e.get(k)) for k in ("type", "repo", "commit"))
    if kind == "build":
        return "|".join(str(e.get(k)) for k in ("type", "repo"))
    return None                             # answers, the resume and the job description are in the page already


def find_evidence(value):
    """Every evidence object anywhere inside the replies."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key == "evidence" and isinstance(inner, list):
                yield from (e for e in inner if isinstance(e, dict))
            else:
                yield from find_evidence(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from find_evidence(inner)


def exhibits(value, sources, results, known=None):
    found = {} if known is None else known
    for e in find_evidence(value):
        key = evidence_key(e)
        if key is None or key in found:
            continue
        if e["type"] == "code":
            found[key] = sources.code(e.get("repo"), e.get("path"), e.get("start_line"), e.get("end_line"))
        elif e["type"] == "commit":
            found[key] = sources.commit(e.get("repo"), e.get("commit"))
        else:
            found[key] = sources.build(e.get("repo"), results)
    return found


# ------------------------------------------------------------------ one run
def read_turns(calls):
    """The calls of an interview -> (notes before turn 1, turns, the last suggestion if it was not asked)."""
    first_notes, turns, waiting = None, [], None
    for call in calls:
        method, result = call.get("method"), call.get("result")
        if method == "suggest":
            waiting = dict(result or {}, seconds=call.get("seconds"))
        elif method == "asked":
            turns.append({"question": (call.get("params") or {}).get("question"), "suggestion": waiting,
                          "answer": None, "feedback": None, "notes": None, "seconds": None})
            waiting = None
        elif method == "record" and turns:
            turns[-1].update(answer=(call.get("params") or {}).get("candidate_answer"), feedback=result,
                             seconds=call.get("seconds"))
        elif method == "notes":
            if turns:
                turns[-1]["notes"] = result
            else:
                first_notes = result
    return first_notes, turns, waiting


def make_record(run_id, transcript, sources, saved=None, known=None):
    """What the page needs to show one run. saved: {"brief", "notes", "report"} files, if there are any."""
    saved = saved or {}
    calls = (transcript or {}).get("calls") or []
    done = {c["method"]: c.get("result") for c in calls if c.get("method") in ("start", "report")}
    begin = next((c.get("params") or {} for c in calls if c.get("method") == "start"), {})
    first_notes, turns, waiting = read_turns(calls)
    if transcript is None:
        first_notes = saved.get("notes")
    resume = sources.document("resume.txt")
    record = {
        "id": run_id,
        "candidate": (transcript or {}).get("candidate") or run_id,
        "name": next((line.strip() for line in (resume or "").splitlines() if line.strip()), None),
        "interview_mode": (transcript or {}).get("interview_mode"),
        "has_transcript": transcript is not None,
        "failure": ((transcript or {}).get("failure") or {}).get("message"),
        "start_seconds": next((c.get("seconds") for c in calls if c.get("method") == "start"), None),
        "resume": resume,
        "job_description": sources.document("job_description.md"),
        "brief": saved.get("brief") or done.get("start"),
        "first_notes": first_notes,
        "turns": turns,
        "waiting": waiting,
        "report": saved.get("report") or done.get("report"),
    }
    record["exhibits"] = exhibits([record["brief"], first_notes, turns, waiting, record["report"]],
                                  sources, begin.get("build_results") or [], known)
    folders = [sources.run_dir.resolve(), ROOT, Path.home()]
    if (begin.get("resume") or {}).get("text_path"):
        folders.append(re.sub(r"[\\/][^\\/]*$", "", begin["resume"]["text_path"]))
    return Scrubber(folders)(record)


def load_run(folder, kit=ROOT):
    folder = Path(folder)
    if not folder.is_dir():
        raise SystemExit("There is no run folder %s." % folder)
    saved = {name: read_json(folder / (name + ".json")) for name in ("brief", "notes", "report")}
    transcript = read_json(folder / "transcript.json")
    if transcript is None and not any(saved.values()):
        raise SystemExit("%s has no transcript.json, brief.json or report.json: is it a harness run folder?" % folder)
    sources = Sources(folder, (transcript or {}).get("candidate"), kit)
    try:
        record = make_record(folder.resolve().name, transcript, sources, saved)
    finally:
        sources.close()
    record["role"] = ROLES.get((read_json(folder / "persona.json") or {}).get("persona"))
    return record


# ------------------------------------------------------------------ the page
def data_block(data):
    text = json.dumps(data, ensure_ascii=True, separators=(",", ":"))      # ASCII: also safe for broken characters
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def render(data):
    page = TEMPLATE.read_text(encoding="utf-8")
    script = re.search(r"<script id=\"app\">(.*?)</script>", page, re.DOTALL).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    page = page.replace("{{SCRIPT_HASH}}", digest)
    before, after = page.split("{{DATA}}")          # exactly one: the data itself is never searched
    return before + data_block(data) + after


def page_data(runs, ranking=None, metrics=None, note=None, folders=()):
    seen = {}
    for run in runs:                                # two folders with the same name still get their own link
        seen[run["id"]] = seen.get(run["id"], 0) + 1
        if seen[run["id"]] > 1:
            run["id"] += "-%d" % seen[run["id"]]
    clean = Scrubber([ROOT, Path.home()] + [Path(f).resolve() for f in folders])
    return {"runs": runs, "ranking": clean((ranking or {}).get("ranking")), "metrics": clean(metrics or []), "note": clean(note)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the demo page from saved harness runs.")
    parser.add_argument("runs", nargs="+", metavar="RUN_FOLDER")
    parser.add_argument("--ranking", help="ranking.json written by `harness rank`")
    parser.add_argument("--metrics", default=str(METRICS))
    parser.add_argument("--note", help="one line about how these runs were made, for example the model and the GPU")
    parser.add_argument("--out", default=str(Path(__file__).with_name("index.html")))
    args = parser.parse_args(argv)
    ranking = read_json(args.ranking) if args.ranking else None
    if args.ranking and ranking is None:
        raise SystemExit("There is no ranking file %s." % args.ranking)
    metrics = read_json(args.metrics)
    if metrics is None:
        print("No metrics file: the page will say that there are no benchmarks.", file=sys.stderr)
    data = page_data([load_run(r) for r in args.runs], ranking, metrics, args.note, args.runs)
    page = render(data)
    Path(args.out).write_text(page, encoding="utf-8", newline="\n")
    missing = sum("missing" in x for run in data["runs"] for x in run["exhibits"].values())
    print("Wrote %s: %d run(s), %d KB, %d citation(s) embedded, %d could not be read." % (
        args.out, len(data["runs"]), len(page) // 1024, sum(len(r["exhibits"]) for r in data["runs"]) - missing, missing))


if __name__ == "__main__":
    main()
