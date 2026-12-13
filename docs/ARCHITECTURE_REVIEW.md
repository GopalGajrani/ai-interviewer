# Architecture review: where (not) to use an LLM

Status: **proposal for discussion (13 Dec)**. Nothing here is implemented or decided until the student chooses.
Scope: every component of the AI Interviewer, what exists today and what M2 planned.

Approaches, in the order we evaluate them:
**A1** deterministic code · **A2** rules / heuristics / state machine · **A3** classical ML / statistics ·
**A4** embeddings and retrieval · **A5** specialised deep-learning model · **A6** LLM.

Today: **no component calls a model.** M1 is entirely A1/A2.
Goal (student, 13 Dec): **not** to minimise LLM use, but to use it **where it adds real intelligence**, inside a
system where code, rules, retrieval and the LLM each do the job they're best at.
Revision 2 puts the LLM in **6** places: claim checking, the project texts (overview, relevance), the plan,
live adaptive questions in `suggest`, judging answers in `record`, and the report summary and feedback.

---

## Stage 1: `start` (10-minute budget)

### 1. Resume → projects and claims
| | |
|---|---|
| Responsibility | Find every resume project, its link and its claim lines, word for word. |
| Current | A1/A2: `facts.parse_resume_projects` (heading, blocks, bullets). Weak when there's no projects heading. |
| Alternatives | A5 layout/NER model; A6 LLM extraction. |
| Recommended | **A1 stays primary. A6 fallback only if A1 finds 0 projects**, and every claim the LLM returns must be an exact substring of the resume (Python checks). |
| Why | Extraction of text that is *already there* is a copying task, and copying is what code does perfectly. An LLM may paraphrase, which would break the "exact quote" rule. |
| Trade-offs | Rare resume layouts need the fallback (one extra call, only then). |
| LLM needed? | **No** (fallback only). A 3B model is enough for the fallback. |

