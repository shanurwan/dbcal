"""JPX (Tokyo, Osaka, TOCOM) and HKEX datasets announced by Databento.

These datasets are not live yet, so these schedules come from the exchanges' own pages
(see `sources`) and are not yet checked against Databento data.
"""
from __future__ import annotations

import datetime as dt

from .core import Calendar, Day, Span

T, D = dt.time, dt.date
ONE = dt.timedelta(days=1)


def _days(kind: str, name: str, *dates: str) -> dict[dt.date, Day]:
    return {D.fromisoformat(s): Day(name, kind) for s in dates}


# https://www.jpx.co.jp/english/corporate/about-jpx/calendar/index.html
JPX_DAYS = _days("closed", "JPX holiday",
    "2025-12-31",  # before `first`, so the first trade date can look back
    "2026-01-01", "2026-01-02", "2026-01-12", "2026-02-11", "2026-02-23", "2026-03-20", "2026-04-29",
    "2026-05-04", "2026-05-05", "2026-05-06", "2026-07-20", "2026-08-11", "2026-09-21", "2026-09-22",
    "2026-09-23", "2026-10-12", "2026-11-03", "2026-11-23", "2026-12-31",
    "2027-01-01", "2027-01-11", "2027-02-11", "2027-02-23", "2027-03-22", "2027-04-29", "2027-05-03",
    "2027-05-04", "2027-05-05", "2027-07-19", "2027-08-11", "2027-09-20", "2027-09-23", "2027-10-11",
    "2027-11-03", "2027-11-23", "2027-12-31")

# https://www.hkex.com.hk/Services/Trading/Derivatives/Overview/Trading-Calendar-and-Holiday-Schedule
HKEX_DAYS = _days("closed", "HKEX holiday",
    "2025-12-25", "2025-12-26",  # before `first`, so the first trade date can look back
    "2026-01-01", "2026-02-17", "2026-02-18", "2026-02-19", "2026-04-03", "2026-04-06", "2026-04-07",
    "2026-05-01", "2026-05-25", "2026-06-19", "2026-07-01", "2026-10-01", "2026-10-19", "2026-12-25",
    "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-26", "2027-03-29", "2027-04-05", "2027-05-13",
    "2027-06-09", "2027-07-01", "2027-09-16", "2027-10-01", "2027-10-08", "2027-12-27")
HKEX_DAYS |= _days("early close", "HKEX half day (no afternoon or evening session)",
    "2025-12-24", "2025-12-31", "2026-02-16", "2026-12-24", "2026-12-31", "2027-02-05", "2027-12-24", "2027-12-31")


class _Apac(Calendar):
    first = D(2026, 1, 1)
    last = D(2027, 12, 31)
    live = False


class XTKS(_Apac):
    dataset = "XTKS.FLEX"
    name = "Tokyo Stock Exchange (FLEX, cash equities)"
    tz = "Asia/Tokyo"
    covers = "TSE-listed stocks and ETFs."
    days = JPX_DAYS
    notes = ("Pre-open 08:00-09:00 (orders only), morning 09:00-11:30, afternoon 12:30-15:30 with a closing auction 15:25-15:30.",
             "Session ends are padded 5 minutes so closing-auction prints are included.",
             "A random close (15:29:30-15:30) is planned from 2027-10-12. ToSTNeT off-auction trades (08:20-18:00) are not modelled.")
    sources = ("https://www.jpx.co.jp/english/equities/trading/domestic/01.html",)

    def _spans(self, d):
        return [self.span(d, "pre-open", d, T(8, 0), T(9, 0), trading=False),
                self.span(d, "morning", d, T(9, 0), T(11, 30)),
                self.span(d, "afternoon", d, T(12, 30), T(15, 35))]


