# RESEARCH

Numbers in brackets point to the sources at the end. Product descriptions come mostly from the companies' own pages, and I have not verified them.

## 1. How interviewers evaluate projects today

The simplest way is to pick a project from the resume and say "tell me about this". It costs little, and a good interviewer can go deep. But an interviewer with many candidates cannot read everyone's code beforehand, so the questions stay general and can often be answered from the README.

Some employers also look at GitHub. In an interview study from 2013, Marlow and Dabbish found that employers saw GitHub activity as a more reliable signal than a resume, because the work is visible and hard to fake [1]. "Hard to fake" is less true now, since a complete repository with a clean README can be generated or copied in an afternoon. A public repo also does not show who understood the code.

In a take-home task the candidate builds something small and then explains it. The interviewer knows the task, so the questions are better, but it costs the candidate hours and says nothing about the projects already on the resume.

In structured interviews every candidate gets comparable questions and is scored on a fixed scale. A large review by Sackett and others (2022) put them at the top of the common selection methods, with a mean validity of about .42 and a wide spread around it [2]. A free chat about a project usually has no such scale, so two interviewers can hear the same answer and rate it differently.

So in my system the questions come from the actual code, which is read before the interview, and every candidate is judged on the same fixed scale.

## 2. Tools and AI interviewers

**Karat.** Human interview engineers run live technical interviews for other companies, using structured rubrics [3]. Its strength is trained interviewers with consistent scoring. But its own FAQ calls the interviews resume-blind, which is good for fairness but leaves the candidate's projects unchecked. It also needs a person for every interview.

**HackerRank's AI interviewer (Chakra).** It talks to the candidate during a task and asks follow-up questions, for example why they chose an approach or what would change under a new constraint [4]. Such questions suit my task too. But as far as I could find, it works on tasks inside the platform. I found no documentation that it reads a candidate's own repositories and history. Its integrity signals watch the session, so they cannot tell who wrote a project last year.

**CodeSignal AI Interviewer.** This is a first-round interview with follow-up questions and a written reason for the score. Everyone is scored on the same rubric, and the company says human reviewers calibrate it first and make the final decision [5]. The questions come from the role and its skills and do not use the candidate's code. I found no independent test of its accuracy.

**Codility follow-up questions.** This is the closest product I found. After a take-home task, a model reads the submitted code and asks three questions with two minutes each. The answers are shown to the reviewer and are left out of the score [6]. So the questions are about the person's own code and a human decides, but it supports only single-file tasks. That means no git history, resume claims or larger projects, and it does not adapt over a whole interview.

**HireVue.** It offers recorded video interviews with automatic scoring, which works for large numbers of applicants. It used to analyse faces and stopped after public criticism and a complaint to the US Federal Trade Commission. The company said visual analysis no longer added much value [7]. A score based on how a person looks or sounds is unfair and hard to check.

**Voice AI interviewers.** In a field experiment with about 70,000 applicants for customer service jobs, people interviewed by an AI voice agent got about 12% more job offers, and more of them were still employed after a month. Humans made the hiring decisions [8]. But this is a working paper, the jobs were not in engineering, and nobody had to prove they built something.

**Small projects that read repositories.** Several hobby tools and new products generate interview questions from a GitHub repo. One of them, InterviewKit, builds questions from resume claims and real code, and says openly that it does not prove authorship [9]. That is the right input for this task. From what I could find, most stop after writing questions and do not judge the answers against the code or give a verdict with evidence.

**Plagiarism checkers such as MOSS.** They compare programs with each other and can find copies inside a known group, such as one class. Stanford's own page says MOSS is not a complete automatic plagiarism detector, because it cannot know why two programs are similar, so a person has to look [10]. I could not use this because I have no collection to compare with and no network at run time.

I did not find a tool that checks resume claims against a repository, interviews the candidate about it, and shows evidence for every conclusion, which is what my system tries to do.

## 3. Methods for understanding code

