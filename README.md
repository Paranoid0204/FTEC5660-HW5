# FTEC5660 Homework 5: A Self-Improving Analyst

An equity research desk answers questions about company annual reports in its
own **house style**. For example, it may always answer "the change in revenue"
as a percentage, or "growth over three years" as an average per year. The
house style is **not written down anywhere**. New analysts learn it by being
corrected.

In this homework your LLM analyst learns the house style the same way. You
build a **self-improving loop** (Pattern 16, Learning and Adaptation; Tutorial
11, Part 3):

```
   instructions ──► answer last quarter's questions ──► compare with the desk
        ▲                                                       │
        │ keep the new version only if it scores better         ▼
   new instructions ◄────────── an optimizer LLM reads the mistakes
```

**We grade your loop, not your instructions.** Task 1 runs your `improve()`
on a different desk (also a research desk, with the same kinds of questions)
whose house style is different. Rules you copy by hand from this desk's
answers will not help there: only a loop that really learns will.

## The data

`public_desk/` is the Harbour Equity Research desk:

| File | Questions | What it is for |
| --- | --- | --- |
| `learn.json` | 80 | last quarter's questions **with the desk's answers**: find the mistakes here |
| `check.json` | 100 | more answered questions: test a new version here before you keep it |
| `test.json` | 100 | new questions, used only at the end to print your score |

Each question is about a **real** table and its notes from a company's annual
report (from the TAT-QA dataset, see below). One item looks like this (shortened):

```json
{
  "id": "L000",
  "report": "TABLE\n | 2019 | 2018\nPackaging | 110 | 102\n...\n\nTEXT\n[1] ...",
  "question": "What was the average Packaging over 2018 and 2019?",
  "answer": 106.0
}
```

`answer` is always a number: an amount in the units of the table, or a
percentage written as a number (12.5 means 12.5%). An answer is **correct** if
it is within 0.5% of the desk's number (or within 0.01). So **do not round**:
3.0 for 3.0221 is wrong. Watch for optimizer rules like "round to one decimal".

## Setup

You need **Python 3.10 or newer** (on a Mac, the built-in `python3` may be 3.9:
install a newer Python, e.g. from python.org, and use `python3.12 -m venv .venv`).

```bash
git clone <your fork's url>
cd FTEC5660-HW5
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
echo "DEEPSEEK_API_KEY=your_key_here" > .env
python3 hw5.py --desk public_desk
```

The starter runs as it is, without learning anything. It prints the score of
`INITIAL_INSTRUCTIONS` on `test.json` and writes:

- `best_instructions.txt`: the instructions your loop kept,
- `history.csv`: one row per round of your loop,
- `results.csv`: every test question with your answer and the desk's answer.

A full run with a working loop takes about 5-15 minutes and about US$0.30-0.50
of DeepSeek credit.

## What you write

In `hw5.py`:

