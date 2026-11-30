"""Properties every calendar must hold on every date in its range."""
import datetime as dt

import pandas as pd
import pytest

import dbcal

ALL = dbcal.datasets()


def all_spans(cal):
    return [s for d in cal.trade_dates(cal.first, cal.last) for s in cal.spans(d)]


@pytest.mark.parametrize("code", ALL)
def test_spans_are_positive_and_never_overlap(code):
    cal = dbcal.get(code)
    sp = sorted(all_spans(cal), key=lambda s: s.start)
    assert sp, "calendar has no sessions"
    for s in sp:
        assert s.start < s.end, s
        assert s.end - s.start <= pd.Timedelta(hours=24), s
    for a, b in zip(sp, sp[1:]):
        assert a.end <= b.start, (a, b)


@pytest.mark.parametrize("code", ALL)
def test_every_span_maps_back_to_its_trade_date(code):
    cal = dbcal.get(code)
    sp = [s for s in all_spans(cal) if s.trading]
    starts = pd.Series([s.start for s in sp])
    lasts = pd.Series([s.end - pd.Timedelta(nanoseconds=1) for s in sp])
    want = pd.Series([pd.Timestamp(s.trade_date) for s in sp])
    assert (cal.trade_date(starts) == want).all()
    assert (cal.trade_date(lasts) == want).all()
    ends = pd.Series([s.end for s in sp])
    got = cal.trade_date(ends)
    # the instant a span ends is either outside every session or in the next one
    nxt = {s.start for s in sp}
    for e, g in zip(ends, got):
        assert pd.isna(g) or e in nxt


@pytest.mark.parametrize("code", ALL)
def test_spans_are_ordered_and_trade_date_is_last_local_day(code):
    cal = dbcal.get(code)
    for d in cal.trade_dates(cal.first, cal.last):
        sp = cal.spans(d)
        assert sp == sorted(sp, key=lambda s: s.start)
        # nothing counts toward d after d ends locally, and the last span ends on d itself
        assert sp[-1].end.tz_convert(cal.tz).date() == d, (d, sp[-1])
        # no span starts more than a week before its trade date
        assert sp[0].start.tz_convert(cal.tz).date() >= d - dt.timedelta(days=7)


@pytest.mark.parametrize("code", ALL)
def test_trade_dates_and_day_types_agree(code):
    cal = dbcal.get(code)
    d = cal.first
    while d <= cal.last:
        kind = cal.day_type(d)
        assert kind in ("regular", "weekend", "closed", "halt", "early close")
        assert cal.is_trade_date(d) == (kind in ("regular", "early close"))
        assert bool(cal.spans(d)) == cal.is_trade_date(d)
        d += dt.timedelta(days=1)


@pytest.mark.parametrize("code", ALL)
def test_next_and_prev_trade_date_are_inverse(code):
    cal = dbcal.get(code)
    dates = cal.trade_dates(cal.first, cal.last)
    for a, b in zip(dates, dates[1:]):
        assert cal.next_trade_date(a) == b
        assert cal.prev_trade_date(b) == a


@pytest.mark.parametrize("code", ALL)
def test_early_closes_shorten_the_last_session(code):
    cal = dbcal.get(code)
    for d, v in cal.days.items():
        if v.kind != "early close" or not (cal.first <= d <= cal.last):
            continue
        near = cal.trade_dates(max(cal.first, d - dt.timedelta(days=14)), min(cal.last, d + dt.timedelta(days=14)))
        regular = next(r for r in near if cal.day_type(r) == "regular")
        last_local = lambda x: cal.spans(x)[-1].end.tz_convert(cal.tz).time()  # noqa: E731
        assert last_local(d) < last_local(regular), (d, regular)


@pytest.mark.parametrize("code", ALL)
def test_explain_agrees_with_trade_date(code):
    cal = dbcal.get(code)
    ts = pd.date_range(pd.Timestamp(cal.first, tz="UTC") + pd.Timedelta(days=8),
                       pd.Timestamp(cal.last, tz="UTC") - pd.Timedelta(days=8), freq="997min")
    got = cal.trade_date(pd.Series(ts), trading_only=False)   # explain also names pre-open phases
    for t, g in list(zip(ts, got))[::25]:
        text = cal.explain(t)
        if pd.isna(g):
            assert "outside every" in text
        else:
            assert f"trade date {g:%a %Y-%m-%d}" in text


def test_calendar_range_edges():
    for code in ALL:
        cal = dbcal.get(code)
        with pytest.raises(ValueError):
            cal.spans(cal.first - dt.timedelta(days=1))
        with pytest.raises(ValueError):
            cal.spans(cal.last + dt.timedelta(days=1))
        cal.window(cal.trade_dates(cal.first, cal.first + dt.timedelta(days=10))[0])
        cal.window(cal.trade_dates(cal.last - dt.timedelta(days=10), cal.last)[-1])


def test_get_is_case_insensitive_and_reports_unknown():
    assert dbcal.get("glbx.mdp3") is dbcal.get("GLBX.MDP3")
    with pytest.raises(KeyError, match="available"):
        dbcal.get("XXXX.NOPE")