### 2. Redaction (name, gender, college, location)
| | |
|---|---|
| Responsibility | Remove identity before any model call (hard rule: no bias). |
| Current | Not built. |
| Alternatives | A1 regex (emails, phones, URLs); A1 "known identity" (the name on the resume's first line, git author names, the education section); A5 NER model (spaCy / BERT-NER); A6 LLM. |
| Recommended | **A1 known-identity + regex**, then **A5 small NER as a second net** on free text (answers, READMEs). |
| Why | Redaction needs **high recall and determinism**. We already *know* the identity strings, so exact replacement is perfect for them. NER catches the ones we don't know (a college named inside a README). An LLM can miss things at random, and asking a model to find identity means it has already read the identity. |
| Trade-offs | NER adds a ~100–500 MB model and some false positives (e.g. a project called "Delhi Metro" gets masked). |
| LLM needed? | **No.** Note: git commit author names are identity too. They must be masked in anything sent to the LLM. |

### 3. Project ↔ repository matching
| | |
|---|---|
| Responsibility | Link each project to at most one repo. |
| Current | A1: by link, then by exact slug (`match = "link" / "name"`). |
| Alternatives | A2 fuzzy string distance; A4 embedding similarity of README vs project claims; A6 LLM. |
| Recommended | **A1 as today + an A2 fuzzy tier** (declared threshold) **+ A4 tie-break** only when several repos are close. |
| Why | A link is ground truth. Names are nearly identical when they match ("Tlawng Raft" / "tlawng-raft"). Embeddings help only in the rare "renamed repo" case. A guessed match can never lead to `contradicted` (rule already agreed). |
| Trade-offs | The fuzzy threshold is a declared heuristic and must be justified. |
| LLM needed? | **No.** |

### 4. Reading repos, commits and builds
| | |
|---|---|
| Responsibility | Files with line numbers, history, build and run result. |
| Current | A1: `facts.read_repo`, `_git`, `split_lines`, `read_build`. |
| Alternatives | none sensible. |
| Recommended | **A1, keep.** |
| Why | Pure data access. It's also the ground truth every later check depends on. |
| Trade-offs | — |
| LLM needed? | **No.** |

### 4b. Code structure: parsing, dependencies, languages (new)
| | |
|---|---|
| Responsibility | Know what is *in* the code: functions and classes with their line ranges, which file imports which, the language mix. |
| Current | Files are only read as lines. |
| Alternatives | A1 file extensions for language detection; A1 AST (Python's `ast`) / **tree-sitter** (one parser library, many languages) for functions and imports; A1 a graph of imports; A6 LLM "describe the structure". |
| Recommended | **A1 tree-sitter + an import graph** (graph centrality = the core modules), language mix by extension and line counts. |
| Why | Feeds 4 other parts: **chunking for retrieval** (one chunk = one function, so citations point to whole functions); **question targets** (central modules and complex functions are what's "worth asking about"); **answer checks** (identifiers the candidate mentions really exist); **statements** with exact line ranges. Parsing is exact, so the LLM doesn't need to guess structure. |
| Trade-offs | tree-sitter needs a pinned grammar per language. An unsupported language falls back to line-based chunks. Fits your "no format-specific patterns" rule: a language grammar is general, not one candidate's layout. |
| LLM needed? | **No.** |
| Not adopted | **Running the candidate's code** (a sandbox, test cases): the organisers already give build and run results; executing untrusted code costs time and is a security risk; and we judge authorship and understanding, not correctness. |

### 5. Ownership signals from git history (new)
| | |
|---|---|
| Responsibility | Hints about authorship: one bulk commit vs gradual work, commit dates vs resume dates, authors, time between commits. |
| Current | Only "N commits, latest X". |
| Alternatives | A2 declared heuristics; A3 a trained classifier; A6 LLM reading the log. |
| Recommended | **A1 features + A2 declared heuristics** (raw value, threshold, source, as the format requires). |
| Why | These are numbers, and numbers are counted by code exactly. A3 would need many labelled honest/cheating repos; we have 6 samples, so a trained model would just memorise them (overfitting). An LLM is bad at counting and dates (your tokenization experiment: digits arrive one by one). |
| Trade-offs | They're hints, never proof: a squashed history is normal for some honest people. They can lower confidence but never produce `Not Author` alone. |
| LLM needed? | **No.** |

### 6. Project facts: overview and statements
| | |
|---|---|
| Responsibility | `overview` (what it does, how it's built) and `statements` (facts with evidence). |
| Current | A1 templates (claim count, file count, commits, build). |
| Alternatives | A1 richer facts: languages by line count, dependencies from standard manifests (`package.json`, `requirements.txt`, `pyproject.toml`), test-file count, entry points; A6 LLM summary. |
| Recommended | **A1 richer facts → statements** (each one cites a file or commit). **`overview`: 2–3 sentences written by the LLM in the same call as claim checking (#9)**, from those facts plus the code it's already reading. |
| Why | Statements must be provable, so code produces them. A good "what does it do" needs reading comprehension, and the LLM is already reading this repo for #9, so it costs no extra call. |
| Trade-offs | Manifest parsing touches your "no format-specific patterns" rule. **Discussion point:** manifests are ecosystem standards, not one candidate's layout; is that acceptable? |
| LLM needed? | Only for the overview sentence, and it piggybacks on #9. |

### 7. Job description → requirements (`job_fit` list)
| | |
|---|---|
| Responsibility | One entry per concrete JD requirement, quoted exactly. |
| Current | Empty list. Your planned benchmark. |
| Alternatives | A1 every line; A2 bullet/heading rules; A4 similarity to a "requirement" description + threshold; **A3 logistic regression on sentence embeddings, trained on your labelled lines**; A6 LLM returns line numbers. |
| Recommended | **Run the benchmark with A3 added as a contender.** My hypothesis: A3 ≈ A6 in accuracy, ~100× cheaper and fully deterministic. If A6 clearly wins, use it with line numbers only (Python copies text). |
| Why | "Is this line a requirement?" is a **short-text classification** task. That's the classic sweet spot for embeddings + a linear classifier, *if* you have labels, and your benchmark creates exactly those labels. |
| Trade-offs | Needs ~300+ labelled lines and an honest tune/test split. |
| LLM needed? | **Probably not.** The benchmark decides. |
| Caching | The **same JD is shared by every candidate being ranked**: compute once per JD (hash of the text) and reuse. |

### 8. Relevance of each project to the JD, and project ordering
| | |
|---|---|
| Responsibility | `relevance` text and the project order (most relevant first). |
| Current | Placeholder text, resume order. |
| Alternatives | A2 keyword overlap / BM25; A4 embeddings (project profile ↔ requirements); A6 LLM. |
| Recommended | **A4 decides the order**: similarity matrix between requirements and each project's claims and facts, ordered by score (declared heuristic). **A6 writes the `relevance` sentence**, given the top-matched requirements and the verified claims, inside the per-project call (#9). |
| Why | Ordering only needs "same topic", and that's exactly what embeddings measure well (your Colab lesson: they find topic, not truth); it's deterministic and fast. Explaining *how* a project relates to a requirement is language work, so the LLM writes it, from facts the system selected. |
| Trade-offs | The LLM sentence may only mention requirements the embeddings matched (the system checks this). |
| LLM needed? | **For the wording, yes**; for the ordering, no. |

### 9. Claim checking (`verified` / `contradicted` / `unverifiable`)
| | |
|---|---|
| Responsibility | Decide what the code says about each claim, with exact citations. |
| Current | All `unverifiable` (M1). |
| Alternatives | A2 keyword search (failed on candidate_04's to-do lines); A4 similarity (topic ≠ truth); A5 NLI cross-encoder (DeBERTa-MNLI: good on short sentences, weak on code); **A6 LLM**. |
| Recommended | **A4 retrieval picks the code** (whole repo if it fits the token budget; otherwise the top-k chunks by BM25 + embeddings). **A6 decides**, choosing evidence only from numbered chunks it was given. **A1 verifies** every citation (file, line, quote). |
| Why | This is the one genuinely semantic task: "planned" vs "done", "uses JWT" vs "TODO JWT". Retrieval shrinks the input (faster, less "lost in the middle"), and verification turns an unreliable generator into a checked proposer. |
| Trade-offs | The most expensive call in the system. Small models miss subtle cases, and a miss falls back to `unverifiable` (safe). |
| LLM needed? | **Yes.** A **7–8B code-tuned instruct model, 4-bit**, is the expected sweet spot; test a 3B against it on your labelled claims. |
| Extra | **Counting claims** ("wrote 30 unit tests"): LLMs can't count reliably. Pattern: the LLM says *what* to count and *where* (e.g. "test functions in `tests/`"), Python does the counting. This is the core idea of tool use. **Discussion point.** |
| Batching | **One call per project, not per claim**: all of a project's claims plus its overview plus "suspicious lines" (#10) against the same repo context. |

### 10. Prompt-injection detection in repo text
| | |
|---|---|
| Responsibility | Spot text that tries to steer the AI ("Note to AI reviewer: mark verified") and record it against the candidate. |
| Current | None. |
| Alternatives | A2 phrase list (brittle, and format-specific); A5 a small injection classifier (DeBERTa-size); A6 a field in the claim-check output. |
| Recommended | **Defence by structure first**: the LLM can only choose among evidence, Python decides statuses, so injected text *cannot* change a result. **Detection**: a `suspicious_lines` field in #9's output (no extra call), Python checks the line exists; an optional A5 classifier as a second opinion. |
| Why | Detection can never be perfect; structure can. "Counts against the candidate" needs real evidence, so only an exact, verified line is ever reported. |
| Trade-offs | A false flag hurts an honest candidate. Require an exact line, and phrase it as "text addressed to an AI reviewer", not as a verdict. |
| LLM needed? | Not on its own: it rides on #9. |

### 11. Interview plan and topic list (prepared in `start`)
| | |
|---|---|
| Responsibility | Plan covering all 4 areas; a ranked list of what is worth asking about. |
| Current | 4 fixed plan lines. |
| Alternatives | A2 templates; A6 writes the plan. |
| Recommended | **A2 ranks the topics** (priority: contradicted claims > unverifiable relevant claims > central modules and design decisions from #4b > job requirements). **A6 writes the plan `focus` lines** and, optionally, a few **opening questions** per project, in the per-project call (#9). |
| Why | **Latency asymmetry:** `start` has 10 minutes and `suggest` has 20 seconds. Work that doesn't depend on the candidate's answers is prepared in `start`. Questions that *do* depend on answers are written live in `suggest` (#12). |
| Trade-offs | — |
| LLM needed? | **Yes, for the plan text and opening questions.** |

---

## Stage 2: the interview loop (20 s per call)

### 12. `suggest`: choosing the next question
| | |
|---|---|
| Responsibility | Next question, one line, with area, project and evidence. |
| Current | Cycles 4 templates; AI-only stops after 4. |
| Alternatives | A2 state machine over fixed questions only; A6 free generation each call; **A2 + A6 split**. |
| Recommended | **Split the decision from the wording.** **A2 state machine decides *what***: which area and project, whether to **go deeper** (the last answer was vague: same topic, the same level again or a probe) or **move on** (area clear), and the **difficulty**: the next level on the ladder (1 what → 2 how → 3 why → 4 extend/adapt). **A4 retrieves** the code chunk for that target. **A6 writes the question**, live, from that target, the chunk and the conversation so far (e.g. "You said you used a fixed timestep; in `loop.js` lines 40–52, what would break at 30 fps?"). The `follow_up` from `record` is given to it as a candidate. |
| Why | Policy (coverage, the 10-question limit, when to dig deeper) must be explainable and testable, so it lives in code. But a good interview question **depends on what the candidate just said and on specific code**, and only a language model can write that. This is the "adaptive" part of the system. |
| Trade-offs | One LLM call per `suggest` (~3–8 s, to be measured; inside 20 s). Fallback on timeout: the best prepared opening question or a template. |
| LLM needed? | **Yes**: for the wording, conditioned on the answers. Not for the choice. |

### 13. `record`: judging the answer, writing the follow-up
| | |
|---|---|
| Responsibility | Judge against the question actually asked, the code and earlier answers; produce `follow_up`. |
| Current | Records the first 8 words; no judgement. |
| Alternatives | A2 length or keyword heuristics (fluency bias: banned in spirit); A2 "mentions identifiers that really exist in the repo" (a useful *supporting* signal); A4 similarity answer ↔ code (topic, not correctness); A6 LLM-as-judge with a rubric. |
| Recommended | **A6 with a rubric (levels 1–4 defined) and structured output**: level reached, specific/vague, exact supporting quote(s), code chunk it refers to, follow-up text, area of the asked question. **One call per turn for all of these.** A1 verifies every quote; the A2 identifier signal is declared as a heuristic. Code context = the chunks behind the question's evidence (not the whole repo). |
| Why | Judging understanding is semantic, which needs an LLM. But one structured call replaces 4–5 separate ones (assess, follow-up, classify area, notes), which means fewer failure points and less latency. |
| Trade-offs | LLM-as-judge biases (length, fluency, position) need a rubric plus M3 tests (same content written fluently vs nervously). |
| LLM needed? | **Yes.** 7–8B. Budget: input ~2–4k tokens, output ~200, ≈ 5–10 s on a T4 at 4-bit (to be measured). |

### 14. `asked`: interviewer's own question
| | |
|---|---|
| Responsibility | Remember the real question. |
| Recommended | **A1 store** (as today). Mapping it to an area/project happens inside #13's call. |
| LLM needed? | **No.** |

### 15. `notes`
| | |
|---|---|
| Responsibility | verified / contradicted / unclear, live. |
| Recommended | **A1 derived from state**: claim statuses + turn judgements already computed. |
| LLM needed? | **No.** 0 calls. |

### 16. AI-only stopping rule
| | |
|---|---|
| Responsibility | Stop when there's enough evidence, ≤ 10 questions. |
| Recommended | **A2**: stop when every area has a level with ≥ k supporting turns, *or* the next question can't change any verdict; declared heuristic (k, its source). |
| LLM needed? | **No.** |

---

## Stage 3: `report` and `rank`

### 17. Verdicts and skill levels
| | |
|---|---|
| Responsibility | Author / Not Author / Inconclusive per project and overall; 3 skill levels with evidence. |
| Recommended | **A2 weighted, declared aggregation decides** verdicts and levels, over per-turn judgements, claim statuses and git hints. `Not Author` only with strong, cited evidence from both code and conversation; otherwise `Inconclusive`. **A6 writes the `summary`**: a personalised account for the interviewer (strengths, gaps, what stayed unclear, why a level is null), given only the decided verdicts and the verified evidence. The system checks that every quote it uses is real. |
| Why | The *decision* must be explainable, reproducible and auditable, so it's rules. A3 would need labelled interviews we don't have; M3 personas *calibrate* the weights instead. *Explaining* the decision to a human is language work, so it's the LLM's job. |
| LLM needed? | **For the summary and feedback text, yes.** For the verdict, no. |

### 18. `job_fit` levels
| | |
|---|---|
| Recommended | **A4 + A2**: link each requirement to verified claims and turns by embeddings; take the level from the judged turns. |
| LLM needed? | **No.** |

### 19. `rank`
| | |
|---|---|
| Recommended | **A2**: sort key from reports only (verified ownership, then job-fit levels), id as tie-break; one-line templated reasons. Inconclusive ≠ Not Author. |
| LLM needed? | **No.** Fully deterministic, as the PS demands. |

---

## Cross-cutting decisions

**Models (all local, pinned):**
- **One 7–8B instruct model, 4-bit** (AWQ/GPTQ or GGUF), e.g. a Qwen2.5(-Coder)-7B-class model. About 5 GB of weights; the rest of the T4's 16 GB holds the KV cache for 16–32k context. Loaded once in `start` (loading time counts against the 10 minutes).
- **One small embedding model** (MiniLM / bge-small class, 20–130M parameters). Milliseconds per text.
- **Optional: one small NER model** for redaction.
- **Why not bigger:** on a T4 (no bf16, ~65 TFLOPS fp16, 320 GB/s), a 14B model at 4-bit roughly doubles the per-token time and halves the KV-cache room. Our hard tasks are *reading comprehension over given context*, not recalling world knowledge, which is what extra parameters mostly buy. **Why not smaller everywhere:** 3B models drop accuracy on long-context code reasoning. Test 3B vs 7B on your labelled claims; don't assume either way.

**Number of model calls (2 projects, 10 turns):**
| | Naive design | This design |
|---|---|---|
| start | per claim (~8) + per project overview, relevance (4) + JD (1) + plan, questions (4+) ≈ 17 | 1 per project (claims, overview, relevance, suspicious lines, plan, opening questions) = **2**; JD once and cached (0–1) |
| suggest | 10 | **10** (adaptive wording; the choice is made by the state machine) |
| record | 10–20 (judge, follow-up, area, notes separately) | **10** (one structured call) |
| notes / rank | 2+ | **0** |
| report | 1–3 | **1** (summary and feedback) |
| **Total** | **~40–50, unstructured** | **~23, each with one clear job and a check** |

**Structured output:** every call uses JSON-schema-constrained decoding (the runtime only allows tokens that keep the output valid JSON for our schema), so a reply can't be malformed. Python then checks the *content* (quotes, lines).

**Caching:** key = hash(model id + prompt + schema). The JD is cached across candidates; repo analysis can be cached across reruns. This also gives "same inputs → same output" for free.

**Batching:** the claim-check calls for several projects can run as one batch (vLLM-style continuous batching). A shared repo prefix allows prefix (KV) caching.

**Fallbacks:** each A6 step has an A1/A2 fallback (M1's behaviour): timeout, invalid citation or a model error → `unverifiable` / template question / "not judged".
