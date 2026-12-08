# BillCheck

An LLM agent that audits outpatient/ER hospital bills and only flags errors it can prove.
Columbia MSDS Agentic AI, final project. Author: kd3070.

**Live demo:** https://billcheck-425887394975.us-east1.run.app (Columbia sign-in required)

**Status:** in development.

## Layout

| Folder | Purpose |
|---|---|
| `src/billcheck/` | Application package |
| `scripts/` | Data download, table build and synthetic bill generation |
| `data/` | Small processed tables (raw CMS files in `data/raw/` are not committed) |
| `eval/` | Benchmark and scoring |
| `tests/` | Unit tests |

## Setup

```
uv venv .venv.nosync
ln -s .venv.nosync .venv
uv sync
```
