"""Three built-in synthetic bills. Descriptions are our own short wording, not AMA text."""
from .schemas import LineItem

DATE = "2026-10-05"


def _bill(*rows):
    """Each row is (code, description, charge, units, modifiers)."""
    return [LineItem(line=n, date=DATE, code=code, description=desc, units=units, modifiers=mods, charge=charge)
            for n, (code, desc, charge, units, mods) in enumerate(rows, start=1)]


SAMPLES = {
    "errors": {
        "title": "Bill with errors",
        "items": _bill(
            ("99284", "Emergency department visit", 2400.00, 1, []),
            ("12002", "Wound repair, medium length", 600.00, 1, []),
            ("12001", "Wound repair, short length", 400.00, 1, []),
            ("70450", "CT scan of head, no contrast", 300.00, 1, []),
            ("70450", "CT scan of head, no contrast", 300.00, 1, []),
            ("85025", "Complete blood count", 225.00, 5, []),
            ("71046", "Chest x-ray, 2 views", 250.00, 1, []),
            ("71045", "Chest x-ray, 1 view", 250.00, 1, []),
        ),
    },
    "clean": {
        "title": "Clean bill",
        "items": _bill(
            ("99283", "Emergency department visit", 780.00, 1, []),
            ("71046", "Chest x-ray, 2 views", 240.00, 1, []),
            ("85025", "Complete blood count", 45.00, 1, []),
            ("36415", "Blood draw", 30.00, 1, []),
            ("96374", "IV push, single drug", 520.00, 1, []),
        ),
    },
    "tricky": {
        "title": "Tricky bill (looks wrong, but is not)",
        "items": _bill(
            ("99284", "Emergency department visit", 1100.00, 1, ["25"]),
            ("71046", "Chest x-ray, 2 views", 250.00, 1, []),
            ("71045", "Chest x-ray, 1 view, separate area", 250.00, 1, ["59"]),
            ("70450", "CT scan of head, no contrast", 300.00, 1, []),
            ("70450", "CT scan of head, no contrast, repeat", 300.00, 1, ["76"]),
        ),
    },
}


def render(items: list[LineItem], hospital: str = "Mercy General Hospital") -> str:
    """Turn line items into the bill text a patient would paste in."""
    day = f"{DATE[5:7]}/{DATE[8:]}/{DATE[:4]}"
    lines = [f"{hospital} - Itemized Statement", f"Date of service: {day}", ""]
    for i in items:
        code = i.code + ("".join(f"-{m}" for m in i.modifiers))
        lines.append(f"{code:<10}{i.description:<40}{i.units:>3}  ${i.charge:,.2f}")
    lines += ["", f"Total: ${sum(i.charge for i in items):,.2f}"]
    return "\n".join(lines)
