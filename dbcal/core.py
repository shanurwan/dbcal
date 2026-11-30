"""A calendar maps each trade date to the UTC spans of time that count toward it.

Everything else (trade date of a timestamp, the request window for one trade date,
session bars, holidays) is derived from that one function, `Calendar.spans`.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ONE_DAY = dt.timedelta(days=1)


@dataclass(frozen=True)
class Span:
    trade_date: dt.date
    name: str
    start: pd.Timestamp      # UTC, inclusive
    end: pd.Timestamp        # UTC, exclusive
    trading: bool = True     # False for order-entry-only phases (no trades)


@dataclass(frozen=True)
class Day:
    """A date that differs from the regular schedule."""
    name: str
    kind: str                # "closed", "early close", "halt" (open part of the day, trades count toward the next trade date)
    time: dt.time | None = None   # early close or halt time, local
    note: str = ""


class Calendar:
    dataset: str = ""
    name: str = ""
    tz: str = "UTC"
    covers: str = ""         # which products or instruments this schedule is for
    live: bool = True        # False while the dataset is announced but not yet on Databento
    notes: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    first: dt.date = dt.date(2025, 1, 1)    # dates outside [first, last] raise
    last: dt.date = dt.date(2027, 12, 31)
    days: dict[dt.date, Day] = {}

    # --- to implement per venue ---------------------------------------------------
    def _spans(self, d: dt.date) -> list[Span]:
        raise NotImplementedError

    # --- helpers for subclasses ---------------------------------------------------
    def at(self, d: dt.date, t: dt.time) -> pd.Timestamp:
        """Local date + time -> UTC timestamp (handles DST)."""
        return pd.Timestamp(dt.datetime.combine(d, t, ZoneInfo(self.tz))).tz_convert("UTC")

    def span(self, d: dt.date, name: str, day: dt.date, start: dt.time, end: dt.time,
             trading: bool = True) -> Span:
        """Span starting on local `day` at `start`; `end <= start` means it runs past midnight."""
        end_day = day + ONE_DAY if end <= start else day
        return Span(d, name, self.at(day, start), self.at(end_day, end), trading)

    # --- public API -----------------------------------------------------------------
    def _check(self, d: dt.date) -> None:
        if not (self.first <= d <= self.last):
            raise ValueError(f"{self.dataset}: {d} is outside the calendar's range {self.first} to {self.last}")

    def _open(self, d: dt.date) -> bool:
        # Unchecked: `days` may list a few dates just before `first` so the first trade dates can look back.
        day = self.days.get(d)
        return d.weekday() < 5 and not (day and day.kind in ("closed", "halt"))

    def is_trade_date(self, d: dt.date) -> bool:
        self._check(d)
        return self._open(d)

    def trade_dates(self, start: dt.date, end: dt.date) -> list[dt.date]:
        """Trade dates in [start, end]."""
        out, d = [], start
        while d <= end:
            if self.is_trade_date(d):
                out.append(d)
            d += ONE_DAY
        return out

    def next_trade_date(self, d: dt.date) -> dt.date:
        d += ONE_DAY
        while not self.is_trade_date(d):
            d += ONE_DAY
        return d

    def prev_trade_date(self, d: dt.date) -> dt.date:
        d -= ONE_DAY
        while not self._open(d):
            d -= ONE_DAY
        return d

    def spans(self, d: dt.date, trading_only: bool = False) -> list[Span]:
        """UTC spans that count toward trade date `d`, in time order. Empty if `d` is not a trade date."""
        if not self.is_trade_date(d):
            return []
        out = sorted(self._spans(d), key=lambda s: s.start)
        return [s for s in out if s.trading] if trading_only else out

    def window(self, d: dt.date, trading_only: bool = False) -> tuple[pd.Timestamp, pd.Timestamp]:
        """UTC [start, end) covering trade date `d`. Pass to `timeseries.get_range(start=..., end=...)`."""
        sp = self.spans(d, trading_only)
        if not sp:
            raise ValueError(f"{d} is not a {self.dataset} trade date ({self.day_type(d)})")
        return sp[0].start, sp[-1].end

    def day_type(self, d: dt.date) -> str:
        self._check(d)
        if d.weekday() >= 5:
            return "weekend"
        day = self.days.get(d)
        return day.kind if day else "regular"

    def sessions(self, start: dt.date, end: dt.date) -> pd.DataFrame:
        """One row per span for trade dates in [start, end], with local and UTC times."""
        tz = ZoneInfo(self.tz)
        rows = []
        for d in self.trade_dates(start, end):
            for s in self.spans(d):
                rows.append({"trade_date": d, "session": s.name, "trading": s.trading,
                             "start_utc": s.start, "end_utc": s.end,
                             "start_local": s.start.tz_convert(tz), "end_local": s.end.tz_convert(tz)})
        return pd.DataFrame(rows)

    def special_days(self, start: dt.date | None = None, end: dt.date | None = None) -> pd.DataFrame:
        """Holidays, early closes and other non-regular dates."""
        start, end = start or self.first, end or self.last
        rows = [{"date": d, "kind": v.kind, "name": v.name,
                 "time": v.time.strftime("%H:%M") if v.time else "", "note": v.note}
                for d, v in sorted(self.days.items()) if start <= d <= end]
        return pd.DataFrame(rows, columns=["date", "kind", "name", "time", "note"])

    def _table(self, lo: pd.Timestamp, hi: pd.Timestamp, trading_only: bool = True):
        d0 = max(self.first, (lo - pd.Timedelta(days=7)).date())
        d1 = min(self.last, (hi + pd.Timedelta(days=7)).date())
        spans = [s for d in self.trade_dates(d0, d1) for s in self.spans(d, trading_only)]
        spans.sort(key=lambda s: s.start)
        starts = np.array([s.start.value for s in spans], dtype=np.int64)
        ends = np.array([s.end.value for s in spans], dtype=np.int64)
        return spans, starts, ends

    def trade_date(self, ts, trading_only: bool = True):
        """Exchange trade date for UTC timestamps (scalar, Series, Index or array).

        Returns NaT where a timestamp is outside every session. With trading_only=False,
        pre-open phases (order entry only) also map to their trade date.
        """
        scalar = not isinstance(ts, (pd.Series, pd.Index, np.ndarray, list, tuple))
        idx = ts.index if isinstance(ts, pd.Series) else None
        t = pd.Series(pd.to_datetime([ts] if scalar else list(ts) if isinstance(ts, (list, tuple)) else ts, utc=True))
        t = t.reset_index(drop=True).dt.as_unit("ns")
        out = pd.Series(pd.NaT, index=range(len(t)), dtype="datetime64[ns]")
        ok = t.notna()
        if ok.any():
            spans, starts, ends = self._table(t[ok].min(), t[ok].max(), trading_only)
            v = t[ok].astype("int64").to_numpy()
            i = np.searchsorted(starts, v, side="right") - 1
            hit = (i >= 0) & (v < ends[np.clip(i, 0, None)])
            dates = np.array([np.datetime64(s.trade_date, "ns") for s in spans] or [np.datetime64("NaT", "ns")])
            res = np.full(len(v), np.datetime64("NaT", "ns"))
            res[hit] = dates[i[hit]]
            out[ok.to_numpy()] = res
        if scalar:
            return out.iloc[0]
        if idx is not None:
            out.index = idx
        return out

    def is_open(self, ts) -> bool | pd.Series:
        r = self.trade_date(ts)
        return pd.notna(r) if not isinstance(r, pd.Series) else r.notna()

    def explain(self, ts) -> str:
        """One line on which trade date a timestamp belongs to, and why."""
        t = pd.Timestamp(ts)
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        local = t.tz_convert(self.tz)
        for d in self.trade_dates(max(self.first, (t - pd.Timedelta(days=7)).date()), min(self.last, (t + pd.Timedelta(days=7)).date())):
            for s in self.spans(d):
                if s.start <= t < s.end:
                    what = "trades count toward" if s.trading else "orders only (no trades), part of"
                    return (f"{t:%Y-%m-%d %H:%M:%S} UTC = {local:%a %Y-%m-%d %H:%M} {self.tz}: in the "
                            f"'{s.name}' session ({s.start.tz_convert(self.tz):%a %H:%M} to "
                            f"{s.end.tz_convert(self.tz):%a %H:%M} local); {what} trade date {d:%a %Y-%m-%d}.")
        return f"{t:%Y-%m-%d %H:%M:%S} UTC = {local:%a %Y-%m-%d %H:%M} {self.tz}: outside every {self.dataset} session."


def session_bars(df: pd.DataFrame, cal: Calendar) -> pd.DataFrame:
    """Daily OHLCV by exchange trade date, from a Databento ohlcv-1s/1m/1h `to_df()` DataFrame.

    Databento's ohlcv-1d bars cut at 00:00 UTC; this cuts at the exchange's own session boundaries.
    """
    x = df.reset_index()
    ts_col = "ts_event" if "ts_event" in x.columns else x.columns[0]
    x["trade_date"] = cal.trade_date(x[ts_col])
    x = x.dropna(subset=["trade_date"]).sort_values(ts_col)
    keys = ["trade_date"] + (["symbol"] if "symbol" in x.columns else [])
    g = x.groupby(keys)
    return pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                         "close": g["close"].last(), "volume": g["volume"].sum(), "bars": g.size()})
