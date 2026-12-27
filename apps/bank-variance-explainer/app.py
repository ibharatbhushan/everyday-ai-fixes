#!/usr/bin/env python3
"""Explain what moved in a US bank's quarter, and check every figure in the explanation."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import commentary
import fdic
import report
import variance

HERE = Path(__file__).resolve().parent


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group()
    src.add_argument("--bank", type=int, metavar="CERT", help="FDIC certificate number (live public data)")
    src.add_argument("--find", metavar="NAME", help="look up a bank's certificate number")
    src.add_argument("--file", type=Path, help="saved FDIC API response")
    p.add_argument("--quarter", help="for example 2026Q3 (default: latest)")
    p.add_argument("--compare", choices=["qoq", "yoy"], default="qoq",
                   help="previous quarter, or same quarter last year")
    p.add_argument("--pct", type=float, default=5.0, help="materiality: minimum %% move (default 5)")
    ai = p.add_mutually_exclusive_group()
    ai.add_argument("--ai", choices=["claude", "openai"], help="let a model write the draft")
    ai.add_argument("--draft", type=Path, help="check a draft you already have (JSON)")
    p.add_argument("--model", help="model name for --ai")
    p.add_argument("--out", type=Path, default=Path("report"), help="output name, without extension")
    args = p.parse_args(argv)

    try:
        if args.find:
            banks = fdic.find_banks(args.find)
            for b in banks:
                print(f"{b['CERT']:>6}  {b['NAME']}, {b.get('CITY')}, {b.get('STALP')}")
            if not banks:
                print("No active bank matches that name.")
            return 0

        data = fdic.load_live(args.bank) if args.bank else \
            fdic.load_file(args.file or HERE / "sample_data.json")
        quarter = variance.parse_quarter(args.quarter) if args.quarter else None
        a = variance.analyse(data, quarter, args.compare, pct=args.pct)

        draft, author = None, "template"
        if args.draft:
            draft, author = commentary.parse_draft(args.draft.read_text(encoding="utf-8")), args.draft.name
        elif args.ai:
            draft, author = commentary.ask_model(a, args.ai, args.model)
    except ImportError as e:
        print(f"Error: {e.name} is not installed. Run: pip install -r requirements-ai.txt", file=sys.stderr)
        return 2
    except (fdic.DataError, ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    notes = commentary.write(a, draft, author)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    html, md = Path(f"{args.out}.html"), Path(f"{args.out}.md")
    html.write_text(report.to_html(a, notes, author), encoding="utf-8")
    md.write_text(report.to_markdown(a, notes, author), encoding="utf-8")

    print(f"{a['name']}: {a['current']} against {a['prior']}")
    for ln in a["lines"].values():
        sign = "+" if ln.change > 0 else "-" if ln.change < 0 else " "
        pct = "n/m" if ln.pct is None else sign + variance.percent(ln.pct)
        print(f"  {'*' if ln.material else ' '} {ln.label:<24}{variance.signed(ln.change):>14}{pct:>9}")
    print(f"* material. {len(notes)} lines need commentary.")
    rejected = [n for n in notes if n["problems"]]
    for n in rejected:
        print(f"  Draft rejected, {n['label']}: {'; '.join(n['problems'])}")
    bad = [c for c in a["checks"] if not c[1]]
    for name, _, detail in bad:
        print(f"  Data check failed, {name}: {detail}")
    print(f"Report: {html} and {md}")
    return 1 if rejected or bad else 0


if __name__ == "__main__":
    sys.exit(main())
