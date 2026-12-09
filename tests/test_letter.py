import pytest

from billcheck import tools
from billcheck.letter import draft_letter
from billcheck.samples import SAMPLES

ITEMS = SAMPLES["errors"]["items"]
FLAGS = {f.id: f for check in (tools.check_bundling, tools.check_units, tools.lookup_medicare_rate)
         for f in check(ITEMS).flags}


def test_letter_only_covers_approved_flags():
    letter = draft_letter(ITEMS, [FLAGS["bundling-L2-L3"]])
    assert "12002" in letter and "12001" in letter
    assert "71046" not in letter and "85025" not in letter  # flags that were not approved


def test_no_approved_flags_means_no_letter():
    with pytest.raises(ValueError):
        draft_letter(ITEMS, [])


def test_price_flag_is_a_question_not_an_error():
    letter = draft_letter(ITEMS, [FLAGS["price-L1"]])
    assert "Possible billing errors" not in letter
    assert "not a billing error" in letter and "financial assistance" in letter


def test_letter_has_placeholders_and_safe_wording():
    letter = draft_letter(ITEMS, list(FLAGS.values())).lower()
    assert "[your name]" in letter and "[account number]" in letter
    for word in ("illegal", "lawsuit", "attorney", "sue "):
        assert word not in letter
