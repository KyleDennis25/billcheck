from pydantic import BaseModel


class LineItem(BaseModel):
    line: int  # line number on the bill, starting at 1
    date: str  # YYYY-MM-DD
    code: str  # CPT or HCPCS
    description: str = ""
    units: int = 1
    modifiers: list[str] = []
    charge: float  # total charge for the line


class Flag(BaseModel):
    id: str
    kind: str  # duplicate, bundling, units or price
    lines: list[int]
    codes: list[str]
    date: str
    explanation: str
    evidence: dict
    confidence: str  # high, medium or low
    amount_at_issue: float
    ask_patient: str | None = None  # question to ask the patient before this flag is shown


class ToolResult(BaseModel):
    flags: list[Flag]
    cleared: list[str]  # things the tool checked and found fine, with the reason
