"""The last gate before a reply leaves our system: every piece of evidence must be real.

A model can invent a line number or a quote that sounds right. So no evidence object is
trusted: each one is looked up in the resume, the job description, the repos or the answers.
Evidence that is not found is dropped, and a verdict that loses its proof falls back to the
safe value: unverifiable, Inconclusive or a null level.

What this cannot do: tell whether real evidence SUPPORTS the statement. That needs meaning,
so it is measured with labelled examples (eval/claim_bench).
"""
import re

SPACES = re.compile(r"[ \t\r\n]+")          # exactly the characters the harness ignores in quotes
COMMIT_ID = re.compile(r"[0-9a-f]{7,40}")
REPOSITORY = ("code", "commit", "build")    # evidence types that point into a repository


def normalize(text):
    """Collapse spaces, tabs and line breaks, and nothing else.

    str.split() also swallows other characters (such as the non-breaking space of pasted
    text), and the quote would then no longer match its source.
    """
    return SPACES.sub(" ", text).strip(" ")


def _visible(value):
    return isinstance(value, str) and re.search(r"\S", value) is not None


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


class EvidenceChecker:

    def __init__(self, resume="", job_description="", repos=()):
        """repos: RepoFacts objects (facts.read_repo)."""
        self.resume = normalize(resume)
        self.job_description = normalize(job_description)
        self.repos = {r.name: r for r in repos}
        self.builds = {r.name: [normalize(t) for t in (r.build.build_log, r.build.run_output) if t]
                       for r in repos if r.build}
        self.answers = {}           # turn -> normalized answer
        self.dropped = []           # (evidence, why): for logs and metrics, never put in a reply

    def add_answer(self, turn, answer):
        self.answers[turn] = normalize(answer)

    # ------------------------------------------------------------ one evidence object
    def problem(self, ref):
        """Why this evidence object is not real, or None if it is."""
        if not isinstance(ref, dict):
            return "not an evidence object"
        kind = ref.get("type")
        if kind in REPOSITORY:
            name = ref.get("repo")
            repo = self.repos.get(name) if isinstance(name, str) else None
            if repo is None:
                return "unknown repository"
            return {"code": self._code, "commit": self._commit, "build": self._build}[kind](ref, repo)
        if kind == "answer":
            if not _integer(ref.get("turn")) or ref["turn"] not in self.answers:
                return "no answer was recorded for this turn"
            return self._quote(ref, [self.answers[ref["turn"]]])
        if kind == "resume":
            return self._quote(ref, [self.resume])
        if kind == "job_description":
            return self._quote(ref, [self.job_description])
        return "unknown evidence type"

    def _quote(self, ref, sources):
        quote = ref.get("quote")
        if not _visible(quote):
            return "empty quote"
        return None if any(normalize(quote) in s for s in sources) else "quote not found in its source"

    def _code(self, ref, repo):
        path, start, end = ref.get("path"), ref.get("start_line"), ref.get("end_line")
        lines = repo.files.get(path) if isinstance(path, str) else None
        if lines is None:
            return "no such file"
        if not (_integer(start) and _integer(end) and 1 <= start <= end <= len(lines)):
            return "no such lines"
        return None

    def _commit(self, ref, repo):
        commit = ref.get("commit")
        if not isinstance(commit, str) or not COMMIT_ID.fullmatch(commit):
            return "not a commit id"
        return None if sum(c.id.startswith(commit) for c in repo.commits) == 1 else "no such commit"

    def _build(self, ref, repo):
        if "quote" not in ref:
            return None if repo.build else "no build result"
        return self._quote(ref, self.builds.get(repo.name, []))

    # ------------------------------------------------------------ lists and replies
    def keep_real(self, refs):
        """The real evidence objects, in order. The others are recorded in self.dropped."""
        real = []
        for ref in refs:
            why = self.problem(ref)
            if why:
                self.dropped.append((ref, why))
            else:
                real.append(ref)
        return real

    def _checked(self, item):
        return dict(item, evidence=self.keep_real(item.get("evidence", [])))

    def _scored(self, item, field, safe):
        """A verdict or a level: the organizers' rule is that it cites the conversation AND the repository."""
        item = self._checked(item)
        kinds = {e["type"] for e in item["evidence"]}
        if item[field] != safe and not ("answer" in kinds and kinds & set(REPOSITORY)):
            item[field] = safe
        return item

    def brief(self, reply):
        projects = []
        for project in reply["projects"]:
            claims = [self._checked(c) for c in project["claims"]]
            for claim in claims:
                if not any(e["type"] in REPOSITORY for e in claim["evidence"]):
                    claim["status"] = "unverifiable"        # only the repository can settle a claim
            statements = [self._checked(s) for s in project["statements"]]
            projects.append(dict(project, claims=claims, statements=[s for s in statements if s["evidence"]]))
        return dict(reply, projects=projects)

    def optional(self, reply):
        """A suggestion or feedback: evidence is optional there."""
        return self._checked(reply) if "evidence" in reply else reply

    def notes(self, reply):
        """A verified or contradicted note that loses its proof becomes an unclear one."""
        out = {"verified": [], "contradicted": [], "unclear": []}
        for group in out:
            for note in map(self._checked, reply[group]):
                out[group if note["evidence"] else "unclear"].append(note)
        return out

    def report(self, reply):
        out = self._scored(reply, "verdict", "Inconclusive")
        out["projects"] = [self._scored(p, "verdict", "Inconclusive") for p in reply["projects"]]
        out["skills"] = {area: self._scored(s, "level", None) for area, s in reply["skills"].items()}
        out["job_fit"] = [self._scored(j, "level", None) for j in reply["job_fit"]]
        return out
