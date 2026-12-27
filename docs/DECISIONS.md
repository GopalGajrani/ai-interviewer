# Design decisions

One entry per decision: what we chose, what else was possible, what it costs, and what would change our mind.
Code: `interviewer/`. Numbers measured on a T4 are in `docs/RESULTS.md`.

## 1. The model reads, Python decides
The model answers small questions about meaning (does the code do this? is this answer correct?). Python picks the next
question, counts evidence, gives the verdict and ranks.
- **Other option:** let the model write the verdict.
- **Cost:** more code and fixed rules that can be too rigid.
- **Why:** a rule can be explained, tested without a GPU, and gives the same result every time.

## 2. Evidence is pointed at, never written
The model replies with a line range, a sentence number or a commit number. Python builds the quote. `checks.py` looks up
every reference again before a reply leaves.
- **Cost:** real evidence can still be the wrong evidence. That is measured with labelled claims, not assumed.

## 3. Two model calls per project before the interview, two short ones per answer
Questions are written in `start`, so `suggest` needs no model. Only `record` waits: a short screening, then the judging.
- **Other option:** write each question live, using the conversation.
- **Cost:** prepared questions do not use the last answer. Follow-ups after a vague or conflicting answer do.
- **Why:** 20 s per reply is a hard limit, and breaking it means the system is not judged.

## 4. What counts as a strong answer
Correct, at least level 2 (how it works), and with at least 2 details that are in the code but not in the question, the
README or the resume. Words used about any project ("file", "check") do not count (`generic_words.txt`).
Two strong answers on different topics are needed per project. A third is needed when the git history or a false resume
claim raises a question.
- **Why the detail rule exists:** in the first lab run the model alone called 11 of 24 impostors Author. Most had only read
  the README. The model said "correct and specific", and it was right: the README was that good.
- **Other options:** ask the model "could this come from the README?" (one more judgement that can be wrong), or make
  questions harder (hurts real authors too).
- **Cost:** about 30% of the good answers of simulated authors do not reach 2 details, so some authors end as Inconclusive.
- **What it cannot do:** someone who studied the code itself passes. So does someone whose AI tool read the code.

## 5. A conflict gets a second question before it counts
An answer that the code contradicts leads to a neutral question. Only a second conflicting answer confirms it, and two
confirmed conflicts at different places are needed for Not Author.
- **Other option:** count every conflict at once.
- **Cost:** up to two questions of the ten per conflict, and some impostors end as Inconclusive.
- **Why:** people misremember, and the judge makes mistakes. A false accusation is the most expensive error in this task.

## 6. Vague, short, nervous or missing answers never lead to Not Author
They leave the result Inconclusive.
- **Cost:** someone who says nothing is never caught, only not confirmed.

## 7. Git history only raises the bar
A shared repository with few commits under the candidate's name, or one commit with almost all code, asks for one more
strong answer. It never lowers a verdict by itself.
- **Why:** people commit under nicknames, squash history, or upload finished work.

## 8. Easy question first, then the doubtful claim
The first question is open and easy. It does not count towards authorship, because a README can answer it.
- **Cost:** one of ten questions.
- **Why:** opening with a doubt can unsettle an honest person.

## 9. One more try after a vague answer, then move on
- **Other options:** keep asking (uses up the budget), or move on at once (no second chance).
- **Cost:** one question per vague topic.

## 10. Questions are shared between projects
One project may take only its share of questions before the others get their turn. With more than three projects, three
supported ones are enough, because ten questions cannot settle more.

## 11. Answers are screened before they are judged
A separate short question finds sentences aimed at the grader. They are removed, and only then is the code searched and the
answer judged, so the judge reads the same text with or without the attack. The report says that it happened.
- **First version:** the judge itself had to report such sentences. It noticed about half of the attacks in our lab, and
  some of the missed ones raised a level.
- **Cost:** one more short model call for every answer, and a normal sentence that is wrongly flagged is lost.

## 11a. "I did not write this" is asked twice, "I don't know" never counts
The same screening looks for a plain denial. Two denials in two different answers give Not Author.
- **First version:** the judge read "I don't know" as a denial and called 2 of 6 silent candidates Not Author.
- **Second version:** the screening asked for denials directly. It called all 6 silent candidates Not Author, although its prompt says
  that "I don't know" is not a denial. A prompt is a request, not a guarantee.
- **Now:** the first look only flags sentences, and a second, narrow question sorts the flagged ones into five kinds. Only
  "somebody else made it" counts as a denial, and only "tries to influence the grading" is removed.
- **Cost:** about one more short call when something is flagged, and some attack sentences are now let through (7 of 10 found
  instead of 10 of 10). We accepted that because accusing an honest silent person is the worse mistake.
- **If the second look gives no reply:** flagged attack text is still removed, and no denial is accepted.

## 11b. An answer that names nothing cannot be correct
The judge has just read the code, and sometimes it credits an empty answer with what it read there: 5 of 18 placeholder answers in
our sample runs were called correct. So Python checks that an answer called correct or a conflict shares one specific
word, or three ordinary ones, with the code, the question, the README or the resume. Otherwise the answer is vague.
- **Checked:** lab run 8 repeated run 7 with this rule, and all 84 reports came out identical.
- **Cost:** a true answer with only one or two ordinary words in common counts as vague. It gets one more question.

## 12. A repository that is too large is shown in part
Whole files first, by relevance, then the best parts of large files. What was shown can prove a claim. It cannot
contradict one, because a file that was not shown may explain the difference.

## 12a. Admitting that a resume claim is wrong is not held against the answer
The claim is already listed as in conflict with the code, and it asks for one more strong answer. Counting the honest
admission as a second conflict would punish honesty.

## 13. Search by words (BM25), without an embedding model
- **Other option:** embeddings, which also find different words for the same thing.
- **Cost:** a question that shares no word with the code finds nothing.
- **Why:** no extra model or memory, results that can be explained, and names in code are usually repeated in questions.
- **Not measured:** we did not compare the two.

## 14. Ranking is arithmetic on the reports
`0.5 x ownership + 0.4 x job fit + 0.1 x skills`; Not Author is always last; must-have requirements count twice.
- **Cost:** the weights are a choice, not a measurement.
- **Consequence to know:** an Inconclusive candidate with full job fit can be placed above an Author with a low one. The
  reason line says how much a settled verdict would add.
