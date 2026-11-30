"""US equities (Nasdaq TotalView-ITCH, XNAS.ITCH) and CME Globex equity index futures (GLBX.MDP3)."""
from __future__ import annotations

import datetime as dt

from .core import Calendar, Day, Span

T, D = dt.time, dt.date

# NYSE/Nasdaq holidays and 13:00 ET early closes (one list for every US equity venue).
US_EQUITY_DAYS = {
    D(2025, 1, 1): Day("New Year's Day", "closed"),
    D(2025, 1, 9): Day("National Day of Mourning (President Carter)", "closed"),
    D(2025, 1, 20): Day("Martin Luther King Jr. Day", "closed"),
    D(2025, 2, 17): Day("Washington's Birthday", "closed"),
    D(2025, 4, 18): Day("Good Friday", "closed"),
    D(2025, 5, 26): Day("Memorial Day", "closed"),
    D(2025, 6, 19): Day("Juneteenth", "closed"),
    D(2025, 7, 3): Day("Day before Independence Day", "early close", T(13, 0)),
    D(2025, 7, 4): Day("Independence Day", "closed"),
    D(2025, 9, 1): Day("Labor Day", "closed"),
    D(2025, 11, 27): Day("Thanksgiving Day", "closed"),
    D(2025, 11, 28): Day("Day after Thanksgiving", "early close", T(13, 0)),
    D(2025, 12, 24): Day("Christmas Eve", "early close", T(13, 0)),
    D(2025, 12, 25): Day("Christmas Day", "closed"),
    D(2026, 1, 1): Day("New Year's Day", "closed"),
    D(2026, 1, 19): Day("Martin Luther King Jr. Day", "closed"),
    D(2026, 2, 16): Day("Washington's Birthday", "closed"),
    D(2026, 4, 3): Day("Good Friday", "closed"),
    D(2026, 5, 25): Day("Memorial Day", "closed"),
    D(2026, 6, 19): Day("Juneteenth", "closed"),
    D(2026, 7, 3): Day("Independence Day (observed)", "closed"),
    D(2026, 9, 7): Day("Labor Day", "closed"),
    D(2026, 11, 26): Day("Thanksgiving Day", "closed"),
    D(2026, 11, 27): Day("Day after Thanksgiving", "early close", T(13, 0)),
    D(2026, 12, 24): Day("Christmas Eve", "early close", T(13, 0)),
    D(2026, 12, 25): Day("Christmas Day", "closed"),
    D(2027, 1, 1): Day("New Year's Day", "closed"),
    D(2027, 1, 18): Day("Martin Luther King Jr. Day", "closed"),
    D(2027, 2, 15): Day("Washington's Birthday", "closed"),
    D(2027, 3, 26): Day("Good Friday", "closed"),
    D(2027, 5, 31): Day("Memorial Day", "closed"),
    D(2027, 6, 18): Day("Juneteenth (observed)", "closed"),
    D(2027, 7, 5): Day("Independence Day (observed)", "closed"),
    D(2027, 9, 6): Day("Labor Day", "closed"),
    D(2027, 11, 25): Day("Thanksgiving Day", "closed"),
    D(2027, 11, 26): Day("Day after Thanksgiving", "early close", T(13, 0)),
    D(2027, 12, 24): Day("Christmas Day (observed)", "closed"),
}


class XNAS(Calendar):
    dataset = "XNAS.ITCH"
    name = "Nasdaq TotalView-ITCH (US equities)"
    tz = "America/New_York"
    covers = "All Nasdaq-listed and other US stocks traded on Nasdaq. Uses the NYSE/Nasdaq holiday list."
    days = US_EQUITY_DAYS
    notes = (
        "Pre-market 04:00-09:30 ET, regular 09:30-16:00, post-market 16:00-20:00. The trade date is the ET calendar date.",
        "On early-close days the regular session ends 13:00 and post-market ends 17:00.",
        "Nasdaq has proposed 24-hour weekday trading; not modelled.",
    )
    sources = (
        "https://www.nasdaq.com/market-activity/stock-market-holiday-schedule",
        "https://www.nyse.com/markets/hours-calendars",
        "https://www.nasdaqtrader.com/Trader.aspx?id=Calendar",
    )

    def _spans(self, d: dt.date) -> list[Span]:
        early = self.days.get(d)
        close, post = (T(13, 0), T(17, 0)) if early else (T(16, 0), T(20, 0))
        return [self.span(d, "pre-market", d, T(4, 0), T(9, 30)),
                self.span(d, "regular", d, T(9, 30), close),
                self.span(d, "post-market", d, close, post)]


