"""Run a full audit: agent checks, then the critic, then the report."""
from pydantic import BaseModel

from .agent import bill_table, run_agent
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


def audit(items: list[LineItem], answers: dict[str, bool] | None = None, critic: bool = True, usage=None) -> Report:
    result = run_agent(items, answers, usage)
    flags, rejected = result.flags, []
    if critic:
        flags, rejected = review_flags(items, flags, result.cleared, bill_table(items), usage)
    return Report(
        flags=flags,
        rejected=rejected,
        questions=result.questions,
        cleared=result.cleared,
        summary=result.summary,
        tool_calls=result.tool_calls,
        estimated_savings=round(sum(f.amount_at_issue for f in flags if f.kind != "price"), 2),
        price_gap=round(sum(f.amount_at_issue for f in flags if f.kind == "price"), 2),
    )
