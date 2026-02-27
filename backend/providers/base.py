from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class PriceResult:
    symbol: str
    name: Optional[str]
    period: str          # "6m" | "3m" | "1m" | "2w" | "1w" | "today"
    start_date: date
    end_date: date
    start_price: float
    end_price: float
    return_pct: float


@dataclass
class FetchError:
    symbol: str
    period: str
    error: str


class DataProvider(ABC):
    """Abstract base class for all market data providers.

    To add a new provider (e.g. AlphaVantage, Polygon):
    1. Create a new file in backend/providers/
    2. Subclass DataProvider and implement fetch_returns()
    3. Swap the singleton in backend/main.py
    """

    @abstractmethod
    def fetch_returns(
        self,
        symbols: list[str],
        periods: list[str],
        fetch_names: bool = False,
        name_hints: Optional[dict[str, str]] = None,
    ) -> tuple[list[PriceResult], list[FetchError]]:
        """
        Fetch price return data for the given symbols and periods.

        Args:
            symbols: Cleaned, deduplicated list of ticker symbols (uppercase)
            periods: Subset of ["6m", "3m", "1m", "2w", "1w", "today"]
            fetch_names: If True, attempt to resolve company names via API
            name_hints: Pre-supplied names from uploaded CSV (avoids extra API calls)

        Returns:
            Tuple of (results, errors). Partial success is expected:
            failed symbols appear in errors, successful ones in results.
        """
        ...
