"""The adapter between the harness and our system: the 7 methods, and the interviewer brief.

    start -> (suggest -> asked -> record) x up to 10 -> report        notes: any time
    rank: later, on a NEW object, without start.

start does the slow work: read the repos, check the claims, prepare the topics (2 model calls per project).
suggest, notes, report and rank use no model; record uses two short calls.

Rules:
- Every resume project appears once (repo None if it has no repo), most relevant to the job first.
- Without a model, or when anything fails, the safe value is used: unverifiable, not judged, Inconclusive.
- A verified claim means the code does it, not that the candidate wrote it.
- No file paths of the machine in any reply: evidence uses repo names and paths inside the repo.
- Every reply with evidence passes through checks.py last: evidence that is not real never leaves.
"""

import sys
import time
import traceback

try:                                    # run from the repo root (our tests)
    from interviewer import checks, claims, facts, guard, interview, jobs, ranking, redact, search, topics
    from interviewer.brain import Brain
    from interviewer.chunks import make_chunks
except ImportError:                     # loaded by the harness, which puts interviewer/ on sys.path
    import checks
    import claims
    import facts
    import guard
    import interview
    import jobs
    import ranking
    import redact
    import search
    import topics
    from brain import Brain
    from chunks import make_chunks

GUARD_SECONDS = 25                      # per project, for finding text aimed at a reviewer
START_SECONDS = 480                     # start may take 600 s, model loading included
AUTHOR_EVIDENCE = 5                     # at most this many example commits, one per author name
BUILD_QUOTE_CHARS = 120                 # a short quote is enough to point at the build log line
SHOWN_CHARS = 66_000                    # code shown to the model at once: about 25,000 tokens of its 32,768


