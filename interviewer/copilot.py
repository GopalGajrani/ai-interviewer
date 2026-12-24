"""The adapter between the harness and our system (claims are checked, answers are not judged yet).

The harness calls 7 methods in this order (kit_docs/PROTOCOL.md):
    start -> (suggest -> asked -> record) x up to 10 -> report        notes: any time
    rank: later, on a NEW object, without start.

This file stays thin: facts.py reads the resume and the repos, this file only
turns those facts into the reply formats of kit_docs/REPORT_FORMAT.md.

Rules:
- Every resume project appears once (repo None if it has no repo), in resume order.
- Claims are checked by claims.py with the local model. Without a model, or when anything fails, a claim is "unverifiable".
- A verified claim means the code does it, not that the candidate wrote it. Who committed is a separate statement.
- Every statement cites real evidence (a commit id, a line of the build log).
- The report says "Inconclusive" with null levels: nothing is judged yet, so any
  other verdict would be a guess.
- No file paths in any reply (PS rule): evidence uses repo names and repo-relative paths only.
- Every reply with evidence passes through checks.py last: evidence that is not real never leaves.
"""

try:                                    # run from the repo root (our tests)
    from interviewer import checks, claims, facts, redact
    from interviewer.brain import Brain
except ImportError:                     # loaded by the harness, which puts interviewer/ on sys.path
    import checks
    import claims
    import facts
    import redact
    from brain import Brain

QUESTION_LIMIT = 10                     # PS rule: at most 10 questions, the interviewer's own included
CLAIM_SECONDS = 420                     # start may take 600 s, model loading included; this is for all claims together
AUTHOR_EVIDENCE = 5                     # at most this many example commits, one per author name
BUILD_QUOTE_CHARS = 120                 # a short quote is enough to point at the build log line

AREAS = ("ownership", "understanding", "design_reasoning", "job_fit")

# Slice 1 placeholder questions, one per area. {project} becomes the project name.
# Only about the project and the job: nothing personal (PS rule).
QUESTIONS = (
    ("understanding", "In a few sentences, what does {project} do?",
     "Level 1 of the skill scale is describing what the project does."),
    ("ownership", "Which part of {project} did you write first, and why that part?",
     "An author can say where the work started; this can be compared with the commit history."),
    ("design_reasoning", "Why is {project} structured the way it is?",
     "Level 3 of the skill scale is explaining why a trade-off was made."),
    ("job_fit", "Which requirement of this job does {project} show best, and how?",
     "Links the project to the job description."),
)

PLAN = (
    ("ownership", "Ask which parts the candidate wrote and compare the answers with the commit history."),
    ("understanding", "Ask what each project does and how it works."),
    ("design_reasoning", "Ask why each project is built the way it is."),
    ("job_fit", "Ask how each project relates to the requirements of the job."),
)


def first_words(text, count=8):
    """The first `count` words of an answer, as a quote, or None if the answer is empty.

    The harness ignores differences in spaces and line breaks when it checks a
    quote, so joining the words with single spaces still gives a valid quote.
    """
    quote = " ".join(checks.normalize(text).split(" ")[:count])
    return quote if quote.strip() else None         # .strip() also catches invisible characters


