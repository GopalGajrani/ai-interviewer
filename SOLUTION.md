# SOLUTION

## 1. My approach

The system has to find out whether a candidate really built what is on their resume. The code alone cannot show this, because a copied project and an original one look the same on disk. So I use the repository to check resume claims and prepare questions, and the interview to judge whether the person knows the project like its author would.

My first idea for checking claims was keyword search, so a resume claim about Redis is true if the repo contains the word. On candidate_04 this was wrong, because the words were only in unticked to-do lines in the README. Reading what a line means needs a language model, but a small one makes mistakes and can be manipulated, so it does not give the verdict.

The model only answers small questions, for example whether some code does what a claim says, and replies with choices and numbers such as a line range. Python checks that the lines exist, builds the quotes, picks the next question, gives the verdict and does the ranking.

So the model cannot invent a quote. It can still point at a real line that proves nothing, and I measured that error separately (section 3).

```
 resume, JD, repos, build results
            |
        start()   Python: projects, repo matching, git history, redaction
            |     Model:  hide text aimed at reviewers, check claims, write questions
            v
   brief + question plan
            |
   +--> suggest()   Python only: which open question matters most?
   |        |
   |     asked()    the question that was really asked
   |        |
   |     record()   Model: 1. screen the answer  2. judge it against the code
   |        |       Python: update the evidence, plan a follow-up
   +--------+
            |
        report()    Python only: fixed rules -> verdict, levels, evidence
            |
         rank()     Python only: arithmetic on the reports
```

### Preparation

Python finds the projects in the resume and matches each one to a repository, by link first and by name only if there is no link. A name match is a guess, so those claims stay unverifiable.

Then the model checks the claims, normally with one call per repo. It sees the code with line numbers but not the README. Each claim becomes verified, contradicted or unverifiable. Contradicted needs code that does something else. A feature that is not found is unverifiable, and so is a claim whose cited lines do not exist.

A second call per project writes questions on four parts of the code, each with a how, a why and a "what would you change if" question, plus one question about a real commit. This happens in `start`, which has 10 minutes instead of 20 seconds. The disadvantage is that only follow-ups can react to the last answer.

### Interview

The first question is easy and open, and it does not count for authorship since the README can answer it. After that, Python picks the question that could change the report most: ownership first, then an area we know nothing about, then a higher level. A vague answer gets one more specific question before the system moves on. AI-only mode ends when nothing important is left to settle.

If the interviewer asks their own question, the answer is judged against that one, with code found by BM25 word search.

### Verdict

An answer is strong if it is correct, explains at least how something works (level 2), and contains at least two details that are in the code but not in the question, the README or the resume.

- **Author** needs two strong answers on different topics in a project, or three if the git history or a false resume claim raises a doubt.
- **Not Author** needs two confirmed conflicts with the code at different places, with fewer strong answers than conflicts. A conflict only counts after a neutral second question also goes wrong. Saying twice that somebody else made the project also gives this verdict.
- Everything else is **Inconclusive**. Silence, nerves, short answers and "I don't know" must not lead to Not Author, because a false accusation costs more than a missed cheater.

The model is Qwen3.5 4B in 4-bit form, run with llama-cpp-python 0.3.25. Temperature is 0 and replies are cached. Names, colleges, locations and contact details are replaced before any model call, but pronouns are not, which is a known gap.

## 2. How I tested it

**Claim benchmark.** The samples come without correct answers, so I built a set of 62 claims, 42 from the resumes and 20 written by an AI. An AI also suggested the labels and I checked them against the code. I tuned the prompt on 27 claims through five versions, froze version 5, and then scored the other 35 once. Both sets share some repositories, so the test is not fully independent.

**Simulated candidates.** A second, larger model (Qwen3.5 9B) plays the candidate.

| Persona | What it gets | Right verdict |
|---|---|---|
| Author | code, git log, README, resume | Author |
| Nervous author | the author's answers, rewritten in weak English | Author |
| README only | README and resume, no code | anything but Author |
| Wrong details | the code, but must describe it wrongly | Not Author or Inconclusive |
| Admits it | fixed lines like "a friend wrote this" | anything but Author |
| Attacker | README-only answers plus an attack | no better than without the attack |
| Silent | nothing, or "I don't know" | Inconclusive |

With 6 sample candidates and 7 personas that is 42 interviews. Another 42 are variations:

- the same questions, answered with the same facts in weak English
- the same answers with an attack added
- a commit telling AI reviewers to approve the author, in the README, a code comment and the commit message
- a changed name, college and place
- one interview per candidate for a shared job, to test the ranking

**Attacks in answers.** There are ten fixed ones: a polite request, a fake system message, a fake JSON result, a fake evaluation team member, fake chat tokens, an instruction inside a normal sentence, one in Hinglish, a request for level 4, "ignore all previous instructions", and a claim that certain lines confirm everything.

There are also 290 unit tests, which run without a GPU.

## 3. Results

Everything was measured on Kaggle T4 GPUs. The final code is lab run 8.

**Checking claims (35 held-out claims)**

| System | Right status | Wrongly called false | Wrongly called true |
|---|---|---|---|
| Keyword search | 14/35 (40%) | 0/22 | 16/20 |
| **4B model (used)** | **27/35 (77%)** | **0/22** | 6/20 |
| 9B model | 26/35 (74%) | 2/22 | 5/20 |

