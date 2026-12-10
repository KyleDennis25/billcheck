"""The web server."""
import uuid
from pathlib import Path

from fastapi import FastAPI, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .agent import CHECKS, run_agent
from .extract import extract_bill, pdf_to_text
from .letter import draft_letter
from .llm import Usage
from .pipeline import finish
from .samples import SAMPLES, render
from .schemas import LineItem

MAX_PDF_BYTES = 5_000_000

app = FastAPI()

# session id -> {"items", "result" (agent result), "report" (latest report)}.
# Kept in memory, so it is lost when the server restarts.
sessions: dict[str, dict] = {}


class ExtractRequest(BaseModel):
    text: str


class AuditRequest(BaseModel):
    items: list[LineItem]
    critic: bool = True


class AnswerRequest(BaseModel):
    session_id: str
    answers: dict[str, bool]


class LetterRequest(BaseModel):
    session_id: str
    flag_ids: list[str]  # the flags the user approved


def usage_dict(usage: Usage) -> dict:
    return {"calls": usage.calls, "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens, "cost": round(usage.cost, 4)}


def error(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/samples")
def samples():
    return [{"id": key, "title": s["title"], "text": render(s["items"])} for key, s in SAMPLES.items()]


@app.post("/extract")
def extract(request: ExtractRequest):
    usage = Usage()
    try:
        extraction = extract_bill(request.text, usage)
    except Exception as e:
        return error(f"The model call failed: {type(e).__name__}: {str(e)[:200]}", 502)
    return {"extraction": extraction, "usage": usage_dict(usage)}


@app.post("/extract-pdf")
async def extract_pdf(file: UploadFile):
    data = await file.read()
    if len(data) > MAX_PDF_BYTES:
        return error("That PDF is larger than 5 MB.")
    try:
        text = pdf_to_text(data)
    except Exception:
        return error("That file could not be read as a PDF.")
    if len(text.strip()) < 20:
        return error("No text could be read from that PDF. Scanned bills are not supported; paste the text instead.")
    return extract(ExtractRequest(text=text))


@app.post("/audit")
def audit(request: AuditRequest):
    if not request.items:
        return error("There are no line items to check.")
    usage = Usage()
    try:
        result = run_agent(request.items, usage)
        report = finish(request.items, result, critic=request.critic, usage=usage)
    except Exception as e:
        return error(f"The model call failed: {type(e).__name__}: {str(e)[:200]}", 502)
    session_id = str(uuid.uuid4())
    sessions[session_id] = {"items": request.items, "result": result, "report": report}
    # What each check returned, for the cards in the page. The checks are plain code, so rerunning them is free.
    checks = [{"name": name, **CHECKS[name][0](request.items).model_dump()}
              for name in dict.fromkeys(result.tool_calls)]
    return {"session_id": session_id, "report": report, "checks": checks, "usage": usage_dict(usage)}


@app.post("/answer")
def answer(request: AnswerRequest):
    if request.session_id not in sessions:
        return error("This session has expired. Run the check again.", 404)
    session = sessions[request.session_id]
    usage = Usage()
    try:
        report = finish(session["items"], session["result"], answers=request.answers, usage=usage)
    except Exception as e:
        return error(f"The model call failed: {type(e).__name__}: {str(e)[:200]}", 502)
    session["report"] = report
    return {"report": report, "usage": usage_dict(usage)}


@app.post("/letter")
def letter(request: LetterRequest):
    """Draft a letter from the flags the user approved. Only flags in the server's own report can be approved."""
    if request.session_id not in sessions:
        return error("This session has expired. Run the check again.", 404)
    session = sessions[request.session_id]
    approved = [f for f in session["report"].flags if f.id in request.flag_ids]
    if not approved:
        return error("Approve at least one flag to draft a letter.")
    return {"letter": draft_letter(session["items"], approved)}
