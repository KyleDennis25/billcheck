Model: `gemini-3.5-flash`. 80 synthetic bills, 3 run(s) each. 2026-12-08.

| Mode | Precision | Recall | False accusations (clean + tricky bills) | Coding-only false accusations | Cost per bill | Tokens in / out per bill | Seconds per bill |
|---|---|---|---|---|---|---|---|
| Plain LLM | 38% | 84% | 94% | 89% | $0.006 | 476 / 633 | 8 |
| Agent, no critic | 100% | 100% | 0% | 0% | $0.009 | 2,073 / 605 | 12 |
| Full agent (with critic) | 100% | 98% | 0% | 0% | $0.011 | 2,640 / 753 | 14 |

False accusations by bill type (share of bills with at least one flag):

| Mode | Clean bills | Tricky clean bills |
|---|---|---|
| Plain LLM | 95% | 94% |
| Agent, no critic | 0% | 0% |
| Full agent (with critic) | 0% | 0% |

Recall by kind of planted error:

| Mode | duplicate | bundling | units | price |
|---|---|---|---|---|
| Plain LLM | 100% | 79% | 100% | 57% |
| Agent, no critic | 100% | 100% | 100% | 100% |
| Full agent (with critic) | 100% | 93% | 100% | 100% |

Bills answered perfectly (every planted error found, nothing extra):

| Mode | pass@1 | pass@k | pass^k |
|---|---|---|---|
| Plain LLM | 15% | 18% | 12% |
| Agent, no critic | 100% | 100% | 100% |
| Full agent (with critic) | 98% | 99% | 98% |

Bills read exactly right (every line, unit, modifier, date and charge): 240 of 240.

Critic effect: it rejected 0 wrong flags and 5 real errors.
