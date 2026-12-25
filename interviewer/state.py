"""The interview's memory: evidence, findings, slots and state (design: docs/INTERVIEW_CONTROLLER.md).

Slice 1: evidence_id. Every later rule counts evidence (e.g. "1 strong answer, or 2 independent
weak ones"), so one fact must always get one ID:
- the same fact -> the same ID, whatever the key order or the spaces inside a quote;
- a different fact -> a different ID;
- the same input -> the same ID in every run (no counters, no random numbers).

Slice 2: the records. Facts never change once recorded (Evidence, Finding, Policy are frozen);
what we know about the candidate grows during the interview (AreaState, ProjectState,
RequirementState, Slot.status, InterviewState). No logic that decides anything lives here:
choosing questions and updating evidence come in later slices.
"""

import hashlib
import json
from dataclasses import dataclass, field

try:                                    # run from the repo root (our tests)
    from interviewer.checks import normalize
except ImportError:                     # loaded by the harness
    from checks import normalize

ID_HASH_CHARS = 12   # 12 hex chars = 48 bits: a clash between two facts is about 1 in 10^14 for one pair

SKILL_AREAS = ("ownership", "understanding", "design_reasoning")    # the report's `skills` keys
COVERAGE_AREAS = SKILL_AREAS + ("job_fit",)                          # the plan must cover all four
LEVELS = (1, 2, 3, 4)                                                # 1 what, 2 how, 3 why, 4 extend
FINDING_TYPES = ("demonstrates", "gap", "contradiction", "injection")
OWNERSHIP_STATES = ("unresolved", "supported", "contradiction_pending_probe", "contradicted")
SLOT_ORIGINS = ("prepared", "emergent")
SLOT_PURPOSES = ("explore", "probe", "gap_followup")
SLOT_STATUSES = ("open", "asked", "retired")
STOP_REASONS = ("sufficient", "budget_exhausted", "no_productive_question")


# ------------------------------------------------------------------ IDs

def _normalise(ref):
    """A copy of ref in which only the parts that define the fact are kept as they are.

    Quotes: the harness ignores differences in spaces and line breaks, so we collapse
    every run of whitespace to one space and trim the ends.
    """
    clean = dict(ref)
    if isinstance(clean.get("quote"), str):
        clean["quote"] = normalize(clean["quote"])
    return clean


def _stable_id(prefix, content):
    """prefix + a short hash of content written in one fixed form (sorted keys, no extra spaces)."""
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "%s:%s" % (prefix, hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:ID_HASH_CHARS])


def evidence_id(ref):
    """A short, stable ID for one evidence object, e.g. "code:8b20e4c1a9f3"."""
    return _stable_id(ref.get("type", "unknown"), _normalise(ref))


def _check(value, allowed, what):
    if value not in allowed:
        raise ValueError("%s must be one of %s, not %r" % (what, allowed, value))


# ------------------------------------------------------------------ facts (frozen)

@dataclass(frozen=True)
class Evidence:
    """One checkable fact. `ref` is the evidence object exactly as REPORT_FORMAT.md wants it."""
    id: str
    kind: str
    ref: dict

    @classmethod
    def from_ref(cls, ref):
        return cls(id=evidence_id(ref), kind=ref["type"], ref=_normalise(ref))


@dataclass(frozen=True)
class Finding:
    """One judgement about the candidate, made from an LLM output after Python verified it.

    turn is None when the finding comes from reading the repo in start (no answer involved).
    """
    type: str
    areas: frozenset
    project: str
    competency: str
    evidence_ids: tuple
    level: int = None             # 1-4: the level shown ("demonstrates") or targeted ("gap")
    requirements: frozenset = frozenset()
    turn: int = None

    def __post_init__(self):
        _check(self.type, FINDING_TYPES, "Finding.type")
        for area in self.areas:
            _check(area, SKILL_AREAS, "Finding area")
        if self.level is not None:
            _check(self.level, LEVELS, "Finding.level")
        if self.type == "demonstrates" and self.level is None:
            raise ValueError("a 'demonstrates' finding needs a level")
        if not self.evidence_ids:
            raise ValueError("a finding needs at least one evidence id")

    @property
    def id(self):
        """Derived from the content, like evidence ids: the same judgement twice = one finding."""
        return _stable_id("finding", {
            "type": self.type, "areas": sorted(self.areas), "project": self.project,
            "competency": self.competency, "evidence": sorted(self.evidence_ids),
            "level": self.level, "requirements": sorted(self.requirements), "turn": self.turn,
        })


