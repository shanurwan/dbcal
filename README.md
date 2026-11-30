# dbcal

Trading calendars keyed by Databento dataset code. For any timestamp in Databento data, dbcal tells you which exchange trade date it belongs to. For any trade date, it gives the UTC window to request. It is checked against Databento's own `status` and `statistics` data.

Databento timestamps and `ohlcv-1d` bars use UTC days, but most exchanges don't:

- CME's trade date starts at 17:00 Chicago time the evening before.
- On US holidays, Globex trades until 12:00 CT and those trades count toward the *next* trade date, which then has two sessions.
- Osaka's night session, and any session on a Japanese holiday, counts toward the next business day. One trade date can start four calendar days earlier.
- HKEX after-hours futures trading is registered as the next business day's trades.

## Checked against Databento data

`scripts/verify_all.py` downloads status and statistics data (about $0.05 at list prices) and compares it with the calendars. Results for 2025-01-01 to 2026-11-27:

| Dataset | Check | Result |
|---|---|---|
| GLBX.MDP3 | Every scheduled session open and close in the ES status feed (all outrights), to the second | 494 / 494 |
| GLBX.MDP3 | Trading windows in the feed that the calendar doesn't have | 0 |
| GLBX.MDP3 | Trade dates vs dates with an ES settlement price (statistics, `stat_type` 3) | 477 / 477, none extra or missing |
| XNAS.ITCH | Pre-market and regular opens, holidays with no activity, early-close events (AAPL status) | 1,022 / 1,022 |

Stops the feed does not mark as scheduled are reported as interruptions, not errors. There were 50 for CME equity index futures, most of them price-limit pauses of about 10 seconds. The longest was the CME outage of 28 Nov 2025: a surveillance halt at 02:44 UTC, with trading resuming at 13:30 UTC (10.8 hours).

The XTKS, XOSE, XTKT, XHKG and XHKF datasets are not on Databento yet. Their schedules come from the exchanges' own pages (linked in each calendar's `sources`), and the same checks can run on their status data once they are live.

### Compared with existing libraries

[exchange_calendars](https://github.com/gerrymanoim/exchange_calendars) and [pandas_market_calendars](https://github.com/rsheftel/pandas_market_calendars) cover many more exchanges, and dbcal builds on the same idea. For US equities, all three agree on every holiday and early close in 2025–2027.

For CME equity index futures, pandas_market_calendars' `CME_Equity` (5.7.0) differs from what Databento's data shows on 19 dates in the period above:

- It dates holiday sessions (MLK Day, July 4, Thanksgiving, ...) on the holiday itself. CME publishes no settlement price for those dates; the trades count toward the next trade date.
- It closes at 12:00 CT on the day before July 4, the day after Thanksgiving and Christmas Eve. The status feed shows 12:15 CT.
- It has 9 January 2025 (the national day of mourning) as closed. ES traded until 08:30 CT; those trades count toward 10 January.

`scripts/verify_all.py` lists each date.

## Use

```python
import databento as db
import dbcal
from datetime import date

cal = dbcal.get("GLBX.MDP3")
start, end = cal.window(date(2025, 11, 28))   # 2025-11-26T23:00Z to 2025-11-28T18:15Z: both Thanksgiving sessions
df = db.Historical().timeseries.get_range(
    dataset="GLBX.MDP3", schema="ohlcv-1m", symbols=["ES.c.0"],
    stype_in="continuous", start=start, end=end).to_df()

df["trade_date"] = cal.trade_date(df.index)   # vectorised; NaT outside every session
daily = dbcal.session_bars(df, cal)           # daily OHLCV cut at session boundaries, not 00:00 UTC

cal.sessions(date(2025, 11, 24), date(2025, 11, 28))   # one row per session, UTC and local
cal.special_days()                                      # holidays, halts and early closes
print(cal.explain("2025-11-27 15:00"))
# 2025-11-27 15:00:00 UTC = Thu 2025-11-27 09:00 America/Chicago: in the 'Thanksgiving Day (holiday session)'
# session (Wed 17:00 to Thu 12:00 local); trades count toward trade date Fri 2025-11-28.
```

`dbcal.datasets()` lists the calendars:

| Dataset | Covers |
|---|---|
| GLBX.MDP3 | CME Globex equity index futures (ES, MES, NQ, MNQ, RTY, M2K, YM, MYM) |
| XNAS.ITCH | US equities on Nasdaq: pre-market, regular and post-market sessions |
| XTKS.FLEX | Tokyo Stock Exchange cash equities |
| XOSE.ITCH | Osaka Exchange index futures and options, including holiday trading |
| XTKT.ITCH | TOCOM energy futures |
| XHKG.OMDC | HKEX securities market |
| XHKF.OMDD | HKEX index futures, including after-hours (T+1) trading |

Each calendar's `notes` say what is not modelled (for example product-specific hours and expiry-day hours). The 2027 CME holidays follow CME's usual pattern and are marked as projected until CME publishes them.

## Web page

`site/` is a static page with the same data. You can look up the trade date of a timestamp (ISO time or a Databento `ts_event` in nanoseconds), see a day's sessions in exchange time, UTC and your own time, browse a month and download each calendar as CSV. To rebuild its data:

```
python scripts/build_site.py      # calendars.json and CSVs, no API calls
python scripts/verify_all.py      # verification.json, needs DATABENTO_API_KEY
python -m http.server -d site
```

Only results derived from the data are written to `site/data`. Raw Databento data stays in `data/`, which is not committed.

## Tests

```
pip install -e ".[test]"
pytest
```

The tests run offline and cover CME holiday sessions, DST, the Carter mourning day, Osaka holiday trading, HKEX after-hours trading after a half day, agreement with exchange_calendars, and the verifier on synthetic status records.

Not affiliated with Databento. Exchange hours change, so check the exchange before trading.
