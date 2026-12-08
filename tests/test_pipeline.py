from billcheck.agent import AgentResult
from billcheck.pipeline import finish, savings, summarize
from billcheck.schemas import Flag, LineItem


def make_flag(kind, lines, amount, ask=None):
    return Flag(id=f"{kind}-L{'-L'.join(map(str, lines))}", kind=kind, lines=lines, codes=["99284"],
                date="2026-10-05", explanation="x", evidence={"source": "table"}, confidence="high",
                amount_at_issue=amount, ask_patient=ask)


ITEMS = [LineItem(line=1, date="2026-10-05", code="99284", charge=100.0)]


def result(*flags):
    return AgentResult(drafts=list(flags), cleared=[], tool_calls=[], summary="")


def test_a_line_flagged_twice_is_counted_once():
    flags = [make_flag("bundling", [1, 6], 1500), make_flag("units", [6], 1000)]
    assert savings(flags) == 1500


def test_different_lines_add_up():
    assert savings([make_flag("bundling", [1, 2], 100), make_flag("units", [3], 50)]) == 150


def test_price_flags_are_not_savings():
    assert savings([make_flag("price", [1], 900)]) == 0


def test_summary_matches_final_flags():
    text = summarize([make_flag("bundling", [1, 2], 100), make_flag("price", [3], 500)], [])
    assert "1 possible coding problem worth up to $100.00" in text
    assert "1 charge far above the Medicare rate" in text


def test_summary_when_nothing_found():
    assert summarize([], []) == "No provable problems found."


def test_report_totals_use_final_flags_only():
    report = finish(ITEMS, result(make_flag("bundling", [1, 2], 100), make_flag("price", [1], 400)), critic=False)
    assert report.estimated_savings == 100 and report.price_gap == 400
