import datetime as dt

import pandas as pd
import pytest

import dbcal
from dbcal import verify

D = dt.date
UTC = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


def spans(code, d):
    return [(s.name, s.start, s.end) for s in dbcal.get(code).spans(d, trading_only=True)]


# --- CME Globex equity index -----------------------------------------------------------

def test_cme_regular_day_opens_previous_evening():
    assert spans("GLBX.MDP3", D(2025, 11, 25)) == [("globex", UTC("2025-11-24 23:00"), UTC("2025-11-25 22:00"))]


def test_cme_monday_opens_sunday_and_follows_dst():
    # DST starts 9 Mar 2025: Sunday 17:00 CDT = 22:00 UTC
    assert spans("GLBX.MDP3", D(2025, 3, 10))[0][1] == UTC("2025-03-09 22:00")


def test_cme_thanksgiving_trades_count_toward_friday():
    cal = dbcal.get("GLBX.MDP3")
    assert not cal.is_trade_date(D(2025, 11, 27))
    assert spans("GLBX.MDP3", D(2025, 11, 28)) == [
        ("Thanksgiving Day (holiday session)", UTC("2025-11-26 23:00"), UTC("2025-11-27 18:00")),
        ("globex", UTC("2025-11-27 23:00"), UTC("2025-11-28 18:15")),
    ]
    assert cal.trade_date(UTC("2025-11-27 15:00")) == pd.Timestamp("2025-11-28")
    assert pd.isna(cal.trade_date(UTC("2025-11-27 20:00")))      # 14:00 CT, halted


def test_cme_july_4th_friday_counts_toward_monday():
    cal = dbcal.get("GLBX.MDP3")
    assert cal.trade_date(UTC("2025-07-04 10:00")) == pd.Timestamp("2025-07-07")
    assert cal.window(D(2025, 7, 7)) == (UTC("2025-07-03 22:00"), UTC("2025-07-07 21:00"))


def test_cme_carter_mourning_day():
    cal = dbcal.get("GLBX.MDP3")
    assert not cal.is_trade_date(D(2025, 1, 9))
    assert cal.trade_date(UTC("2025-01-09 14:00")) == pd.Timestamp("2025-01-10")   # 08:00 CT
    assert pd.isna(cal.trade_date(UTC("2025-01-09 15:00")))


def test_cme_good_friday_2026_short_session():
    cal = dbcal.get("GLBX.MDP3")
    assert cal.trade_date(UTC("2026-04-03 12:30")) == pd.Timestamp("2026-04-06")


def test_cme_christmas_closed():
    cal = dbcal.get("GLBX.MDP3")
    assert spans("GLBX.MDP3", D(2025, 12, 24))[0][2] == UTC("2025-12-24 18:15")
    assert spans("GLBX.MDP3", D(2025, 12, 26)) == [("globex", UTC("2025-12-25 23:00"), UTC("2025-12-26 22:00"))]
    assert cal.trade_dates(D(2025, 12, 22), D(2025, 12, 31)) == [D(2025, 12, d) for d in (22, 23, 24, 26, 29, 30, 31)]


def test_vectorised_matches_scalar():
    cal = dbcal.get("GLBX.MDP3")
    ts = pd.Series(pd.date_range("2025-11-20", "2025-12-02", freq="17min", tz="UTC"))
    vec = cal.trade_date(ts)
    assert vec.index.equals(ts.index)
    for t, d in zip(ts[::40], vec[::40]):
        s = cal.trade_date(t)
        assert (pd.isna(s) and pd.isna(d)) or s == d


# --- US equities ---------------------------------------------------------------------------

def test_xnas_sessions_and_early_close():
    assert spans("XNAS.ITCH", D(2025, 11, 28)) == [
        ("pre-market", UTC("2025-11-28 09:00"), UTC("2025-11-28 14:30")),
        ("regular", UTC("2025-11-28 14:30"), UTC("2025-11-28 18:00")),
        ("post-market", UTC("2025-11-28 18:00"), UTC("2025-11-28 22:00")),
    ]


def test_xnas_holidays():
    cal = dbcal.get("XNAS.ITCH")
    assert not cal.is_trade_date(D(2025, 1, 9))
    assert pd.isna(cal.trade_date(UTC("2025-01-02 08:59:59")))
    assert cal.trade_date(UTC("2025-01-02 09:00")) == pd.Timestamp("2025-01-02")


def test_xnas_agrees_with_exchange_calendars():
    xcals = pytest.importorskip("exchange_calendars")
    x = xcals.get_calendar("XNYS", start="2025-01-02", end="2027-12-31")
    theirs = {d.date() for d in x.sessions_in_range("2025-01-02", "2027-12-31")}
    assert theirs == set(dbcal.get("XNAS.ITCH").trade_dates(D(2025, 1, 2), D(2027, 12, 31)))