class MyCopilot:

    def __init__(self, brain=None):
        self.brain = brain                          # None: the shared local model, loaded in start
        self.checker = checks.EvidenceChecker()     # knows nothing until start

    # ------------------------------------------------------------------ start
    def start(self, resume, repos, job_description, build_results, mode):
        self.mode = mode                # "copilot" (a person asks) or "ai_only" (we ask, we decide when to stop)
        self.turns = []                 # one dict per question asked: {"question", "quote"}
        self.question = None            # the question the interviewer actually asked last

        resume_text = facts.read_text(resume["text_path"])
        projects = facts.parse_resume_projects(resume_text)
        facts.match_repos(projects, repos)
        repo_by_name = {r["name"]: r for r in repos}
        build_by_repo = {b["repo"]: b for b in build_results}
        read = {p.repo: facts.read_repo(repo_by_name[p.repo], build_results) for p in projects if p.repo}
        self.checker = checks.EvidenceChecker(resume_text, facts.read_text(job_description["path"]), read.values())

        self.brain = self.brain or Brain.shared()
        deadline = self.brain.clock() + CLAIM_SECONDS
        name = redact.resume_name(resume_text)
        self.projects = []              # kept for the later methods: name, repo, evidence, claim results
        brief_projects = []
        for p in projects:              # resume order; ordering by relevance to the JD comes in M2
            repo = read.get(p.repo)
            statements = self._statements(repo, build_by_repo.get(p.repo), name)
            evidence = [e for s in statements for e in s["evidence"]]
            terms = redact.collect_terms(resume_text, [r["url"] for r in repos if r.get("url")],
                                         sorted({c.author for c in repo.commits}) if repo else ())
            results = claims.check_claims(self.brain, self.checker, [b.strip() for b in p.bullets], repo, p.match,
                                          terms, deadline - self.brain.clock())
            self.projects.append({"name": p.name, "repo": p.repo, "evidence": evidence, "claims": results})
            brief_projects.append({
                "name": p.name,
                "repo": p.repo,
                "overview": self._overview(p, repo),
                "relevance": "Not judged yet: comparing the project with the job description comes later.",
                "build_status": repo.build.status if repo and repo.build else "unknown",
                "claims": [
                    {"claim": r.claim, "status": r.status,
                     "evidence": [{"type": "resume", "quote": r.claim}] + r.evidence}
                    for r in results
                ],
                "statements": statements,
            })

        with_repo = sum(1 for p in projects if p.repo)
        return self.checker.brief({
            "summary": "The resume lists %d project(s); %d of them have a matching repository. "
                       "%s "
                       "The statements below only repeat facts from the commit history and the build results."
                       % (len(projects), with_repo, self._claims_summary()),
            "projects": brief_projects,
            "plan": [{"area": area, "focus": focus} for area, focus in PLAN],
        })

    def _claims_summary(self):
        found = [r.status for p in self.projects for r in p["claims"]]
        if self.brain.model is None:
            return "No language model is loaded, so no claim was checked and every claim is marked unverifiable."
        return ("Of %d resume claim(s), the code supports %d, conflicts with %d and does not settle %d. "
                "Verified means that the code does it, not that the candidate wrote it. "
                "A conflict is a reason to ask, not a verdict."
                % (len(found), found.count("verified"), found.count("contradicted"), found.count("unverifiable")))

    def _overview(self, project, repo):
        """A plain, factual overview. What the project DOES needs the LLM (M2)."""
        text = "Resume project with %d claim line(s)." % len(project.bullets)
        if repo is None:
            return text + " No repository was found for it."
        return text + " Repository %s: %d file(s) read, %d commit(s) on main." % (
            repo.name, len(repo.files), len(repo.commits))

    def _statements(self, repo, build_result, resume_name=None):
        """Facts we can prove, each with at least one real evidence object."""
        if repo is None:
            return []
        statements = []
        if repo.commits:                # empty if git failed: then we say nothing, rather than "0 commits"
            last = repo.commits[-1]     # commits are oldest first
            statements.append({
                "text": "The branch main has %d commit(s); the latest one is %s." % (len(repo.commits), last.id[:10]),
                "evidence": [{"type": "commit", "repo": repo.name, "commit": last.id}],
            })
            authors, mine = claims.authorship(repo.commits, resume_name)
            first = {c.author: c for c in reversed(repo.commits)}       # the first commit of each author name
            if authors > 1:
                text = "The commits carry %d different author names." % authors
                if mine:
                    text += " %d of %d are under the name on the resume." % (mine, len(repo.commits))
                statements.append({
                    "text": text + " Ask which parts the candidate wrote.",
                    "evidence": [{"type": "commit", "repo": repo.name, "commit": c.id}
                                 for c in repo.commits if first[c.author] is c][:AUTHOR_EVIDENCE],
                })
        if repo.build and build_result:
            evidence = {"type": "build", "repo": repo.name}
            log_lines = [line.strip() for line in repo.build.build_log.splitlines() if line.strip()]
            if log_lines:
                evidence["quote"] = log_lines[0][:BUILD_QUOTE_CHARS]
            statements.append({
                "text": "The build command `%s` ended with exit code %d, so the build status is %s."
                        % (build_result["build_command"], build_result["build_exit_code"], repo.build.status),
                "evidence": [evidence],
            })
        return statements

    # ---------------------------------------------------------------- interview
    def suggest(self):
        number = len(self.turns) + 1
        if number > QUESTION_LIMIT:
            return {"question": None, "reason": "The limit of %d questions is reached." % QUESTION_LIMIT}
        if self.mode == "ai_only" and number > len(QUESTIONS):
            # Slice 1: one question per area, then stop. Real "enough evidence" decisions come later.
            return {"question": None, "reason": "Each of the 4 areas has been asked about once."}
        area, question, reason = QUESTIONS[(number - 1) % len(QUESTIONS)]
        if not self.projects:
            return {"question": question.format(project="your main project"), "reason": reason, "area": area}
        project = self.projects[(number - 1) % len(self.projects)]
        suggestion = {"question": question.format(project=project["name"]), "reason": reason,
                      "area": area, "project": project["name"]}
        if project["evidence"]:
            suggestion["evidence"] = project["evidence"]
        return self.checker.optional(suggestion)

    def asked(self, question):
        # The interviewer may ask their own or a changed question: judge the answer against THIS one.
        self.question = question
        return {}

    def record(self, candidate_answer):
        quote = first_words(candidate_answer)
        self.turns.append({"question": self.question, "quote": quote})
        self.checker.add_answer(len(self.turns), candidate_answer)
        reply = {"assessment": "Turn %d is recorded. Answers are not judged yet." % len(self.turns),
                 "follow_up": None}
        if quote is not None:
            reply["evidence"] = [{"type": "answer", "turn": len(self.turns), "quote": quote}]
        return self.checker.optional(reply)

    def notes(self):
        # Student writes this one, test-first. Rule: the keys "verified", "contradicted"
        # and "unclear" are always present, even before the first turn.
        
        return self.checker.notes({"verified": [], "contradicted": [], "unclear": []})

    # ------------------------------------------------------------------ report
    def report(self):
        no_level = {"level": None, "evidence": []}
        return self.checker.report({
            "verdict": "Inconclusive",
            "evidence": [],
            "summary": "%d answer(s) were recorded. Answers are not judged yet, so there is not enough "
                       "evidence for Author or Not Author, and every level is null because no area "
                       "was assessed (not because the candidate failed to reach level 1)." % len(self.turns),
            "projects": [{"name": p["name"], "repo": p["repo"], "verdict": "Inconclusive", "evidence": []}
                         for p in self.projects],
            "skills": {"ownership": dict(no_level), "understanding": dict(no_level),
                       "design_reasoning": dict(no_level)},
            "job_fit": [],              # one entry per JD requirement comes in M1 step 2
            "heuristics": [{
                "name": "Questions asked in AI-only mode before stopping",
                "raw_value": len(self.turns),
                "threshold": len(QUESTIONS),
                "verdict": "Placeholder stopping rule: stop after one question per area.",
                "source": "Slice 1 choice, not evidence-based; replaced when answers are judged.",
            }] if self.mode == "ai_only" else [],
        })

    # -------------------------------------------------------------------- rank
    def rank(self, job_description, reports):
        # A new object: start was never called. Sorted by id so the same reports
        # always give the same order (PS: deterministic ranking).
        return {"ranking": [
            {"candidate": entry["candidate"],
             "reason": "Not compared yet: every report is Inconclusive, so the order is by candidate id."}
            for entry in sorted(reports, key=lambda e: e["candidate"])
        ]}
