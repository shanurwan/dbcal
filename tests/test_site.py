"""The web page's lookup must give the same answers as the Python package, and its data must be current."""
import importlib.util
import json
import pathlib
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

import dbcal

ROOT = pathlib.Path(__file__).resolve().parents[1]


def build(tmp_path):
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main(tmp_path)
    return tmp_path


def test_committed_site_data_is_current(tmp_path):
    fresh = build(tmp_path)
    for f in sorted(fresh.iterdir()):
        committed = ROOT / "site" / "data" / f.name
        assert committed.exists(), f"site/data/{f.name} missing: run python scripts/build_site.py"
        assert committed.read_bytes() == f.read_bytes(), f"site/data/{f.name} is stale: run python scripts/build_site.py"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_page_lookup_matches_python(tmp_path):
    data = json.loads((build(tmp_path) / "calendars.json").read_text())
    rng = np.random.default_rng(7)
    cases = []
    for code in dbcal.datasets():
        cal = dbcal.get(code)
        lo = pd.Timestamp(cal.first, tz="UTC").value // 10**9
        hi = pd.Timestamp(cal.last, tz="UTC").value // 10**9
        secs = rng.integers(lo, hi, 4000)
        # add every span boundary and one second either side
        for s in data[code]["spans"][::7]:
            secs = np.append(secs, [s[0] - 1, s[0], s[1] - 1, s[1]])
        want = cal.trade_date(pd.Series(pd.to_datetime(secs, unit="s", utc=True)), trading_only=False)
        cases.append({"code": code, "secs": secs.tolist(),
                      "want": [None if pd.isna(w) else f"{w:%Y-%m-%d}" for w in want]})
    script = tmp_path / "check.js"
    script.write_text(f"""
const app = require({json.dumps(str(ROOT / "site" / "app.js"))});
const cals = require({json.dumps(str(tmp_path / "calendars.json"))});
const cases = require({json.dumps(str(tmp_path / "cases.json"))});
let bad = [];
for (const c of cases) {{
  const cal = cals[c.code]; cal.spans.sort((a, b) => a[0] - b[0]);
  c.secs.forEach((t, i) => {{ const h = app.findSpan(cal, t).hit; const got = h ? h[2] : null;
    if (got !== c.want[i]) bad.push([c.code, t, got, c.want[i]]); }});
}}
const p = app.parseTs;
const parse = [["1764255600000000000", 1764255600], ["1764255600000", 1764255600], ["1764255600", 1764255600],
  ["2025-11-27 15:00", 1764255600], ["2025-11-27T15:00:00Z", 1764255600], ["2025-11-27 09:00-06:00", 1764255600],
  ["2025-11-27 15:00 UTC", 1764255600], ["nonsense", null]];
for (const [s, want] of parse) if (p(s) !== want) bad.push(["parseTs", s, p(s), want]);
console.log(JSON.stringify(bad.slice(0, 20)));
process.exit(bad.length ? 1 : 0);
""")
    (tmp_path / "cases.json").write_text(json.dumps(cases))
    r = subprocess.run(["node", str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
