# Everyday AI Fixes

**Everyday problems, fixed with small AI apps you can run yourself.** Each one runs in about a minute, needs no API key to try, and checks the AI's work before anyone relies on it.

The first two fix everyday problems in banking, the field I know best. More are on the way, and not only for finance.

[![ci](https://github.com/ibharatbhushan/everyday-ai-fixes/actions/workflows/ci.yml/badge.svg)](../../actions)
![license](https://img.shields.io/badge/license-MIT-blue)

## The apps

| App | The problem | What you get |
|---|---|---|
| [**Bank Variance Explainer**](apps/bank-variance-explainer/) | Every quarter someone has to explain what moved in a bank's numbers. AI drafts read well and can get figures wrong. | A review pack from public FDIC data, with every figure in the commentary checked |
| [**GenAI Assurance Kit**](https://github.com/ibharatbhushan/genai-assurance-kit) (own repo) | An AI assistant needs to be tested before it goes live. | A risk tier, a test run and a validation report |

## Try one now

Needs Python 3.10 or later. Nothing to install.

```bash
git clone https://github.com/ibharatbhushan/everyday-ai-fixes.git
cd everyday-ai-fixes/apps/bank-variance-explainer
python app.py --draft sample_draft.json
```

This checks a commentary draft with three planted mistakes. Open `report.html` to see what was caught.

[![Sample report: a table of what moved, and commentary with rejected drafts marked](apps/bank-variance-explainer/examples/sample-report.png)](apps/bank-variance-explainer/)

## Rules every app follows

1. **It runs without a key.** Sample data is included, and AI is optional.
2. **Code does the arithmetic.** The model only writes words.
3. **The AI's work is checked.** A draft that fails is replaced, and the report shows what was rejected and why.
4. **A person decides.** The app shows its working, and you make the call.
5. **Public or synthetic data only.**

## Suggest a problem

Is there something in your work or your day that should be easier? [Open an issue](../../issues) and describe it in plain English.

## Important

This is an independent personal project. It is not affiliated with, endorsed by, or built using information from any current or former employer, client or regulator. Nothing here is professional advice.

Built by [Bharat Bhushan](https://www.linkedin.com/in/ibharatbhushan/). MIT licensed.
