"""The adapter between the harness and our system (slice 1: valid and honest, judges nothing yet).

The harness calls 7 methods in this order (kit_docs/PROTOCOL.md):
    start -> (suggest -> asked -> record) x up to 10 -> report        notes: any time
    rank: later, on a NEW object, without start.

This file stays thin: facts.py reads the resume and the repos, this file only
turns those facts into the reply formats of kit_docs/REPORT_FORMAT.md.

Slice 1 rules:
- Every resume project appears once (repo None if it has no repo), in resume order.
- Every claim is "unverifiable": checking claims needs the LLM (M2, plan change 9 Dec).
- Every statement cites real evidence (a commit id, a line of the build log).
- The report says "Inconclusive" with null levels: nothing is judged yet, so any
  other verdict would be a guess.
- No file paths in any reply (PS rule): evidence uses repo names and repo-relative paths only.
"""

try:                                    # run from the repo root (our tests)
    from interviewer import facts
except ImportError:                     # loaded by the harness, which puts interviewer/ on sys.path
    import facts

QUESTION_LIMIT = 10                     # PS rule: at most 10 questions, the interviewer's own included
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
    words = text.split()
    return " ".join(words[:count]) or None


class MyCopilot:

    # ------------------------------------------------------------------ start
    def start(self, resume, repos, job_description, build_results, mode):
        self.mode = mode                # "copilot" (a person asks) or "ai_only" (we ask, we decide when to stop)
        self.turns = []                 # one dict per question asked: {"question", "quote"}
        self.question = None            # the question the interviewer actually asked last

        projects = facts.parse_resume_projects(facts.read_text(resume["text_path"]))
        facts.match_repos(projects, repos)
        repo_by_name = {r["name"]: r for r in repos}
        build_by_repo = {b["repo"]: b for b in build_results}

        self.projects = []              # kept for the later methods: name, repo, evidence
        brief_projects = []
        for p in projects:              # resume order; ordering by relevance to the JD comes in M2
            repo = facts.read_repo(repo_by_name[p.repo], build_results) if p.repo else None
            statements = self._statements(repo, build_by_repo.get(p.repo))
            evidence = [e for s in statements for e in s["evidence"]]
            self.projects.append({"name": p.name, "repo": p.repo, "evidence": evidence})
            brief_projects.append({
                "name": p.name,
                "repo": p.repo,
                "overview": self._overview(p, repo),
                "relevance": "Not judged yet: comparing the project with the job description comes later.",
                "build_status": repo.build.status if repo and repo.build else "unknown",
                "claims": [
                    {"claim": line.strip(), "status": "unverifiable",
                     "evidence": [{"type": "resume", "quote": line.strip()}]}
                    for line in p.bullets
                ],
                "statements": statements,
            })

        with_repo = sum(1 for p in projects if p.repo)
        return {
            "summary": "The resume lists %d project(s); %d of them have a matching repository. "
                       "No claim is checked yet, so every claim is marked unverifiable. "
                       "The statements below only repeat facts from the commit history and the build results."
                       % (len(projects), with_repo),
            "projects": brief_projects,
            "plan": [{"area": area, "focus": focus} for area, focus in PLAN],
        }

    def _overview(self, project, repo):
        """A plain, factual overview. What the project DOES needs the LLM (M2)."""
        text = "Resume project with %d claim line(s)." % len(project.bullets)
        if repo is None:
            return text + " No repository was found for it."
        return text + " Repository %s: %d file(s) read, %d commit(s) on main." % (
            repo.name, len(repo.files), len(repo.commits))

    def _statements(self, repo, build_result):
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
        return suggestion

    def asked(self, question):
        # The interviewer may ask their own or a changed question: judge the answer against THIS one.
        self.question = question
        return {}

    def record(self, candidate_answer):
        quote = first_words(candidate_answer)
        self.turns.append({"question": self.question, "quote": quote})
        reply = {"assessment": "Turn %d is recorded. Answers are not judged yet." % len(self.turns),
                 "follow_up": None}
        if quote is not None:
            reply["evidence"] = [{"type": "answer", "turn": len(self.turns), "quote": quote}]
        return reply

    def notes(self):
        # Student writes this one, test-first. Rule: the keys "verified", "contradicted"
        # and "unclear" are always present, even before the first turn.
        
        return {"verified": [], "contradicted": [], "unclear": []}

    # ------------------------------------------------------------------ report
    def report(self):
        no_level = {"level": None, "evidence": []}
        return {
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
        }

    # -------------------------------------------------------------------- rank
    def rank(self, job_description, reports):
        # A new object: start was never called. Sorted by id so the same reports
        # always give the same order (PS: deterministic ranking).
        return {"ranking": [
            {"candidate": entry["candidate"],
             "reason": "Not compared yet: every report is Inconclusive, so the order is by candidate id."}
            for entry in sorted(reports, key=lambda e: e["candidate"])
        ]}
