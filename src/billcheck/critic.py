"""The critic: a second model that reviews draft flags. It can keep or reject a flag, never create or edit one."""
import json
import os

from .llm import complete
from .schemas import CriticOutput, Flag, LineItem

CRITIC_MODEL = os.environ.get("BILLCHECK_CRITIC_MODEL")  # defaults to the main model

PROMPT = """You are a skeptical reviewer of a hospital bill audit. Another system produced draft flags from rule checks. Decide for each flag whether to keep it or reject it. A wrong accusation costs the patient their credibility with the hospital, so reject when in doubt.

Reject a flag if:
- its evidence does not actually show the problem the explanation describes
- a modifier, date, unit count or another line on the bill explains the charge
- a price comparison is worded as if it were a coding error
- its wording says "illegal" or gives legal advice

A price flag is a legitimate comparison, not a coding error. Keep it if it is labeled as a price comparison and its evidence shows the charge is far above the Medicare rate. Do not reject it just because it is not a coding error.

Keep a flag only if the evidence directly supports it. Do not suggest new flags. Give one short sentence of reasoning per flag, and return one verdict for every flag."""


def reject_without_proof(flag: Flag) -> str | None:
    """Rules that need no model: no citation means no flag."""
    if not flag.evidence.get("source"):
        return "No citation: the flag does not point to a rule or price table."
    if "illegal" in flag.explanation.lower():
        return "The wording says 'illegal', which this tool never claims."
    return None


def review_flags(items: list[LineItem], flags: list[Flag], cleared: list[str], bill_text: str, usage=None):
    """Return (kept flags, rejected flags with reasons)."""
    kept, rejected, to_review = [], [], []
    for flag in flags:
        reason = reject_without_proof(flag)
        if reason:
            rejected.append({"flag": flag, "reason": reason})
        else:
            to_review.append(flag)
    if not to_review:
        return kept, rejected

    payload = {
        "bill": bill_text,
        "draft_flags": [f.model_dump(exclude={"amount_at_issue"}) for f in to_review],
        "checked_and_cleared": cleared,
    }
    reply = complete([{"role": "system", "content": PROMPT}, {"role": "user", "content": json.dumps(payload)}],
                     usage=usage, model=CRITIC_MODEL, response_format=CriticOutput)
    verdicts = {v.flag_id: v for v in CriticOutput.model_validate_json(reply.content).verdicts}

    for flag in to_review:
        verdict = verdicts.get(flag.id)
        if verdict and not verdict.keep:
            rejected.append({"flag": flag, "reason": verdict.reason})
        else:
            kept.append(flag)  # the critic missed it, or kept it; the rule check already proved it
    return kept, rejected
