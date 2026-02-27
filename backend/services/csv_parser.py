import csv
import io
import re
from typing import Optional

JUNK_TOKENS: frozenset[str] = frozenset({
    "DATE", "PRICE", "SYMBOL", "TICKER", "TICK", "NAME", "COMPANY",
    "COMPANYNAME", "OPEN", "CLOSE", "HIGH", "LOW", "VOLUME", "ADJ",
    "NULL", "NONE", "NA", "N/A", "NAN", "#N/A",
})

TICKER_RE = re.compile(r'^[A-Za-z0-9.\-^=]{1,15}$')

# Column name candidates for auto-detection (lowercase, stripped)
SYMBOL_CANDIDATES = {"symbol", "ticker", "tick", "sym", "stock"}
NAME_CANDIDATES = {"name", "company", "companyname", "company name", "issuer"}


def is_valid_ticker(token: str) -> bool:
    """Return True if the token looks like a valid ticker symbol."""
    t = token.strip().upper()
    if not t:
        return False
    if t in JUNK_TOKENS:
        return False
    if t.isdigit():
        return False
    return bool(TICKER_RE.match(t))


def _find_column(fieldnames: list[str], candidates: set[str]) -> Optional[str]:
    """Case-insensitive column name match against a set of candidate names."""
    for fn in fieldnames:
        if fn.strip().lower() in candidates:
            return fn
    return None


def parse_csv(raw_text: str) -> tuple[list[str], dict[str, str]]:
    """
    Parse raw CSV text into a list of ticker symbols and an optional name mapping.

    Handles:
    - Single-column CSVs (tickers only, header optional)
    - Multi-column CSVs with auto-detected Symbol and Name columns
    - Plain newline- or comma-separated lists of tickers

    Returns:
        symbols: Deduplicated list in original order, all uppercase
        names: {symbol: company_name} for rows that had a Name column value
    """
    text = raw_text.strip()
    if not text:
        return [], {}

    symbols: list[str] = []
    seen: set[str] = set()
    names: dict[str, str] = {}

    # Try CSV parsing with DictReader (handles headers automatically)
    reader = csv.DictReader(io.StringIO(text))
    fieldnames: list[str] = list(reader.fieldnames or [])

    symbol_col = _find_column(fieldnames, SYMBOL_CANDIDATES)
    name_col = _find_column(fieldnames, NAME_CANDIDATES)

    if symbol_col:
        # Multi-column CSV with a recognized symbol column
        for row in reader:
            raw = row.get(symbol_col, "").strip()
            sym = raw.upper()
            if not is_valid_ticker(sym):
                continue
            if sym not in seen:
                seen.add(sym)
                symbols.append(sym)
            name_val = row.get(name_col, "").strip() if name_col else ""
            if name_val and sym not in names:
                names[sym] = name_val
    else:
        # No recognized symbol column. DictReader always consumes the first row as headers.
        # If those header tokens are valid tickers (no real header present), add them first
        # so that insertion order is preserved correctly.
        for fn in fieldnames:
            sym = fn.strip().upper()
            if is_valid_ticker(sym) and sym not in seen:
                seen.add(sym)
                symbols.append(sym)

        # Then read remaining data rows, treating the first column value as the ticker.
        for row in reader:
            vals = list(row.values())
            if not vals:
                continue
            raw = vals[0].strip()
            sym = raw.upper()
            if not is_valid_ticker(sym):
                continue
            if sym not in seen:
                seen.add(sym)
                symbols.append(sym)

    return symbols, names
