"""Write the review pack as HTML and Markdown."""
from __future__ import annotations

from html import escape as e

from variance import money, percent, signed

CSS = """
:root{--ink:#17212b;--mut:#5b6875;--line:#dde3e8;--bg:#fff;--soft:#f4f6f8;--acc:#0b5c8a;--bad:#a5321f;--ok:#22694a}
@media(prefers-color-scheme:dark){:root{--ink:#e6ebf0;--mut:#9aa7b3;--line:#2d3843;--bg:#11181f;--soft:#1a232c;--acc:#6bb7e3;--bad:#f0917f;--ok:#7cc9a4}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:960px;margin:0 auto;padding:40px 24px}h1{font-size:28px;line-height:1.2;margin:0 0 4px}
h2{font-size:18px;margin:36px 0 12px}p{margin:0 0 10px}.mut{color:var(--mut)}.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{font-size:13px;color:var(--mut);font-weight:600}
tr.mat td{background:var(--soft);font-weight:600}.tag{color:var(--acc)}
.sum{display:flex;gap:32px;flex-wrap:wrap;margin:24px 0;padding:16px 20px;background:var(--soft);border-radius:8px}
.sum b{display:block;font-size:24px;line-height:1.2}.note{padding:14px 0;border-bottom:1px solid var(--line)}
.note h3{font-size:16px;margin:0 0 4px}.rej{margin-top:10px;padding:10px 14px;background:var(--soft);border-radius:6px;font-size:14px}
.bad{color:var(--bad);font-weight:600}.ok{color:var(--ok);font-weight:600}.aud td{white-space:normal;text-align:left;overflow-wrap:anywhere}
.aud td:first-child{width:180px;color:var(--mut)}
"""


def _pct(ln):
    return "n/m" if ln.pct is None else f"{'+' if ln.pct > 0 else '-' if ln.pct < 0 else ''}{percent(ln.pct)}"


def _value(v):
    return ("-" if v < 0 else "") + money(v)


def _rows(a):
    for ln in a["lines"].values():
        yield ln, [ln.label, _value(ln.prior), _value(ln.current), signed(ln.change), _pct(ln),
                   "Yes" if ln.material else ""]


def _audit(a, author):
    t = a["thresholds"]
    return [
        ("Source", a["source"]), ("Read at", a["retrieved"]), ("Data fingerprint", f"SHA-256 {a['sha256']}"),
        ("Material when", f"the move is at least {t['pct']:g}% and at least {money(t['balance_amount'])} "
                          f"for balances or {money(t['income_amount'])} for income lines"),
        ("Income lines", "Filed year to date. Shown here as single quarters."),
        ("Draft written by", author),
    ]


def _summary(a, notes):
    return [(len(notes), "lines need commentary"),
            (sum(1 for n in notes if n["problems"]), "drafts rejected"),
            (f"{sum(1 for c in a['checks'] if c[1])}/{len(a['checks'])}", "data checks passed")]


HEAD = ["Line", None, None, "Change", "%", "Material"]
OPEN = "Reason for the move: to be added by the preparer. The filing shows what moved, not why."


def to_markdown(a, notes, author) -> str:
    head = [h or q for h, q in zip(HEAD, [None, a["prior"], a["current"], None, None, None])]
    out = [f"# {a['name']}: {a['current']} variance review", "",
           f"{a['current']} against {a['prior']}. " +
           ", ".join(f"{n} {t}" for n, t in _summary(a, notes)) + ".", "",
           "## What moved", "", "| " + " | ".join(head) + " |", "|---|" + "---:|" * 4 + "---|"]
    out += ["| " + " | ".join(r) + " |" for _, r in _rows(a)]
    for ln in a["lines"].values():
        if ln.bridge:
            out += ["", f"**{ln.label}, change of {signed(ln.change)}:** " +
                    ", ".join(f"{n.lower()} {signed(v)}" for n, v in ln.bridge) + "."]
    out += ["", "## Commentary", ""]
    for n in notes:
        out += [f"### {n['label']}", "", n["text"], "", f"*{OPEN}*", ""]
        if n["problems"]:
            out += [f"> Draft rejected: {'; '.join(n['problems'])}.", ">",
                    f"> Rejected text: {n['rejected'] or '(empty)'}", ""]
    if not notes:
        out += ["No line crossed the materiality threshold.", ""]
    out += ["## Data checks", ""]
    out += [f"- {'Pass' if ok else '**FAIL**'}: {name} ({d})" for name, ok, d in a["checks"]]
    out += ["", "## Audit trail", ""] + [f"- {k}: {v}" for k, v in _audit(a, author)]
    out += ["", "## Sign-off", "", "| Role | Name | Date | Decision |", "|---|---|---|---|",
            "| Preparer | | | |", "| Reviewer | | | |", ""]
    return "\n".join(out)


def to_html(a, notes, author) -> str:
    head = "".join(f"<th>{e(h or q)}</th>" for h, q in
                   zip(HEAD, [None, a["prior"], a["current"], None, None, None]))
    rows = "".join(f"<tr{' class=mat' if ln.material else ''}>" +
                   "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for ln, r in _rows(a))
    bridges = "".join(
        f"<p><b>{e(ln.label)}, change of {signed(ln.change)}:</b> " +
        ", ".join(f"{e(n.lower())} {signed(v)}" for n, v in ln.bridge) + ".</p>"
        for ln in a["lines"].values() if ln.bridge)
    body = ""
    for n in notes:
        rej = ""
        if n["problems"]:
            rej = (f"<div class=rej><span class=bad>Draft rejected:</span> {e('; '.join(n['problems']))}."
                   f"<br><span class=mut>Rejected text:</span> {e(str(n['rejected'] or '(empty)'))}</div>")
        body += f"<div class=note><h3>{e(n['label'])}</h3><p>{e(n['text'])}</p><p class=mut>{e(OPEN)}</p>{rej}</div>"
    body = body or "<p>No line crossed the materiality threshold.</p>"
    checks = "".join(f"<tr><td><span class={'ok' if ok else 'bad'}>{'Pass' if ok else 'Fail'}</span></td>"
                     f"<td>{e(n)} ({e(d)})</td></tr>" for n, ok, d in a["checks"])
    audit = "".join(f"<tr><td>{e(k)}</td><td>{e(str(v))}</td></tr>" for k, v in _audit(a, author))
    summ = "".join(f"<div><b>{n}</b>{t}</div>" for n, t in _summary(a, notes))
    title = f"{e(a['name'])}: {a['current']} variance review"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{CSS}</style></head><body><main>
<h1>{e(a['name'])}</h1><p class=mut>Variance review, {a['current']} against {a['prior']}</p>
<div class=sum>{summ}</div>
<h2>What moved</h2><div class=scroll><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>
<h2>What made up the move</h2>{bridges}
<h2>Commentary</h2>{body}
<h2>Data checks</h2><table class=aud>{checks}</table>
<h2>Audit trail</h2><table class=aud>{audit}</table>
<h2>Sign-off</h2><table><thead><tr><th>Role</th><th>Name</th><th>Date</th><th>Decision</th></tr></thead>
<tbody><tr><td>Preparer</td><td></td><td></td><td></td></tr><tr><td>Reviewer</td><td></td><td></td><td></td></tr></tbody></table>
</main></body></html>
"""
