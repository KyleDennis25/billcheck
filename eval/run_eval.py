"""Score three ways of checking a bill on the same synthetic bills.

Modes:
  plain          one model call, no tools: "act as a billing advocate and find errors"
  agent_nocritic extraction, then the agent with the four rule checks
  agent_full     the same agent run, then the critic reviews its flags

The two agent modes share one agent run per bill, so the only difference between them is the critic.

Run:  uv run python eval/run_eval.py --limit 12          (cheap smoke test)
      uv run python eval/run_eval.py --k 1               (all 80 bills)
      BILLCHECK_MODEL=vertex_ai/<other model> uv run python eval/run_eval.py --tag other-model
Output: eval/traces/<tag>/<bill>_run<n>.json and eval/results/<tag>.json and .md
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from billcheck.agent import run_agent
from billcheck.extract import extract_bill
from billcheck.llm import MODEL, Usage, complete
from billcheck.pipeline import finish
from billcheck.scoring import KINDS, summarize

HERE = Path(__file__).resolve().parent

PLAIN_PROMPT = """You are a patient advocate who reviews hospital bills for billing errors. Read the bill and list every error you can find.

Use these kinds:
- duplicate: the same service billed twice
- bundling: two codes that should not be billed together
- units: too many units billed for a code
- price: a charge far above what is normal
- other: anything else