**Keyword search (tried, rejected for claims).** This is fast and easy to explain, but in my benchmark of 35 held-out claims it got only 40% right. It called 16 of 20 claims true that were not, because a word in a file says nothing about whether the thing works. I kept it as a baseline.

**Embeddings (tried, rejected for claims).** An embedding turns a text into numbers, so that similar meanings are close. I tested all-MiniLM-L6-v2 in Colab. "Reduced" and "decreased" scored 0.67, which is fine, but "reduced" and "increased" still scored 0.38. The score mostly shows whether two texts share a topic, and a resume claim shares its topic with the code that contradicts it. So embeddings can help to find code but cannot judge a claim.

**BM25 word search (chosen for finding code).** It ranks pieces of code by the rare words they share with a question. I split names first, so "lap timer" finds `lapTimer`. It fails when the question and the code use different words. I chose it because it needs no extra model or memory and I can explain every result, but I did not measure it against embeddings.

**Giving the model the whole repository (chosen when it fits).** The sample repos are about 3,000 to 16,000 tokens, which fits in a 32,000 token window. The known risk, described in "Lost in the Middle", is that models use information at the start and end of a long text better than in the middle [11]. For larger repos I show the most relevant files and parts. Then a claim can be verified but not contradicted, because the explanation may be in a file the model did not see.

**Parsing the code with syntax trees (considered, not built).** Cutting code at function borders would be cleaner than fixed windows of 40 lines. But it needs a parser per language, and new candidates could use any language, so I left it out until a test shows that the simple windows are a problem.

**Git history (chosen, but only as a hint).** Many small commits look like real work, and one huge commit looks like an upload. Both can mislead, because people squash their history, commit under a nickname, or upload a finished project once. Dates can also be changed. So in my system history can only raise the amount of proof needed for Author.

**Code stylometry (rejected).** Caliskan-Islam and others showed in 2015 that programmers can be recognised by their coding style, using features from syntax trees [12]. It needs other code that we know the person wrote, and I have none. Group work, formatters and AI assistants also blur the style, so the result is too weak to accuse somebody with.

**AI-text detectors (rejected).** Liang and others tested seven detectors, and on average they marked about 61% of TOEFL essays by non-native English writers as AI-written [13]. In a hiring tool used in India this would wrongly flag many honest candidates. Also, someone who used an AI assistant can still understand their project.

**Local language model (chosen for meaning).** I use a model where meaning has to be judged, for example whether some code does what a claim says. I compared a 4B and a 9B version of Qwen3.5, both in 4-bit form. Quantising to 4 bits makes the weights much smaller, so they fit on a T4. On the held-out claims the 4B got 77% and the 9B got 74%. With only 35 claims that is a tie, so I use the 4B, which needs less memory and is faster.

I force the model to answer in a fixed JSON shape so Python can check it. In my first version this made writing 2 to 3 times slower. I wrote my own loop that tests the most likely word first, and on three real prompts it took 26.9 seconds instead of 53.1 with the same output.

## 4. Methods for choosing questions

Research on "questions about learners' code" is close to this task, because students are asked about their own program. In one introductory course, about a third of the students had trouble explaining their own code [14]. Such questions do reveal weak understanding, but a real author can also fail one, so in my system one bad answer is never enough for Not Author.

I considered four ways:

- **A fixed list (rejected).** It is fair and simple, but the same questions for every project are easy to prepare for.
- **Letting the model write every question live (rejected).** Each reply has only 20 seconds, the order would be hard to explain, and a candidate could steer it by saying "ask me about X".
- **A simple ladder (rejected).** The system goes deeper when the answer is good and repeats when it is vague. This can use all ten questions on one topic and forget the other areas.
- **Prepared questions picked by rules (chosen).** The model writes the questions during preparation, using the real code, and Python then picks the one that can change the report the most. The order can be explained and is the same every time. A prepared question does not react to the last answer, so I added follow-ups for vague and conflicting answers.

I prefer "why" and "what would you change" over "what does this do", because someone who read the code for an hour can answer "what". A person with a good AI assistant can answer the others too, and I found no method that fully solves this in a text interview.

## 5. Methods for judging answers

