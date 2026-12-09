from billcheck.scoring import mode_metrics


def rec(bill_id, category, pred, truth, run=0, **extra):
    return {"mode": "m", "bill_id": bill_id, "category": category, "run": run, "cost": 0.1, "seconds": 2.0,
            "tokens_in": 100, "tokens_out": 50, "pred": pred, "truth": truth, **extra}


DUP = ["duplicate", ["70450"]]
PRICE = ["price", ["99284"]]


def test_precision_and_recall():
    records = [rec("a", "planted", [DUP, PRICE], [DUP]),   # one right, one wrong
               rec("b", "planted", [], [PRICE])]            # one missed
    m = mode_metrics(records)
    assert (m["tp"], m["fp"], m["fn"]) == (1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5


def test_codes_are_compared_without_order():
    pair = ["bundling", ["71046", "71045"]]
    swapped = ["bundling", ["71045", "71046"]]
    assert mode_metrics([rec("a", "planted", [swapped], [pair])])["recall"] == 1.0


def test_false_accusations_only_count_bills_with_no_errors():
    records = [rec("a", "clean", [PRICE], []), rec("b", "clean", [], []),
               rec("c", "tricky", [DUP], []), rec("d", "planted", [DUP], [DUP])]
    m = mode_metrics(records)
    assert m["false_accusation_rate"] == 2 / 3
    assert m["false_accusation_clean"] == 0.5 and m["false_accusation_tricky"] == 1.0


def test_coding_only_ignores_price_flags():
    records = [rec("a", "clean", [PRICE], []), rec("b", "clean", [DUP], [])]
    assert mode_metrics(records)["false_accusation_rate_coding"] == 0.5


def test_pass_at_k_and_pass_pow_k():
    records = [rec("a", "planted", [DUP], [DUP], run=0), rec("a", "planted", [], [DUP], run=1),
               rec("b", "planted", [DUP], [DUP], run=0), rec("b", "planted", [DUP], [DUP], run=1)]
    m = mode_metrics(records, k=2)
    assert m["pass_at_1"] == 0.75
    assert m["pass_at_k"] == 1.0   # both bills passed at least once
    assert m["pass_pow_k"] == 0.5  # only bill b passed every time


def test_recall_by_kind():
    records = [rec("a", "planted", [DUP], [DUP, PRICE])]
    by_kind = mode_metrics(records)["recall_by_kind"]
    assert by_kind["duplicate"] == 1.0 and by_kind["price"] == 0.0 and by_kind["units"] is None
