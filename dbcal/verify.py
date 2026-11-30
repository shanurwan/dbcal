"""Check a calendar against Databento's own `status` and `statistics` data.

The status schema publishes each instrument's trading state changes (pre-open, trading,
halt, close) with a reason (scheduled, surveillance, market event, ...). Scheduled
changes should line up exactly with the calendar; anything else is reported as an
interruption, not as a calendar error.

    store = client.timeseries.get_range(dataset="GLBX.MDP3", schema="status",
                                        symbols=["ES.FUT"], stype_in="parent", start=..., end=...)
    report = verify.check_windows(dbcal.get("GLBX.MDP3"), store.to_df(map_symbols=True))
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

from .core import Calendar

# databento_dbn enums (StatusAction, StatusReason)
ACTION = {0: "none", 1: "pre-open", 2: "pre-cross", 3: "quoting", 4: "cross", 5: "rotation",
          6: "new price indication", 7: "trading", 8: "halt", 9: "pause", 10: "suspend",
          11: "pre-close", 12: "close", 13: "post-close", 14: "short-sell restriction change",
          15: "not available for trading"}
REASON = {0: "none", 1: "scheduled", 2: "surveillance intervention", 3: "market event",
          4: "instrument activation", 5: "instrument expiration", 6: "recovery in progress"}
TOL = pd.Timedelta(seconds=1)
MAX_DELAY = pd.Timedelta(minutes=30)   # longest late open accepted when the feed gives a non-scheduled reason


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    x = df.reset_index()
    # Each UTC day starts with a snapshot of the current state (ts_recv at 00:00, old ts_event). Drop those.
    x = x[(x.ts_recv - x.ts_event) < pd.Timedelta(minutes=1)]
    if "symbol" in x.columns:
        x = x[~x.symbol.astype(str).str.contains("-")]     # outrights only, not calendar spreads
    return x.sort_values("ts_event")


def observed_windows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Trading windows (any outright trading) and interruptions, from a status `to_df()`.

    A stop with a non-scheduled reason (surveillance, market event, recovery) is an
    interruption inside a window; only scheduled stops end a window.
    """
    x = _clean(df)
    x = x[x.is_trading.isin(["Y", "N"])]
    state: dict[int, bool] = {}
    n, start, stop, start_reason = 0, None, None, 1
    windows, gaps = [], []
    for r in x.itertuples():
        y = r.is_trading == "Y"
        if state.get(r.instrument_id, False) == y:
            continue
        state[r.instrument_id] = y
        n += 1 if y else -1
        if y and n == 1:
            if start is None:
                start, start_reason = r.ts_event, r.reason
            elif stop is not None:          # resuming after an interruption
                gaps.append({"halted": stop[0], "resumed": r.ts_event, "reason": REASON.get(stop[1], stop[1]),
                             "action": ACTION.get(stop[2], stop[2])})
            stop = None
        elif not y and n == 0:
            if r.reason == 1:               # scheduled: the window ends here
                windows.append({"start": start, "end": r.ts_event, "end_action": ACTION.get(r.action, r.action),
                                "start_reason": start_reason})
                start, stop = None, None
            else:
                stop = (r.ts_event, r.reason, r.action)
    return (pd.DataFrame(windows, columns=["start", "end", "end_action", "start_reason"]),
            pd.DataFrame(gaps, columns=["halted", "resumed", "reason", "action"]))


def check_windows(cal: Calendar, status_df: pd.DataFrame) -> dict:
    """Compare every trading span in the calendar with the windows the status feed shows."""
    obs, gaps = observed_windows(status_df)
    lo, hi = obs.start.min(), obs.end.max()
    exp = [s for d in cal.trade_dates(lo.date(), hi.date()) for s in cal.spans(d, trading_only=True)
           if lo - MAX_DELAY <= s.start < hi]   # a late first open still counts
    rows, used, late = [], set(), []
    for s in exp:
        m = obs[((obs.start - s.start).abs() <= TOL) & ((obs.end - s.end).abs() <= TOL)]
        ok, note = len(m) == 1, ""
        if not ok:
            # A late open that the feed itself attributes to a non-scheduled reason (e.g. price limits
            # at the open) is an interruption, not a schedule difference. The close must still match.
            m = obs[((obs.end - s.end).abs() <= TOL) & (obs.start > s.start) & (obs.start - s.start <= MAX_DELAY)
                    & (obs.start_reason != 1)]
            if len(m) == 1:
                ok, note = True, "opened late: " + REASON.get(m.start_reason.iloc[0], m.start_reason.iloc[0])
                late.append({"halted": s.start, "resumed": m.start.iloc[0], "reason": REASON.get(m.start_reason.iloc[0]),
                             "action": "delayed open"})
        if ok:
            used.add(m.index[0])
        rows.append({"trade_date": s.trade_date, "session": s.name, "expected_start": s.start, "expected_end": s.end,
                     "ok": ok, "observed": note if ok else _near(obs, s.start, s.end)})
    if late:
        gaps = pd.concat([gaps, pd.DataFrame(late)], ignore_index=True).sort_values("halted", ignore_index=True)
    extra = obs.drop(index=list(used))
    spans = pd.DataFrame(rows)
    if len(gaps):
        gaps["trade_date"] = cal.trade_date(gaps.halted)
    return {"dataset": cal.dataset, "from": lo, "to": hi, "spans": spans,
            "unexpected_windows": extra.reset_index(drop=True), "interruptions": gaps}


