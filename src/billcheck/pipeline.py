"""Run a full audit: agent checks, then patient answers, then the critic, then the report."""
from pydantic import BaseModel

from .agent import AgentResult, apply_answers, bill_table, run_agent
from .critic import review_flags
from .schemas import Flag, LineItem


class Report(BaseModel):
    flags: list[Flag]
    rejected: list[dict]  # {"flag": Flag, "reason": str}
    questions: list[dict]
    cleared: list[str]
    summary: str
    tool_calls: list[str]
    estimated_savings: float  # from coding flags only
    price_gap: float  # charges above Medicare rates, a price comparison


def savings(flags: list[Flag]) -> float:
    """Total of the coding flags, counting each billed line once (its largest amount)."""
    per_line = {}
    for f in flags:
        if f.kind != "price":
            per_line[f.lines[-1]] = max(per_line.get(f.lines[-1], 0), f.amount_at_issue)
    return round(sum(per_line.values()), 2)


def summarize(flags: list[Flag], questions: list[dict]) -> str:
    """Plain summary built from the final flags, so it always matches the findings."""
    coding = [f for f in flags if f.kind != "price"]
    prices = [f for f in flags if f.kind == "price"]
    parts = []
    if coding:
        parts.append(f"{len(coding)} possible coding problem{'s' * (len(coding) != 1)} worth up to "
                     f"${savings(flags):,.2f}.")
    if prices:
        parts.append(f"{len(prices)} charge{'s' * (len(prices) != 1)} far above the Medicare rate "
                     "(a price comparison, not an error).")
    if questions:
        parts.append(f"{len(questions)} question{'s' * (len(questions) != 1)} for you before the report is final.")
    return " ".join(parts) or "No provable problems found."


def finish(items: list[LineItem], result: AgentResult, answers: dict[str, bool] | None = None,
           critic: bool = True, usage=None) -> Report:
    """Turn the agent's draft flags into a report. Runs again when the patient answers a question."""
    flags, questions, dropped = apply_answers(result.drafts, answers or {})
    cleared = result.cleared + dropped
    rejected = []
    if critic:
        flags, rejected = review_flags(items, flags, cleared, bill_table(items), usage)
    return Report(
        flags=flags,
        rejected=rejected,
        questions=questions,
        cleared=cleared,
        summary=summarize(flags, questions),
        tool_calls=result.tool_calls,
        estimated_savings=savings(flags),
        price_gap=round(sum(f.amount_at_issue for f in flags if f.kind == "price"), 2),
    )


def audit(items: list[LineItem], answers: dict[str, bool] | None = None, critic: bool = True, usage=None) -> Report:
    return finish(items, run_agent(items, usage), answers, critic, usage)
