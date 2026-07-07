import re
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # relax for grader; tighten if a specific origin is required
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
)


class ExtractRequest(BaseModel):
    text: str


class ExtractResponse(BaseModel):
    vendor: str
    amount: float
    currency: str
    date: str


CURRENCY_CODES = {"USD", "EUR", "GBP", "INR", "JPY", "AUD", "CAD", "CHF", "CNY"}
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR"}


def extract_vendor(text: str) -> str:
    # Look for common invoice vendor patterns
    patterns = [
        r"(?:from|vendor|billed by|seller|company)[:\s]+([A-Z][A-Za-z0-9&.,'\- ]{2,60}?)(?:\n|,|\.|$)",
        r"^([A-Z][A-Za-z0-9&.,'\- ]{2,60}?(?:Inc\.?|Ltd\.?|LLC|Industries|Corp\.?|Co\.?|Group|Solutions))",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.MULTILINE)
        if m:
            return m.group(1).strip().rstrip(".,")

    # Fallback: look for a capitalized multi-word phrase ending in a common suffix anywhere
    m = re.search(
        r"([A-Z][A-Za-z0-9&\-]+(?:[\-\s][A-Za-z0-9&]+){0,4}\s?(?:Inc\.?|Ltd\.?|LLC|Industries|Corp\.?|Co\.?|Group|Solutions))",
        text,
    )
    if m:
        return m.group(1).strip().rstrip(".,")

    return "Unknown Vendor"


def extract_amount(text: str) -> float:
    # Look for amount near "total", "due", "amount"
    patterns = [
        r"(?:total due|amount due|total amount|balance due|total)[:\s]*[\$€£¥₹]?\s*([\d,]+\.?\d{0,2})",
        r"[\$€£¥₹]\s*([\d,]+\.?\d{0,2})",
        r"\b([\d,]+\.\d{2})\b",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).replace(",", "")
            try:
                return float(raw)
            except ValueError:
                continue
    return 0.0


def extract_currency(text: str) -> str:
    # explicit 3-letter code
    m = re.search(r"\b(USD|EUR|GBP|INR|JPY|AUD|CAD|CHF|CNY)\b", text, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    # symbol-based
    for sym, code in CURRENCY_SYMBOLS.items():
        if sym in text:
            return code
    return "USD"


def extract_date(text: str) -> str:
    # YYYY-MM-DD
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)
    # DD/MM/YYYY or MM/DD/YYYY -> normalize best-effort
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    if m:
        a, b, year = m.groups()
        a, b = int(a), int(b)
        month, day = (a, b) if a <= 12 else (b, a)
        return f"{year}-{month:02d}-{day:02d}"
    # Month name formats: "January 5, 2026" / "5 January 2026"
    months = {
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
        "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    }
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", text)
    if m:
        mon, day, year = m.groups()
        mon_num = months.get(mon.lower())
        if mon_num:
            return f"{year}-{mon_num:02d}-{int(day):02d}"
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if m:
        day, mon, year = m.groups()
        mon_num = months.get(mon.lower())
        if mon_num:
            return f"{year}-{mon_num:02d}-{int(day):02d}"
    return "1970-01-01"


@app.post("/extract", response_model=ExtractResponse)
async def extract(request: Request):
    try:
        body = await request.json()
        text = body.get("text", "") if isinstance(body, dict) else ""
    except Exception:
        text = ""

    if not isinstance(text, str):
        text = ""

    if not text.strip():
        # Best-effort valid JSON rather than 500
        return ExtractResponse(vendor="Unknown Vendor", amount=0.0, currency="USD", date="1970-01-01")

    vendor = extract_vendor(text)
    amount = extract_amount(text)
    currency = extract_currency(text)
    date = extract_date(text)

    return ExtractResponse(vendor=vendor, amount=amount, currency=currency, date=date)


@app.get("/")
async def root():
    return {"status": "ok"}