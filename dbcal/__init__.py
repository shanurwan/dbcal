"""Trading calendars keyed by Databento dataset code.

    import dbcal
    cal = dbcal.get("GLBX.MDP3")
    start, end = cal.window(date(2025, 11, 28))     # UTC range for one trade date
    df["trade_date"] = cal.trade_date(df.index)       # exchange trade date per record
    daily = dbcal.session_bars(ohlcv_1m_df, cal)      # daily bars cut at session boundaries
"""
from __future__ import annotations

from .apac import XHKF, XHKG, XOSE, XTKS, XTKT
from .core import Calendar, Day, Span, session_bars
from .us import XNAS, GLBXEquityIndex

__all__ = ["Calendar", "Day", "Span", "get", "datasets", "session_bars"]

_CALENDARS: dict[str, Calendar] = {c.dataset: c() for c in (GLBXEquityIndex, XNAS, XTKS, XOSE, XTKT, XHKG, XHKF)}


def get(dataset: str) -> Calendar:
    try:
        return _CALENDARS[dataset.upper()]
    except KeyError:
        raise KeyError(f"no calendar for {dataset!r}; available: {', '.join(_CALENDARS)}") from None


def datasets() -> list[str]:
    return list(_CALENDARS)
