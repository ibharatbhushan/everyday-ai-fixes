"""Draft commentary, then check it.

The draft comes from a template (default) or an AI model. Either way it goes through
`check`, which compares each sentence with the computed facts for that line only.
An AI draft that fails is not used: the template text takes its place and the report says so.
"""
from __future__ import annotations

import json
import re

from variance import money, percent

SYSTEM = """You draft variance commentary for a bank's quarterly financial review.
For each line you are given facts. Write one or two plain sentences per line.
Rules:
- Use only the figures given for that line. Copy each one exactly, including $, m and %.
- Say whether the line rose or fell, by how much, and from what to what.
- Where contributions are given, you may say which part contributed most.
- The facts show what moved, never why. Do not give or guess a cause.
Return a JSON object that maps each line key to its commentary text."""

UP = r"\b(rose|rises?|risen|increas\w*|grew|grown|growth|higher|climb\w*|gain(?:ed|s)?|up)\b"
DOWN = r"\b(fell|falls?|fallen|decreas\w*|declin\w*|lower|dropp?\w*|shrank|reduc\w*|down)\b"
CAUSE = r"\b(because|due to|owing to|caused by|as a result of|driven by|reflect(?:s|ing|ed)?|thanks to|amid)\b"
PERIOD = r"\bQ[1-4]\s+\d{4}\b"
NUMBER = r"\$?\d[\d,]*(?:\.\d+)?\s?(?:%|(?:bn|billion|million|m|k|thousand)\b)?"


def facts(ln, a) -> dict:
    f = {"line": ln.label, "direction": "rose" if ln.change > 0 else "fell",
         "change": money(ln.change), "percent_change": percent(ln.pct),
         f"value_{a['prior']}": _value(ln.prior), f"value_{a['current']}": _value(ln.current)}
    if ln.bridge:
        f["contributions"] = {name: ("added " if v > 0 else "took away ") + money(v)
                              for name, v in ln.bridge if v}
    return f


def _value(v) -> str:
    return ("minus " if v < 0 else "") + money(v)


def template(ln, a) -> str:
    f = facts(ln, a)
    pct = "" if ln.pct is None else f" ({f['percent_change']})"
    text = (f"{ln.label} {f['direction']} {f['change']}{pct}, from {_value(ln.prior)} in "
            f"{a['prior']} to {_value(ln.current)} in {a['current']}.")
    if ln.bridge:
        same = [(n, v) for n, v in ln.bridge if v * ln.change > 0]
        if same:
            name, v = max(same, key=lambda x: abs(x[1]))
            text += f" The largest part of the move was {name.lower()}, which " \
                    f"{'added' if v > 0 else 'took away'} {money(v)}."
    return text


def _numbers(text: str) -> set[str]:
    """Figures as written, minus spacing. '$1.2bn' never equals '$1,200.0m': copy, don't convert."""
    text = re.sub(PERIOD, " ", text)
    return {re.sub(r"\s", "", m).rstrip(",") for m in re.findall(NUMBER, text, re.I)}


def check(text: str, ln, a) -> list[str]:
    """Problems found in one line's commentary. An empty list means it passed."""
    if not isinstance(text, str) or not text.strip():
        return ["no commentary was written"]
    problems = []
    allowed = _numbers(json.dumps(facts(ln, a)))
    invented = sorted(_numbers(text) - allowed)
    if invented:
        problems.append(f"figure not in this line's facts: {', '.join(invented)}")
    if money(ln.change) not in text:
        problems.append(f"does not state the change of {money(ln.change)}")
    periods = {re.sub(r"\s+", " ", p) for p in re.findall(PERIOD, text)}
    if periods - {a["current"], a["prior"]}:
        problems.append(f"wrong period: {', '.join(sorted(periods - {a['current'], a['prior']}))}")
    first = re.split(r"(?<=[a-z%])\.\s", text, maxsplit=1)[0]
    wrong = DOWN if ln.change > 0 else UP
    if re.search(wrong, first, re.I):
        problems.append("says the line moved the wrong way")
    moved = re.search(rf"from ({NUMBER}).*?\bto ({NUMBER})", text, re.I | re.S)
    if moved:
        a_, b_ = (re.sub(r"\s", "", g) for g in moved.groups())
        if (a_, b_) == (money(ln.current), money(ln.prior)):
            problems.append("swaps the two quarters")
    cause = re.search(CAUSE, text, re.I)
    if cause:
        problems.append(f"claims a cause the data cannot show (\"{cause.group(0)}\")")
    return problems


def write(a: dict, draft: dict | None = None, author: str = "template") -> list[dict]:
    """One entry per material line, each with the text used and what the check found."""
    out = []
    for ln in a["lines"].values():
        if not ln.material:
            continue
        safe = template(ln, a)
        if draft is None:
            text, problems = safe, []
        else:
            text = draft.get(ln.key, "")
            problems = check(text, ln, a)
        out.append({"key": ln.key, "label": ln.label, "text": safe if problems else text,
                    "author": "template" if problems or draft is None else author,
                    "rejected": text if problems else None, "problems": problems})
    return out


def prompt(a: dict) -> tuple[str, list[str]]:
    lines = [ln for ln in a["lines"].values() if ln.material]
    body = {ln.key: facts(ln, a) for ln in lines}
    return "Facts:\n" + json.dumps(body, indent=1), [ln.key for ln in lines]


def ask_model(a: dict, provider: str, model: str | None) -> tuple[dict, str]:
    """Returns (draft, model name). Only the computed facts are sent, never the bank's name."""
    user, keys = prompt(a)
    if not keys:
        return {}, model or provider
    if provider == "claude":
        import anthropic
        model = model or "claude-opus-5-6"
        schema = {"type": "object", "additionalProperties": False, "required": keys,
                  "properties": {k: {"type": "string"} for k in keys}}
        reply = anthropic.Anthropic().beta.messages.create(
            model=model, max_tokens=16000, system=SYSTEM,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        if reply.stop_reason != "end_turn":
            raise ValueError(f"the model stopped early ({reply.stop_reason})")
        text, model = "".join(b.text for b in reply.content if b.type == "text"), reply.model
    else:
        # OpenAI, or any compatible endpoint (Gemini, Ollama) through OPENAI_BASE_URL.
        from openai import OpenAI
        if not model:
            raise ValueError("pass --model with a current model name")
        reply = OpenAI().chat.completions.create(
            model=model, messages=[{"role": "system", "content": SYSTEM},
                                   {"role": "user", "content": user}])
        text = reply.choices[0].message.content or ""
    return parse_draft(text), model


def parse_draft(text: str) -> dict:
    text = re.sub(r"^\s*```(?:json)?|```\s*$", "", text.strip())
    draft = json.loads(text)
    if not isinstance(draft, dict):
        raise ValueError("the draft is not a JSON object")
    return draft