**Comparing the answer with a model answer (rejected).** This means measuring how similar the answer is to an ideal one. As with embeddings, a wrong answer about the right topic still looks similar. It also rewards people who speak like the ideal answer.

**Language model as judge (chosen, with limits).** Zheng and others found that strong models agree with people more than 80% of the time, but also described typical biases: they can prefer longer answers, prefer an answer because of its position, and prefer their own style [15]. That study used large models. Mine has 4 billion parameters, so I trust it less and limit what it does. It judges one answer against the code and does not compare candidates. The prompt says that broken English with a correct fact is worth the same as fluent English. The model gives a category and a level and points at the lines, but it never sees or gives the final verdict. Python also checks that a strong answer holds details which the README does not give. I added this check because in my tests the model alone let 11 of 24 simulated impostors pass, and most of them had only read a good README.

**Letting the model write the verdict (rejected).** It is less code, but I could not explain such a verdict to the candidate or test it without a GPU. Fixed rules are more rigid but easy to read.

**Several votes from the same model (not used).** Asking three times and taking the majority can reduce random errors. But at temperature 0 the replies are the same each time, and at a higher temperature the result is harder to repeat. It would also take three times as long. I ask a second, narrower question instead, and only when the first one flags something.

## 6. Manipulation

Greshake and others described indirect prompt injection in 2023, where instructions are hidden in data that a model reads later [16]. Here that can happen in a repository or in a candidate's answer.

Telling the model to ignore such instructions is easy, but in my tests it did not always hold. I did not use a list of forbidden phrases, because it is easy to get around with other words or another language. Instead, a separate short call finds sentences aimed at the grader and removes them before the judge sees the text. It still misses some. The strongest protection is that even a fooled model can only return a category, some numbers and short comments. The output has no field for a verdict.

## 7. Conclusion

On my held-out claims, the 9B model was no better than the 4B one. The larger improvement in the simulated interviews came after changing what the model is asked and what it is allowed to decide.

## Sources

1. Marlow, Dabbish. Activity traces and signals in software developer recruitment and hiring. CSCW 2013. https://www.cs.cmu.edu/~xia/resources/Documents/Marlow-cscw13.pdf
2. Sackett, Zhang, Berry, Lievens. Revisiting meta-analytic estimates of validity in personnel selection. 2022. Summary: https://www.siop.org/tip-article/is-cognitive-ability-the-best-predictor-of-job-performance
3. Karat. https://karat.com/karat-interview/
4. HackerRank AI interviewer. https://techcrunch.com/2026/10/05/hackerranks-ai-interviewer-offers-a-glimpse-into-what-job-interviews-could-become/
5. CodeSignal. https://codesignal.com/products/ai-interviewer
6. Codility. https://support.codility.com/hc/en-us/articles/39175728044689-Follow-Up-Questions-for-Take-Home-Assessments
7. HireVue. https://www.shrm.org/in/topics-tools/news/talent-acquisition/hirevue-discontinues-facial-analysis-screening and https://epic.org/?p=19432
8. Jabarian, Henkel. Voice AI in firms. https://www.chicagobooth.edu/review/does-ai-beat-humans-recruiting
9. InterviewKit. https://devpost.com/software/interviewkit-gs1xna
10. MOSS. https://theory.stanford.edu/~aiken/moss
11. Liu and others. Lost in the middle. https://arxiv.org/abs/2307.03172
12. Caliskan-Islam and others. De-anonymizing programmers via code stylometry. USENIX Security 2015. https://www.usenix.org/conference/usenixsecurity15/technical-sessions/presentation/caliskan-islam
13. Liang and others. GPT detectors are biased against non-native English writers. https://arxiv.org/abs/2304.02819
14. Lehtinen and others. Students struggle to explain their own program code. https://arxiv.org/abs/2104.06710
15. Zheng and others. Judging LLM-as-a-judge with MT-Bench and Chatbot Arena. https://arxiv.org/abs/2306.05685
16. Greshake and others. Not what you've signed up for. https://arxiv.org/abs/2302.12173
