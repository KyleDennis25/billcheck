# BillCheck

An agent that checks a hospital bill against Medicare billing rules and only flags what it can prove. Columbia MSDS Agentic AI, final project. Author: kd3070.

**Live demo:** https://billcheck-425887394975.us-east1.run.app (Columbia sign-in required)

## What it does

**User story:** As a patient who got a confusing hospital bill, I want every charge checked against official billing rules and fair prices, so that I only dispute real errors and don't overpay.

You paste or upload an itemized outpatient or ER bill. BillCheck:

1. **Reads** the bill into line items (date, code, units, modifiers, charge). If no billing codes can be read, it says so and tells you to ask the hospital for an itemized bill. It never guesses a code.
2. **Checks** the lines with four plain-code tools: duplicates, bundling (NCCI pair edits), unit limits (MUE) and price against the Medicare outpatient rate. Only these tools can create a flag. The model chooses which to run; it cannot write a finding of its own.
3. **Asks you** when a flag depends on something only you know ("did you get two CT scans that day?").
4. **Reviews** every draft flag with a second model, the critic, which can keep or reject a flag but never add or edit one.
5. **Reports** each finding with its evidence (which table, which rule), confidence and amount. Coding problems and price comparisons are kept apart, because a high price is not an error.
6. **Drafts a letter** only from the flags you tick. Nothing is ever sent.

Wording rule: a flagged charge "breaks Medicare's coding rule, which many insurers also follow". It never says "illegal" and does not give legal advice.

## Three tasks for the grader

Sign in with a Columbia account. Each task takes under a minute. Use the built-in samples, which are synthetic bills.

**Task 1: find real errors.**
1. Open the live demo and click **Bill with errors**, then **Check this bill**.
2. Wait about 15 seconds. You should see 8 lines read from the bill, the four checks that ran, and a question: *Did you receive CT scan of head, no contrast (70450) more than once?*
3. Click **No, it did not**.
4. Under Findings you should see: a never-allowed pair (12002 with 12001, high confidence), a pair missing its modifier (71046 with 71045), 5 units of 85025 against a limit of 4, the duplicate CT scan, and 99284 shown as a **price comparison** (5.6 times the Medicare rate), not an error. Possible coding savings: **$995.00**. Charges above Medicare rates: **$1,973.70**. Each finding has an Evidence drop-down naming its CMS table.

**Task 2: don't accuse when nothing is wrong.**
1. Click **Tricky bill (looks wrong, but is not)**, then **Check this bill**.
2. The bill has a repeated CT scan (modifier 76), a chest X-ray pair (modifier 59) and an ER visit with modifier 25. You should see **"No provable problems found."** and, under Checked and fine, the reason for each (for example "modifier 59 allows the pair").
3. Click **Clean bill** to see the same result with no flags.

**Task 3: approve flags and draft a letter.**
1. Run **Bill with errors** again and answer the question.
2. Tick **Include this in my letter** on two flags only.
3. Click **Draft letter from approved flags**. The letter covers only those two flags, uses the safe wording, treats a price flag as a question about price, and keeps your name and account number as placeholders.
4. Try the button with nothing ticked: it asks you to tick a flag. Nothing is sent anywhere.

Extra: pasting text that isn't a bill gives "This does not look like a hospital bill". A bill with no codes asks for an itemized bill.

## Concepts used and where they live

| Group | Concept | Where |
|---|---|---|
| Tools and Harnesses | Structured output | The model returns validated structures for reading a bill (`RawExtraction`) and for the critic's verdicts (`CriticOutput`), both in `src/billcheck/schemas.py`, used in `extract.py` and `critic.py`. Findings are a typed `Flag`. |
| Tools and Harnesses | Guardrails | Code checks the model's reading against the original text: a code must be valid and printed on the bill (`extract.py`, `validate`). No citation means no flag, and "illegal" wording is rejected (`critic.py`, `reject_without_proof`). Only tools can create flags (`agent.py`). Non-bills and bills without codes are refused with a clear message. |
| Tools and Harnesses | Human-in-the-loop approval | The patient answers questions before a flag is shown (`agent.py`, `apply_answers`), and ticks the flags to include before any letter exists (`index.html`, `app.py` `/letter`, `letter.py`). |
| Multi-Agent | Generator/Critic | The agent loop generates flags (`agent.py`); a second model reviews them (`critic.py`). Both run in `pipeline.py`. |
| Evaluation | Offline eval suite with a gold dataset and deterministic checks | 80 synthetic bills with planted, labeled errors (`scripts/generate_bills.py`, `eval/bills.json`), scored by code (`eval/run_eval.py`, `src/billcheck/scoring.py`). `tests/test_generate.py` checks the rule tools against every label. |
| Evaluation | pass@1, pass@k, pass^k | `src/billcheck/scoring.py`, reported below with k = 3. |
| Evaluation | Write-up on the hill-climbing loop | See "What the eval showed". |

## What the eval showed

80 synthetic bills (14 clean, 16 tricky clean, 50 with 67 planted errors), 3 runs each, model `gemini-3.5-flash` through Vertex AI. Per-bill traces are in `eval/traces/`, full results in `eval/results/`.

