from billcheck.extract import validate
from billcheck.schemas import RawExtraction, RawItem

TEXT = "Mercy Hospital 2026-10-05\n71046 Chest x-ray 2 views 1 $300.00\n85025 CBC 1 $90.00\nMisc supplies $40.00"


def raw_item(code, date="2026-10-05", charge=100.0, units=1, mods=None):
    return RawItem(date=date, code=code, description="x", units=units, modifiers=mods or [], charge=charge)


def test_not_a_bill():
    result = validate(RawExtraction(is_bill=False, items=[]), "a recipe for soup")
    assert result.status == "not_a_bill"


def test_good_lines_are_kept():
    result = validate(RawExtraction(is_bill=True, items=[raw_item("71046"), raw_item("85025")]), TEXT)
    assert result.status == "ok"
    assert [i.line for i in result.items] == [1, 2]


def test_line_without_code_is_skipped_and_reported():
    result = validate(RawExtraction(is_bill=True, items=[raw_item("71046"), raw_item(None)]), TEXT)
    assert len(result.items) == 1
    assert "skipped" in result.message


def test_code_not_in_the_text_is_rejected():
    # the model made up 99999; it is not printed on the bill
    result = validate(RawExtraction(is_bill=True, items=[raw_item("99999")]), TEXT)
    assert result.status == "missing_codes"


def test_all_codes_missing_asks_for_itemized_bill():
    result = validate(RawExtraction(is_bill=True, items=[raw_item(None), raw_item(None)]), TEXT)
    assert result.status == "missing_codes"
    assert "itemized bill" in result.message


def test_bad_date_is_skipped():
    result = validate(RawExtraction(is_bill=True, items=[raw_item("71046", date="October fifth")]), TEXT)
    assert result.status == "missing_codes"


def test_modifiers_are_uppercased():
    result = validate(RawExtraction(is_bill=True, items=[raw_item("71046", mods=["lt"])]), TEXT)
    assert result.items[0].modifiers == ["LT"]
