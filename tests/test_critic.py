import json
from types import SimpleNamespace

from billcheck import critic
from billcheck.schemas import Flag, LineItem

ITEMS = [LineItem(line=1, date="2026-10-05", code="71046", charge=300.0)]


def make_flag(flag_id="bundling-L1-L2", source="NCCI table", explanation="Breaks a coding rule."):
    return Flag(id=flag_id, kind="bundling", lines=[1, 2], codes=["71046", "71045"], date="2026-10-05",
                explanation=explanation, evidence={"source": source} if source else {},
                confidence="medium", amount_at_issue=180.0)


def verdicts(*items):
    """Make the critic get these (flag_id, keep) verdicts instead of calling the real model."""
    content = json.dumps({"verdicts": [{"flag_id": i, "keep": k, "reason": "r"} for i, k in items]})
    return lambda messages, **kwargs: SimpleNamespace(content=content)


def no_model_call(messages, **kwargs):
    raise AssertionError("the model should not have been called")


def test_flag_without_citation_is_rejected_without_the_model(monkeypatch):
    monkeypatch.setattr(critic, "complete", no_model_call)
    kept, rejected = critic.review_flags(ITEMS, [make_flag(source="")], [], "bill")
    assert kept == [] and "No citation" in rejected[0]["reason"]


def test_illegal_wording_is_rejected_without_the_model(monkeypatch):
    monkeypatch.setattr(critic, "complete", no_model_call)
    kept, rejected = critic.review_flags(ITEMS, [make_flag(explanation="This is illegal.")], [], "bill")
    assert kept == [] and len(rejected) == 1


def test_no_flags_means_no_model_call(monkeypatch):
    monkeypatch.setattr(critic, "complete", no_model_call)
    assert critic.review_flags(ITEMS, [], [], "bill") == ([], [])


def test_critic_can_reject(monkeypatch):
    monkeypatch.setattr(critic, "complete", verdicts(("bundling-L1-L2", False)))
    kept, rejected = critic.review_flags(ITEMS, [make_flag()], [], "bill")
    assert kept == [] and rejected[0]["flag"].id == "bundling-L1-L2"


def test_critic_can_keep(monkeypatch):
    monkeypatch.setattr(critic, "complete", verdicts(("bundling-L1-L2", True)))
    kept, rejected = critic.review_flags(ITEMS, [make_flag()], [], "bill")
    assert len(kept) == 1 and rejected == []


def test_flag_the_critic_forgot_is_kept(monkeypatch):
    monkeypatch.setattr(critic, "complete", verdicts())
    kept, _ = critic.review_flags(ITEMS, [make_flag()], [], "bill")
    assert len(kept) == 1


def test_critic_cannot_add_a_flag(monkeypatch):
    monkeypatch.setattr(critic, "complete", verdicts(("made-up-flag", True)))
    kept, rejected = critic.review_flags(ITEMS, [], [], "bill")
    assert kept == [] and rejected == []