| Mode | Precision | Recall | False accusations (clean and tricky bills) | Cost per bill | Seconds per bill |
|---|---|---|---|---|---|
| Plain LLM, no tools | 38% | 84% | **96%** | $0.006 | 8 |
| Agent, no critic | 100% | 100% | **0%** | $0.008 | 11 |
| Full agent, with critic | 100% | 100% | **0%** | $0.010 | 15 |

| Mode | Perfect bills, pass@1 | pass@3 | pass^3 |
|---|---|---|---|
| Plain LLM | 14% | 15% | 14% |
| Agent, no critic | 100% | 100% | 100% |
| Full agent, with critic | 100% | 100% | 100% |

The plain model, told to act as a billing advocate, flagged something on 96% of bills that had nothing wrong, including 94% of the tricky ones. It also missed 21% of bundling errors and 43% of price outliers. The agent flagged nothing on any clean or tricky bill. All 240 bill readings matched the true lines exactly.

**Hill-climbing, in two steps.**

| Critic prompt | Real errors wrongly rejected | Recall | pass^3 |
|---|---|---|---|
| v1 (`eval/results/critic-v1.md`) | 5 | 98% | 98% |
| v2 (`eval/results/critic-v2.md`) | 0 | 100% | 100% |

- **Finding:** in v1 the critic rejected real bundling flags, saying things like "there is no NCCI edit bundling an IV push into a head CT". The official table does list that pair. The critic trusted its memory over the table evidence.
- **Change:** v2 tells the critic the table evidence is authoritative, to reject only when the explanation contradicts its own evidence or the bill shows context the check could not see, and to keep a flag when unsure.
- **Result:** no real errors were rejected in the v2 run.

## What the eval did not show

- **The critic added nothing measurable.** It now rejects nothing, because the rule tools produce no wrong flags on this bill set. It costs about $0.002 and 4 seconds per bill. It is kept as a second check on wording and on explanations that contradict their evidence, but we have no example of it catching a mistake.
- **Recall is partly built in.** The planted errors come from the same CMS tables the tools read, so near-perfect recall is expected. The false-accusation comparison is the fair result.
- **The bills are synthetic and cleaner than real ones.** Three layouts and three date styles are varied, but real bills are messier, and scanned PDFs are not supported.

## Limits

- Facility outpatient and ER bills only, checked against **Q4 2026** Medicare rules, which many insurers also follow but some do not.
- Lab tests such as 85025 have no rate in the outpatient price file, so they get no price comparison. The clinical lab fee schedule is not loaded.
- The price check flags charges above 3 times the national Medicare outpatient rate. Hospitals commonly charge more than Medicare pays, so this is a talking point, not an error, and the page says so.
- A pair of codes allowed "with an appropriate modifier" is flagged when the line has no modifier. A hospital may have a valid reason, so such flags are medium confidence.
- Sessions live in memory and are lost when the server restarts.
- Not legal or medical advice.

## Data

Public CMS files, Q4 2026: NCCI procedure-to-procedure edits (hospital), medically unlikely edits (outpatient hospital) and OPPS Addendum B. `scripts/download_data.py` fetches them into `data/raw/`, which is not committed, and `scripts/build_data.py` builds three small Parquet tables in `data/`. The tables hold billing codes, not AMA descriptions. The short plain-English descriptions in the synthetic bills are our own wording. The CMS PTP and Addendum B files are distributed under an AMA/CPT license, which you accept when you download them.

## Run it yourself

```
uv venv .venv.nosync
ln -s .venv.nosync .venv
uv sync
gcloud auth application-default login      # Vertex AI access, no API keys in the code
uv run uvicorn billcheck.app:app --port 8000
uv run pytest
```

Rebuild the data and the benchmark:

```
uv run python scripts/download_data.py --accept-ama-license
uv run python scripts/build_data.py
uv run python scripts/generate_bills.py
```

Run the eval (about $4 and 35 minutes for 3 runs of 80 bills):

```
uv run python eval/run_eval.py --k 3 --workers 6 --tag my-run
```

Settings: `BILLCHECK_MODEL` (default `vertex_ai/gemini-3.5-flash`), `BILLCHECK_CRITIC_MODEL`, `BILLCHECK_REASONING` (`low` by default).

## Deploy

Cloud Run in `us-east1`, deployed from GitHub `main` with Google Cloud buildpacks (`Procfile`) and Columbia sign-in through IAP. A `Dockerfile` is included for hosting elsewhere; it has not been tested.

## Layout

| Path | Purpose |
|---|---|
| `src/billcheck/` | The app: `app.py`, `extract.py`, `agent.py`, `tools.py`, `critic.py`, `pipeline.py`, `letter.py`, `scoring.py`, `schemas.py`, `llm.py`, `samples.py`, `index.html` |
| `scripts/` | Data download and build, synthetic bill generator |
| `data/` | Small processed tables |
| `eval/` | Bills, eval runner, traces and results |
| `tests/` | Unit tests for the tools, extraction, agent loop, critic, letter, scoring and the benchmark |
