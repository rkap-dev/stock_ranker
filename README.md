# Stock Ranker

A local web app that ranks a list of stock symbols by % return over multiple time periods using Yahoo Finance.

## Features

- Upload a CSV or paste tickers directly
- Ranks across 6 periods by default: 6m, 3m, 1m, 2w, 1w, today
- Color-coded return % (green = gain, red = loss)
- Sortable table columns
- Export results to CSV
- Provider abstraction — swap Yahoo Finance for any other data source in one line

## Setup

```bash
# From the stock_ranker/ directory:
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
```

## Run

```bash
# From the stock_ranker/ directory:
uvicorn backend.main:app --reload --port 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

## Input CSV Formats

**Single-column (tickers only):**
```
AAPL
MSFT
TSLA
```

**Multi-column with optional Name:**
```
Symbol,Name
AAPL,Apple Inc.
MSFT,Microsoft Corp
TSLA,Tesla Inc.
```

Ticker detection is case-insensitive. Blank rows, pure numbers, and common junk tokens are ignored automatically.

## Swapping Data Providers

1. Create `backend/providers/myprovider.py` — subclass `DataProvider` from `base.py`
2. In `backend/main.py`, change:
   ```python
   _provider = YahooProvider()
   # to:
   _provider = MyProvider()
   ```

## API

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Serves the web UI |
| `/api/parse-csv` | POST | Parse an uploaded CSV → `{symbols, name_hints}` |
| `/api/rank` | POST | Fetch & rank symbols → `{results, errors}` |

### `/api/rank` request body

```json
{
  "symbols": ["AAPL", "MSFT"],
  "periods": ["6m", "3m", "1m", "2w", "1w", "today"],
  "fetch_names": false,
  "name_hints": {}
}
```
