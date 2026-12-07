"""Read a bill (pasted text or PDF) into line items. The model reads; plain code checks what it returned."""
import io
import re
from datetime import date

from pypdf import PdfReader

from .llm import complete
from .schemas import Extraction, LineItem, RawExtraction

CODE = re.compile(r"^[0-9A-Z]{5}$")  # CPT and HCPCS codes are 5 characters

PROMPT = """You read hospital bills. Copy the line items from the bill text below.

Rules:
- Copy each procedure code exactly as printed (5 characters, like 99284 or J1885). If a line has no code, set code to null. Never guess or infer a code from the description.
- date is the date of service for that line, as YYYY-MM-DD. If the line has no date, use the service date shown for the bill.
- charge is the total charge for the line (not the price per unit).
- units is the number of units as printed; use 1 if none is printed.
- modifiers are the 2-character modifiers printed next to the code (like 59, 25, LT). Use an empty list if none.
- Skip totals, payments, adjustments and insurance lines.
- If the text is not a hospital or medical bill, set is_bill to false and items to an empty list."""


def pdf_to_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def validate(raw: RawExtraction, text: str) -> Extraction:
    """Check the model's output against the original text. Nothing here calls the model."""
    if not raw.is_bill:
        return Extraction(status="not_a_bill", items=[],
                          message="This does not look like a hospital bill, so BillCheck did not check it.")

    items, skipped = [], 0
    upper_text = text.upper()
    for r in raw.items:
        code = (r.code or "").strip().upper()
        try:
            date.fromisoformat(r.date or "")
        except ValueError:
            skipped += 1
            continue
        # the code must be valid and must really appear in the bill text
        if not CODE.match(code) or code not in upper_text or r.charge is None:
            skipped += 1
            continue
        items.append(LineItem(line=len(items) + 1, date=r.date, code=code, description=r.description or "",
                              units=max(r.units or 1, 1), modifiers=[m.upper() for m in r.modifiers],
                              charge=r.charge))

    if not items:
        return Extraction(status="missing_codes", items=[], message=(
            "No billing codes could be read from this bill. Ask the hospital for an itemized bill that "
            "lists the CPT/HCPCS code for each charge, then check that one."))
    message = f"Read {len(items)} line items."
    if skipped:
        message += f" {skipped} lines were skipped because they had no readable code or date."
    return Extraction(status="ok", items=items, message=message)


def extract_bill(text: str, usage=None) -> Extraction:
    if len(text.strip()) < 20:
        return Extraction(status="not_a_bill", items=[], message="There is no bill text to read.")
    reply = complete(
        [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}],
        usage=usage, response_format=RawExtraction)
    return validate(RawExtraction.model_validate_json(reply.content), text)
