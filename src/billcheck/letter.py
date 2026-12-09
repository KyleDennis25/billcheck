"""The dispute letter. It is built only from flags the user approved, uses no model, and is never sent."""
from .schemas import Flag, LineItem


def _describe(item: LineItem) -> str:
    return f"line {item.line}: {item.code} {item.description}, ${item.charge:,.2f}".replace("  ", " ")


def draft_letter(items: list[LineItem], flags: list[Flag]) -> str:
    if not flags:
        raise ValueError("Approve at least one flag to draft a letter.")
    by_line = {i.line: i for i in items}
    errors = [f for f in flags if f.kind != "price"]
    prices = [f for f in flags if f.kind == "price"]
    dates = sorted({f.date for f in flags})

    lines = ["Re: Request to review my itemized bill",
             "Patient: [your name]     Account number: [account number]",
             f"Date of service: {', '.join(dates)}", "",
             "To the Billing Department,", "",
             "I checked my itemized bill against Medicare's published billing rules, which many insurers also "
             "follow. I am asking you to review the charges below.", ""]

    if errors:
        lines.append("Possible billing errors")
        for n, flag in enumerate(errors, start=1):
            lines.append(f"{n}. {flag.explanation}")
            lines.append("   Charges involved: " + "; ".join(_describe(by_line[i]) for i in flag.lines if i in by_line))
            lines.append(f"   Amount in question: ${flag.amount_at_issue:,.2f}")
            lines.append(f"   Source: {flag.evidence.get('source', 'the bill itself')}")
        lines += ["", "Please send me a corrected bill, or a written explanation of why each charge is correct. "
                      "I would also appreciate it if the account is not sent to collections while this review "
                      "is open.", ""]

    if prices:
        lines.append("Prices")
        for flag in prices:
            e = flag.evidence
            lines.append(f"- {flag.codes[0]} is charged at ${e['charge_per_unit']:,.2f} per unit. The national "
                         f"Medicare outpatient rate is ${e['medicare_rate']:,.2f}.")
        lines += ["", "This is a question about price, not a billing error. Please tell me whether a lower "
                      "self-pay price or your financial assistance policy applies to these charges.", ""]

    lines += ["Thank you for your help.", "", "Sincerely,", "[Your name]", "[Phone or email]"]
    return "\n".join(lines)