def _near(obs: pd.DataFrame, start, end) -> str:
    m = obs[(obs.end > start) & (obs.start < end)]
    return "; ".join(f"{a:%Y-%m-%d %H:%M:%S}-{b:%Y-%m-%d %H:%M:%S} UTC" for a, b in zip(m.start, m.end)) or "no trading"


def check_settlements(cal: Calendar, stats_df: pd.DataFrame) -> dict:
    """Trade dates that have a settlement price (statistics stat_type 3) vs the calendar's trade dates."""
    s = stats_df.reset_index()
    s = s[s.stat_type == 3]
    settled = {pd.Timestamp(t).date() for t in s.ts_ref}
    first, last = s.ts_recv.min().date() + dt.timedelta(days=1), s.ts_recv.max().date() - dt.timedelta(days=1)
    first = max(first, cal.first)
    expected = set(cal.trade_dates(first, last))
    settled = {d for d in settled if first <= d <= last}
    return {"dataset": cal.dataset, "from": first, "to": last, "trade_dates": len(expected),
            "settled_not_in_calendar": sorted(settled - expected),
            "in_calendar_not_settled": sorted(expected - settled)}


def check_opens(cal: Calendar, status_df: pd.DataFrame, sessions: dict[int, str], closes: bool = True) -> dict:
    """For feeds that publish session starts but not always the ends (e.g. Nasdaq ITCH per stock).

    `sessions` maps a status action to the span name whose start it marks, e.g.
    {1: "pre-market", 7: "regular"}. Checks every weekday: a trade date must show each start
    at the calendar's time; a holiday must show none. Every scheduled close event must equal
    the end of some span.
    """
    x = _clean(status_df)
    x = x[x.reason.isin([0, 1])]
    tz = cal.tz
    x["local_date"] = x.ts_event.dt.tz_convert(tz).dt.date
    lo, hi = x.ts_event.min().tz_convert(tz).date() + dt.timedelta(days=1), x.ts_event.max().tz_convert(tz).date()
    lo = max(lo, cal.first)
    rows = []
    d = lo
    while d <= hi:
        if d.weekday() < 5:
            ev = x[x.local_date == d]
            spans = {s.name: s for s in cal.spans(d)}
            for action, name in sessions.items():
                got = ev[(ev.action == action) & (ev.is_trading == "Y")].ts_event
                if name in spans:
                    want = spans[name].start
                    ok = len(got) > 0 and (got - want).abs().min() <= TOL
                    rows.append({"date": d, "check": f"{name} starts", "expected": want,
                                 "observed": got.iloc[0] if len(got) else pd.NaT, "ok": ok})
                else:
                    rows.append({"date": d, "check": f"no {name} ({cal.day_type(d)})", "expected": pd.NaT,
                                 "observed": got.iloc[0] if len(got) else pd.NaT, "ok": len(got) == 0})
            if closes:
                ends = [s.end for s in spans.values()]
                if cal.day_type(d) == "early close":
                    got = ev[ev.action == 12].ts_event
                    rows.append({"date": d, "check": "early close event", "expected": ends[-1],
                                 "observed": got.iloc[0] if len(got) else pd.NaT,
                                 "ok": any(abs(t - ends[-1]) <= TOL for t in got)})
                for t in ev[ev.action == 12].ts_event:
                    ok = any(abs(t - e) <= TOL for e in ends)
                    rows.append({"date": d, "check": "close matches a session end", "expected": pd.NaT,
                                 "observed": t, "ok": ok})
        d += dt.timedelta(days=1)
    return {"dataset": cal.dataset, "from": lo, "to": hi, "checks": pd.DataFrame(rows)}