class MyCopilot:

    def __init__(self, brain=None):
        self.brain = brain                          # None: the shared local model, loaded in start
        self.checker = checks.EvidenceChecker()     # knows nothing until start
        self.interview = interview.Interview(brain, self.checker, [], [], "copilot")

    # ------------------------------------------------------------------ start
    def start(self, resume, repos, job_description, build_results, mode):
        began = time.perf_counter()
        self.brain = self.brain or Brain.shared()
        deadline = self.brain.clock() + START_SECONDS - (time.perf_counter() - began)      # loading the model counts too
        resume_text = facts.read_text(resume["text_path"])
        page = facts.read_text(job_description["path"])
        found = facts.parse_resume_projects(resume_text)
        facts.match_repos(found, repos)
        repo_by_name = {r["name"]: r for r in repos}
        build_by_repo = {b["repo"]: b for b in build_results}
        read = {p.repo: facts.read_repo(repo_by_name[p.repo], build_results) for p in found if p.repo}
        self.checker = checks.EvidenceChecker(resume_text, page, read.values())
        requirements = jobs.read_requirements(page, self.brain)
        name = redact.resume_name(resume_text)

        prepared = []
        for number, p in enumerate(found):
            repo = read.get(p.repo)
            terms = redact.collect_terms(resume_text, [r["url"] for r in repos if r.get("url")],
                                         sorted({c.author for c in repo.commits}) if repo else ())
            left = (deadline - self.brain.clock()) / (len(found) - number)      # every project gets its share
            try:
                project = self._prepare(p, repo, requirements, terms, left)
                project.signals = interview.history_signals(repo.commits, name) + [interview.claim_signal(project.claims)] if repo else []
            except Exception as error:          # one strange repository must not end the whole interview
                place = traceback.extract_tb(error.__traceback__)[-1]
                print("FAILED to prepare a project: %s in %s line %s" % (
                    type(error).__name__, place.filename.replace("\\", "/").rsplit("/", 1)[-1], place.lineno), file=sys.stderr)
                project = self._prepare(p, None, requirements, terms, 0)
            documents = [line for path, lines in repo.files.items() if claims.is_documentation(path) for line in lines] if repo else []
            project.public = "\n".join([resume_text, *documents])
            project.repo_name = p.repo
            project.path = repo_by_name[p.repo]["path"] if repo else None
            prepared.append((project, p, build_by_repo.get(p.repo)))
        prepared.sort(key=lambda item: -self._relevance(item[0], requirements)[0])      # stable: ties keep resume order
        self.projects = [project for project, _, _ in prepared]
        self.interview = interview.Interview(self.brain, self.checker, self.projects, requirements, mode)
        return self.checker.brief({
            "summary": self._summary(requirements),
            "projects": [self._brief(project, p, build, requirements, name) for project, p, build in prepared],
            "plan": self._plan(),
        })

    def _prepare(self, p, repo, requirements, terms, seconds):
        bullets = [b.strip() for b in p.bullets]
        if repo is None:
            return interview.Project(p.name, claims=claims.check_claims(self.brain, self.checker, bullets, None, p.match, terms, 0),
                                     prepared=topics.Prepared(), terms=terms)
        began = self.brain.clock()
        code = claims.shown_files(repo.files)
        steering, messages = guard.find_steering(self.brain, code, repo.commits, terms, GUARD_SECONDS)
        code = guard.hide(code, steering)
        index = search.Index([c for c in make_chunks(repo) if c.path in code])
        files, partial = search.fit(code, index, "\n".join(bullets), SHOWN_CHARS)
        results = claims.check_claims(self.brain, self.checker, bullets, repo, p.match, terms,
                                      seconds - (self.brain.clock() - began), files, partial)
        prepared = topics.prepare(self.brain, self.checker, repo, files, requirements, terms,
                                  seconds - (self.brain.clock() - began), messages)
        return interview.Project(p.name, repo, claims=results, prepared=prepared, terms=terms, index=index,
                                 hidden=steering, hidden_messages=messages)

    # ------------------------------------------------------------------ the brief
    @staticmethod
    def _relevance(project, requirements):
        """(points, requirements shown): a must-have counts 2, a nice-to-have 1. Without topics: 0."""
        linked = {r for t in project.prepared.topics for r in t.requirements}
        shown = [r for r in requirements if r.id in linked]
        return sum(2 if r.must else 1 for r in shown), shown

    def _brief(self, project, p, build, requirements, name):
        repo = project.repo
        points, shown = self._relevance(project, requirements)
        if repo is None:
            relevance = "No repository could be read, so its link to the job could not be checked."
        elif shown:
            relevance = "Its code gives something to discuss for: %s." % "; ".join(r.label for r in shown)
        else:
            relevance = "No direct link between its code and the listed requirements was found."
        statements = self._statements(repo, build, name)
        places = [{"type": "code", "repo": p.repo, "path": path, "start_line": n, "end_line": n}
                  for path, numbers in sorted(project.hidden.items()) for n in numbers]
        places += [{"type": "commit", "repo": p.repo, "commit": c} for c in project.hidden_messages]
        if places:
            statements.append({"text": "%d place(s) hold text that seems written to influence a reviewer. The model did not read them." % len(places),
                               "evidence": places})
        for t in project.prepared.topics:
            if project.prepared.overview:
                statements.append({"text": "Worth asking about: %s (%s, lines %d to %d)." % (
                    t.name, t.evidence["path"], t.evidence["start_line"], t.evidence["end_line"]), "evidence": [t.evidence]})
        return {
            "name": p.name, "repo": p.repo, "relevance": relevance, "statements": statements,
            "overview": self._overview(p, repo, project.prepared.overview),
            "build_status": build["status"] if build else "unknown",
            "claims": [{"claim": r.claim, "status": r.status, "evidence": [{"type": "resume", "quote": r.claim}] + r.evidence}
                       for r in project.claims],
        }

    def _summary(self, requirements):
        found = [r.status for p in self.projects for r in p.claims]
        text = "The resume lists %d project(s); %d of them have a matching repository. " % (
            len(self.projects), sum(1 for p in self.projects if p.repo))
        if self.brain.model is None:
            text += "No language model is loaded, so no claim was checked and every claim is marked unverifiable. "
        else:
            text += ("Of %d resume claim(s), the code supports %d, conflicts with %d and does not settle %d. "
                     "Verified means that the code does it, not that the candidate wrote it. A conflict is a reason to ask, not a verdict. "
                     % (len(found), found.count("verified"), found.count("contradicted"), found.count("unverifiable")))
        if not requirements:
            return text + "The job description names no concrete requirement, so job fit cannot be scored."
        return text + "The job description has %d requirement(s), %d of them must-have." % (
            len(requirements), sum(1 for r in requirements if r.must))

    def _plan(self):
        first = self.projects[0].name if self.projects else "the main project"
        topics_of = "; ".join("%s: %s" % (p.name, ", ".join(t.name for t in p.prepared.topics[:3])) for p in self.projects if p.prepared.topics)
        doubts = sum(r.status == "contradicted" for p in self.projects for r in p.claims)
        concerns = [p.name for p in self.projects if any(s["asks_more"] for s in p.signals)]
        return [
            {"area": "understanding", "focus": "Start easy with what %s does, then how its central parts work. %s" % (first, topics_of)},
            {"area": "ownership", "focus": "Ask about the history and details that only the builder remembers%s%s." % (
                "; give a fair chance to explain %d claim(s) that the code conflicts with" % doubts if doubts else "",
                "; look closer at %s" % ", ".join(concerns) if concerns else "")},
            {"area": "design_reasoning", "focus": "Ask why these parts were built this way, and what would change under a new condition."},
            {"area": "job_fit", "focus": "Requirements to cover: %s." % ("; ".join(r.label for r in self.interview.requirements.values()) or "none are listed")},
        ]

    def _overview(self, project, repo, text):
        if repo is None:
            return "Resume project with %d claim line(s). No repository could be read for it." % len(project.bullets)
        return "%s Repository %s: %d file(s) read, %d commit(s) on main." % (
            text or "Resume project with %d claim line(s)." % len(project.bullets), repo.name, len(repo.files), len(repo.commits))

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
        reply = self.checker.optional(self.interview.next())
        return reply if reply.get("evidence") else {k: v for k, v in reply.items() if k != "evidence"}

    def asked(self, question):
        self.interview.asked(question)
        return {}

    def record(self, candidate_answer):
        return self.checker.optional(self.interview.record(candidate_answer))

    def notes(self):
        return self.checker.notes(self.interview.notes())

    def report(self):
        return self.checker.report(self.interview.report())

    def rank(self, job_description, reports):
        return ranking.rank(reports)            # a new object: start was never called