class XOSE(_Apac):
    dataset = "XOSE.ITCH"
    name = "Osaka Exchange (index futures and options)"
    tz = "Asia/Tokyo"
    covers = "Nikkei 225, TOPIX and other index futures and options. JGB futures, Nikkei VI and some others have other hours."
    days = JPX_DAYS
    notes = ("Trade date D = the night session that starts on the previous business day (17:00-06:00 JST) + D's day session (08:45-15:45).",
             "Holiday trading (since 2022-09-23): sessions on a JPX weekday holiday count toward the next business day. None from 31 Dec to 3 Jan.",
             "Session ends are padded 5 minutes so closing-auction prints are included.")
    sources = ("https://www.jpx.co.jp/english/derivatives/rules/trading-hours/index.html",
               "https://www.jpx.co.jp/english/derivatives/rules/holidaytrading/index.html")

    @staticmethod
    def holiday_trading(h: dt.date) -> bool:
        return h.weekday() < 5 and not ((h.month, h.day) in ((12, 31), (1, 1), (1, 2), (1, 3)))

    def _day(self, td, day, label=""):
        return [self.span(td, "day pre-open" + label, day, T(8, 0), T(8, 45), trading=False),
                self.span(td, "day" + label, day, T(8, 45), T(15, 50))]

    def _night(self, td, day, label=""):
        return [self.span(td, "night pre-open" + label, day, T(16, 45), T(17, 0), trading=False),
                self.span(td, "night" + label, day, T(17, 0), T(6, 5))]

    def _spans(self, d):
        pb = self.prev_trade_date(d)
        out = self._night(d, pb)
        h = pb + ONE
        while h < d:
            if self.holiday_trading(h):
                out += self._day(d, h, " (holiday trading)") + self._night(d, h, " (holiday trading)")
            h += ONE
        return out + self._day(d, d)


class XTKT(XOSE):
    dataset = "XTKT.ITCH"
    name = "Tokyo Commodity Exchange (TOCOM, energy futures)"
    covers = "TOCOM energy futures on the Osaka platform. Electricity and LNG have other hours."
    sources = ("https://www.jpx.co.jp/english/derivatives/rules/trading-hours/index.html",)


class _HK(_Apac):
    tz = "Asia/Hong_Kong"
    days = HKEX_DAYS


class XHKG(_HK):
    dataset = "XHKG.OMDC"
    name = "HKEX Securities Market (OMD-C)"
    covers = "Stocks, ETFs and warrants on the HKEX securities market."
    notes = ("Pre-opening 09:00-09:30 (auction matches at random 09:20-09:22), morning 09:30-12:00, afternoon 13:00-16:00, closing auction 16:00-16:10.",
             "Half days: morning session only, closing auction 12:00-12:10.",
             "Trading continues under typhoon and black-rainstorm signals since 2024-09-23.")
    sources = ("https://www.hkex.com.hk/Services/Trading-hours-and-Severe-Weather-Arrangements/Trading-Hours/Securities-Market?sc_lang=en",)

    def _spans(self, d):
        out = [self.span(d, "pre-opening", d, T(9, 0), T(9, 30)),
               self.span(d, "morning", d, T(9, 30), T(12, 0))]
        if self.day_type(d) == "early close":
            return out + [self.span(d, "closing auction", d, T(12, 0), T(12, 10))]
        return out + [self.span(d, "afternoon", d, T(13, 0), T(16, 0)),
                      self.span(d, "closing auction", d, T(16, 0), T(16, 10))]


class XHKF(_HK):
    dataset = "XHKF.OMDD"
    name = "HKEX Futures (OMD-D)"
    covers = "Hang Seng, HSCEI and HS TECH index futures. Stock futures and some others have other hours."
    notes = ("After-hours trading (17:00-03:00 HKT) is registered as the next business day's trades. It opened at 17:15 before 2026-07-20.",
             "No after-hours session on the evening of a half day, so the next trade date has none.",
             "On its last trading day the expiring month trades 09:15-12:00 and 13:00-16:00 with no after-hours session; not modelled. "
             "A 04:15 after-hours close is proposed for March 2027; not modelled.")
    sources = ("https://www.hkex.com.hk/Services/Trading-hours-and-Severe-Weather-Arrangements/Trading-Hours/Derivatives-Market?sc_lang=en",
               "https://www.hkex.com.hk/Services/Trading/Derivatives/Overview/Trading-Mechanism/After-Hours-Trading?sc_lang=en")

    def _spans(self, d):
        out = []
        pb = self.prev_trade_date(d)
        if self.days.get(pb) is None or self.days[pb].kind != "early close":
            aht = T(17, 0) if pb >= D(2026, 7, 20) else T(17, 15)
            out.append(self.span(d, "after-hours (T+1)", pb, aht, T(3, 5)))
        out += [self.span(d, "morning pre-open", d, T(8, 45), T(9, 15)),
                self.span(d, "morning", d, T(9, 15), T(12, 0))]
        if self.day_type(d) == "early close":
            out[-1] = self.span(d, "morning", d, T(9, 15), T(12, 35))
            return out
        return out + [self.span(d, "afternoon pre-open", d, T(12, 30), T(13, 0)),
                      self.span(d, "afternoon", d, T(13, 0), T(16, 35))]
