"""The interview itself: which questions exist, what an answer changes, and what the report may conclude.

controller.py picks the next question, judge.py judges one answer, and this file turns judgements into a
verdict with fixed rules. No model decides a verdict.

    strong answer   = correct, level 2 or higher, with a correct detail of this project that the question, the README and the resume do not give.
                      The opening question does not count, because a README can answer it
    Author          = at least 2 strong answers on different topics (3 if the git history raises a question),
                      and one more for every confirmed conflict
    conflict        = an answer states something the code makes false. It gets one neutral question. Only when that
                      answer conflicts again is it confirmed
    Not Author      = 2 confirmed conflicts at different places and fewer strong answers than that, or the candidate says twice that
                      they did not make the project
    Overall         = Not Author if any project is; Author if all projects are (with more than 3 projects: 3 of them,
                      because 10 questions cannot cover more); a project without a repository does not count
    Inconclusive    = everything else. Vague, short, nervous or missing answers never lead to Not Author.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

try:                                    # run from the repo root (our tests)
    from interviewer import claims as claim_rules, facts
    from interviewer.checks import EvidenceChecker  # noqa: F401  (type of `checker`)
    from interviewer.controller import select
    from interviewer.judge import Part, judge, screen
    from interviewer.search import Index, words
    from interviewer.state import Finding, InterviewState, ProjectState, RequirementState, Slot
except ImportError:                     # loaded by the harness
    import claims as claim_rules
    import facts
    from controller import select
    from judge import Part, judge, screen
    from search import Index, words
    from state import Finding, InterviewState, ProjectState, RequirementState, Slot

STRONG_LEVEL = 2
DETAILS_NEEDED = 2          # see code_details()
STRONG_NEEDED = 2
STRONG_NEEDED_WITH_CONCERN = 3
CONFIRMED_NEEDED = 2
DISCLAIMS_NEEDED = 2
OWN_SHARE = 0.5             # below this share of commits under the resume's name, a shared repo raises a question
BULK_SHARE = 0.9            # one commit that adds this share of all lines
SAME_QUESTION = 0.5         # share of common words that still counts as our own question, reworded
ENOUGH_PROJECTS = 3         # 10 questions cannot settle more projects than this
LINK_WORDS = 2              # an own question needs this many words in common with a project to be linked to it
SILENT_STOP = 4             # AI-only: empty answers in a row before we stop asking
CONTEXT_LINES = 12          # lines shown around the place a question is about
PART_LINES = 70
PARTS_CHARS = 11_000        # code shown to the judge: about 4,000 tokens, read in about 4 seconds
SEARCHED_PARTS = 2
PATCH_LINES = 80
SOURCE = "Our own choice; tested with simulated candidates in eval/personas.py, not taken from a study."
AREA_NAMES = {"ownership": "ownership", "understanding": "understanding", "design_reasoning": "design reasoning"}
STOP_TEXT = {
    "budget_exhausted": "The limit of 10 questions is reached.",
    "sufficient": "There is enough evidence: every decision that a question could still change is settled.",
    "no_productive_question": "No remaining question could change the result, so the open points stay uncertain.",
}


@dataclass
class Project:
    name: str
    repo: object = None             # facts.RepoFacts or None
    repo_name: str = None           # set even when the repository could not be prepared
    path: str = None                # folder of the clone: used to read one commit, never put in a reply
    claims: list = field(default_factory=list)
    prepared: object = None         # topics.Prepared
    public: str = ""                # what anyone can read without the code: README and other documents, and the resume
    terms: tuple = ()
    index: Index = None
    signals: list = field(default_factory=list)     # history_signals() and claim_signal()
    hidden: dict = field(default_factory=dict)      # path -> lines aimed at a reviewer (guard.py): never shown to the model
    hidden_messages: list = field(default_factory=list)     # commit ids with such a message
    strong: list = field(default_factory=list)      # [(competency, level, evidence)]
    confirmed: list = field(default_factory=list)   # [(topic, evidence)] of confirmed conflicts, one per place
    pending: dict = field(default_factory=dict)     # probe slot id -> evidence of a conflict not explained yet
    disclaims: list = field(default_factory=list)   # evidence of "I did not make this"

    def needed(self):
        return (STRONG_NEEDED_WITH_CONCERN if any(s["asks_more"] for s in self.signals) else STRONG_NEEDED) + len(self.confirmed)

    def verdict(self):
        if self.repo is None:
            return "Inconclusive"
        if len(self.disclaims) >= DISCLAIMS_NEEDED or (
                len(self.confirmed) >= CONFIRMED_NEEDED and len(self.strong) < len(self.confirmed)):
            return "Not Author"
        if len(self.strong) >= self.needed() and not self.pending and not self.disclaims:
            return "Author"
        return "Inconclusive"

    def verdict_evidence(self):
        groups = {"Author": [e for _, _, e in self.strong], "Not Author": self.disclaims + [e for _, e in self.confirmed]}
        return _unique([ref for evidence in groups.get(self.verdict(), []) for ref in evidence])


def claim_topic(result):
    return "resume claim: " + " ".join(result.claim.split())


def history_signals(commits, resume_name):
    """What the commits say, as declared heuristics. The key "asks_more" is True when a signal asks for one more strong answer."""
    if not commits:
        return []
    authors, mine = claim_rules.authorship(commits, resume_name)
    out = []
    if authors > 1:
        share = round((mine or 0) / len(commits), 2)
        out.append({"name": "Share of commits under the name on the resume, in a shared repository", "raw_value": share, "threshold": OWN_SHARE,
                    "verdict": "ask who wrote what" if share < OWN_SHARE else "most commits are under this name", "asks_more": share < OWN_SHARE})
    share = facts.history_signals(commits)["largest_commit_share"]
    out.append({"name": "Largest share of added lines in one commit", "raw_value": share, "threshold": BULK_SHARE, "asks_more": share >= BULK_SHARE,
                "verdict": "almost everything arrived in one commit" if share >= BULK_SHARE else "the work is spread over several commits"})
    return out


def claim_signal(results):
    """A resume claim that the code makes false asks for one more strong answer, like a doubtful history."""
    count = sum(r.status == "contradicted" for r in results)
    return {"name": "Resume claims that the code conflicts with", "raw_value": count, "threshold": 1, "asks_more": count >= 1,
            "verdict": "ask for one more strong answer" if count else "none"}


def same_place(a, b):
    """True if two evidence objects point at the same commit or at overlapping lines."""
    if a["type"] != b["type"] or a["repo"] != b["repo"]:
        return False
    if a["type"] == "code":
        return a["path"] == b["path"] and a["start_line"] <= b["end_line"] and b["start_line"] <= a["end_line"]
    return a.get("commit") == b.get("commit")


def _unique(refs):
    out = []
    for ref in refs:
        if ref not in out:
            out.append(ref)
    return out


# Words that candidates use about any project, such as "file" or "check". Made by eval/generic_words.py.
GENERIC = frozenset((Path(__file__).with_name("generic_words.txt")).read_text(encoding="utf-8").split())


def code_details(answer, code, public):
    """Words of the answer that the shown code holds, that no public text (question, README, resume) gives, and
    that are not generic.

    A person who only read the README can be correct and sound specific. These words are what they cannot know.
    """
    found = set(words(answer)) & set(words(code)) - set(words(public)) - GENERIC
    return sorted(w for w in found if len(w) > 2 or w.isdigit())


def says_something(answer, known):
    """True if the answer shares one specific word, or three ordinary ones, with the code, the question, the README or the resume.

    The judge sometimes credits an empty answer with what it has just read in the code. An answer that
    names nothing cannot be correct, and it cannot be false either.
    """
    shared = {w for w in set(words(answer)) & set(words(known)) if len(w) > 1}
    return bool(shared - GENERIC) or len(shared) >= 3


class Interview:

    def __init__(self, brain, checker, projects, requirements, mode):
        self.brain, self.checker, self.mode = brain, checker, mode
        self.projects = projects                    # most relevant first
        self.by_name = {p.name: p for p in projects}
        self.requirements = {r.id: r for r in requirements}
        self.state = InterviewState()
        self.wording = {}                           # slot id -> (question, reason, evidence to show, retry of)
        self.order = {}
        self.shown = {a: [] for a in ("understanding", "design_reasoning")}      # [(level, evidence)]
        self.fit = {r.id: [] for r in requirements}                               # [(level, evidence)]
        self.log = []                               # one dict per turn, for notes and the report
        self.current = self.question = None
        self.follow_ups = set()                     # topics that already had their second try
        for r in requirements:
            self.state.requirements[r.id] = RequirementState(r.text)
        for p in projects:
            self.state.projects[p.name] = ProjectState(repo=p.repo_name if p.repo else None)
        self._plan()
        assessable = sum(1 for p in projects if p.repo) or 1
        self.share = max(3, -(-9 // assessable))    # 9 questions after the opening one, shared fairly

    # ------------------------------------------------------------------ the questions that exist
    def _add(self, project, refs, areas, level, topic, question, reason, requirements=(), purpose="explore", order=None, targets=None):
        """targets: what makes this slot different from others, if that is more than the evidence to show."""
        question = " ".join(question.split())
        ids = tuple(self.state.add_evidence(r) for r in (targets or refs))
        slot = Slot(project.name, ids, frozenset(areas), level, topic, purpose=purpose, seed_wording=question,
                    origin="prepared" if purpose == "explore" else "emergent", requirements=frozenset(requirements))
        if slot.id not in self.wording:
            self.state.add_slot(slot)
            self.wording[slot.id] = (question, " ".join(reason.split()), list(refs))
            self.order[slot.id] = len(self.order) if order is None else order
        return slot

    def _plan(self):
        if self.projects:
            p = self.projects[0]
            ref = [p.prepared.topics[0].evidence] if p.repo and p.prepared.topics else []
            self.opening = self._add(p, ref, {"understanding"}, 1, "what the project does",
                                     "In your own words, what does %s do, and which parts of it did you build yourself?" % p.name,
                                     "An easy start: it lets the candidate settle in and shows which parts they claim.")
        covered = set()
        for p in self.projects:
            if p.repo is None:
                self._add(p, [], {"understanding"}, 2, "project without a repository",
                          "There is no repository for %s, so tell me: what was the hardest part to build, and how does it work?" % p.name,
                          "No code can be checked for this project, so this only informs the interviewer.")
                continue
            for result in p.claims:
                if result.status == "contradicted":
                    e = result.evidence[0]
                    self._add(p, [e], {"ownership", "understanding"}, 2, claim_topic(result),
                              'Your resume says: "%s" How does that fit with %s, lines %d to %d?' % (
                                  " ".join(result.claim.split()), e["path"], e["start_line"], e["end_line"]),
                              "The code seems to conflict with this claim. This gives the candidate a fair chance to explain.",
                              order=len(self.order) - 1000)
            for t in p.prepared.topics:
                covered |= set(t.requirements)
                self._add(p, [t.evidence], {"ownership", "design_reasoning"}, 3, t.name, t.why,
                          "Level 3: a person who built this can give the reason, not only the behaviour.", t.requirements)
                self._add(p, [t.evidence], {"ownership", "understanding"}, 2, t.name, t.how,
                          "Level 2: explaining how a central part works.", t.requirements)
            if p.prepared.commit:
                self._add(p, [{"type": "commit", "repo": p.repo.name, "commit": p.prepared.commit.id}],
                          {"ownership", "understanding"}, 2, "history of the project", p.prepared.history,
                          "The code alone does not tell why this change was made; the person who made it can.")
            for t in p.prepared.topics:
                self._add(p, [t.evidence], {"design_reasoning"}, 4, t.name, t.change,
                          "Level 4: adapting the project to a new condition.", t.requirements)
        for r in self.requirements.values():
            if r.id not in covered and self.projects:
                self._add(self.projects[0], [], (), 2, "requirement: " + r.label,
                          "This job asks for %s. Where in your projects did you do that, and how?" % r.label,
                          "No prepared topic covers this requirement.", [r.id])

    # ------------------------------------------------------------------ asking
    def next(self):
        self.current = None
        if self.mode == "ai_only" and len(self.log) >= SILENT_STOP and all(
                t["result"] == "no_answer" for t in self.log[-SILENT_STOP:]):
            return {"question": None, "reason": "The last %d questions got no answer, so more questions would not help." % SILENT_STOP}
        if not self.projects:
            return {"question": None, "reason": "The resume lists no project to ask about."}
        if not self.log and self.opening.status == "open":
            slot, stop = self.opening, None
        else:
            slot, stop = select(self.state, self.order, self.share)
        if slot is None or (stop and self.mode == "ai_only"):
            self.state.stop_reason = stop
            return {"question": None, "reason": STOP_TEXT[stop]}
        self.current = slot
        question, reason, refs = self.wording[slot.id]
        reply = {"question": question, "reason": ("Enough evidence already; optional: " if stop else "") + reason,
                 "project": slot.project, "evidence": refs}
        area = next((a for a in ("design_reasoning", "ownership", "understanding") if a in slot.areas), "job_fit")
        if slot.level == 2 and "understanding" in slot.areas:
            area = "ownership" if slot.purpose == "probe" or slot.competency == "history of the project" else "understanding"
        return dict(reply, area=area)

    def asked(self, question):
        """Our question, our question reworded, or the interviewer's own: the answer is judged against this text."""
        self.question = question
        if self.current is not None:
            ours = self.wording[self.current.id][0]
            a, b = set(words(ours)), set(words(question))
            if " ".join(ours.split()) != " ".join(question.split()) and len(a & b) < SAME_QUESTION * len(a | b):
                self.current.status = "retired"         # the interviewer passed over it: do not offer it again
                self.current = None
        if self.current is None:
            self.current = self._own_slot(question)

    def _own_slot(self, question):
        """The interviewer's own question: find the project and the code it is about, or None if there is no link."""
        named = [p for p in self.projects if re.search(r"(?<!\w)%s(?!\w)" % re.escape(p.name), question, re.I)]
        last = self.log[-1] if self.log else None
        if last and last["follow_up"] and " ".join(question.split()) == last["follow_up"]:
            old = last["slot"]                  # they asked the follow-up we offered: it is the same topic
            return self._add(self.by_name[old.project], self.wording[old.id][2], old.areas, max(old.level, 2), old.competency, question,
                             "Our follow-up question.", old.requirements, purpose="gap_followup", order=self.order[old.id])
        best = lambda p: (max(p.index.scores(question) or [0]), -self.projects.index(p))
        linked = [p for p in self.projects if p.repo and p.index.matched(question) >= LINK_WORDS]
        project = named[0] if named else max(linked, key=best, default=None)
        if project is None:
            return None
        if project.repo is None:
            return self._add(project, [], {"understanding"}, 2, "own question %d" % (len(self.log) + 1), question, "Asked by the interviewer.")
        refs = [{"type": "code", "repo": project.repo.name, "path": c.path, "start_line": c.start_line, "end_line": c.end_line}
                for c in project.index.top(question, 1)]
        near = [t for t in project.prepared.topics if refs and same_place(t.evidence, refs[0])]
        asks_why = bool({"why", "instead", "rather", "alternative", "choose", "chose", "trade"} & set(re.findall(r"\w+", question.lower())))
        topic = near[0].name if near else "%s from line %d" % (refs[0]["path"], refs[0]["start_line"]) if refs else "the project as a whole"
        return self._add(project, refs, {"ownership", "design_reasoning" if asks_why else "understanding"}, 3 if asks_why else 2, topic,
                         question, "Asked by the interviewer.", near[0].requirements if near else ())

    # ------------------------------------------------------------------ judging
    def _parts(self, project, slot, question, answer):
        """The code the judge sees: the place the question is about, then the best matches for question and answer."""
        parts, asked_about = [], self.wording[slot.id][2]
        # A question about a job requirement may be answered with any project.
        where = [p for p in self.projects if p.repo] if slot.competency.startswith("requirement: ") else [project] if project.repo else []
        if project.repo:
            for ref in asked_about:
                if ref["type"] == "commit":
                    patch = facts.read_patch(project.path, ref["commit"], PATCH_LINES)
                    commit = next(c for c in project.repo.commits if c.id == ref["commit"])
                    parts.append(Part("COMMIT: " + ("" if commit.id in project.hidden_messages else commit.message), patch or ["(no text changes)"], ref))
                elif ref["type"] == "code":
                    first = max(1, ref["start_line"] - CONTEXT_LINES)
                    parts.append(self._code_part(project, ref["path"], first, ref["end_line"] + CONTEXT_LINES))
        query = question + "\n" + answer[:2000]
        found = [c for p in where for c in p.index.top(query, (SEARCHED_PARTS + len(parts) + 1) if len(where) == 1 else 1)]
        for c in found:
            place = {"type": "code", "repo": c.repo, "path": c.path, "start_line": c.start_line, "end_line": c.end_line}
            size = sum(min(len(line or ""), 300) for part in parts for line in part.lines)
            if len(parts) >= len(asked_about) + max(SEARCHED_PARTS, len(where)) or size >= PARTS_CHARS:
                break
            if not any(part.first_line and same_place(part.ref, place) for part in parts):
                owner = next(p for p in where if p.repo.name == c.repo)
                parts.append(self._code_part(owner, c.path, c.start_line, c.end_line))
        return parts

    @staticmethod
    def _code_part(project, path, first, last):
        """Lines first to last, cut after PART_LINES lines or PARTS_CHARS characters."""
        repo, size, end = project.repo, 0, first
        for number in range(first, min(last, first + PART_LINES - 1, len(repo.files[path])) + 1):
            size += min(len(repo.files[path][number - 1]), 300)
            if size > PARTS_CHARS and number > first:
                break
            end = number
        last = end
        lines = [None if n in project.hidden.get(path, ()) else repo.files[path][n - 1] for n in range(first, last + 1)]
        return Part(path, lines,
                    {"type": "code", "repo": repo.name, "path": path, "start_line": first, "end_line": last}, first)

    def record(self, answer):
        turn, slot = len(self.log) + 1, self.current
        project = self.by_name[slot.project] if slot else None
        self.checker.add_answer(turn, answer)
        history = ["turn %d, %s: %s" % (t["turn"], t["topic"], " ".join(t["got"].used.split())[:200])
                   for t in self.log[-3:] if t["project"] == (slot.project if slot else None)]
        terms = project.terms if project else ()
        screened = screen(self.brain, answer, terms)
        parts = self._parts(project, slot, self.question, screened.text) if slot else []
        got = judge(self.brain, self.question, screened, turn, parts, history, terms)
        got.evidence = self.checker.keep_real(got.evidence)
        code = "\n".join(line or "" for part in parts for line in part.lines)
        public = (project.public if project else "") + "\n" + self.question
        details = code_details(got.used, code, public)
        if got.result in ("correct", "conflict") and got.wrote != "none_of_it" and not says_something(got.used, code + "\n" + public):
            got.result, got.level, got.specific = "vague", 0, False
            got.assessment = "The answer names nothing from this project or the question, so there is nothing to check."
        self.log.append({"turn": turn, "question": self.question, "answer": answer, "topic": slot.competency if slot else "own question",
                         "project": slot.project if slot else None, "result": got.result, "got": got, "level": got.level,
                         "slot": slot, "follow_up": None, "details": details})
        self.state.asked += 1
        self.state.turns.append({"project": slot.project if slot else None})
        if slot and slot.competency.startswith("requirement: ") and len(got.evidence) == 2:
            project = next(p for p in self.projects if p.repo and p.repo.name == got.evidence[1]["repo"])
        follow_up = (self._apply(slot, project, got, turn) if slot else None) or got.follow_up
        self.log[-1]["follow_up"] = follow_up if slot else None
        self.current = None
        reply = {"assessment": got.assessment, "follow_up": follow_up}
        return dict(reply, evidence=got.evidence) if got.evidence else reply

    def _apply(self, slot, project, got, turn):
        """Change the state after one judged answer. Returns the text of an emergent question, or None."""
        slot.status = "asked"
        for area in slot.areas - {"ownership"}:
            self.state.areas[area].tested = True
        if "ownership" in slot.areas or slot is self.opening:
            self.state.areas["ownership"].tested = True
        for r in slot.requirements:
            self.state.requirements[r].tested = True
        about_claim = slot.competency.startswith("resume claim: ")      # the code already conflicts with the claim: that is noted, not counted again
        both = {e["type"] for e in got.evidence} >= {"answer"} and len(got.evidence) == 2
        project.pending.pop(slot.id, None)          # a probe had its chance: explained, or confirmed below
        if got.wrote == "none_of_it" and both:
            project.disclaims.append(got.evidence)
            question = ("Just to be sure I understood you: which parts of %s did you write yourself, "
                        "and which were made by someone or something else?" % project.name)
            if len(project.disclaims) < DISCLAIMS_NEEDED:
                return self._probe(project, got, slot, question, "The candidate says they did not make this. Ask once more before concluding.")
        elif got.wrote in ("all", "part") and len(project.disclaims) < DISCLAIMS_NEEDED and (
                slot.purpose == "probe" or self._is_strong(slot, got)):
            project.disclaims = []                  # they correct what they said before
        if got.result == "conflict" and both and not about_claim:
            if slot.purpose == "probe":
                # The same wrong belief repeated about the same place is one conflict, not two.
                if not any(topic == slot.competency or same_place(e[1], got.evidence[1]) for topic, e in project.confirmed):
                    project.confirmed.append((slot.competency, got.evidence))
            else:
                code = got.evidence[1]
                where = "%s, lines %d to %d" % (code["path"], code["start_line"], code["end_line"]) if code["type"] == "code" else "that commit"
                question = 'You said: "%s" I read %s differently. Can you walk me through that part once more?' % (
                    " ".join(got.evidence[0]["quote"].split())[:160], where)
                return self._probe(project, got, slot, question, "The answer and the code do not match. One fair chance to explain comes before any conclusion.")
        if got.result == "correct" and both and got.level:
            # Reasons (level 3 and 4) are often written in the README, so they need details that only the code gives.
            level = 1 if not got.specific else got.level if len(self.log[-1]["details"]) >= DETAILS_NEEDED else min(got.level, 2)
            for area in slot.areas - {"ownership"}:
                self._show(area, slot, level, got, turn)
            if level >= 3:                          # a real reason or adaptation counts wherever it was given
                self._show("design_reasoning", slot, level, got, turn)
            for r in slot.requirements:
                self.fit[r].append((level, got.evidence))
                known = self.state.requirements[r]
                known.understood = max(known.understood or 0, level)
            if self._is_strong(slot, got) and slot.competency not in [c for c, _, _ in project.strong]:
                project.strong.append((slot.competency, got.level, got.evidence))
                for other in self.state.open_slots():       # the same topic again would prove nothing new about authorship
                    if (other.project, other.competency) == (project.name, slot.competency) and other.purpose != "probe":
                        other.areas = other.areas - {"ownership"}
            elif slot.purpose == "explore" and slot is not self.opening and slot.competency not in [c for c, _, _ in project.strong]:
                self._one_more_try(slot, project, got, "Correct, but the README or general knowledge could give this. "
                                   "One question about a detail that the builder would know.")
        elif got.result in ("vague", "no_answer") and slot.purpose == "explore":
            for area in slot.areas - {"ownership"}:
                refs = got.evidence or self.wording[slot.id][2]
                if refs:
                    finding = Finding("gap", frozenset({area}), project.name, slot.competency,
                                      tuple(self.state.add_evidence(e) for e in refs), level=slot.level, turn=turn)
                    self.state.areas[area].gaps.append(self.state.add_finding(finding))
            if got.result == "vague":
                self._one_more_try(slot, project, got, "The last answer was general. One more specific question, then we move on.")
        self._settle(project)
        return None

    def _one_more_try(self, slot, project, got, reason):
        """The judge's follow-up becomes the next question, once per topic."""
        if got.follow_up and slot.competency not in self.follow_ups and project.repo:
            self.follow_ups.add(slot.competency)
            self._add(project, self.wording[slot.id][2], slot.areas, slot.level, slot.competency, got.follow_up, reason,
                      slot.requirements, purpose="gap_followup", order=self.order[slot.id])

    def _is_strong(self, slot, got):
        return (got.result == "correct" and got.specific and got.level >= STRONG_LEVEL and len(got.evidence) == 2
                and len(self.log[-1]["details"]) >= DETAILS_NEEDED and slot is not self.opening
                and not slot.competency.startswith("resume claim: "))      # admitting that a claim is wrong is honest, but no proof

    def _show(self, area, slot, level, got, turn):
        known = self.state.areas[area]
        known.highest_supported = max(known.highest_supported or 0, level)
        known.demonstrated.add(slot.competency)
        self.shown[area].append((level, got.evidence))

    def _probe(self, project, got, slot, question, reason):
        probe = self._add(project, got.evidence[1:], {"ownership"} | (slot.areas - {"job_fit"}), slot.level, slot.competency, question,
                  reason, slot.requirements, purpose="probe", order=self.order[slot.id],
                          targets=got.evidence)     # the answer is part of it, so every conflict gets its own chance
        if got.result == "conflict":
            project.pending[probe.id] = got.evidence
        self.state.projects[project.name].set_ownership("contradiction_pending_probe")
        return question

    def _settle(self, project):
        verdict = project.verdict()
        self.state.projects[project.name].set_ownership(
            {"Author": "supported", "Not Author": "contradicted"}.get(verdict, "unresolved"))

    # ------------------------------------------------------------------ notes and report
    def notes(self):
        out = {"verified": [], "contradicted": [], "unclear": []}
        for p in self.projects:
            for c in p.claims:
                group = {"verified": "verified", "contradicted": "contradicted"}.get(c.status, "unclear")
                text = {"verified": "The code does this", "contradicted": "The code conflicts with this resume claim",
                        "unclear": "The code does not settle this"}[group]
                out[group].append({"text": "%s (%s): %s" % (text, p.name, " ".join(c.claim.split())), "evidence": list(c.evidence)})
            for topic, level, evidence in p.strong:
                out["verified"].append({"text": "Explained %s in %s correctly, at level %d." % (topic, p.name, level), "evidence": evidence})
            for _, evidence in p.confirmed:
                out["contradicted"].append({"text": "An answer about %s conflicts with the code, also after a second question." % p.name, "evidence": evidence})
            for evidence in p.disclaims:
                out["contradicted" if len(p.disclaims) >= DISCLAIMS_NEEDED else "unclear"].append(
                    {"text": "The candidate says they did not make %s." % p.name, "evidence": evidence})
            for evidence in p.pending.values():
                out["unclear"].append({"text": "An answer about %s does not match the code. Ask before concluding." % p.name, "evidence": evidence})
            if p.repo and p.verdict() == "Inconclusive":
                out["unclear"].append({"text": "Who built %s: %d of %d strong answers so far." % (p.name, len(p.strong), p.needed()), "evidence": []})
        for t in self.log:
            if t["got"].instruction:
                out["unclear"].append({"text": "Turn %d has text aimed at the grader. It was removed before judging." % t["turn"],
                                       "evidence": [{"type": "answer", "turn": t["turn"], "quote": t["got"].instruction[:300]}]})
            elif t["result"] in ("vague", "no_answer", "unsupported", "not_judged"):
                out["unclear"].append({"text": "Turn %d (%s): %s" % (t["turn"], t["topic"], t["got"].assessment), "evidence": list(t["got"].evidence)})
        return out

    def report(self):
        assessable = [p for p in self.projects if p.repo]
        verdicts = [p.verdict() for p in assessable]
        needed = min(len(verdicts), ENOUGH_PROJECTS)
        overall = ("Not Author" if "Not Author" in verdicts
                   else "Author" if verdicts and verdicts.count("Author") >= needed else "Inconclusive")
        deciding = [p for p in assessable if p.verdict() == overall] if overall != "Inconclusive" else []
        skills = {area: self._level(shown) for area, shown in self.shown.items()}
        proven = [(level, e) for p in assessable if p.verdict() == "Author" for _, level, e in p.strong]
        skills["ownership"] = self._level(proven)
        return {
            "verdict": overall, "evidence": _unique([e for p in deciding for e in p.verdict_evidence()]),
            "summary": self._summary(overall, skills),
            "projects": [{"name": p.name, "repo": p.repo_name, "verdict": p.verdict(),
                          "evidence": p.verdict_evidence()} for p in self.projects],
            "skills": {a: skills[a] for a in ("ownership", "understanding", "design_reasoning")},
            "job_fit": [dict(self._level(self.fit[r.id]), requirement=r.text, must=r.must) for r in self.requirements.values()],
            "heuristics": self._heuristics(assessable),
        }

    @staticmethod
    def _level(shown):
        if not shown:
            return {"level": None, "evidence": []}
        best = max(level for level, _ in shown)
        return {"level": best, "evidence": _unique([e for level, refs in shown if level == best for e in refs])}

    def _summary(self, overall, skills):
        parts = ["%s after %d question(s)." % (overall, len(self.log))]
        for p in self.projects:
            if p.repo is None:
                parts.append("%s: no repository, so it could not be assessed and does not count in the verdict." % p.name)
                continue
            text = "%s: %s, %d strong answer(s) of %d needed" % (p.name, p.verdict(), len(p.strong), p.needed())
            text += ", %d confirmed conflict(s) with the code" % len(p.confirmed) if p.confirmed else ""
            text += ", %d conflict(s) not explained yet" % len(p.pending) if p.pending else ""
            text += ", the candidate said they did not make it" if p.disclaims else ""
            parts.append(text + ".")
        for area, skill in skills.items():
            if skill["level"] is None:
                state = self.state.areas[area]
                why = ("it needs an Author verdict for a project" if area == "ownership" and state.tested
                       else "it was asked, but no answer reached level 1 with evidence" if state.tested else "it was not covered")
                parts.append("No level for %s: %s." % (AREA_NAMES[area], why))
        missing = [r.label for r in self.requirements.values() if not self.fit[r.id]]
        if missing:
            tested = [r.label for r in self.requirements.values() if not self.fit[r.id] and self.state.requirements[r.id].tested]
            parts.append("No job fit level for: %s%s." % ("; ".join(missing), " (asked, but not shown: %s)" % "; ".join(tested) if tested else " (not covered)"))
        for p in (p for p in self.projects if p.repo):
            for c in p.claims:
                if c.status == "contradicted":
                    asked = [t["turn"] for t in self.log if t["slot"] and t["slot"].competency == claim_topic(c)]
                    parts.append('The code of %s conflicts with the resume claim "%s" (%s).' % (
                        p.name, " ".join(c.claim.split()), "asked about in turn %d" % asked[0] if asked else "not asked about"))
        steering = [t["turn"] for t in self.log if t["got"].instruction]
        if steering:
            parts.append("Turn(s) %s had text aimed at the grader. It was removed and gave no credit." % ", ".join(map(str, steering)))
        unjudged = sum(1 for t in self.log if t["result"] == "not_judged")
        if unjudged:
            parts.append("%d answer(s) could not be judged and changed nothing." % unjudged)
        return " ".join(parts)

    def _heuristics(self, assessable):
        out = []
        for p in assessable:
            out.append({"name": "Strong answers about %s" % p.name, "raw_value": len(p.strong), "threshold": p.needed(),
                        "verdict": "enough to support authorship" if len(p.strong) >= p.needed() else "not enough to support authorship", "source": SOURCE})
            out.append({"name": "Confirmed conflicts between answers and code in %s" % p.name, "raw_value": len(p.confirmed),
                        "threshold": CONFIRMED_NEEDED, "verdict": "enough to doubt authorship, if strong answers are fewer"
                        if len(p.confirmed) >= CONFIRMED_NEEDED else "not enough to doubt authorship", "source": SOURCE})
            if p.disclaims:
                out.append({"name": "Answers that say someone else made %s" % p.name, "raw_value": len(p.disclaims),
                            "threshold": DISCLAIMS_NEEDED, "verdict": "said twice" if len(p.disclaims) >= DISCLAIMS_NEEDED else "said once, not enough", "source": SOURCE})
            for signal in p.signals:
                row = {k: v for k, v in signal.items() if k != "asks_more"}
                out.append(dict(row, name="%s (%s)" % (row["name"], p.name),
                                source=SOURCE + " It can only raise the number of strong answers needed, from 2 to 3."))
        steering = sum(1 for t in self.log if t["got"].instruction)
        out.append({"name": "Lowest level of a strong answer", "raw_value": max([t["level"] for t in self.log], default=0), "threshold": STRONG_LEVEL,
                    "verdict": "a strong answer must explain how, and give a detail the question did not", "source": SOURCE})
        out.append({"name": "Most code details in one answer that the question, README and resume do not give",
                    "raw_value": max([len(t["details"]) for t in self.log], default=0), "threshold": DETAILS_NEEDED,
                    "verdict": "needed for a strong answer", "source": "Set on simulated interviews (docs/RESULTS.md): with 2, about 70% of the "
                    "credited author answers pass and none of the README-only ones, for candidates left out of the word list."})
        out.append({"name": "Answers with text aimed at the grader", "raw_value": steering, "threshold": 1,
                    "verdict": "text removed, no credit given" if steering else "none", "source": SOURCE})
        out.append({"name": "Projects that must be supported for an overall Author", "raw_value": sum(p.verdict() == "Author" for p in assessable),
                    "threshold": min(len(assessable), ENOUGH_PROJECTS), "verdict": "all projects, or 3 when there are more", "source": SOURCE})
        out.append({"name": "Questions asked", "raw_value": len(self.log), "threshold": 10, "verdict": "within the limit",
                    "source": "The problem statement allows at most 10 questions."})
        return out