# CME Globex equity index futures (ES, NQ, RTY, YM and micros).
# "halt": Globex opens the evening before and halts at `time` CT; those trades, and the
# session that reopens at 17:00 CT, count toward the next trade date.
CME_EQUITY_DAYS = {
    D(2025, 1, 1): Day("New Year's Day", "closed"),
    D(2025, 1, 9): Day("National Day of Mourning (President Carter)", "halt", T(8, 30),
                       "No settlement on 9 Jan; trades before the 08:30 CT halt count toward 10 Jan."),
    D(2025, 1, 20): Day("Martin Luther King Jr. Day", "halt", T(12, 0)),
    D(2025, 2, 17): Day("Washington's Birthday", "halt", T(12, 0)),
    D(2025, 4, 18): Day("Good Friday", "closed"),
    D(2025, 5, 26): Day("Memorial Day", "halt", T(12, 0)),
    D(2025, 6, 19): Day("Juneteenth", "halt", T(12, 0)),
    D(2025, 7, 3): Day("Day before Independence Day", "early close", T(12, 15)),
    D(2025, 7, 4): Day("Independence Day", "halt", T(12, 0)),
    D(2025, 9, 1): Day("Labor Day", "halt", T(12, 0)),
    D(2025, 11, 27): Day("Thanksgiving Day", "halt", T(12, 0)),
    D(2025, 11, 28): Day("Day after Thanksgiving", "early close", T(12, 15)),
    D(2025, 12, 24): Day("Christmas Eve", "early close", T(12, 15)),
    D(2025, 12, 25): Day("Christmas Day", "closed"),
    D(2026, 1, 1): Day("New Year's Day", "closed"),
    D(2026, 1, 19): Day("Martin Luther King Jr. Day", "halt", T(12, 0)),
    D(2026, 2, 16): Day("Washington's Birthday", "halt", T(12, 0)),
    D(2026, 4, 3): Day("Good Friday (US jobs report day)", "halt", T(8, 15),
                       "Open 17:00 CT Thursday to 08:15 CT Friday, then closed until Sunday."),
    D(2026, 5, 25): Day("Memorial Day", "halt", T(12, 0)),
    D(2026, 6, 19): Day("Juneteenth", "halt", T(12, 0)),
    D(2026, 7, 3): Day("Independence Day (observed)", "halt", T(12, 0)),
    D(2026, 9, 7): Day("Labor Day", "halt", T(12, 0)),
    D(2026, 11, 26): Day("Thanksgiving Day", "halt", T(12, 0)),
    D(2026, 11, 27): Day("Day after Thanksgiving", "early close", T(12, 15)),
    D(2026, 12, 24): Day("Christmas Eve", "early close", T(12, 15)),
    D(2026, 12, 25): Day("Christmas Day", "closed"),
}
_P = "Projected from CME's usual holiday pattern; confirm against CME's holiday calendar."
CME_EQUITY_DAYS |= {
    D(2027, 1, 1): Day("New Year's Day", "closed", note=_P),
    D(2027, 1, 18): Day("Martin Luther King Jr. Day", "halt", T(12, 0), _P),
    D(2027, 2, 15): Day("Washington's Birthday", "halt", T(12, 0), _P),
    D(2027, 3, 26): Day("Good Friday", "closed", note=_P),
    D(2027, 5, 31): Day("Memorial Day", "halt", T(12, 0), _P),
    D(2027, 6, 18): Day("Juneteenth (observed)", "halt", T(12, 0), _P),
    D(2027, 7, 5): Day("Independence Day (observed)", "halt", T(12, 0), _P),
    D(2027, 9, 6): Day("Labor Day", "halt", T(12, 0), _P),
    D(2027, 11, 25): Day("Thanksgiving Day", "halt", T(12, 0), _P),
    D(2027, 11, 26): Day("Day after Thanksgiving", "early close", T(12, 15), _P),
    D(2027, 12, 24): Day("Christmas Day (observed)", "closed", note=_P),
}


class GLBXEquityIndex(Calendar):
    dataset = "GLBX.MDP3"
    name = "CME Globex equity index futures"
    tz = "America/Chicago"
    covers = "E-mini and Micro E-mini S&P 500, Nasdaq-100, Russell 2000 and Dow futures (ES, MES, NQ, MNQ, RTY, M2K, YM, MYM). Other CME products have other hours."
    days = CME_EQUITY_DAYS
    notes = (
        "Trade date D runs 17:00 CT on D-1 to 16:00 CT on D, so Monday's trade date opens Sunday 17:00 CT.",
        "On most US holidays Globex opens the evening before and halts at 12:00 CT; those trades and the 17:00 CT reopen count toward the next trade date, which then has two sessions.",
        "Settlement, block trades and options expiry hours are not modelled.",
    )
    sources = (
        "https://www.cmegroup.com/trading-hours.html",
        "https://www.cmegroup.com/tools-information/holiday-calendar.html",
    )

    def _spans(self, d: dt.date) -> list[Span]:
        out = []
        # Halt holidays since the previous trade date: their morning session counts toward d.
        p = d - dt.timedelta(days=1)
        while not self._open(p):
            h = self.days.get(p)
            if h and h.kind == "halt":
                out.append(self.span(d, f"{h.name} (holiday session)", p - dt.timedelta(days=1), T(17, 0), h.time))
            p -= dt.timedelta(days=1)
        day = self.days.get(d)
        close = day.time if day and day.kind == "early close" else T(16, 0)
        out.append(self.span(d, "globex", d - dt.timedelta(days=1), T(17, 0), close))
        return out
