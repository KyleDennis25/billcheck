"""The agent loop. The model chooses which rule checks to run; only the checks can create flags."""
import json

from pydantic import BaseModel

from . import tools
from .llm import complete
from .schemas import Flag, LineItem

MAX_ROUNDS = 6

CHECKS = {
    "find_duplicates": (tools.find_duplicates, "Find the same code billed more than once on the same date."),
    "check_bundling": (tools.check_bundling, "Find pairs of codes on the same date that Medicare's NCCI rules say should not be billed separately."),
    "check_units": (tools.check_units, "Find codes billed for more units than Medicare's medically unlikely edit (MUE) limit."),
    "lookup_medicare_rate": (tools.lookup_medicare_rate, "Find charges far above the Medicare outpatient rate. This is a price comparison, not a coding error."),
}

TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": name, "description": description,
                                      "parameters": {"type": "object", "properties": {}}}}
    for name, (_, description) in CHECKS.items()
]

SYSTEM = """You audit a hospital bill. The bill's line items are in the user message.

- Run the checks that could apply. Each check reads the bill itself, so call it with no arguments.
- Only the checks can find problems. Never claim a problem the checks did not return.
- When the checks are done, write a short plain-English summary of what they found, using only their results. Mention that price comparisons are not errors.
- Say a charge "breaks Medicare's coding rule, which many insurers also follow". Never say "illegal" and never give legal advice."""


class AgentResult(BaseModel):
    flags: list[Flag]
    questions: list[dict]  # patient questions still waiting for an answer: {"flag_id", "question"}
    cleared: list[str]
    tool_calls: list[str]
    summary: str


def bill_table(items: list[LineItem]) -> str:
    rows = [f"{i.line} | {i.date} | {i.code} | {i.description} | units {i.units} | "
            f"modifiers {','.join(i.modifiers) or 'none'} | ${i.charge:,.2f}" for i in items]
    return "Line | Date | Code | Description | Units | Modifiers | Charge\n" + "\n".join(rows)


def apply_answers(flags: list[Flag], answers: dict[str, bool]) -> tuple[list[Flag], list[dict], list[str]]:
    """Split flags into confirmed flags and questions for the patient.

    An answer is True if the patient says the service really happened as billed (so the flag is dropped),
    and False if they say it did not (so the flag stays).
    """
    kept, questions, dropped = [], [], []
    for flag in flags:
        if not flag.ask_patient:
            kept.append(flag)
        elif flag.id not in answers:
            questions.append({"flag_id": flag.id, "question": flag.ask_patient})
        elif answers[flag.id]:
            dropped.append(f"{flag.id}: the patient confirmed the service happened as billed")
        else:
            kept.append(flag)
    return kept, questions, dropped


def run_agent(items: list[LineItem], answers: dict[str, bool] | None = None, usage=None) -> AgentResult:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": bill_table(items)}]
    found: dict[str, Flag] = {}
    cleared: list[str] = []
    calls: list[str] = []
    summary = "The checks ran, but the model did not write a summary."

    for round_no in range(MAX_ROUNDS):
        last_round = round_no == MAX_ROUNDS - 1
        reply = complete(messages, usage=usage, tools=TOOL_SCHEMAS,
                         tool_choice="none" if last_round else "auto")
        messages.append(reply.model_dump())

        if not reply.tool_calls:
            if not reply.content:
                messages.pop()  # an empty reply would poison the history; try again
                continue
            summary = reply.content
            break

        for call in reply.tool_calls:
            name = call.function.name
            if name not in CHECKS:
                content = json.dumps({"error": f"Unknown tool {name}."})
            else:
                result = CHECKS[name][0](items)
                calls.append(name)
                for flag in result.flags:
                    found[flag.id] = flag
                cleared += [c for c in result.cleared if c not in cleared]
                content = result.model_dump_json()
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    flags, questions, dropped = apply_answers(list(found.values()), answers or {})
    return AgentResult(flags=flags, questions=questions, cleared=cleared + dropped, tool_calls=calls, summary=summary)