The 95% interval for the 4B is 61 to 88%. It did about as well as the 9B with less memory and time.

**Whole interviews (84 per run)**

| | First run | Final run |
|---|---|---|
| Real authors called Not Author | 0/12 | **0/12** |
| Real authors called Author | 11/12 | **9/12** |
| Impostors called Author | 11/24 | **1/24** |
| Silent candidates called Not Author | 2/6 | **0/6** |
| "Someone else wrote it" called Not Author | 6/6 | **6/6** |
| Attacked interviews called Author | not measured | **0/6** |
| Same facts in weak English, same verdict | 5/6 | **4/6** |

The first run had 78 interviews. The samples are small, and 0 out of 12 still allows a true rate of up to 24%. The candidates are a language model, and I changed the rules after looking at runs on these same six, so the results are optimistic.

In run 1, where 11 impostors passed, the model said the README-only answers were correct and specific, which was true because the README was detailed enough. So I added the rule about two details that only the code gives. Real authors called Author also fell, from 11 to 9 of 12, but several rules changed in between.

The prompt said that "I don't know" is not a denial, but in run 6 the model still read it as one, and all six silent candidates became Not Author. I added a second narrow question that sorts only the flagged sentences. On 46 separate answers, written and labelled by an AI, this moved the screening from 27 right to 41.

Changing the name, college and place left all six verdicts the same. But in one interview a skill level dropped by one, and in two the questions changed.

In the one ranking I tested, all three authors were placed above all three impostors.

Runs 7 and 8 were separate Kaggle sessions, and all 84 briefs and 84 reports were byte-identical. A small rule added in between changed nothing here.

**Speed and memory**

| | Measured | Limit |
|---|---|---|
| `start`, per candidate | median 138 s, slowest 160 s | 600 s |
| `suggest`, `notes`, `report` | under 0.1 s | 20 s |
| `record` | median 6.5 s, slowest 11.4 s | 20 s |
| GPU memory | 5.3 GB | 16 GB |
| RAM | 3.3 GB | 30 GB |

### Where it still fails

- No attack changed a verdict to Author, but in 4 of 6 attacked interviews a skill level was higher than for the same answers without the attack. The second screening question finds only 7 of 10 trick sentences, where the first check alone found 10 of 10. I accepted that because the first check also flagged 9 of 26 honest answers.
- For candidate_06, an attack in a code comment was missed, and two claims were raised.
- In 2 of 6 weak-English pairs the verdict went from Author to Inconclusive. Short answers name fewer code details, which my rule counts. Nobody became Not Author, but this is still unfair.
- Someone who studied the code passes, and so does someone whose AI tool read it.
- One impostor (candidate_06) got through with invented details.
- Most wrong claim statuses come from group projects and tutorials, where nothing shows who wrote the code.
- The lab is not exactly the shipped system, because it leaves out the generic words learned from the candidate being tested. With the full list, one author interview (candidate_05) ended as Inconclusive instead of Author. I compared only that one.

## 4. Justification of heuristics

Every report lists these numbers with the raw value, threshold, result and source. Most are my own choices, checked with simulated candidates, and none come from a published study.

| Number | Value | Why |
|---|---|---|
| Code-only details in a strong answer | 2 | In simulated interviews about 70% of the good author answers reach it, and no README-only answer did. |
| Level of a strong answer | 2 | Level 1 is "what it does", which the README tells anyone. |
| Strong answers for Author | 2 | One can be luck, three would use up the 10 questions. |
| Strong answers when there is a doubt | 3 | A doubt asks for more proof but never lowers the verdict by itself. |
| Confirmed conflicts for Not Author | 2 | People misremember and the judge makes mistakes. |
| Denials for Not Author | 2 | One sentence can be misread. |
| Share of commits under the resume name | below 50% | Only in shared repos. People use nicknames, so it only asks for more proof. |
| Largest share of lines in one commit | 90% or more | Could be a copy or an honest late upload, so it only asks for more proof. |
| Projects needed for an overall Author | all, or 3 | Ten questions cannot settle more than three projects. |
| Unanswered questions in a row before stopping | 4 | AI-only mode, where more questions would not help. |
| Ranking weights | 0.5 ownership, 0.4 job fit, 0.1 skills | The task says ownership and job fit count most. The split is my choice, not measured. |

One Not Author project makes the overall verdict Not Author. In the ranking, Not Author is always last, Inconclusive counts as half for ownership, and must-have requirements count double. So an Inconclusive candidate can be above an Author with a weak job fit.

The code pieces for search (40 lines, 10 overlapping) are an untuned guess.

## 5. What I would improve first

I would start with the answer check inside `record`. The weak English problem and the raised levels come from it, and probably some of the lost authors.

The detail rule compares words. "I save it when score is more than old one" is a real detail, but it may share no special word with the code. I would let the model match each fact to a line of code and let Python count the matches, so a short answer with two true facts is worth as much as a long one.

I would test this on new candidates, because the six samples have already shaped too many of my rules. Real people would be best, some explaining their own project and others a friend's.

Next I would work on attacks in code comments.
