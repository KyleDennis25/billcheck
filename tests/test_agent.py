from types import SimpleNamespace

from billcheck import agent
from billcheck.schemas import LineItem


def line(n, code, date="2026-10-05", mods=None, charge=100.0):
    return LineItem(line=n, date=date, code=code, modifiers=mods or [], charge=charge)


class FakeMessage:
    def __init__(self, content=None, calls=()):
        self.content = content
        self.tool_calls = [SimpleNamespace(id=f"c{i}", function=SimpleNamespace(name=name, arguments="{}"))
                           for i, name in enumerate(calls)] or None

    def model_dump(self):
        return {"role": "assistant", "content": self.content}


def script(monkeypatch, *replies):
    """Make the agent get these replies instead of calling the real model."""
    queue = list(replies)
    monkeypatch.setattr(agent, "complete", lambda messages, **kwargs: queue.pop(0))


def test_flag_comes_from_the_tool(monkeypatch):
    script(monkeypatch, FakeMessage(calls=["check_bundling"]), FakeMessage("Done."))
    result = agent.run_agent([line(1, "71046"), line(2, "71045")])
    assert [f.kind for f in result.flags] == ["bundling"]
    assert result.tool_calls == ["check_bundling"]
    assert result.summary == "Done."


def test_model_cannot_create_a_flag_without_a_tool(monkeypatch):
    script(monkeypatch, FakeMessage("I found a duplicate on line 1."))
    result = agent.run_agent([line(1, "71046"), line(2, "71045")])
    assert result.flags == []


def test_unknown_tool_is_ignored(monkeypatch):
    script(monkeypatch, FakeMessage(calls=["delete_everything"]), FakeMessage("Done."))
    result = agent.run_agent([line(1, "71046")])
    assert result.flags == [] and result.tool_calls == []


def test_empty_reply_is_retried(monkeypatch):
    script(monkeypatch, FakeMessage(None), FakeMessage("Done."))
    assert agent.run_agent([line(1, "71046")]).summary == "Done."


def test_duplicate_waits_for_patient_answer(monkeypatch):
    items = [line(1, "70450"), line(2, "70450")]
    script(monkeypatch, FakeMessage(calls=["find_duplicates"]), FakeMessage("Done."))
    result = agent.run_agent(items)
    assert result.flags == []
    assert result.questions[0]["flag_id"] == "duplicate-L1-L2"


def test_patient_says_it_happened_drops_the_flag(monkeypatch):
    script(monkeypatch, FakeMessage(calls=["find_duplicates"]), FakeMessage("Done."))
    result = agent.run_agent([line(1, "70450"), line(2, "70450")], answers={"duplicate-L1-L2": True})
    assert result.flags == [] and result.questions == []


def test_patient_says_it_did_not_happen_keeps_the_flag(monkeypatch):
    script(monkeypatch, FakeMessage(calls=["find_duplicates"]), FakeMessage("Done."))
    result = agent.run_agent([line(1, "70450"), line(2, "70450")], answers={"duplicate-L1-L2": False})
    assert [f.kind for f in result.flags] == ["duplicate"]
