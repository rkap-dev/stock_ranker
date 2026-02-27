import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from .providers.yahoo import YahooProvider
from .services.csv_parser import parse_csv
from .services.ranker import ALL_PERIODS, rank

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Stock Ranker", version="1.0.0")

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

# Mount static assets at /static (CSS, JS)
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# Provider singleton — swap this one line to use a different data provider
_provider = YahooProvider()


# ── Routes ──────────────────────────────────────────────────────────────────

@app.get("/")
async def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")


# ── CSV Parse Endpoint ───────────────────────────────────────────────────────

class ParseResponse(BaseModel):
    symbols: list[str]
    name_hints: dict[str, str]


@app.post("/api/parse-csv", response_model=ParseResponse)
async def api_parse_csv(file: UploadFile = File(...)):
    """
    Parse an uploaded CSV file and extract ticker symbols and optional company names.
    Supports single-column (tickers only) and multi-column (with Symbol/Name columns).
    """
    contents = await file.read()
    try:
        text = contents.decode("utf-8-sig")  # handles UTF-8 BOM
    except UnicodeDecodeError:
        text = contents.decode("latin-1")

    symbols, name_hints = parse_csv(text)

    if not symbols:
        raise HTTPException(status_code=422, detail="No valid ticker symbols found in the uploaded file.")

    return ParseResponse(symbols=symbols, name_hints=name_hints)


# ── Rank Endpoint ────────────────────────────────────────────────────────────

class RankRequest(BaseModel):
    symbols: list[str]
    periods: list[str] = ALL_PERIODS
    fetch_names: bool = False
    name_hints: dict[str, str] = {}

    @field_validator("periods")
    @classmethod
    def validate_periods(cls, v: list[str]) -> list[str]:
        invalid = [p for p in v if p not in ALL_PERIODS]
        if invalid:
            raise ValueError(f"Unknown periods: {invalid}. Valid: {ALL_PERIODS}")
        if not v:
            raise ValueError("At least one period must be selected.")
        return v

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("symbols list cannot be empty.")
        if len(v) > 500:
            raise ValueError("Maximum 500 symbols per request.")
        return [s.strip().upper() for s in v if s.strip()]


class RankResponse(BaseModel):
    results: list[dict]
    errors: list[dict]


@app.post("/api/rank", response_model=RankResponse)
async def api_rank(req: RankRequest):
    """
    Fetch % returns for the given symbols over the requested periods.
    Results are sorted by period (in canonical order), then by return_pct descending.
    Errors (bad tickers, missing data) are returned separately alongside valid results.
    """
    try:
        results, errors = rank(
            provider=_provider,
            symbols=req.symbols,
            periods=req.periods,
            fetch_names=req.fetch_names,
            name_hints=req.name_hints,
        )
        return RankResponse(results=results, errors=errors)
    except Exception as exc:
        logger.exception("Unexpected error in /api/rank")
        raise HTTPException(status_code=500, detail=str(exc))
