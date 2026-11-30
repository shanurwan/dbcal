"""Write site/data/calendars.json and one CSV per dataset from the calendars (no API calls)."""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import dbcal  # noqa: E402

OUT = pathlib.Path("site/data")


def main(dest: pathlib.Path = OUT) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    out = {}
    for code in dbcal.datasets():
        cal = dbcal.get(code)
        names: list[str] = []
        spans = []
        for d in cal.trade_dates(cal.first, cal.last):
            for s in cal.spans(d):
                if s.name not in names:
                    names.append(s.name)
                spans.append([int(s.start.timestamp()), int(s.end.timestamp()), d.isoformat(), names.index(s.name), int(s.trading)])
        df = cal.sessions(cal.first, cal.last)
        csv = df.assign(start_utc=df.start_utc.dt.strftime("%Y-%m-%dT%H:%M:%SZ"), end_utc=df.end_utc.dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        start_local=df.start_local.dt.strftime("%Y-%m-%dT%H:%M:%S%z"), end_local=df.end_local.dt.strftime("%Y-%m-%dT%H:%M:%S%z"))
        csv.to_csv(dest / f"{code}.csv", index=False)
        out[code] = {
            "name": cal.name, "tz": cal.tz, "covers": cal.covers, "notes": list(cal.notes), "sources": list(cal.sources),
            "first": cal.first.isoformat(), "last": cal.last.isoformat(), "live": cal.live,
            "days": {d.isoformat(): [v.name, v.kind, v.time.strftime("%H:%M") if v.time else "", v.note] for d, v in sorted(cal.days.items())
                     if cal.first <= d <= cal.last},
            "names": names, "spans": spans,
        }
        print(code, len(spans), "spans")
    (dest / "calendars.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
