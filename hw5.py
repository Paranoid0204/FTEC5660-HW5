#!/usr/bin/env python3
"""FTEC5660 HW5 starter: a self-improving analyst for an equity research desk.

How this file works
-------------------
Step 1. You run:  python3 hw5.py --desk public_desk
Step 2. The provided code loads the desk's three files:
          learn.json  last quarter's questions WITH the desk's answers
          check.json  more answered questions, to test a new version
          test.json   new questions (used only at the end, to score you)
Step 3. improve() (YOUR CODE) starts from INITIAL_INSTRUCTIONS, finds the
        analyst's mistakes on learn.json, asks an LLM to rewrite the
        instructions, keeps a new version only if it is better, and repeats.
Step 4. The provided code answers test.json with your best instructions,
        writes best_instructions.txt, history.csv and results.csv, and
        prints your score.

You write the part marked ### YOUR CODE HERE. You may also change
INITIAL_INSTRUCTIONS and answer(). Everything below the line
"Everything below is provided" is ready to use: read it to see what the
helpers do.

Grading: we run YOUR improve() on a DIFFERENT desk whose house style is not
the same as this desk's. Rules you copy from this desk's answers will not
help there: only a loop that really learns will.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import operator
import os
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

MODEL_NAME = "deepseek-v4-flash"
MAX_ROUNDS = 5      # improve() may rewrite the instructions at most this often
MAX_CALLS = 1500    # model calls improve() may make (about US$0.40)
WORKERS = 16        # questions answered at the same time

# The analyst's first instructions. You may change them, but remember: we
# grade on another desk, so do not write this desk's house style here.
INITIAL_INSTRUCTIONS = (
    "You are an analyst at an equity research desk. You answer questions "
    "about a company's annual report using the TABLE and the TEXT. "
    "Find the exact row and the column for each year named in the question. "
    "Treat a number in parentheses as negative and a dash as zero. "
    "Use the exact numbers in the table. Follow the desk's conventions below. "
    "Do not round and do not use outside knowledge."
)

# The reply format is added after the instructions on every call.
ANSWER_FORMAT = """
Reply with JSON only: {"answer": <a number>}
Give amounts in the units of the table (no $ or commas) and percentages as a
number (12.5 means 12.5%). Do not round to fewer than 4 decimals."""


# The analyst uses PAL: it writes a formula from the table numbers and the
# calculator (calc) evaluates that formula, so long arithmetic is exact.
PAL_ANSWER_FORMAT = """
Work out the answer as one arithmetic expression using the exact numbers from
the TABLE, then reply with JSON only:
{"formula": "the arithmetic expression", "answer": <the final number>}
Use only numbers and + - * / ** ( ) in the formula. The formula must evaluate
to the final answer. Do not round. Give amounts in the units of the table and
percentages as a number (12.5 means 12.5%). If the desk's instructions specify
a percentage, make sure the formula includes *100.
"""


# The six question kinds.  The wording is the same on every desk; only the
# desk's unwritten convention for the answer changes.
_KIND_ORDER = ("change", "growth", "share", "by how much", "average", "ratio", "other")
_KIND_EXAMPLES = {
    "change": 'What was the change in X from 2018 to 2019?',
    "growth": 'What was the growth in X from 2017 to 2019?',
    "share": 'How did X as a share of Y change from 2018 to 2019?',
    "by how much": 'By how much did X increase from 2018 to 2019?',
    "average": 'What was the average X over 2018 and 2019?',
    "ratio": 'What was the ratio of X to Y in 2019?',
}


def _question_kind(question: str) -> str:
    """Classify a question by its fixed wording (not by the desk's answer)."""
    q = question.lower()
    if "by how much" in q:
        return "by how much"
    if "as a share of" in q:
        return "share"
    if "average" in q:
        return "average"
    if "ratio of" in q:
        return "ratio"
    if "growth in" in q:
        return "growth"
    if "change in" in q:
        return "change"
    return "other"


def _clean_formula(formula: str) -> str:
    """Make a model-written arithmetic expression acceptable to calc()."""
    text = str(formula).strip().strip("`").strip()
    if "=" in text:
        # The model sometimes writes "formula = result"; keep the left side.
        left = text.split("=", 1)[0].strip()
        if left:
            text = left
    for src, dst in (
        ("−", "-"), ("–", "-"), ("—", "-"), ("×", "*"), ("÷", "/"),
        ("·", "*"), ("（", "("), ("）", ")"), ("$", ""), ("%", ""),
        ("^", "**"), ("，", ","),
    ):
        text = text.replace(src, dst)
    return text.strip()


def _calc_formula(formula: Any) -> float | None:
    if not isinstance(formula, str) or not formula.strip():
        return None
    return calc(_clean_formula(formula))


def _is_bare_number(formula: str) -> bool:
    text = _clean_formula(formula).strip()
    return bool(re.fullmatch(r"[+-]?\(?\d[\d,]*(?:\.\d+)?\)?", text))


def _answer_impl(llm: Any, instructions: str, item: dict,
                 trace: dict | None = None) -> float | None:
    """One answer call.  Use the exact formula when possible, else the answer."""
    kind = _question_kind(item["question"])
    user = (item["report"].rstrip() + f"\n\nQUESTION KIND: {kind}\n"
            f"QUESTION: {item['question']}")
    reply = ask(llm, instructions.rstrip() + "\n\n" + PAL_ANSWER_FORMAT, user)
    data = parse_json(reply)
    formula = (data.get("formula") or data.get("calculation")
               or data.get("expression"))
    answer_raw = data.get("answer")
    formula_value = _calc_formula(formula)
    answer_value = to_float(answer_raw)
    if formula_value is not None:
        # A bare constant is not a real calculation; prefer the stated answer
        # in that case (it may be the model's final, more precise value).
        if answer_value is not None and _is_bare_number(str(formula)):
            value = answer_value
        else:
            value = formula_value
    else:
        value = answer_value
    if value is None:
        # Last-resort recovery from a non-JSON reply: use its last number.
        numbers = re.findall(r"[-+]?\(?\d[\d,]*(?:\.\d+)?\)?", reply)
        if numbers:
            value = to_float(numbers[-1])
    if trace is not None:
        trace[item["id"]] = {
            "formula": str(formula)[:500] if formula else "",
            "answer": answer_raw,
        }
    return value


def answer(llm: Any, instructions: str, item: dict) -> float | None:
    """Answer ONE question with the given instructions; return a number.

    ``item`` has "id", "report" (the table and the text) and "question".
    The analyst writes a formula; calc() evaluates it.  The answer field is a
    fallback when the formula is missing or not valid arithmetic.
    """
    return _answer_impl(llm, instructions, item)


def _score_with_trace(llm: Any, instructions: str,
                      items: list[dict]) -> tuple[float, list[dict], dict]:
    """score() plus the formula the analyst wrote for each item."""
    trace: dict = {}

    def traced(llm_: Any, instructions_: str, item: dict) -> float | None:
        return _answer_impl(llm_, instructions_, item, trace)

    accuracy, rows = score(llm, instructions, items, answer_fn=traced)
    return accuracy, rows, trace


def _kind_stats(rows: list[dict]) -> dict[str, tuple[int, int]]:
    stats: dict[str, tuple[int, int]] = {}
    for row in rows:
        kind = _question_kind(row["question"])
        correct, total = stats.get(kind, (0, 0))
        stats[kind] = (correct + int(row["correct"]), total + 1)
    return stats


def _format_kind_stats(stats: dict[str, tuple[int, int]]) -> str:
    lines = []
    for kind in _KIND_ORDER:
        if kind not in stats:
            continue
        correct, total = stats[kind]
        lines.append(f"- {kind}: {correct}/{total} correct "
                     f"({100 * correct / max(total, 1):.1f}%)")
    return "\n".join(lines) or "- (no training questions)"


def _select_mistakes(rows: list[dict], round_no: int,
                     per_kind: int = 3) -> list[dict]:
    """Different kinds, and different examples from a kind in each round."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        if not row["correct"]:
            groups.setdefault(_question_kind(row["question"]), []).append(row)
    selected: list[dict] = []
    for kind in _KIND_ORDER:
        wrong = sorted(groups.get(kind, []), key=lambda r: r["id"])
        if not wrong:
            continue
        start = ((max(1, round_no) - 1) * per_kind) % len(wrong)
        for i in range(min(per_kind, len(wrong))):
            selected.append(wrong[(start + i) % len(wrong)])
    return selected


def _mistake_block(row: dict, trace: dict) -> str:
    text = mistake_text(row)
    formula = (trace or {}).get(row["id"], {}).get("formula", "")
    if formula:
        text += f"\nANALYST FORMULA: {formula[:500]}"
    return text


def _format_rejected(rejected: list[tuple[float, str]]) -> str:
    if not rejected:
        return "(none)"
    blocks = []
    for score_value, instructions in rejected[-2:]:
        blocks.append(f"- check score {score_value:.1f}%:\n{instructions[:1200]}")
    return "\n".join(blocks)


_OPTIMIZER_SYSTEM = (
    "You are an expert prompt optimizer for an LLM financial analyst. You infer "
    "a research desk's unwritten house style from marked examples and rewrite "
    "the analyst's system instructions so future answers match that style. Be "
    "precise about formulas, signs, units, percentages and annualisation. Never "
    "introduce rounding. Return only the material requested by the user prompt."
)


def _optimizer_prompt(best: str, best_check: float,
                      stats: dict[str, tuple[int, int]],
                      mistakes: list[dict], trace: dict, rejected: list[tuple[float, str]]) -> str:
    kinds = "\n".join(f'- {kind}: {example}'
                      for kind, example in _KIND_EXAMPLES.items())
    examples = "\n\n".join(_mistake_block(row, trace) for row in mistakes)
    return f'''You are improving the instructions of an LLM analyst at an equity research desk.

The analyst sees a TABLE and TEXT from a company's annual report and one question. The desk's answer is always one number: an amount in the units of the table, or a percentage written as a number (12.5 means 12.5%). The desk has a house style that is not written down. The same style applies to unseen questions of the same kind.

The six question kinds (the wording is identical on every desk):
{kinds}

CURRENT INSTRUCTIONS (the analyst's system prompt)
--------------------------------------------------
{best}
--------------------------------------------------

Current held-out check score: {best_check:.1f}%.

Training accuracy by kind (the analyst's current answers against the desk's answers):
{_format_kind_stats(stats)}

These are training questions the analyst got wrong. They are sampled across the kinds; each shows the report, the question, the analyst's answer, the analyst's formula when available, and the desk's correct answer.

{examples}

WHAT TO DO
1. Diagnose the desk's house style from this evidence. A "change" can be an amount or a percentage; "growth" can be total growth or a per-year rate (e.g. compound annual growth); a change in a "share" can be percentage points or a percentage change in the share; "by how much" can be an amount or a percentage; "ratio of A to B" can be A/B or B/A; a decrease can be signed or a magnitude. Infer which convention this desk uses. Do not assume the current style is right.
2. Rewrite the instructions so they state general, exact rules for every kind where the evidence shows a mismatch. State the formula, the sign convention, and whether the result is an amount or a percentage (and *100 where needed). The analyst has a calculator, so exact formulas are good.
3. Preserve rules for kinds that are already correct. Do not introduce company-specific or year-specific rules; use placeholders such as X, Y1 and Y2.
4. Never tell the analyst to round. The checker tolerates 0.5%, and rounding to one decimal can make correct answers wrong. Do not include "reply with JSON" or other output-format text; the harness adds that separately.
5. Prefer concise, self-contained instructions. Do not mention the examples, the validation set, or the optimizer.

Previous rejected attempts (these scored lower; do not repeat them):
{_format_rejected(rejected)}

You may write a brief diagnosis first. Then put the COMPLETE new instructions between <instructions> and </instructions>. The text inside those tags is used verbatim as the analyst's new system prompt.'''


def _parse_instructions(text: str) -> str:
    if not text:
        return ""
    match = re.search(r"<instructions>(.*?)</instructions>", text, re.S | re.I)
    if match:
        candidate = match.group(1)
    else:
        data = parse_json(text)
        candidate = ""
        for key in ("instructions", "new_instructions", "system", "prompt"):
            if isinstance(data.get(key), str):
                candidate = data[key]
                break
        if not candidate:
            candidate = text
            fenced = re.search(r"```(?:json|text)?\s*(.*?)```", candidate, re.S)
            if fenced:
                candidate = fenced.group(1)
    candidate = candidate.strip()
    if candidate.startswith("Instructions:"):
        candidate = candidate[len("Instructions:"):].strip()
    return candidate


def improve(llm: Any, llm_creative: Any, learn: list[dict], check: list[dict],
            max_rounds: int = MAX_ROUNDS) -> tuple[str, list[dict]]:
    """Your self-improving loop. Return (best instructions, history)."""
    history: list[dict] = []
    best = INITIAL_INSTRUCTIONS
    tried: set[str] = {best}
    rejected: list[tuple[float, str]] = []

    best_learn, learn_rows, learn_trace = _score_with_trace(llm, best, learn)
    best_check, _ = score(llm, best, check)
    history.append({
        "round": 0, "learn_score": round(best_learn, 4),
        "new_check_score": round(best_check, 4),
        "check_score": round(best_check, 4), "kept": True,
        "candidate_check_scores": "", "instructions": best,
    })
    print(f"  round 0: learn {best_learn:.1f}%, check {best_check:.1f}%")

    keep_margin = 1.0
    for round_no in range(1, max_rounds + 1):
        # Sample extra candidates early, when learning the style matters most.
        n_candidates = 2 if (round_no <= 3 and best_check < 94.0) else 1
        # Be conservative about the 1,500-call limit.  A candidate costs one
        # optimizer call, one check score, and (if kept) one learn score.
        while n_candidates > 0:
            estimated = (llm.calls() + n_candidates * (len(check) + 1)
                         + len(learn) + 30)
            if estimated <= llm.limit:
                break
            n_candidates -= 1
        if n_candidates == 0:
            print("  stopping: not enough model calls left for another round")
            break

        stats = _kind_stats(learn_rows)
        mistakes = _select_mistakes(learn_rows, round_no)
        prompt = _optimizer_prompt(best, best_check, stats, mistakes,
                                   learn_trace, rejected)
        candidates: list[str] = []
        for _ in range(n_candidates):
            reply = ask(llm_creative, _OPTIMIZER_SYSTEM, prompt)
            new = _parse_instructions(reply)
            if new and new not in tried:
                candidates.append(new)
                tried.add(new)
        if not candidates:
            history.append({
                "round": round_no, "learn_score": round(best_learn, 4),
                "new_check_score": None, "check_score": round(best_check, 4),
                "kept": False, "candidate_check_scores": "",
                "instructions": best,
            })
            print(f"  round {round_no}: no usable new instructions")
            continue

        candidate_scores: list[float] = []
        for new in candidates:
            score_value, _ = score(llm, new, check)
            candidate_scores.append(score_value)
        best_index = max(range(len(candidates)),
                         key=lambda i: candidate_scores[i])
        new_score = candidate_scores[best_index]
        new_instructions = candidates[best_index]
        kept = new_score >= best_check + keep_margin
        if kept:
            best = new_instructions
            best_check = new_score
            best_learn, learn_rows, learn_trace = _score_with_trace(
                llm, best, learn)
        else:
            for score_value, candidate in zip(candidate_scores, candidates):
                rejected.append((score_value, candidate))
        history.append({
            "round": round_no, "learn_score": round(best_learn, 4),
            "new_check_score": round(new_score, 4),
            "check_score": round(best_check, 4), "kept": kept,
            "candidate_check_scores": ";".join(
                f"{s:.2f}" for s in candidate_scores),
            "instructions": best,
        })
        print(f"  round {round_no}: candidate check {new_score:.1f}%, "
              f"best {best_check:.1f}%, kept={kept}, "
              f"calls={llm.calls()}")
        if best_check >= 99.5:
            break

    return best, history


# Everything below is provided. No edits are needed.


def load_env_file(path: Path = Path(".env")) -> None:
    """Load the simple KEY=VALUE entries used by this homework."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class LimitedLLM:
    """A DeepSeek model that counts its calls and tokens.

    After ``limit`` calls it stops calling DeepSeek and returns an empty
    reply, so a loop that runs too long cannot cost a lot of money.
    Use it like the usual model: llm.invoke(messages) or
    llm.with_structured_output(MyClass).invoke(messages).
    """

    def __init__(self, model: Any, limit: int, counter: dict | None = None,
                 structured: bool = False):
        from langchain_core.callbacks import UsageMetadataCallbackHandler

        self._model = model
        self._structured = structured
        self.limit = limit
        self.counter = counter if counter is not None else {
            "calls": 0, "lock": threading.Lock(),
            "usage": UsageMetadataCallbackHandler()}

    def invoke(self, messages: Any, config: dict | None = None, **kwargs: Any):
        from langchain_core.messages import AIMessage

        with self.counter["lock"]:
            self.counter["calls"] += 1
            over = self.counter["calls"] > self.limit
        if over:
            return None if self._structured else AIMessage(content="")
        config = dict(config or {})
        config["callbacks"] = list(config.get("callbacks") or []) + [
            self.counter["usage"]]
        return self._model.invoke(messages, config=config, **kwargs)

    def with_structured_output(self, schema: Any, **kwargs: Any) -> "LimitedLLM":
        inner = self._model.with_structured_output(schema, **kwargs)
        return LimitedLLM(inner, self.limit, self.counter, structured=True)

    def calls(self) -> int:
        return min(self.counter["calls"], self.limit)

    def tokens(self) -> tuple[int, int]:
        meta = self.counter["usage"].usage_metadata.values()
        return (sum(m.get("input_tokens", 0) for m in meta),
                sum(m.get("output_tokens", 0) for m in meta))


def make_llms(limit: int) -> tuple[LimitedLLM, LimitedLLM]:
    """llm (temperature 0) does the work; llm_creative (0.8) rewrites.

    Both share one call counter and one limit.
    """
    from langchain_deepseek import ChatDeepSeek

    kw: dict[str, Any] = dict(model=os.environ.get("HW5_MODEL", MODEL_NAME),
                              timeout=60, max_retries=2)
    if os.environ.get("DEEPSEEK_API_BASE"):
        kw["api_base"] = os.environ["DEEPSEEK_API_BASE"]
    llm = LimitedLLM(ChatDeepSeek(temperature=0, **kw), limit)
    creative = LimitedLLM(ChatDeepSeek(temperature=0.8, **kw), limit, llm.counter)
    return llm, creative


def ask(llm: Any, system: str, user: str) -> str:
    """One call: a system message and a user message; returns the reply text."""
    try:
        reply = llm.invoke([("system", system), ("user", user)])
    except Exception as exc:  # a failed call counts as an empty reply
        print(f"  (model call failed: {str(exc)[:80]})")
        return ""
    return str(getattr(reply, "content", reply) or "")


def parse_json(text: str) -> dict:
    """The first {...} in the text as a dictionary ({} if there is none)."""
    match = re.search(r"\{.*\}", str(text), re.S)
    if not match:
        return {}
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def to_float(value: Any) -> float | None:
    """12.5, '12.5', '12.5%', '$1,452.4', '(135)' -> a float; else None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("$", "").replace("%", "")
    negative = text.startswith("(") and text.endswith(")")
    try:
        number = float(text.strip("()"))
    except ValueError:
        return None
    return -number if negative else number


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def calc(formula: str) -> float | None:
    """A safe calculator: + - * / ** ( ), round() and abs() on numbers.

    calc("(1496.5 - 1202.9) / 1202.9 * 100") -> 24.408...
    Returns None if the formula is not valid.
    """

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            right = ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("power too large")
            return _OPS[type(node.op)](ev(node.left), right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in ("round", "abs") and not node.keywords):
            return {"round": round, "abs": abs}[node.func.id](*map(ev, node.args))
        raise ValueError("not allowed")

    try:
        text = re.sub(r"(?<=\d),(?=\d{3})", "", str(formula))  # 1,452.4 -> 1452.4
        return float(ev(ast.parse(text, mode="eval")))
    except Exception:
        return None


def is_correct(model_answer: float | None, correct_answer: float) -> int:
    """1 if within 0.5% of the correct number (or within 0.01), else 0."""
    if model_answer is None:
        return 0
    tolerance = max(0.005 * abs(correct_answer), 0.01)
    return int(abs(model_answer - correct_answer) <= tolerance)


def question_only(item: dict) -> dict:
    """The item without its answer: what answer() is allowed to see."""
    return {"id": item["id"], "report": item["report"], "question": item["question"]}


def score(llm: Any, instructions: str, items: list[dict],
          answer_fn: Any = None) -> tuple[float, list[dict]]:
    """Answer every item (WORKERS at a time); return (accuracy %, rows)."""
    answer_fn = answer_fn or answer

    def one(item: dict) -> float | None:
        try:
            return answer_fn(llm, instructions, question_only(item))
        except Exception as exc:
            print(f"  (answer() failed on {item['id']}: {str(exc)[:80]})")
            return None

    with ThreadPoolExecutor(WORKERS) as pool:
        answers = list(pool.map(one, items))
    rows = []
    for item, model_answer in zip(items, answers):
        rows.append({"id": item["id"], "question": item["question"],
                     "report": item["report"], "model_answer": model_answer,
                     "correct_answer": item["answer"],
                     "correct": is_correct(model_answer, item["answer"])})
    accuracy = 100 * sum(r["correct"] for r in rows) / max(len(rows), 1)
    return accuracy, rows


def mistake_text(row: dict) -> str:
    """One wrong answer as text, ready to paste into an optimizer prompt."""
    return (f"--- {row['id']}\n{row['report']}\n\nQUESTION: {row['question']}\n"
            f"ANALYST ANSWERED: {row['model_answer']}\n"
            f"CORRECT ANSWER: {row['correct_answer']}")


def load_desk(folder: Path) -> dict[str, Any]:
    """The desk's name and its learn, check and test questions."""
    desk = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    for name in ("learn", "check", "test"):
        desk[name] = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    return desk


def write_history(history: Any, path: Path) -> None:
    rows = [h for h in (history or []) if isinstance(h, dict)]
    keys = sorted({k for h in rows for k in h}, key=lambda k: (k == "instructions", k))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys or ["round"])
        writer.writeheader()
        writer.writerows(rows)


