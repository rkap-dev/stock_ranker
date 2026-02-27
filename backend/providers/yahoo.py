import logging
from datetime import date
from typing import Optional

import pandas as pd
import yfinance as yf

from .base import DataProvider, FetchError, PriceResult

logger = logging.getLogger(__name__)

ALL_PERIODS = ["6m", "3m", "1m", "2w", "1w", "1d"]

# Download groups: each group covers multiple periods with one yf.download() call.
# This keeps total API calls to ≤3 regardless of how many periods are requested.
DOWNLOAD_GROUPS: dict[str, dict] = {
    "historical_long": {
        "period": "6mo",
        "interval": "1d",
        "serves": ["6m", "3m", "1m"],
    },
    "historical_short": {
        "period": "1mo",
        "interval": "1d",
        "serves": ["2w", "1w"],
    },
    "intraday": {
        "period": "1d",
        "interval": "1m",
        "serves": ["1d"],
    },
}


def _batch_download(
    symbols: list[str],
    period: str,
    interval: str,
) -> Optional[pd.DataFrame]:
    """Run yf.download() for a batch of symbols, returning None on failure."""
    try:
        df = yf.download(
            tickers=symbols,
            period=period,
            interval=interval,
            auto_adjust=True,
            progress=False,
            threads=True,
            multi_level_index=True,
        )
        if df is None or df.empty:
            return None
        return df
    except Exception as exc:
        logger.error("yf.download failed (period=%s interval=%s): %s", period, interval, exc)
        return None


def _slice_close(close_df: pd.DataFrame, period_label: str) -> pd.DataFrame:
    """
    Slice a Date×Symbol close DataFrame to the relevant date window.
    Used for historical periods served by the same download group.
    """
    last = close_df.index[-1]
    if period_label == "6m":
        return close_df
    elif period_label == "3m":
        cutoff = last - pd.DateOffset(months=3)
        return close_df[close_df.index >= cutoff]
    elif period_label == "1m":
        cutoff = last - pd.DateOffset(months=1)
        return close_df[close_df.index >= cutoff]
    elif period_label == "2w":
        return close_df.iloc[-10:]
    elif period_label == "1w":
        return close_df.iloc[-5:]
    else:
        raise ValueError(f"Unknown historical period: {period_label}")


def _process_historical(
    symbols: list[str],
    raw_df: pd.DataFrame,
    period_label: str,
    names: dict[str, Optional[str]],
) -> tuple[list[PriceResult], list[FetchError]]:
    results: list[PriceResult] = []
    errors: list[FetchError] = []

    # raw_df has MultiIndex columns: (Price, Ticker)
    # df["Close"] → Date × Ticker DataFrame
    try:
        close_df = raw_df["Close"]
    except KeyError:
        for sym in symbols:
            errors.append(FetchError(sym, period_label, "No Close column in download"))
        return results, errors

    sliced = _slice_close(close_df, period_label)

    for sym in symbols:
        if sym not in sliced.columns:
            errors.append(FetchError(sym, period_label, "Symbol not found in data"))
            continue

        series = sliced[sym].dropna()
        if len(series) < 2:
            errors.append(FetchError(sym, period_label, "Insufficient price data for this period"))
            continue

        start_price = float(series.iloc[0])
        end_price = float(series.iloc[-1])
        start_date_val: date = series.index[0].date()
        end_date_val: date = series.index[-1].date()
        return_pct = round(((end_price - start_price) / start_price) * 100, 4)

        results.append(PriceResult(
            symbol=sym,
            name=names.get(sym),
            period=period_label,
            start_date=start_date_val,
            end_date=end_date_val,
            start_price=round(start_price, 4),
            end_price=round(end_price, 4),
            return_pct=return_pct,
        ))

    return results, errors


def _process_today(
    symbols: list[str],
    raw_df: pd.DataFrame,
    names: dict[str, Optional[str]],
) -> tuple[list[PriceResult], list[FetchError]]:
    """Handle intraday '1d' period: open of first bar → close of last bar."""
    results: list[PriceResult] = []
    errors: list[FetchError] = []

    try:
        open_df = raw_df["Open"]
        close_df = raw_df["Close"]
    except KeyError:
        for sym in symbols:
            errors.append(FetchError(sym, "1d", "No Open/Close column in intraday data"))
        return results, errors

    for sym in symbols:
        open_sym = sym if sym in open_df.columns else None
        close_sym = sym if sym in close_df.columns else None

        if open_sym is None or close_sym is None:
            errors.append(FetchError(sym, "1d", "Symbol not found in intraday data"))
            continue

        open_series = open_df[open_sym].dropna()
        close_series = close_df[close_sym].dropna()

        if open_series.empty or close_series.empty:
            errors.append(FetchError(sym, "1d", "No intraday data (market may be closed)"))
            continue

        start_price = float(open_series.iloc[0])
        end_price = float(close_series.iloc[-1])
        start_date_val: date = open_series.index[0].date()
        end_date_val: date = close_series.index[-1].date()
        return_pct = round(((end_price - start_price) / start_price) * 100, 4)

        results.append(PriceResult(
            symbol=sym,
            name=names.get(sym),
            period="1d",
            start_date=start_date_val,
            end_date=end_date_val,
            start_price=round(start_price, 4),
            end_price=round(end_price, 4),
            return_pct=return_pct,
        ))

    return results, errors


def _fetch_name(symbol: str) -> Optional[str]:
    """Fetch company name from Yahoo Finance. Returns None on failure."""
    try:
        info = yf.Ticker(symbol).info
        return info.get("longName") or info.get("shortName")
    except Exception:
        return None


class YahooProvider(DataProvider):
    """Data provider backed by Yahoo Finance via yfinance."""

    def fetch_returns(
        self,
        symbols: list[str],
        periods: list[str],
        fetch_names: bool = False,
        name_hints: Optional[dict[str, str]] = None,
    ) -> tuple[list[PriceResult], list[FetchError]]:
        all_results: list[PriceResult] = []
        all_errors: list[FetchError] = []
        name_hints = name_hints or {}

        # Step 1: Resolve company names
        # Use hints from CSV where available; only call Yahoo for missing ones if flag set.
        names: dict[str, Optional[str]] = dict(name_hints)
        if fetch_names:
            for sym in symbols:
                if sym not in names:
                    names[sym] = _fetch_name(sym)

        # Step 2: Determine which download groups are needed
        needed_groups = {
            key: cfg
            for key, cfg in DOWNLOAD_GROUPS.items()
            if any(p in periods for p in cfg["serves"])
        }

        # Step 3: For each group, batch-download all symbols, then process each period
        for group_key, cfg in needed_groups.items():
            raw_df = _batch_download(symbols, cfg["period"], cfg["interval"])

            if raw_df is None:
                for sym in symbols:
                    for p in cfg["serves"]:
                        if p in periods:
                            all_errors.append(FetchError(sym, p, "Download failed"))
                continue

            for period_label in cfg["serves"]:
                if period_label not in periods:
                    continue

                if period_label == "1d":
                    r, e = _process_today(symbols, raw_df, names)
                else:
                    r, e = _process_historical(symbols, raw_df, period_label, names)

                all_results.extend(r)
                all_errors.extend(e)

        return all_results, all_errors
