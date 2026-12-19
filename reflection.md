# Task 3: Reflection — Guidelines for Human–AI Collaboration

*SEEM5660 Agentic AI for Business and FinTech, Individual Homework 05*

## 1. The partnership I want

I want a partnership in which the human and the AI do not pretend to be the same kind of thinker. The human owns the purpose, the context, the values, and the final accountability. The AI brings speed, breadth, tirelessness, and the ability to hold many possibilities at once. An ideal collaboration therefore feels less like "asking a smarter friend" and more like working with a very fast, very literal research assistant who never gets tired but also never knows what matters.

The most useful principle is **propose, then dispose**. The AI should generate options, evidence, drafts, and critiques. The human should decide which option serves the actual goal. This is not a ritual of control; it is a division of labour that matches each party's strengths. The AI is excellent at producing a plausible answer, and that is exactly why the human must be excellent at asking whether the answer is *the right answer for this purpose*. Plausibility is not truth, and fluency is not judgment.

A second principle is **make claims checkable**. The best AI outputs are not the most confident ones; they are the ones whose path can be inspected. In this course, the self-improving analyst is a good example. It does not merely say a number. It writes a formula, and a calculator evaluates the formula. That small design choice turns an opaque assertion into a reproducible calculation. In general, I want to prefer outputs that come with sources, intermediate steps, test cases, or a way to reproduce them. A claim I cannot check is a claim I should hold loosely.

A third principle is **calibrated trust**. Trust should not be a global setting ("I trust AI" or "I do not trust AI"). It should be local, task-specific, and revised by evidence. I trust a calculator with arithmetic; I do not trust a language model with an unexplained total. I trust a retrieval system to find a passage; I do not trust it to decide whether the passage is relevant to an investment thesis. Calibration means keeping a mental record of where the AI has been reliable, where it has failed, and why. Every failure should adjust the next interaction.

Finally, I want **reversibility and a clear stopping point**. Before delegating, I should know what "done" looks like and how I can undo or correct the result. The AI should make me more willing to experiment, not more afraid to be wrong. In the Homework 5 loop, a candidate rewrite is kept only if it clears a held-out check set. The keep rule, the margin, and the round limit are all forms of reversibility: the system can try, fail, and return to the previous version without losing the good version. That is a healthy pattern for human–AI work too. Try a new workflow; keep it only if it survives an independent test.

## 2. Using AI without outsourcing my own development

There is a real risk that the AI becomes a substitute for thinking rather than a tool for thinking. The danger is subtle: the answer arrives, it looks reasonable, and the effort that would have built my understanding never happens. Over time, the skill that atrophies is not just arithmetic or recall; it is the habit of sitting with an ambiguous problem long enough to form a view.

I want to use AI in a way that keeps that habit alive. Three practices help.

**First, I write the question before I ask the question.** A useful prompt is already an act of thinking. What exactly am I trying to decide? What would count as a good answer? What do I already believe, and what evidence would change my mind? Writing this down before seeing the AI's response forces me to expose my assumptions. It also makes the AI's answer easier to evaluate, because I have a standard rather than a vibe.

**Second, I use AI as a critic more than as an oracle.** I try to ask "What is wrong with this argument?", "What would a skeptical reviewer say?", "What evidence would falsify this?", and "What am I not seeing?" An oracle ends the conversation by giving an answer. A critic extends the conversation by making me defend or revise my own position. The critic role is often more valuable precisely because it pushes back against my first draft instead of replacing it.

**Third, I keep some work deliberately AI-off.** Deep reading, the first draft of a synthesis, the decision about what matters, and the final edit are places where I want my own judgment to do the work. I can use AI to find sources, generate alternatives, check consistency, and point out blind spots, but I should not let it write the sentence that expresses my considered view. The point is not purity. The point is to protect the parts of the process where my understanding is actually formed.

I also want to keep a **judgment journal**: a short record of decisions, what I expected, what happened, and what I learned. This is the human analogue of an evaluation set. Without it, experience becomes a vague feeling. With it, I can see which prompts, workflows, and habits actually improve my thinking, and which ones merely make me sound productive.

## 3. Expanding agency rather than diminishing it

A good AI system should increase the range of things a person can attempt. It should absorb drudgery so that attention can move to the parts of the work that require taste, responsibility, and context. It should also make it easier to ask better questions, learn unfamiliar material, and test ideas cheaply. In that sense, AI can be a genuine expansion of human agency.

But expansion is not automatic. The same system can create dependence, narrow attention, and quietly centralize judgment in a small number of model providers. I think three safeguards matter.

**Keep the human in the loop for consequential decisions.** The loop should be meaningful, not decorative. A human who sees only a final recommendation and a "yes" button is not really in the loop. A meaningful loop shows the evidence, the alternatives, the uncertainty, and the cost of being wrong. It also gives the human a real ability to say no.

**Preserve choice and portability.** I should be able to export my data, switch tools, and continue my work without the AI. Systems that make themselves indispensable by making exit painful are not expanding freedom; they are capturing it. This is why open formats, clear data policies, and the ability to run parts of a workflow locally matter.

**Design for attention, not engagement.** The most valuable AI is not the one that keeps me in a chat window. It is the one that helps me finish a task and leave with a clearer mind. Metrics such as "time spent" or "messages exchanged" can be actively misleading. I would rather measure whether the collaboration produces a better decision, a better artifact, or a better understanding.

The Homework 5 setup illustrates a healthy allocation of agency. The human defines the objective, the six question kinds, the scoring rule, the validation set, and the acceptance threshold. The AI does the repetitive work of proposing instructions and answering questions. The optimizer can change the analyst's instructions, but it cannot change the goal or the evaluation. That separation is exactly what I want in a real partnership: the AI is powerful inside a frame that the human has deliberately chosen.

## 4. Building agents as a way of becoming a better thinker

Building an AI agent changes the builder in ways that are easy to overlook. To build one, I have to specify what success means. That is harder than it sounds. In Homework 5, "answer the question correctly" had to be turned into a concrete check: a number within 0.5% of the desk's number, or within 0.01. Once the objective is written down, vagueness has nowhere to hide. I learned that a poorly specified objective does not produce a mysterious failure; it produces a very predictable failure that I chose.

Building an agent also makes me confront my own assumptions. The optimizer in this homework is only as good as the mistakes the designer chooses to show it. If I show only one kind of error, the loop overfits to that kind. If I show the model's answer but not its reasoning, I may reward the right number for the wrong reason. The agent is a mirror of what I measure. That is a useful lesson for any collaboration: tell me what you reward, and I can tell you what you will get.

Debugging an agent teaches a distinct kind of humility. When the system fails, the tempting response is to blame the model. But often the failure comes from an ambiguous instruction, a leaky evaluation, a mislabeled example, or a success metric that did not capture what I actually wanted. The disciplined response is to locate the error in the specification, the data, or the loop before blaming the intelligence. That habit transfers directly to human work. Most disagreements are not failures of intelligence; they are failures of shared context and unstated criteria.

Finally, building agents teaches me to keep only what survives evidence. The self-improving loop is a small model of how I would like to revise my own beliefs: make a change, test it on cases that were not used to invent it, keep it only if it is genuinely better, and avoid rounding away the detail that matters. It is a modest algorithm, but the discipline behind it is broad. It says: do not fall in love with your new idea; give it a fair test; and be willing to return to the previous version.

## 5. The guidelines I will actually use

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