def write_results(rows: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "question", "model_answer", "correct_answer", "correct"])
        for r in rows:
            writer.writerow([r["id"], r["question"], r["model_answer"],
                             r["correct_answer"], r["correct"]])


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run FTEC5660 HW5 on one desk")
    parser.add_argument("--desk", required=True, type=Path,
                        help="folder with desk.json, learn.json, check.json, test.json")
    parser.add_argument("--rounds", type=int, default=MAX_ROUNDS,
                        help=f"rounds for improve() (at most {MAX_ROUNDS})")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_env_file()                                        # read the API key
    desk = load_desk(args.desk)                            # Step 2
    print(f"Desk: {desk['desk']}  learn {len(desk['learn'])}, "
          f"check {len(desk['check'])}, test {len(desk['test'])}")
    start = time.time()

    llm, creative = make_llms(MAX_CALLS)                   # Step 3: your loop
    instructions, history = improve(llm, creative, desk["learn"], desk["check"],
                                    min(args.rounds, MAX_ROUNDS))
    if not isinstance(instructions, str) or not instructions.strip():
        raise SystemExit("improve() must return the instructions as text")
    t_in, t_out = llm.tokens()
    print(f"improve(): {llm.calls()} model calls, {t_in:,} / {t_out:,} tokens"
          + ("  (call limit reached!)" if llm.calls() >= MAX_CALLS else ""))
    Path("best_instructions.txt").write_text(instructions, encoding="utf-8")
    write_history(history, Path("history.csv"))

    test_llm, _ = make_llms(5 * len(desk["test"]))         # Step 4: the test
    accuracy, rows = score(test_llm, instructions, desk["test"])
    write_results(rows, Path("results.csv"))
    minutes = (time.time() - start) / 60
    print(f"Wrote best_instructions.txt, history.csv, results.csv ({minutes:.1f} min).")
    print(f"Test score: {sum(r['correct'] for r in rows)}/{len(rows)} "
          f"({accuracy:.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