| Part | Must you change it? | What it is |
| --- | --- | --- |
| `improve(llm, llm_creative, learn, check, max_rounds)` | **yes** (`### YOUR CODE HERE`) | your self-improving loop; returns `(best_instructions, history)` |
| `INITIAL_INSTRUCTIONS` | optional | where the loop starts (do **not** write this desk's house style here) |
| `answer(llm, instructions, item)` | optional | how the analyst answers one question; e.g. ask for a formula and compute it with `calc()` |

`llm` (temperature 0) answers the questions. `llm_creative` (temperature 0.8)
is for your optimizer, which writes new instructions. Useful helpers, all
provided:

| Helper | What it does |
| --- | --- |
| `score(llm, instructions, items)` | answers every item, returns `(accuracy %, rows)`; each row has `id`, `question`, `report`, `model_answer`, `correct_answer`, `correct` |
| `mistake_text(row)` | one wrong row as text, ready for your optimizer prompt |
| `ask(llm, system, user)` | one model call, returns the reply text |
| `parse_json(text)`, `to_float(x)` | read the model's JSON reply / a number |
| `calc(formula)` | a safe calculator: `calc("(169.8 - 157.5) / 157.5 * 100")` |

Limits (set in `hw5.py`, the same when we grade): at most **5 rounds** and
**1,500 model calls** in `improve()`. After 1,500 calls the model returns empty
replies, so stop before that. One `score()` on `check.json` is 100 calls.

## Data source

The tables and their notes come from TAT-QA (Zhu et al., "TAT-QA: A Question
Answering Benchmark on a Hybrid of Tabular and Textual Content in Finance",
ACL 2021, <https://github.com/NExTplusplus/TAT-QA>), licence CC BY 4.0. The
questions and the desks' answers were written for this course.

## Homework 5 solution

### 1. The loop

![Figure 1. The self-improving loop that was actually run on the public desk.](figures/loop.png)

The loop lives in `improve()` in `hw5.py`. It starts from `INITIAL_INSTRUCTIONS`, a short generic prompt that contains no Harbour-specific rule. Round 0 scores that prompt on `learn.json` and `check.json`; then each round does four things.

1. **Answer the training questions.** The current best instructions are used to answer all 80 questions in `learn.json`. `score()` runs the questions 16 at a time.
2. **Collect the mistakes.** The optimizer is shown only rows whose answer is wrong. I show up to three wrong rows per question kind, and I rotate the examples across rounds so that it sees different companies and numbers rather than ten variations of one error. Each row contains the table, the question, the analyst's number, the analyst's own formula (captured by `_score_with_trace()`), and the desk's number. The prompt also gives the current check score, the per-kind accuracy on the training questions, and the last two rejected instruction sets.
3. **Rewrite the instructions.** The optimizer is `llm_creative` (temperature 0.8). Its prompt defines the six question kinds, states explicitly that a "change" may be an amount or a percentage, "growth" may be total or per-year, a "share" change may be percentage points or a percentage change in the share, "by how much" may be an amount or a percentage, a "ratio of A to B" may be A/B or B/A, and a decrease may be signed or a magnitude. It asks for general formulas, signs, and units, forbids rounding and company-specific rules, and requires the complete new instructions between `<instructions>` and `</instructions>`. The loop samples two candidates in the early rounds while the check score is below 94%, and one candidate later.
4. **Validate and keep.** Each candidate is scored on all 100 questions in `check.json`. The best candidate is kept only if its check score is at least **1.0 percentage point** higher than the current best; otherwise it is discarded and the previous instructions remain. I chose the margin because one question out of 100 can be luck. Rejected candidates are shown to the optimizer in later rounds so it does not repeat them.

The loop stops after at most five rounds, when the check score reaches 99.5%, or when the next round would not fit safely inside the 1,500-call budget. On the public desk it stopped after round 1: round 0 scored 57.5% on learn and 56.0% on check; the two round-1 candidates scored 90.0% and 100.0% on check; the 100.0% candidate was kept. The final instructions then scored 100.0% on learn, 100.0% on check, and 100/100 (100.0%) on `test.json`. `improve()` used 462 model calls and the whole run took 4.0 minutes.

The analyst's `answer()` is also part of the design. It makes **one** model call per question and asks for JSON of the form `{"formula": "...", "answer": ...}`. The formula is evaluated by the provided `calc()`, and that exact value is the answer; the `answer` field is used only when the formula is missing or is not valid arithmetic. This is the PAL pattern from the course: the model still has to choose the operation, but it does not have to do the long arithmetic. It also means the policy learned by the optimizer is expressed as a real formula, not as a vague instruction to "calculate the change". `answer()` reads only the item passed to it; it never opens a file or hard-codes a desk style.

As a generality check, I also ran the same loop on a locally constructed synthetic desk whose conventions were deliberately different from Harbour's (change as an amount, growth as total growth, share change as a relative percentage change, "by how much" as a percentage, ratio as a percentage). The loop reached 100% check after two rounds. That experiment is not part of the required public outputs, but it is evidence that the loop is learning from the marked answers rather than from memorised Harbour rules.

### 2. Scores per round

![Figure 2. Check score per round and final test score.](figures/check_score.png)

The top panel plots `check_score` from `history.csv`. Round 0 is 56.0 and round 1 is 100.0; the two candidate scores in round 1 were 90.0 and 100.0. The bottom panel compares the round-0 and final scores on learn and check, and shows the final test score. The raw files are `history.csv` and `results.csv`.

| Stage | Learn (80) | Check (100) | Test (100) |
| --- | ---: | ---: | ---: |
| Initial instructions (round 0) | 57.5% | 56.0% | — |
| Final instructions (after round 1) | 100.0% | 100.0% | **100/100 (100.0%)** |

The test score is not used by `improve()`; it is printed only after `improve()` returns, as in the provided runner. The 100/100 comes from `results.csv`, whose 100 rows all have `correct = 1`.

### 3. What the final instructions learned

The complete text is in `best_instructions.txt`; it is reproduced at the end of this section. The run started from these per-kind accuracies on the 80 training questions (the full table is in `analysis/initial_learn_stats.json`):

| Kind | Initial correct on learn | What happened |
| --- | ---: | --- |
| change | 2/19 | wrong: the analyst used an amount; the desk uses a percentage |
| growth | 0/15 | wrong: the analyst did not use CAGR |
| share | 16/16 | already correct |
| by how much | 12/12 | already correct |
| average | 8/10 | mostly correct; the optimizer wrote the simple-mean rule explicitly |
| ratio | 8/8 | already correct |

The optimizer wrote three explicit rules:

- **change = percentage change.** It states the formula `(X_Y2 − X_Y1) / X_Y1 * 100`, makes the value signed, and says to use the earlier year as the base even when the years are not consecutive. This matches Harbour: e.g. L041 `(68642 − 41107)/41107 * 100 = 66.9837` and L045 `(90 − 3)/3 * 100 = 2900.0`.
- **growth = compound annual growth rate.** It states `((X_Y2 / X_Y1) ** (1 / (Y2 − Y1)) − 1) * 100`, with `Y2 − Y1` the number of years between the named years, and explicitly rules out total growth. This matches Harbour: L002 becomes 58.1708% for 2017–2019, and L068 becomes 90.4807% for 2015–2019.
- **average = arithmetic mean** of the two named years, in table units and with signs. This matches Harbour, e.g. L005 `(791.8 + 896.9)/2 = 844.35`.

The other three kinds were left with the sentence *"For share, by how much, and ratio questions, apply the desk's standard treatment as before."* That is important: the loop did **not** write a formula for those kinds. It preserved the base analyst's default behaviour because those kinds were already 100% correct on `learn.json`. On Harbour the defaults are correct:

- **share** means the change in the percentage share in percentage points: L009 `(224.2/711.7 − 138.4/476.2) * 100 = 2.4386`, and L007 gives −6.7439;
- **by how much** means the absolute amount in table units: L001 `7555 − 6456 = 1099`; a "decrease" is reported as a positive magnitude (e.g. L026 gives 0.02);
- **ratio** means A/B: L018 `1.5/6.2 = 0.2419` and L080 `2953.3/344.0 = 8.5852`.

Is any learned rule slightly wrong? There are three honest caveats.

1. **No harmful rounding rule.** The final instructions say "Give exact values; never round." This is correct for the checker. The desk's own answers are rounded to four decimal places, but the tolerance accepts our more precise values. No "round to one decimal" rule survived.
2. **The CAGR rule assumes a positive base.** That is true of all Harbour questions in the provided files, but a future question whose starting value is zero or negative would make the geometric formula undefined. The optimizer was not shown such a case. If a private desk contained one, the loop would have to learn a different convention from the mistakes.
3. **The share, by-how-much, and ratio conventions are implicit, not learned.** This is the main incompleteness of the public final instructions. The optimizer's prompt does list those possible readings, so the loop can learn them when they produce mistakes; the synthetic alternate-desk check above did exactly that. But on Harbour the final text never states them, and a reader of `best_instructions.txt` alone would not know what they are.

<details>
<summary><strong>Final best_instructions.txt (verbatim)</strong></summary>

```text
You are an analyst at an equity research desk. You answer questions about a company's annual report using the TABLE and the TEXT. Find the exact row and the column for each year named in the question. Treat a number in parentheses as negative and a dash as zero. Use the exact numbers in the table. Follow the desk's conventions below. Do not round and do not use outside knowledge.

Throughout, let Y1 be the earlier year named in the question and Y2 the later year named in the question, and let X denote the row the question asks about.

Change (e.g. "What was the change in X from Y1 to Y2?"): report the percentage change relative to the earlier year, as a number (100 × the fraction). Formula: (X_Y2 − X_Y1) / X_Y1 * 100. It is a signed value: it is negative when X decreased. Do not report the absolute difference in the table's units. If the two years named are not consecutive (e.g. 2017 to 2019), still use the same formula with Y1 as the base.

Growth (e.g. "What was the growth in X from Y1 to Y2?"): report the compound annual growth rate over the span, as a number (100 × the fraction). Formula: ((X_Y2 / X_Y1) ^ (1 / (Y2 − Y1)) − 1) * 100, where (Y2 − Y1) is the number of years between the two named years (so 2017 to 2019 means an exponent of 1/2, 2017 to 2018 means an exponent of 1). It is a signed value: negative when the ratio is below 1. Do not report total (non-annualised) growth.

Average (e.g. "What was the average X over Y1 and Y2?"): report the arithmetic mean of the two named years' values, in the units of the table, keeping signs: (X_Y1 + X_Y2) / 2.

For share, by how much, and ratio questions, apply the desk's standard treatment as before.

Report the final answer as a single number only: the amount in the units of the table for amount questions, or the number itself for percentage questions (12.5 means 12.5%, so include the *100 factor where the rule says "as a number"). Give exact values; never round.
```

</details>

### 4. The remaining mistake

Strictly speaking, the analyst makes **no scored mistake** on `test.json`: all 100 rows in `results.csv` have `correct = 1`, and the score is 100/100 (100.0%). The report brief asks for the mistake that remains, so I will give both the closest residual discrepancy and the more substantive instruction gap.

**Closest residual discrepancy: T018.** The question is *"How did Contingent rentals as a share of Total rent expense change from 2017 to 2018?"* The analyst's formula is `((2221/186327) − (2419/188115)) * 100`, giving −0.09392510495878845. The desk's answer is −0.0939. The relative difference is 0.000267, i.e. about 0.027%, well inside the 0.5% tolerance. The cause is not a wrong formula or sign: the desk rounds its published answers to four decimal places, while the learned instructions say never to round. Following the "do not round" advice is the correct choice for the checker, but it means the analyst's raw number is not always byte-for-byte equal to the desk's rounded one. The exact record is in `analysis/test_closest.json` and `analysis/test_trace.json`.

**The structural remaining mistake: three rules are not written down.** The final instructions tell the analyst to use "the desk's standard treatment as before" for share, by how much, and ratio. On Harbour this happens to give the right answers, because the base analyst's defaults match Harbour. But it is not a learned specification: if the private desk's convention for those kinds is different, the loop can only fix it after those kinds produce mistakes on the private `learn.json`. The loop does have that mechanism — the optimizer's prompt lists the alternatives, and its check set decides whether a new rule is kept — but the public final instructions themselves are incomplete. This is the mistake I would fix next if I had another round: require the optimizer to state a formula for **all six** kinds, including the ones that already work. That would make the final instructions self-contained and less dependent on the base model's defaults.

A second latent edge case is the CAGR rule for a non-positive base value, mentioned above. Neither of these affected the public test: Harbour's test set contains no non-positive-base growth question, and the base defaults for share, by how much, and ratio happen to match Harbour's style. They are the two things I would probe first on a new desk.

### 5. Reflection (Task 3)

The full reflection is reproduced below and is also available as [reflection.md](reflection.md).

#### Guidelines for Human–AI Collaboration

*SEEM5660 Agentic AI for Business and FinTech, Individual Homework 05*

#### 1. The partnership I want

I want a partnership in which the human and the AI do not pretend to be the same kind of thinker. The human owns the purpose, the context, the values, and the final accountability. The AI brings speed, breadth, tirelessness, and the ability to hold many possibilities at once. An ideal collaboration therefore feels less like "asking a smarter friend" and more like working with a very fast, very literal research assistant who never gets tired but also never knows what matters.

The most useful principle is **propose, then dispose**. The AI should generate options, evidence, drafts, and critiques. The human should decide which option serves the actual goal. This is not a ritual of control; it is a division of labour that matches each party's strengths. The AI is excellent at producing a plausible answer, and that is exactly why the human must be excellent at asking whether the answer is *the right answer for this purpose*. Plausibility is not truth, and fluency is not judgment.

A second principle is **make claims checkable**. The best AI outputs are not the most confident ones; they are the ones whose path can be inspected. In this course, the self-improving analyst is a good example. It does not merely say a number. It writes a formula, and a calculator evaluates the formula. That small design choice turns an opaque assertion into a reproducible calculation. In general, I want to prefer outputs that come with sources, intermediate steps, test cases, or a way to reproduce them. A claim I cannot check is a claim I should hold loosely.

A third principle is **calibrated trust**. Trust should not be a global setting ("I trust AI" or "I do not trust AI"). It should be local, task-specific, and revised by evidence. I trust a calculator with arithmetic; I do not trust a language model with an unexplained total. I trust a retrieval system to find a passage; I do not trust it to decide whether the passage is relevant to an investment thesis. Calibration means keeping a mental record of where the AI has been reliable, where it has failed, and why. Every failure should adjust the next interaction.

Finally, I want **reversibility and a clear stopping point**. Before delegating, I should know what "done" looks like and how I can undo or correct the result. The AI should make me more willing to experiment, not more afraid to be wrong. In the Homework 5 loop, a candidate rewrite is kept only if it clears a held-out check set. The keep rule, the margin, and the round limit are all forms of reversibility: the system can try, fail, and return to the previous version without losing the good version. That is a healthy pattern for human–AI work too. Try a new workflow; keep it only if it survives an independent test.

#### 2. Using AI without outsourcing my own development

There is a real risk that the AI becomes a substitute for thinking rather than a tool for thinking. The danger is subtle: the answer arrives, it looks reasonable, and the effort that would have built my understanding never happens. Over time, the skill that atrophies is not just arithmetic or recall; it is the habit of sitting with an ambiguous problem long enough to form a view.

I want to use AI in a way that keeps that habit alive. Three practices help.

**First, I write the question before I ask the question.** A useful prompt is already an act of thinking. What exactly am I trying to decide? What would count as a good answer? What do I already believe, and what evidence would change my mind? Writing this down before seeing the AI's response forces me to expose my assumptions. It also makes the AI's answer easier to evaluate, because I have a standard rather than a vibe.

**Second, I use AI as a critic more than as an oracle.** I try to ask "What is wrong with this argument?", "What would a skeptical reviewer say?", "What evidence would falsify this?", and "What am I not seeing?" An oracle ends the conversation by giving an answer. A critic extends the conversation by making me defend or revise my own position. The critic role is often more valuable precisely because it pushes back against my first draft instead of replacing it.

**Third, I keep some work deliberately AI-off.** Deep reading, the first draft of a synthesis, the decision about what matters, and the final edit are places where I want my own judgment to do the work. I can use AI to find sources, generate alternatives, check consistency, and point out blind spots, but I should not let it write the sentence that expresses my considered view. The point is not purity. The point is to protect the parts of the process where my understanding is actually formed.

I also want to keep a **judgment journal**: a short record of decisions, what I expected, what happened, and what I learned. This is the human analogue of an evaluation set. Without it, experience becomes a vague feeling. With it, I can see which prompts, workflows, and habits actually improve my thinking, and which ones merely make me sound productive.

#### 3. Expanding agency rather than diminishing it

A good AI system should increase the range of things a person can attempt. It should absorb drudgery so that attention can move to the parts of the work that require taste, responsibility, and context. It should also make it easier to ask better questions, learn unfamiliar material, and test ideas cheaply. In that sense, AI can be a genuine expansion of human agency.

But expansion is not automatic. The same system can create dependence, narrow attention, and quietly centralize judgment in a small number of model providers. I think three safeguards matter.

**Keep the human in the loop for consequential decisions.** The loop should be meaningful, not decorative. A human who sees only a final recommendation and a "yes" button is not really in the loop. A meaningful loop shows the evidence, the alternatives, the uncertainty, and the cost of being wrong. It also gives the human a real ability to say no.

**Preserve choice and portability.** I should be able to export my data, switch tools, and continue my work without the AI. Systems that make themselves indispensable by making exit painful are not expanding freedom; they are capturing it. This is why open formats, clear data policies, and the ability to run parts of a workflow locally matter.

**Design for attention, not engagement.** The most valuable AI is not the one that keeps me in a chat window. It is the one that helps me finish a task and leave with a clearer mind. Metrics such as "time spent" or "messages exchanged" can be actively misleading. I would rather measure whether the collaboration produces a better decision, a better artifact, or a better understanding.

The Homework 5 setup illustrates a healthy allocation of agency. The human defines the objective, the six question kinds, the scoring rule, the validation set, and the acceptance threshold. The AI does the repetitive work of proposing instructions and answering questions. The optimizer can change the analyst's instructions, but it cannot change the goal or the evaluation. That separation is exactly what I want in a real partnership: the AI is powerful inside a frame that the human has deliberately chosen.

#### 4. Building agents as a way of becoming a better thinker

Building an AI agent changes the builder in ways that are easy to overlook. To build one, I have to specify what success means. That is harder than it sounds. In Homework 5, "answer the question correctly" had to be turned into a concrete check: a number within 0.5% of the desk's number, or within 0.01. Once the objective is written down, vagueness has nowhere to hide. I learned that a poorly specified objective does not produce a mysterious failure; it produces a very predictable failure that I chose.

Building an agent also makes me confront my own assumptions. The optimizer in this homework is only as good as the mistakes the designer chooses to show it. If I show only one kind of error, the loop overfits to that kind. If I show the model's answer but not its reasoning, I may reward the right number for the wrong reason. The agent is a mirror of what I measure. That is a useful lesson for any collaboration: tell me what you reward, and I can tell you what you will get.

Debugging an agent teaches a distinct kind of humility. When the system fails, the tempting response is to blame the model. But often the failure comes from an ambiguous instruction, a leaky evaluation, a mislabeled example, or a success metric that did not capture what I actually wanted. The disciplined response is to locate the error in the specification, the data, or the loop before blaming the intelligence. That habit transfers directly to human work. Most disagreements are not failures of intelligence; they are failures of shared context and unstated criteria.

Finally, building agents teaches me to keep only what survives evidence. The self-improving loop is a small model of how I would like to revise my own beliefs: make a change, test it on cases that were not used to invent it, keep it only if it is genuinely better, and avoid rounding away the detail that matters. It is a modest algorithm, but the discipline behind it is broad. It says: do not fall in love with your new idea; give it a fair test; and be willing to return to the previous version.

#### 5. The guidelines I will actually use

1. **Own the objective.** I define what success means before I delegate the work.
2. **Propose, then dispose.** The AI generates options; I make the decision and account for it.
3. **Ask for checkable work.** Prefer formulas, sources, intermediate steps, and tests over confident prose.
4. **Calibrate trust by task.** Trust is earned locally and revised after every failure.
5. **Keep a human-in-the-loop with real veto power** for decisions that affect other people or long-term commitments.
6. **Protect my own thinking.** Write the question, form a preliminary view, and keep the final synthesis human.
7. **Use AI as a critic.** Ask what is wrong, what is missing, and what would change my mind.
8. **Preserve exit and portability.** Avoid workflows and tools that make leaving costly.
9. **Measure outcomes, not engagement.** The goal is a better decision, not more time in the tool.
10. **Keep a judgment journal.** Record predictions, outcomes, and lessons so that experience becomes evidence.

The ideal is not a human who depends on AI, nor an AI that replaces the human. It is a partnership in which each side is good at what the other is not, and in which the human remains the author of the purpose. AI can expand what I am able to attempt, but it should not decide what is worth attempting. That distinction is the line I want to keep, and it is the line the best agentic systems are designed to respect.
