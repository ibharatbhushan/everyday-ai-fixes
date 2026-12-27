# Bank Variance Explainer

Shows what moved in a US bank's quarter, drafts the commentary, and checks every figure in it.

Here is a line an AI might write:

> Credit loss provision rose $19.3m (165.6%), from $12.4m in Q2 2026 to $31.7m in Q3 2026.

It reads well. The real figure is 155.6%. This app catches that and keeps the line out of the report.

![Sample report](examples/sample-report.png)

## Try it

Python 3.10 or later. Nothing to install, no key.

```bash
python app.py                             # sample bank, synthetic data
python app.py --draft sample_draft.json   # check a draft with three planted mistakes
```

Open `report.html`. The second command also exits with status 1, so it can block a pipeline.

| Draft line | Result | Why |
|---|---|---|
| Cash fell $520.0m (32.3%) | Accepted | Matches the data |
| Loans rose $940.0m, driven by strong demand | Rejected | The filing shows what moved, not why |
| Provision rose $19.3m (165.6%) | Rejected | The figure is 155.6% |
| Net income increased $14.2m | Rejected | It fell |

## Use a real bank

Data comes from the public [FDIC BankFind API](https://api.fdic.gov/banks/docs/).

```bash
python app.py --find "Regions Bank"       # look up the certificate number
python app.py --bank 12368                # latest quarter against the one before
python app.py --bank 12368 --quarter 2026Q2 --compare yoy
```

## Let a model write the draft

```bash
pip install -r requirements-ai.txt

ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python app.py --bank 12368 --ai claude

export OPENAI_API_KEY=...                 # set OPENAI_BASE_URL too for a compatible service
python app.py --bank 12368 --ai openai --model <model-name>
```

The model receives the computed figures and the quarter names. It does not receive the bank's name. API use may cost money.

## How it works

1. **Read** the filing data and check that assets equal liabilities plus equity.
2. **Convert** income to single quarters. Banks file income as year to date, so subtracting Q2 from Q3 as filed gives the wrong comparison. If a needed quarter is missing, the app stops.
3. **Select** the lines worth explaining. A line must move by 5% or more and by a minimum amount: 0.25% of total assets for balances, 2% of quarterly revenue for income.
4. **Draft** one or two sentences per line, from a template or a model.
5. **Check** each draft against the figures for that line only. It fails if it has an unknown figure, the wrong direction, the wrong quarter or a claimed cause.
6. **Report** the result as HTML and Markdown, with rejected drafts, an audit trail and a sign-off block.

## Limits

- It does not say why a number moved. A person adds that.
- The wording check uses patterns. It can miss an unusual phrase or reject a harmless one. A reviewer still reads every line.
- Mergers and restatements can cause large moves. The app does not detect them.
- The materiality defaults are examples. Set your own with `--pct`.

## Tests

```bash
pip install pytest && pytest
```
