"""The critic: a second model that reviews draft flags. It can keep or reject a flag, never create or edit one."""
import json
import os

from .llm import complete
from .schemas import CriticOutput, Flag, LineItem

CRITIC_MODEL = os.environ.get("BILLCHECK_CRITIC_MODEL")  # defaults to the main model

PROMPT = """You review draft flags on a hospital bill audit. The flags come from checks that read official CMS tables (NCCI pair edits, MUE unit limits, Medicare rates). The evidence in each flag is a lookup from those tables, so it is correct and authoritative. You cannot see the tables; the checks can. Never reject a flag because you remember a rule differently, or because you think two services are clinically separate.

Reject a flag only if:
- its explanation does not match its own evidence (for example it says units are over the limit, but the billed units are not above the limit in the evidence)
- the bill itself shows something that explains the charge and the check could not see it, such as a modifier on the line, a different date, or a note on the bill
- a price comparison is worded as if it were a coding error
- its wording says "illegal" or gives legal advice

A price flag is a legitimate comparison, not a coding error. Keep it if it is labeled as a price comparison and its evidence shows the charge is far above the Medicare rate.

If you are not sure, keep the flag. Do not suggest new flags. Give one short sentence of reasoning per flag, and return one verdict for every flag."""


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
