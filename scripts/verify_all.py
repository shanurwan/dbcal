"""Check the calendars against Databento status/statistics data and write site/data/verification.json.

    DATABENTO_API_KEY=... python scripts/verify_all.py

Downloads (cached in data/, about $0.25 in total at list prices) and prints the cost first.
Only summaries derived from the data are written; raw records stay in data/ (not committed).
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

import databento as db
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import dbcal  # noqa: E402
from dbcal import verify  # noqa: E402

START, END = "2025-01-01", "2026-11-28"
DATA = pathlib.Path("data")
OUT = pathlib.Path("site/data/verification.json")

CME_PRODUCTS = ["ES", "NQ", "RTY", "YM"]      # the micros (MES, MNQ, M2K, MYM) share these hours
FETCH = [(f"glbx_{p.lower()}_status", "GLBX.MDP3", "status", [f"{p}.FUT"], "parent") for p in CME_PRODUCTS]
FETCH += [(f"glbx_{p.lower()}c0_statistics", "GLBX.MDP3", "statistics", [f"{p}.c.0"], "continuous") for p in CME_PRODUCTS]
FETCH += [("xnas_aapl_status", "XNAS.ITCH", "status", ["AAPL"], "raw_symbol")]


def fetch() -> dict[str, pathlib.Path]:
    DATA.mkdir(exist_ok=True)
    client, paths = None, {}
    for name, ds, schema, syms, stype in FETCH:
        p = DATA / f"{name}.dbn.zst"
        if not p.exists():
            client = client or db.Historical()
            kw = dict(dataset=ds, schema=schema, symbols=syms, stype_in=stype, start=START, end=END)
            print(f"{name}: ${client.metadata.get_cost(**kw):.4f}")
            client.timeseries.get_range(**kw, path=str(p))
        paths[name] = p
    return paths


def ts(t) -> str:
    return pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%SZ")


def prior_art_cme(cal, settled: set, windows: pd.DataFrame) -> list[dict]:
    """Where pandas_market_calendars' CME_Equity differs from what Databento's data shows."""
    try:
        import pandas_market_calendars as mcal
    except ImportError:
        return []
    s = mcal.get_calendar("CME_Equity").schedule("2025-01-02", "2026-11-26")
    ends = set(windows.end)
    out = []
    for day, r in s.iterrows():
        d = day.date()
        if d not in settled:
            out.append({"date": str(d), "theirs": f"session dated {d}, closes {r.market_close.tz_convert(cal.tz):%H:%M} CT",
                        "data": "no settlement price for this date; " + _ours(cal, d)})
        elif r.market_close not in ends:
            close = cal.spans(d, trading_only=True)[-1].end
            out.append({"date": str(d), "theirs": f"closes {r.market_close.tz_convert(cal.tz):%H:%M} CT",
                        "data": f"status feed closes {close.tz_convert(cal.tz):%H:%M} CT"})
    for d in cal.trade_dates(dt.date(2025, 1, 2), dt.date(2026, 11, 26)):
        if pd.Timestamp(d) not in s.index:
            out.append({"date": str(d), "theirs": "no session", "data": "settled trade date"})
    for d, v in cal.days.items():
        if v.kind == "halt" and dt.date(2025, 1, 2) <= d <= dt.date(2026, 11, 26) and pd.Timestamp(d) not in s.index:
            out.append({"date": str(d), "theirs": "closed", "data": f"traded until {v.time:%H:%M} CT; " + _ours(cal, d)})
    return sorted(out, key=lambda x: x["date"])


def _ours(cal, d) -> str:
    return f"trades count toward {cal.next_trade_date(d):%a %Y-%m-%d}"


def load(path: pathlib.Path, **kw) -> pd.DataFrame:
    return db.DBNStore.from_file(path).to_df(**kw)


def main() -> None:
    p = fetch()
    g, x = dbcal.get("GLBX.MDP3"), dbcal.get("XNAS.ITCH")

    products = []
    for prod in CME_PRODUCTS:
        st = load(p[f"glbx_{prod.lower()}_status"], map_symbols=True)
        w = verify.check_windows(g, st)
        s = verify.check_settlements(g, load(p[f"glbx_{prod.lower()}c0_statistics"], map_symbols=False))
        products.append({"product": prod, "w": w, "s": s, "status": st})
        print(f"{prod}: sessions {w['spans'].ok.sum()}/{len(w['spans'])}, unexpected {len(w['unexpected_windows'])}, "
              f"trade dates {s['trade_dates']} (mismatches {len(s['settled_not_in_calendar']) + len(s['in_calendar_not_settled'])}), "
              f"interruptions {len(w['interruptions'])}")

    es = products[0]
    w, s = es["w"], es["s"]
    windows, _ = verify.observed_windows(es["status"])
    stats = load(p["glbx_esc0_statistics"], map_symbols=False)
    settled = {pd.Timestamp(t).date() for t in stats.reset_index().query("stat_type == 3").ts_ref}
    a = load(p["xnas_aapl_status"])
    o = verify.check_opens(x, a, {1: "pre-market", 7: "regular"})
    c = o["checks"]

    sp, gaps = w["spans"], w["interruptions"]
    gaps = gaps.assign(minutes=((gaps.resumed - gaps.halted).dt.total_seconds() / 60).round(1))
    mism = lambda s: len(s["settled_not_in_calendar"]) + len(s["in_calendar_not_settled"])  # noqa: E731
    result = {
        "generated": dt.date.today().isoformat(),
        "GLBX.MDP3": {
            "source": "status schema, ES.FUT parent (all ES outrights); statistics schema, ES.c.0 settlement prices",
            "from": str(w["from"].date()), "to": str(w["to"].date()),
            "sessions_checked": int(len(sp)), "sessions_matched": int(sp.ok.sum()),
            "unexpected_windows": int(len(w["unexpected_windows"])),
            "trade_dates_checked": s["trade_dates"],
            "trade_date_mismatches": mism(s),
            "products": [{"product": q["product"], "sessions_checked": int(len(q["w"]["spans"])),
                          "sessions_matched": int(q["w"]["spans"].ok.sum()),
                          "unexpected_windows": int(len(q["w"]["unexpected_windows"])),
                          "trade_dates_checked": q["s"]["trade_dates"], "trade_date_mismatches": mism(q["s"]),
                          "delayed_opens": int(q["w"]["spans"].observed.str.startswith("opened late").sum()),
                          "interruptions": int(len(q["w"]["interruptions"]))} for q in products],
            "special_days_checked": [{"date": str(d), "name": v.name, "kind": v.kind, "time": v.time.strftime("%H:%M") if v.time else ""}
                                     for d, v in sorted(g.days.items()) if dt.date(2025, 1, 2) <= d <= dt.date(2026, 11, 26)],
            "interruptions": [{"halted": ts(r.halted), "resumed": ts(r.resumed), "minutes": r.minutes,
                               "reason": r.reason, "action": r.action, "trade_date": str(pd.Timestamp(r.trade_date).date())}
                              for r in gaps.itertuples()],
            "prior_art": prior_art_cme(g, settled, windows),
        },
        "XNAS.ITCH": {
            "source": "status schema, AAPL",
            "from": str(o["from"]), "to": str(o["to"]),
            "checks": int(len(c)), "matched": int(c.ok.sum()),
            "by_check": {k: [int(v.ok.sum()), int(len(v))] for k, v in c.groupby("check")},
            "special_days_checked": [{"date": str(d), "name": v.name, "kind": v.kind}
                                     for d, v in sorted(x.days.items()) if o["from"] <= d <= o["to"]],
        },
        "APAC": apac_crosscheck(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1))
    bad = [q["product"] for q in products if q["w"]["spans"].ok.sum() != len(q["w"]["spans"])
           or len(q["w"]["unexpected_windows"]) or mism(q["s"])]
    print(f"prior-art differences {len(result['GLBX.MDP3']['prior_art'])}; XNAS checks {c.ok.sum()}/{len(c)}; "
          f"APAC {result['APAC']}")
    if bad or c.ok.sum() != len(c):
        sys.exit(f"mismatches: {bad or 'XNAS'}")


def apac_crosscheck() -> dict:
    """The APAC datasets are not live yet: compare their trade dates and half days with exchange_calendars."""
    import exchange_calendars as xc
    out = {}
    for code, ds in [("XTKS", "XTKS.FLEX"), ("XHKG", "XHKG.OMDC")]:
        cal = dbcal.get(ds)
        x = xc.get_calendar(code, start=str(cal.first), end=str(cal.last))
        theirs = {d.date() for d in x.sessions}
        ours = set(cal.trade_dates(cal.first, x.last_session.date()))
        early = {d.date() for d in x.early_closes}
        our_early = {d for d, v in cal.days.items() if v.kind == "early close" and cal.first <= d <= x.last_session.date()}
        out[code] = {"datasets": [k for k in dbcal.datasets() if dbcal.get(k).days is cal.days],
                     "from": str(cal.first), "to": str(x.last_session.date()), "trade_dates": len(ours),
                     "differences": len(theirs ^ ours) + len(early ^ our_early), "half_days": len(our_early)}
    return out


if __name__ == "__main__":
    main()
