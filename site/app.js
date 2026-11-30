"use strict";
const $ = (s) => document.querySelector(s);
const userTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
let CALS = {}, VER = {}, code = "GLBX.MDP3", day = "2025-11-28", month = "2025-11";

const fmt = (tz, opts) => new Intl.DateTimeFormat("en-GB", { timeZone: tz, hourCycle: "h23", ...opts });
const fTime = (sec, tz) => fmt(tz, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(sec * 1000);
const fShort = (sec, tz) => fmt(tz, { weekday: "short", hour: "2-digit", minute: "2-digit" }).format(sec * 1000);
const fRange = (a, b, tz) => `${fTime(a, tz)} – ${fShort(b, tz)}`;
const fFull = (sec, tz) => fmt(tz, { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(sec * 1000);
const fDate = (iso) => new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", weekday: "short", day: "numeric", month: "short", year: "numeric" }).format(new Date(iso + "T00:00:00Z"));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const addDays = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const cal = () => CALS[code];

function dayType(c, iso) {
  if (iso < c.first || iso > c.last) return ["out of range", "closed"];
  const wd = new Date(iso + "T00:00:00Z").getUTCDay();
  if (wd === 0 || wd === 6) return ["weekend", "weekend"];
  const d = c.days[iso];
  if (!d) return ["regular", "regular"];
  return [d[1], d[1] === "early close" ? "early" : d[1]];
}

function byDate(c) {
  if (!c._byDate) {
    c._byDate = {};
    for (const s of c.spans) (c._byDate[s[2]] ||= []).push(s);
  }
  return c._byDate;
}

function parseTs(raw) {
  const s = raw.trim();
  if (/^\d{16,19}$/.test(s)) return Number(BigInt(s) / 1000000n) / 1000;   // ns (Databento ts_event)
  if (/^\d{13}$/.test(s)) return Number(s) / 1000;
  if (/^\d{9,10}$/.test(s)) return Number(s);
  let iso = s.replace(" UTC", "Z").replace(" ", "T");
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) iso += "T00:00";
  if (!/(Z|[+-]\d{2}:?\d{2})$/.test(iso)) iso += "Z";
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? null : ms / 1000;
}

function findSpan(c, t) {
  const sp = c.spans;
  let lo = 0, hi = sp.length - 1, i = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (sp[m][0] <= t) { i = m; lo = m + 1; } else hi = m - 1; }
  return { hit: i >= 0 && t < sp[i][1] ? sp[i] : null, next: sp[i + 1] || null };
}

function lookup() {
  const c = cal(), out = $("#answer");
  const t = parseTs($("#ts").value);
  if (t === null) { out.className = "answer bad"; out.innerHTML = `<div class="big">Can't read that timestamp</div><div class="why">Use an ISO time (UTC unless it has an offset) or a Databento ts_event in nanoseconds.</div>`; return; }
  const iso = new Date(t * 1000).toISOString().slice(0, 10);
  const when = `<div class="mono small">${fFull(t, "UTC")} UTC · ${fFull(t, c.tz)} ${esc(c.tz)} · ${fFull(t, userTz)} your time</div>`;
  if (iso < addDays(c.first, -1) || iso > c.last) { out.className = "answer bad"; out.innerHTML = `<div class="big">Outside this calendar (${c.first} to ${c.last})</div>${when}`; return; }
  const { hit, next } = findSpan(c, t);
  if (hit) {
    const name = c.names[hit[3]], d = c.days[hit[2]];
    out.className = "answer";
    out.innerHTML = `<div class="big">Trade date ${fDate(hit[2])}${hit[4] ? "" : " (pre-open: orders only, no trades)"}</div>
      <div class="why">In the <b>${esc(name)}</b> session, ${fTime(hit[0], c.tz)} to ${fTime(hit[1], c.tz)} exchange time.
      ${iso !== hit[2] ? `The UTC date is ${iso}, so a UTC-day bar would put this on the wrong day.` : ""}
      ${d && d[3] ? esc(d[3]) : ""}</div>${when}`;
    showDay(hit[2]);
  } else {
    out.className = "answer";
    out.innerHTML = `<div class="big">No session: exchange closed</div>
      <div class="why">${next ? `Next session: <b>${esc(c.names[next[3]])}</b> opens ${fTime(next[0], c.tz)} exchange time (${fTime(next[0], "UTC")} UTC), trade date ${fDate(next[2])}.` : ""}</div>${when}`;
  }
}

function showDay(iso) {
  const c = cal();
  if (iso < c.first) iso = c.first;
  if (iso > c.last) iso = c.last;
  day = iso; month = iso.slice(0, 7);
  $("#date").value = iso;
  $("#date").min = c.first; $("#date").max = c.last;
  const [kind, cls] = dayType(c, iso);
  const d = c.days[iso];
  $("#daybadge").textContent = d ? `${d[0]} · ${kind}${d[2] ? " " + d[2] : ""}` : kind;
  $("#daybadge").className = "badge " + cls;
  const spans = byDate(c)[iso] || [];
  let note = d && d[3] ? d[3] : "";
  if (!spans.length && kind !== "weekend") {
    let n = addDays(iso, 1); while (!byDate(c)[n] && n <= c.last) n = addDays(n, 1);
    note = (kind === "halt" ? `Not a trade date. Globex is open part of the day; those trades count toward ${fDate(n)}.` : `Not a trade date. Next trade date: ${fDate(n)}.`) + (note ? " " + note : "");
  }
  $("#daynote").textContent = note;
  $("#sessions tbody").innerHTML = spans.length ? spans.map((s) => `<tr class="${s[4] ? "" : "orders"}">
      <td>${esc(c.names[s[3]])}${s[4] ? "" : " <span class=muted>(orders only)</span>"}</td>
      <td class="t">${fRange(s[0], s[1], c.tz)}</td>
      <td class="t">${fRange(s[0], s[1], "UTC")}</td>
      <td class="t">${fRange(s[0], s[1], userTz)}</td></tr>`).join("")
    : `<tr><td colspan="4" class="muted">No sessions count toward this date.</td></tr>`;
  $("#window").textContent = spans.length
    ? `get_range(start="${new Date(spans[0][0] * 1000).toISOString().replace(".000", "")}", end="${new Date(spans[spans.length - 1][1] * 1000).toISOString().replace(".000", "")}")  # whole trade date`
    : "";
  renderMonth();
  history.replaceState(null, "", `#${code}/${iso}`);
}

function renderMonth() {
  const c = cal();
  const [y, m] = month.split("-").map(Number);
  $("#mlabel").textContent = new Date(Date.UTC(y, m - 1, 1)).toLocaleString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
  const first = new Date(Date.UTC(y, m - 1, 1)), days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const pad = (first.getUTCDay() + 6) % 7;
  let html = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<div class="h">${d}</div>`).join("");
  html += "<div></div>".repeat(pad);
  for (let i = 1; i <= days; i++) {
    const iso = `${month}-${String(i).padStart(2, "0")}`;
    const [kind, cls] = dayType(c, iso), d = c.days[iso];
    html += `<button class="${cls}${iso === day ? " sel" : ""}" data-d="${iso}" title="${esc(d ? d[0] + " (" + kind + ")" : kind)}">${i}</button>`;
  }
  $("#month").innerHTML = html;
}

function selectDataset(c) {
  code = c; $("#dataset").value = c;
  const x = cal();
  $("#covers").textContent = `${x.name}. ${x.covers}${x.live ? "" : " Not on Databento yet: times are from the exchange's own pages."}`;
  $("#notelist").innerHTML = x.notes.map((n) => `<li>${esc(n)}</li>`).join("");
  $("#srclist").innerHTML = x.sources.map((s) => `<li><a href="${esc(s)}" rel="noopener">${esc(s.replace(/^https?:\/\//, "").slice(0, 90))}</a></li>`).join("");
  $("#csv").href = `data/${c}.csv`;
  $("#yourtz").textContent = `Your time (${userTz})`;
  showDay(day);
}

function renderChecks() {
  const g = VER["GLBX.MDP3"], x = VER["XNAS.ITCH"];
  const n = (v) => v.toLocaleString("en-US");
  const others = (g.products || []).filter((p) => p.product !== "ES");
  const okAll = others.every((p) => p.sessions_matched === p.sessions_checked && !p.unexpected_windows && !p.trade_date_mismatches);
  const late = others.filter((p) => p.delayed_opens).map((p) => p.product).join(" and ");
  const apac = VER.APAC || {};
  const apacDiff = Object.values(apac).reduce((a, v) => a + v.differences, 0);
  $("#checks").innerHTML = `
    <div class="stat"><div class="n">${n(g.sessions_matched)} / ${n(g.sessions_checked)}</div><div class="l">CME equity index sessions match the ES status feed to the second, ${g.from} to ${g.to}, including ${g.special_days_checked.length} holidays, halts and early closes. ${g.unexpected_windows} trading windows the calendar doesn't know about.${others.length && okAll ? ` Same for ${others.map((p) => p.product).join(", ")}${late ? ` (${late} opened 2 minutes late on 2 Apr 2025; the feed gives a market event as the reason)` : ""}.` : others.length ? " Other products: see verification.json." : ""}</div></div>
    <div class="stat"><div class="n">${n(g.trade_dates_checked - g.trade_date_mismatches)} / ${n(g.trade_dates_checked)}</div><div class="l">CME trade dates match the dates with an ES settlement price (${g.trade_date_mismatches} differences).${others.length && okAll ? ` Same for ${others.map((p) => p.product).join(", ")}.` : ""}</div></div>
    <div class="stat"><div class="n">${n(x.matched)} / ${n(x.checks)}</div><div class="l">Nasdaq checks pass against the AAPL status feed, ${x.from} to ${x.to}: pre-market and regular opens, ${x.special_days_checked.length} holidays and early closes.</div></div>
    <div class="stat"><div class="n wait">Not live yet</div><div class="l">JPX (XTKS, XOSE, XTKT) and HKEX (XHKG, XHKF) are announced. ${apac.XTKS ? `Their trade dates and half days agree with exchange_calendars for ${apac.XTKS.from.slice(0, 4)}–${apac.XTKS.to.slice(0, 4)} (${apacDiff} differences). ` : ""}The status-feed checks will run once they launch.</div></div>`;
  $("#gaps tbody").innerHTML = g.interruptions.filter((i) => i.minutes >= 1).map((i) => `<tr>
      <td class="t">${i.halted.replace("T", " ").replace("Z", "")}</td><td class="t">${i.resumed.replace("T", " ").replace("Z", "")}</td>
      <td>${i.minutes >= 60 ? (i.minutes / 60).toFixed(1) + " h" : i.minutes + " min"}</td><td>${esc(i.reason)}</td>
      <td><button class="link" data-goto="GLBX.MDP3|${i.trade_date}">${i.trade_date}</button></td></tr>`).join("")
    + `<tr><td colspan="5" class="muted">${g.interruptions.filter((i) => i.minutes < 1).length} more price-limit pauses under a minute.</td></tr>`;
  $("#prior tbody").innerHTML = g.prior_art.map((r) => `<tr><td><button class="link" data-goto="GLBX.MDP3|${r.date}">${r.date}</button></td><td>${esc(r.theirs)}</td><td>${esc(r.data)}</td></tr>`).join("");
}

async function main() {
  [CALS, VER] = await Promise.all([fetch("data/calendars.json").then((r) => r.json()), fetch("data/verification.json").then((r) => r.json())]);
  for (const c of Object.values(CALS)) c.spans.sort((a, b) => a[0] - b[0]);
  const groups = [["On Databento now", true], ["Announced (from exchange sources)", false]];
  $("#dataset").innerHTML = groups.map(([label, live]) => `<optgroup label="${label}">` +
    Object.entries(CALS).filter(([, c]) => c.live === live).map(([k, c]) => `<option value="${k}">${k} · ${esc(c.name)}</option>`).join("") + "</optgroup>").join("");
  const [hc, hd] = decodeURIComponent(location.hash.slice(1)).split("/");
  if (CALS[hc]) code = hc;
  if (/^\d{4}-\d{2}-\d{2}$/.test(hd || "")) day = hd;
  selectDataset(code);
  renderChecks();
  $("#dataset").onchange = (e) => selectDataset(e.target.value);
  $("#lookup").onsubmit = (e) => { e.preventDefault(); lookup(); };
  $("#date").onchange = (e) => e.target.value && showDay(e.target.value);
  $("#prev").onclick = () => showDay(addDays(day, -1));
  $("#next").onclick = () => showDay(addDays(day, 1));
  $("#mprev").onclick = () => { const [y, m] = month.split("-").map(Number); month = new Date(Date.UTC(y, m - 2, 1)).toISOString().slice(0, 7); renderMonth(); };
  $("#mnext").onclick = () => { const [y, m] = month.split("-").map(Number); month = new Date(Date.UTC(y, m, 1)).toISOString().slice(0, 7); renderMonth(); };
  $("#month").onclick = (e) => { const d = e.target.dataset.d; if (d) showDay(d); };
  document.body.addEventListener("click", (e) => {
    const ex = e.target.dataset.ex, go = e.target.dataset.goto;
    if (ex) { const [c, t] = ex.split("|"); selectDataset(c); $("#ts").value = t; lookup(); }
    if (go) { const [c, d] = go.split("|"); selectDataset(c); showDay(d); $("#tool").scrollIntoView({ behavior: "smooth" }); }
  });
}
if (typeof document !== "undefined") main();
if (typeof module !== "undefined") module.exports = { parseTs, findSpan, dayType };
