from typing import Optional

from ..providers.base import DataProvider, FetchError, PriceResult

ALL_PERIODS = ["6m", "3m", "1m", "2w", "1w", "1d"]

_PERIOD_ORDER = {p: i for i, p in enumerate(ALL_PERIODS)}


def rank(
    provider: DataProvider,
    symbols: list[str],
    periods: list[str],
    fetch_names: bool,
    name_hints: Optional[dict[str, str]] = None,
) -> tuple[list[dict], list[dict]]:
    """
    Fetch price returns for the given symbols/periods and return sorted results.

    Sorting:
    - Primary: period order as defined in ALL_PERIODS
    - Secondary: return_pct descending (best performers first within each period)

    Returns:
        (results_dicts, error_dicts) — ready for JSON serialization
    """
    results, errors = provider.fetch_returns(
        symbols=symbols,
        periods=periods,
        fetch_names=fetch_names,
        name_hints=name_hints or {},
    )

    sorted_results = sorted(
        results,
        key=lambda r: (_PERIOD_ORDER.get(r.period, 99), -r.return_pct),
    )

    return (
        [_result_to_dict(r) for r in sorted_results],
        [_error_to_dict(e) for e in errors],
    )


def _result_to_dict(r: PriceResult) -> dict:
    return {
        "symbol": r.symbol,
        "name": r.name,
        "period": r.period,
        "start_date": r.start_date.isoformat(),
        "end_date": r.end_date.isoformat(),
        "start_price": r.start_price,
        "end_price": r.end_price,
        "return_pct": r.return_pct,
    }


def _error_to_dict(e: FetchError) -> dict:
    return {
        "symbol": e.symbol,
        "period": e.period,
        "error": e.error,
    }