Give the CPT/HCPCS codes involved in each error."""


class PlainFlag(BaseModel):
    kind: str
    codes: list[str]
    explanation: str


class PlainOutput(BaseModel):
    flags: list[PlainFlag]


def timed(fn, *args, **kwargs):
    """Run a stage. Returns (result, seconds, error)."""
    start = time.time()
    try:
        return fn(*args, **kwargs), time.time() - start, None
    except Exception as e:
        return None, time.time() - start, f"{type(e).__name__}: {str(e)[:300]}"


def run_plain(text, usage):
    reply = complete([{"role": "system", "content": PLAIN_PROMPT}, {"role": "user", "content": text}],
                     usage=usage, response_format=PlainOutput)
    return PlainOutput.model_validate_json(reply.content)


def item_key(item):
    return (item["date"], item["code"], item["units"], tuple(sorted(item["modifiers"])), round(item["charge"], 2))


def pred_list(flags):
    return [[f.kind, sorted(f.codes)] for f in flags]


def run_bill(bill, run):
    truth = [[label["kind"], label["codes"]] for label in bill["labels"]]
    base = {"bill_id": bill["id"], "category": bill["category"], "run": run, "truth": truth}
    trace = {"bill_id": bill["id"], "run": run, "errors": []}

    # Mode 1: plain model, no tools
    u_plain = Usage()
    plain, t_plain, err = timed(run_plain, bill["text"], u_plain)
    trace["plain"] = plain.model_dump() if plain else None
    if err:
        trace["errors"].append(f"plain: {err}")
    plain_pred = [[f.kind if f.kind in KINDS else "other", sorted(f.codes)] for f in plain.flags] if plain else []
    records = [{**base, "mode": "plain", "pred": plain_pred, "cost": u_plain.cost, "seconds": t_plain}]

    # Read the bill, then run the agent once and score it with and without the critic
    u_read, u_agent, u_critic = Usage(), Usage(), Usage()
    extraction, t_read, err = timed(extract_bill, bill["text"], u_read)
    if err:
        trace["errors"].append(f"extract: {err}")
    items = extraction.items if extraction and extraction.status == "ok" else []
    trace["extraction"] = {"status": extraction.status if extraction else "error",
                           "exact": sorted(map(item_key, [i.model_dump() for i in items])) ==
                                    sorted(map(item_key, bill["items"]))}

    nocritic_pred, full_pred, t_agent, t_critic = [], [], 0.0, 0.0
    rejected_true = rejected_false = 0
    if items:
        result, t_agent, err = timed(run_agent, items, u_agent)
        if err:
            trace["errors"].append(f"agent: {err}")
        if result:
            trace["drafts"] = [f.id for f in result.drafts]
            trace["tool_calls"] = result.tool_calls
            nocritic = finish(items, result, bill["answers"], critic=False)
            nocritic_pred = pred_list(nocritic.flags)
            full, t_critic, err = timed(finish, items, result, bill["answers"], critic=True, usage=u_critic)
            if err:
                trace["errors"].append(f"critic: {err}")
            if full:
                full_pred = pred_list(full.flags)
                truth_keys = {(k, tuple(c)) for k, c in truth}
                trace["critic_rejected"] = []
                for x in full.rejected:
                    was_true = (x["flag"].kind, tuple(sorted(x["flag"].codes))) in truth_keys
                    rejected_true, rejected_false = rejected_true + was_true, rejected_false + (not was_true)
                    trace["critic_rejected"].append({"flag": x["flag"].id, "was_a_real_error": was_true,
                                                     "reason": x["reason"]})

    def totals(*usages):
        return {"cost": sum(u.cost for u in usages), "tokens_in": sum(u.prompt_tokens for u in usages),
                "tokens_out": sum(u.completion_tokens for u in usages)}

    records[0].update(totals(u_plain))
    records += [
        {**base, "mode": "agent_nocritic", "pred": nocritic_pred, **totals(u_read, u_agent),
         "seconds": t_read + t_agent},
        {**base, "mode": "agent_full", "pred": full_pred, **totals(u_read, u_agent, u_critic),
         "seconds": t_read + t_agent + t_critic,
         "critic_rejected_true": rejected_true, "critic_rejected_false": rejected_false},
    ]
    trace["records"] = records
    return records, trace


def pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def markdown(summary, tag, n_bills, k, read_exactly):
    names = {"plain": "Plain LLM", "agent_nocritic": "Agent, no critic", "agent_full": "Full agent (with critic)"}
    modes = [m for m in names if m in summary]
    lines = [f"Model: `{tag}`. {n_bills} synthetic bills, {k} run(s) each. {date.today()}.", "",
             "| Mode | Precision | Recall | False accusations (clean + tricky bills) | Coding-only false accusations | Cost per bill | Tokens in / out per bill | Seconds per bill |",
             "|---|---|---|---|---|---|---|---|"]
    for m in modes:
        s = summary[m]
        lines.append(f"| {names[m]} | {pct(s['precision'])} | {pct(s['recall'])} | {pct(s['false_accusation_rate'])} "
                     f"| {pct(s['false_accusation_rate_coding'])} | ${s['cost_per_bill']:.3f} "
                     f"| {s['tokens_in']:,.0f} / {s['tokens_out']:,.0f} | {s['seconds_per_bill']:.0f} |")
    lines += ["", "False accusations by bill type (share of bills with at least one flag):", "",
              "| Mode | Clean bills | Tricky clean bills |", "|---|---|---|"]
    for m in modes:
        lines.append(f"| {names[m]} | {pct(summary[m]['false_accusation_clean'])} | {pct(summary[m]['false_accusation_tricky'])} |")
    lines += ["", "Recall by kind of planted error:", "", "| Mode | " + " | ".join(KINDS) + " |",
              "|---|" + "---|" * len(KINDS)]
    for m in modes:
        lines.append(f"| {names[m]} | " + " | ".join(pct(summary[m]["recall_by_kind"][kind]) for kind in KINDS) + " |")
    lines += ["", "Bills answered perfectly (every planted error found, nothing extra):", "",
              "| Mode | pass@1 | pass@k | pass^k |", "|---|---|---|---|"]
    for m in modes:
        s = summary[m]
        lines.append(f"| {names[m]} | {pct(s['pass_at_1'])} | {pct(s['pass_at_k'])} | {pct(s['pass_pow_k'])} |")
    lines += ["", f"Bills read exactly right (every line, unit, modifier, date and charge): "
                  f"{sum(read_exactly)} of {len(read_exactly)}."]
    if "agent_full" in summary:
        s = summary["agent_full"]
        lines += ["", f"Critic effect: it rejected {s['critic_rejected_false']} wrong flags and "
                      f"{s['critic_rejected_true']} real errors."]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--k", type=int, default=1, help="runs per bill")
    parser.add_argument("--limit", type=int, help="use only this many bills, spread across the set")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--tag", help="name for the output files (default: the model name)")
    args = parser.parse_args()

    bills = json.loads((HERE / "bills.json").read_text())
    if args.limit:
        bills = bills[::max(1, len(bills) // args.limit)][:args.limit]
    tag = args.tag or MODEL.split("/")[-1]
    trace_dir, results_dir = HERE / "traces" / tag, HERE / "results"
    trace_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(exist_ok=True)

    jobs = [(bill, run) for bill in bills for run in range(args.k)]
    records, read_exactly = [], []
    with ThreadPoolExecutor(args.workers) as pool:
        for done, (recs, trace) in enumerate(pool.map(lambda j: run_bill(*j), jobs), start=1):
            (trace_dir / f"{trace['bill_id']}_run{trace['run']}.json").write_text(json.dumps(trace, indent=1, default=str))
            records += recs
            read_exactly.append(trace["extraction"]["exact"])
            print(f"{done}/{len(jobs)} {trace['bill_id']} run {trace['run']}" +
                  (f"  ERRORS: {trace['errors']}" if trace["errors"] else ""), flush=True)

    summary = summarize(records, args.k)
    table = markdown(summary, tag, len(bills), args.k, read_exactly)
    (results_dir / f"{tag}.json").write_text(json.dumps({"summary": summary, "records": records}, indent=1))
    (results_dir / f"{tag}.md").write_text(table + "\n")
    print("\n" + table)


if __name__ == "__main__":
    main()
