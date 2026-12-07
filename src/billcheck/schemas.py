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


class RawItem(BaseModel):
    """One line as the model read it from the bill."""
    date: str | None
    code: str | None
    description: str | None
    units: int | None
    modifiers: list[str]
    charge: float | None


class RawExtraction(BaseModel):
    """What the model returns when reading a bill."""
    is_bill: bool
    items: list[RawItem]


class Extraction(BaseModel):
    status: str  # ok, not_a_bill or missing_codes
    message: str
    items: list[LineItem]


class Verdict(BaseModel):
    flag_id: str
    keep: bool
    reason: str


class CriticOutput(BaseModel):
    verdicts: list[Verdict]
