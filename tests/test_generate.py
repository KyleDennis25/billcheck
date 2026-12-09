"""The rule tools should find exactly the errors the generator planted, and nothing on clean bills."""
import json
from pathlib import Path

import pytest

from billcheck import tools
from billcheck.schemas import LineItem

BILLS = json.loads((Path(__file__).resolve().parent.parent / "eval" / "bills.json").read_text())
CHECKS = [tools.find_duplicates, tools.check_bundling, tools.check_units, tools.lookup_medicare_rate]


def tool_findings(bill):
    items = [LineItem(**i) for i in bill["items"]]
    return {(f.kind, tuple(sorted(f.codes))) for check in CHECKS for f in check(items).flags}


@pytest.mark.parametrize("bill", BILLS, ids=lambda b: b["id"])
def test_tools_find_exactly_the_planted_errors(bill):
    planted = {(label["kind"], tuple(sorted(label["codes"]))) for label in bill["labels"]}
    assert tool_findings(bill) == planted


def test_bill_set_has_the_expected_mix():
    categories = [b["category"] for b in BILLS]
    assert categories.count("clean") == 14 and categories.count("tricky") == 16
    assert categories.count("planted") == 50


def test_every_code_appears_in_the_bill_text():
    for bill in BILLS:
        for item in bill["items"]:
            assert item["code"] in bill["text"], bill["id"]