@dataclass(frozen=True)
class Policy:
    """Every policy choice in one place, fixed for the whole run (reproducibility).

    Defaults = the student's decisions of 13 Dec (docs/INTERVIEW_CONTROLLER.md, section 10).
    The alternatives exist so persona tests can compare them; each choice used is declared
    in the report's heuristics.
    """
    max_questions: int = 10                              # PS limit
    verdict_aggregation: str = "conservative"            # D1: or "lenient"
    no_repo_projects: str = "excluded"                   # D1a: or "counted"
    author_corroboration: str = "one_strong_or_two_weak"  # D2: or "two_always"
    fairness_probes: int = 1                             # one chance to explain before any negative finding

    def __post_init__(self):
        _check(self.verdict_aggregation, ("conservative", "lenient"), "verdict_aggregation")
        _check(self.no_repo_projects, ("excluded", "counted"), "no_repo_projects")
        _check(self.author_corroboration, ("one_strong_or_two_weak", "two_always"), "author_corroboration")
        if not 1 <= self.max_questions <= 10:
            raise ValueError("max_questions must be 1-10 (PS limit)")


# ------------------------------------------------------------------ what we know (changes)

@dataclass
class Slot:
    """Something worth asking about. The question text is written later, from the conversation."""
    project: str
    target_evidence_ids: tuple
    areas: frozenset
    level: int
    competency: str
    origin: str = "prepared"
    purpose: str = "explore"
    requirements: frozenset = frozenset()
    seed_wording: str = None
    status: str = "open"

    def __post_init__(self):
        _check(self.origin, SLOT_ORIGINS, "Slot.origin")
        _check(self.purpose, SLOT_PURPOSES, "Slot.purpose")
        _check(self.status, SLOT_STATUSES, "Slot.status")
        _check(self.level, LEVELS, "Slot.level")
        for area in self.areas:
            _check(area, COVERAGE_AREAS, "Slot area")
        if not self.areas and not self.requirements:
            raise ValueError("a slot must inform at least one area or requirement")

    @property
    def id(self):
        """Same target, level and purpose = the same slot, so it can't be created twice."""
        return _stable_id("slot", {
            "project": self.project, "target": sorted(self.target_evidence_ids),
            "level": self.level, "purpose": self.purpose, "competency": self.competency,
        })

    def covers(self):
        """The coverage areas an answer could touch (job_fit counts when a requirement is involved)."""
        return set(self.areas) | ({"job_fit"} if self.requirements else set())


@dataclass
class AreaState:
    highest_supported: int = None     # a level only with answer + code evidence (rule applied in the update slice)
    demonstrated: set = field(default_factory=set)   # competencies shown
    gaps: list = field(default_factory=list)         # finding ids: recorded gaps, never a ceiling
    tested: bool = False


@dataclass
class ProjectState:
    repo: str = None
    ownership: str = "unresolved"
    contradictions: list = field(default_factory=list)   # finding ids
    probed: bool = False

    def set_ownership(self, value):
        _check(value, OWNERSHIP_STATES, "ownership")
        self.ownership = value


@dataclass
class RequirementState:
    """Job fit keeps three channels apart: the repo implementing it is not the candidate understanding it."""
    text: str
    relevant: bool = True
    implemented: list = field(default_factory=list)   # code evidence ids
    understood: int = None                            # the only channel that gives the reported level
    understood_evidence: list = field(default_factory=list)
    tested: bool = False                              # asked about, whatever the answer was


@dataclass
class InterviewState:
    policy: Policy = field(default_factory=Policy)
    asked: int = 0
    turns: list = field(default_factory=list)              # [{question, slot_id, answer, finding_ids}]
    evidence: dict = field(default_factory=dict)           # id -> Evidence
    findings: dict = field(default_factory=dict)           # id -> Finding
    slots: dict = field(default_factory=dict)              # id -> Slot
    areas: dict = field(default_factory=lambda: {a: AreaState() for a in SKILL_AREAS})
    projects: dict = field(default_factory=dict)           # name -> ProjectState
    requirements: dict = field(default_factory=dict)       # id -> RequirementState
    stop_reason: str = None

    def add_evidence(self, ref):
        """Store a fact once; return its id. Adding the same fact again changes nothing."""
        ev = Evidence.from_ref(ref)
        self.evidence.setdefault(ev.id, ev)
        return ev.id

    def add_finding(self, finding):
        """Store a judgement once; every evidence id it cites must already be stored."""
        missing = [e for e in finding.evidence_ids if e not in self.evidence]
        if missing:
            raise ValueError("finding cites unknown evidence: %s" % missing)
        self.findings.setdefault(finding.id, finding)
        return finding.id

    def add_slot(self, slot):
        """Store a slot once (same id = same slot); return its id."""
        self.slots.setdefault(slot.id, slot)
        return slot.id

    def open_slots(self):
        """Open slots in a fixed order (by id), so selection never depends on insertion order."""
        return [self.slots[k] for k in sorted(self.slots) if self.slots[k].status == "open"]

    def untested_areas(self):
        """Coverage areas with no question asked yet (a weak answer still counts as asked)."""
        untested = {a for a in SKILL_AREAS if not self.areas[a].tested}
        if not any(r.tested for r in self.requirements.values()):
            untested.add("job_fit")
        return untested

    def remaining_questions(self):
        return self.policy.max_questions - self.asked
