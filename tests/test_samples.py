from billcheck import tools
from billcheck.samples import SAMPLES, render

CHECKS = [tools.find_duplicates, tools.check_bundling, tools.check_units, tools.lookup_medicare_rate]


def flag_ids(name):
    items = SAMPLES[name]["items"]
    return sorted(f.id for check in CHECKS for f in check(items).flags)


def test_errors_bill_has_exactly_the_planted_flags():
    assert flag_ids("errors") == ["bundling-L2-L3", "bundling-L7-L8", "duplicate-L4-L5", "price-L1", "units-L6"]


def test_clean_bill_has_no_flags():
    assert flag_ids("clean") == []


def test_tricky_bill_has_no_flags():
    assert flag_ids("tricky") == []


def test_rendered_text_contains_every_code_and_modifier():
    text = render(SAMPLES["tricky"]["items"])
    assert "71045-59" in text and "70450-76" in text and "99284-25" in text