# --- JPX / HKEX ----------------------------------------------------------------------------

def test_ose_holiday_trading_counts_toward_next_business_day():
    cal = dbcal.get("XOSE.ITCH")
    # Mon 23 Nov 2026 is a JPX holiday: Friday night, Monday day + night all count toward Tuesday
    assert not cal.is_trade_date(D(2026, 11, 23))
    names = [s.name for s in cal.spans(D(2026, 11, 24), trading_only=True)]
    assert names == ["night", "day (holiday trading)", "night (holiday trading)", "day"]
    assert cal.trade_date(UTC("2026-11-20 09:00")) == pd.Timestamp("2026-11-24")   # Fri 18:00 JST
    assert cal.trade_date(UTC("2026-11-23 01:00")) == pd.Timestamp("2026-11-24")   # Mon 10:00 JST


def test_ose_day_session_starts_previous_utc_day():
    # 08:45 JST = 23:45 UTC the day before
    s = [x for x in dbcal.get("XOSE.ITCH").spans(D(2026, 12, 1)) if x.name == "day"][0]
    assert s.start == UTC("2026-11-30 23:45")


def test_hkfe_no_after_hours_after_half_day():
    cal = dbcal.get("XHKF.OMDD")
    assert cal.spans(D(2026, 12, 24))[0].name == "after-hours (T+1)"
    assert cal.spans(D(2026, 12, 28))[0].name == "morning pre-open"
    assert cal.trade_date(UTC("2026-12-22 10:00")) == pd.Timestamp("2026-12-23")   # 18:00 HKT AHT


def test_out_of_range_raises():
    with pytest.raises(ValueError):
        dbcal.get("XHKG.OMDC").is_trade_date(D(2025, 6, 2))


def test_explain():
    s = dbcal.get("GLBX.MDP3").explain("2025-11-27 15:00")
    assert "trade date Fri 2025-11-28" in s


# --- verify ----------------------------------------------------------------------------------

def _status(rows):
    df = pd.DataFrame(rows, columns=["ts_event", "instrument_id", "action", "reason", "is_trading"])
    df["ts_event"] = pd.to_datetime(df.ts_event, utc=True)
    df["ts_recv"] = df.ts_event + pd.Timedelta(microseconds=5)
    df["symbol"] = "ESZ5"
    return df.set_index("ts_recv")


def test_verify_matches_and_reports_interruptions():
    st = _status([
        ("2025-11-24 23:00", 1, 7, 1, "Y"), ("2025-11-25 22:00", 1, 12, 1, "N"),
        ("2025-11-25 23:00", 1, 7, 1, "Y"), ("2025-11-26 03:00", 1, 8, 2, "N"),
        ("2025-11-26 04:00", 1, 7, 1, "Y"), ("2025-11-26 22:00", 1, 12, 1, "N"),
    ])
    r = verify.check_windows(dbcal.get("GLBX.MDP3"), st)
    assert r["spans"].ok.all() and len(r["spans"]) == 2
    assert len(r["unexpected_windows"]) == 0
    i = r["interruptions"].iloc[0]
    assert i.reason == "surveillance intervention" and i.trade_date == pd.Timestamp("2025-11-26")


def test_verify_flags_wrong_close():
    st = _status([("2025-11-24 23:00", 1, 7, 1, "Y"), ("2025-11-25 21:00", 1, 12, 1, "N")])
    r = verify.check_windows(dbcal.get("GLBX.MDP3"), st)
    assert not r["spans"].ok.any()
    assert len(r["unexpected_windows"]) == 1


def test_verify_late_open_for_market_event_is_an_interruption():
    # 2 Apr 2025: NQ and RTY held in pre-open until 17:02 CT, reason "market event"
    st = _status([("2025-11-24 23:02", 1, 7, 3, "Y"), ("2025-11-25 22:00", 1, 12, 1, "N")])
    r = verify.check_windows(dbcal.get("GLBX.MDP3"), st)
    assert r["spans"].ok.all() and r["spans"].observed.iloc[0] == "opened late: market event"
    assert len(r["unexpected_windows"]) == 0
    i = r["interruptions"].iloc[0]
    assert i.action == "delayed open" and i.resumed - i.halted == pd.Timedelta(minutes=2)


def test_verify_late_scheduled_open_is_a_mismatch():
    st = _status([("2025-11-24 23:02", 1, 7, 1, "Y"), ("2025-11-25 22:00", 1, 12, 1, "N")])
    r = verify.check_windows(dbcal.get("GLBX.MDP3"), st)
    assert not r["spans"].ok.any()
