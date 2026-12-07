from billcheck.schemas import LineItem
from billcheck.tools import check_bundling, check_units, find_duplicates, lookup_medicare_rate

DATE = "2026-10-05"


def item(line, code, units=1, mods=None, charge=100.0, date=DATE):
    return LineItem(line=line, date=date, code=code, units=units, modifiers=mods or [], charge=charge)


def test_bundling_never_allowed_pair():
    # 12002 and 12001 are a pair with modifier indicator 0
    result = check_bundling([item(1, "12002"), item(2, "12001")])
    assert len(result.flags) == 1
    assert result.flags[0].evidence["modifier_indicator"] == 0
    assert result.flags[0].codes == ["12002", "12001"]


def test_bundling_modifier_indicator_zero_ignores_modifier():
    result = check_bundling([item(1, "12002"), item(2, "12001", mods=["59"])])
    assert len(result.flags) == 1


def test_bundling_allowed_pair_without_modifier_is_flagged():
    result = check_bundling([item(1, "71046"), item(2, "71045")])
    assert len(result.flags) == 1
    assert result.flags[0].confidence == "medium"


def test_bundling_allowed_pair_with_modifier_is_cleared():
    result = check_bundling([item(1, "71046"), item(2, "71045", mods=["59"])])
    assert result.flags == []
    assert len(result.cleared) == 1


def test_bundling_different_dates_not_flagged():
    result = check_bundling([item(1, "71046"), item(2, "71045", date="2026-10-06")])
    assert result.flags == []


def test_duplicates_flagged_and_asks_patient():
    result = find_duplicates([item(1, "70450", charge=1200), item(2, "70450", charge=1200)])
    assert len(result.flags) == 1
    assert result.flags[0].amount_at_issue == 1200
    assert result.flags[0].ask_patient


def test_duplicates_with_repeat_modifier_not_flagged():
    result = find_duplicates([item(1, "70450"), item(2, "70450", mods=["76"])])
    assert result.flags == []


def test_units_over_limit():
    # 99284 has a limit of 2 per day
    result = check_units([item(1, "99284", units=3, charge=900)])
    assert len(result.flags) == 1
    assert result.flags[0].amount_at_issue == 300


def test_units_same_code_on_two_lines_adds_up():
    result = check_units([item(1, "99284", units=2), item(2, "99284", units=1)])
    assert len(result.flags) == 1


def test_units_within_limit():
    assert check_units([item(1, "99284", units=2)]).flags == []


def test_price_far_above_medicare_rate():
    # Medicare pays 426.30 for 99284
    result = lookup_medicare_rate([item(1, "99284", charge=2000)])
    assert len(result.flags) == 1
    assert result.flags[0].evidence["medicare_rate"] == 426.30
    assert "not a coding error" in result.flags[0].explanation


def test_price_near_medicare_rate_not_flagged():
    assert lookup_medicare_rate([item(1, "99284", charge=900)]).flags == []


def test_price_code_without_rate_is_cleared():
    # 85025 (a lab test) has no rate in Addendum B
    result = lookup_medicare_rate([item(1, "85025", charge=500)])
    assert result.flags == []
    assert "85025" in result.cleared[0]
