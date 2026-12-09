"""Score predicted flags against the planted errors. Pure functions, no model calls.

A record is one mode's result on one bill:
  {"mode", "bill_id", "category", "run", "pred", "truth", "cost", "seconds", "critic_rejected_true",
   "critic_rejected_false"}
where pred and truth are lists of [kind, [codes]].
"""
KINDS = ["duplicate", "bundling", "units", "price"]


def key(kind, codes):
    return (kind, tuple(sorted(codes)))


def sets(record):
    return {key(k, c) for k, c in record["pred"]}, {key(k, c) for k, c in record["truth"]}


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def mode_metrics(records, k=1):
    tp = fp = fn = 0
    for r in records:
        pred, truth = sets(r)
        tp, fp, fn = tp + len(pred & truth), fp + len(pred - truth), fn + len(truth - pred)

    no_errors = [r for r in records if r["category"] in ("clean", "tricky")]
    recall_by_kind = {}
    for kind in KINDS:
        found = total = 0
        for r in records:
            pred, truth = sets(r)
            found += len({t for t in truth if t[0] == kind} & pred)
            total += len({t for t in truth if t[0] == kind})
        recall_by_kind[kind] = found / total if total else None

    by_bill = {}
    for r in records:
        pred, truth = sets(r)
        by_bill.setdefault(r["bill_id"], []).append(pred == truth)

    return {
        "bills": len(by_bill), "runs": len(records),
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "tp": tp, "fp": fp, "fn": fn,
        "false_accusation_rate": mean(bool(r["pred"]) for r in no_errors),
        "false_accusation_rate_coding": mean(any(kind != "price" for kind, _ in r["pred"]) for r in no_errors),
        "false_accusation_clean": mean(bool(r["pred"]) for r in no_errors if r["category"] == "clean"),
        "false_accusation_tricky": mean(bool(r["pred"]) for r in no_errors if r["category"] == "tricky"),
        "recall_by_kind": recall_by_kind,
        "pass_at_1": mean(p for runs in by_bill.values() for p in runs),
        "pass_at_k": mean(any(runs) for runs in by_bill.values()),
        "pass_pow_k": mean(all(runs) for runs in by_bill.values()),
        "k": k,
        "cost_per_bill": mean(r["cost"] for r in records),
        "tokens_in": mean(r["tokens_in"] for r in records),
        "tokens_out": mean(r["tokens_out"] for r in records),
        "seconds_per_bill": mean(r["seconds"] for r in records),
        "critic_rejected_true": sum(r.get("critic_rejected_true", 0) for r in records),
        "critic_rejected_false": sum(r.get("critic_rejected_false", 0) for r in records),
    }


def summarize(records, k=1):
    modes = sorted({r["mode"] for r in records})
    return {m: mode_metrics([r for r in records if r["mode"] == m], k) for m in modes}
