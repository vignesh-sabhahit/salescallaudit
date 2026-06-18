#!/usr/bin/env python3
"""Phase 8 report generator. Builds self-contained HTML from the analysis artifacts. No new
judgment: it renders the narratives, council, rep roll-up, and funnel that earlier phases produced.
Every cited quote is wrapped in a verbatim element (exempt from, and visually distinct in, the
anti-slop gate) and every cited call carries its recording link. Pages written to <workdir>/reports/.
Authored prose here is kept plain to pass antislop_check.py, which is run on the output afterward.

Reads:  canonical/deals.json, canonical/transcripts.json, analysis/stage_paths.json,
        analysis/funnel_and_hold.json, analysis/rep_rollup.json, analysis/opp_index.json,
        analysis/syn_out/unit_*.json, analysis/council_output.json
Writes: reports/{index,council,stall-autopsy,opportunities,reps}.html
"""
import os, sys, glob, json, html
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import audit  # noqa: E402

cfg = audit.load()
ORG = cfg.org_name
STALL = cfg.stall_label
REC_LABEL = cfg.recording_link_label
DEMO_STAGE = cfg.demo_stage

opps = audit.read_json(cfg.canonical("deals.json"), []) or []
transcripts = audit.read_json(cfg.canonical("transcripts.json"), []) or []
sp = audit.read_json(cfg.analysis("stage_paths.json"), {}) or {}
fn = audit.read_json(cfg.analysis("funnel_and_hold.json"), {}) or {}
rollup = audit.read_json(cfg.analysis("rep_rollup.json"), {}) or {}
opp_index = {i["unit_index"]: i for i in (audit.read_json(cfg.analysis("opp_index.json"), []) or [])}
narr = {}
for fp in sorted(glob.glob(cfg.analysis("syn_out/unit_*.json"))):
    n = json.load(open(fp)); narr[n["unit_index"]] = n
council = audit.read_json(cfg.analysis("council_output.json"), None)

GEN_DATE = os.environ.get("REPORT_DATE", "") or cfg.as_of_date

def F(*keys, default=None):
    for k in keys:
        if k in fn:
            return fn[k]
    return default
FUNNEL = F("funnel_distinct_deals_ever_at_stage", default={}) or {}
STALL_COUNT = F("stall_pile_count", "hold_pile_count", default=0) or 0
STALL_WON = F("stall_then_won_count", "hold_then_won_count", default=0) or 0
STALL_REC = F("stall_recovery_rate", "hold_recovery_rate", default=0) or 0

def is_stall(n):
    return bool(n.get("any_stall") if n.get("any_stall") is not None else n.get("any_hold"))
def stall_note(n):
    return n.get("stall_note") or n.get("hold_note") or ""

# ---------- helpers ----------
def e(s): return html.escape(str(s if s is not None else ""))
def vq(s): return f'<span class="verbatim">{e(s)}</span>'
def readai(url, label=None):
    label = label or REC_LABEL
    if not url: return '<span class="nolink">no link</span>'
    return f'<a class="readai" href="{e(url)}" target="_blank" rel="noopener">{e(label)} &#8599;</a>'

VERDICT_CLASS = {"win": "win", "miss": "miss", "partial": "partial", "neutral": "neutral"}
def vbadge(v):
    v = (v or "").lower(); return f'<span class="badge {VERDICT_CLASS.get(v,"neutral")}">{e(v or "?")}</span>'

CSS = """
:root{--bg:#faf9f7;--ink:#1d1d1f;--muted:#6b6b6b;--card:#ffffff;--bd:#e6e3dd;--bd2:#d8d4cc;
--accent:#b3531d;--win:#2e7d4f;--miss:#b23b3b;--partial:#b5791f;--neutral:#7a7a7a;--hold:#8a5a00;
--soft:#f2efe9;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;}
.wrap{max-width:1060px;margin:0 auto;padding:0 22px 90px}
header.top{background:var(--ink);color:#fff;padding:30px 0 26px;margin-bottom:30px}
header.top .wrap{padding-bottom:0}
header.top h1{font-size:28px;margin:0 0 6px;font-weight:650;letter-spacing:-.3px}
header.top .sub{color:#c9c6c0;font-size:14.5px}
nav.pages{display:flex;gap:8px;flex-wrap:wrap;margin-top:18px}
nav.pages a{color:#e9e6df;text-decoration:none;font-size:13.5px;padding:6px 12px;border:1px solid #3a3a3c;border-radius:7px}
nav.pages a:hover{background:#2a2a2c}
nav.pages a.here{background:var(--accent);border-color:var(--accent);color:#fff}
h2{font-size:21px;margin:38px 0 12px;font-weight:640;letter-spacing:-.2px;border-bottom:2px solid var(--bd2);padding-bottom:7px}
h3{font-size:16.5px;margin:20px 0 8px;font-weight:620}
p{margin:9px 0}
.lead{color:var(--muted);font-size:15px;max-width:760px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:18px 20px;margin:14px 0;box-shadow:0 1px 2px rgba(0,0,0,.03)}
.grid{display:grid;gap:14px}
.g2{grid-template-columns:1fr 1fr}
.g3{grid-template-columns:repeat(3,1fr)}
.g4{grid-template-columns:repeat(4,1fr)}
@media(max-width:820px){.g2,.g3,.g4{grid-template-columns:1fr}}
.stat{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:14px 16px}
.stat .n{font-size:26px;font-weight:680;letter-spacing:-.5px}
.stat .l{color:var(--muted);font-size:12.5px;margin-top:2px}
table{border-collapse:collapse;width:100%;font-size:13.8px;margin:10px 0}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--bd)}
th{font-size:12px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted);font-weight:600}
tr:hover td{background:var(--soft)}
.num{text-align:right;font-variant-numeric:tabular-nums}
.badge{display:inline-block;font-size:11.5px;font-weight:650;padding:2px 8px;border-radius:20px;color:#fff;text-transform:uppercase;letter-spacing:.3px}
.badge.win{background:var(--win)}.badge.miss{background:var(--miss)}.badge.partial{background:var(--partial)}.badge.neutral{background:var(--neutral)}
.badge.hold{background:var(--hold)}.badge.crm{background:#3a5a8a}.badge.nocrm{background:#8a7a5a}
.tag{display:inline-block;font-size:11.5px;padding:2px 8px;border:1px solid var(--bd2);border-radius:6px;color:var(--muted);margin:2px 4px 2px 0}
.verbatim{display:block;background:var(--soft);border-left:3px solid var(--bd2);padding:7px 12px;margin:6px 0;font-size:14px;color:#33312e;border-radius:0 6px 6px 0}
.verbatim.prospect{border-left-color:#3a5a8a}.verbatim.rep{border-left-color:var(--accent)}
.qlabel{font-size:11px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted);font-weight:600;margin-top:8px}
.readai{color:var(--accent);text-decoration:none;font-size:12.5px;font-weight:600}
.readai:hover{text-decoration:underline}
.nolink{color:#b5b1a9;font-size:12px}
.rationale{font-size:13.8px;color:#3d3b38;margin:4px 0 2px}
.evt{border-top:1px dashed var(--bd);padding:11px 0 4px}
.evt:first-of-type{border-top:none}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:6px}
@media(max-width:820px){.cols{grid-template-columns:1fr}}
.col h4{margin:0 0 4px;font-size:12.5px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted)}
.col.craft{border-left:3px solid var(--accent);padding-left:12px}
.col.outcome{border-left:3px solid #3a5a8a;padding-left:12px}
.meta{color:var(--muted);font-size:12.5px}
.bar{height:9px;border-radius:5px;background:var(--soft);overflow:hidden;display:flex;margin-top:5px}
.bar i{display:block;height:100%}
.bar .e{background:var(--win)}.bar .w{background:var(--partial)}.bar .m{background:var(--miss)}
.caveats{background:#fbf6ee;border:1px solid #ecdcc2}
.caveats li{margin:5px 0}
.controls{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 4px}
.controls button{font:13px system-ui;padding:5px 11px;border:1px solid var(--bd2);background:#fff;border-radius:7px;cursor:pointer}
.controls button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.hint{color:var(--muted);font-size:12.5px}
footer{color:var(--muted);font-size:12.5px;margin-top:50px;border-top:1px solid var(--bd);padding-top:14px}
a.unit{color:var(--accent);text-decoration:none;font-weight:600}
"""

PAGES = [("index.html", "Overview"), ("council.html", "Council diagnosis"),
         ("stall-autopsy.html", f"{STALL} autopsy"), ("opportunities.html", "Opportunities"),
         ("reps.html", "Per-rep dimension")]

def shell(active, title, body):
    nav = "".join(f'<a class="{"here" if f==active else ""}" href="{f}">{e(t)}</a>' for f, t in PAGES)
    stamp = f"Generated {e(GEN_DATE)}. " if GEN_DATE else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><style>{CSS}</style></head><body>
<header class="top"><div class="wrap"><h1>{e(ORG)} sales-call analysis</h1>
<div class="sub">Consequence and value-selling read across {len(narr)} opportunities and {len(transcripts)} transcripts. {stamp}Craft is reported separately from deal outcome.</div>
<nav class="pages">{nav}</nav></div></header>
<div class="wrap">{body}
<footer>Method: every customer call was read in full by a model under independent lenses, stitched per opportunity, then diagnosed by an independent council. Quotes are verbatim and link to the source recording. Deal data joined from the CRM export by account and deal id. {stamp}</footer>
</div></body></html>"""

def write(fname, title, body):
    os.makedirs(cfg.reports(), exist_ok=True)
    path = cfg.reports(fname)
    open(path, "w", encoding="utf-8").write(shell(fname, title, body))
    return path

def render_event(ev):
    pq = ev.get("prospect_quote") or ""
    rq = ev.get("rep_quote") or ""
    parts = [f'<div class="evt">{vbadge(ev.get("verdict"))} <span class="meta">{e(ev.get("datetime",""))}</span> {readai(ev.get("report_url"))}']
    if pq: parts.append(f'<div class="qlabel">Prospect</div><span class="verbatim prospect">{e(pq)}</span>')
    if rq: parts.append(f'<div class="qlabel">Rep</div><span class="verbatim rep">{e(rq)}</span>')
    if ev.get("rationale"): parts.append(f'<div class="rationale">{e(ev.get("rationale"))}</div>')
    parts.append("</div>")
    return "".join(parts)

CORPUS_VERDICTS = Counter()
for n in narr.values():
    CORPUS_VERDICTS.update((x.get("verdict") or "").lower() for x in (n.get("signal_events") or []))
STALL_UNITS = sorted([n for n in narr.values() if is_stall(n)],
                     key=lambda n: -(opp_index.get(n["unit_index"], {}).get("call_count", 0)))
DEMO = FUNNEL.get(DEMO_STAGE)
STAGE_ROWS = sum(len(v.get("sequence", [])) for v in sp.values())

# ---------- index ----------
def page_index():
    gates = [("Deals (distinct CRM records)", len(opps)),
             (f"Distinct deals ever at {DEMO_STAGE}" if DEMO_STAGE else "Distinct deals ever at demo", DEMO or 0),
             ("Stage-history rows", STAGE_ROWS),
             ("Transcripts indexed", len(transcripts))]
    g = "".join(f'<div class="stat"><div class="n">{v:,}</div><div class="l">{e(l)}</div></div>' for l, v in gates)
    tot_sig = sum(CORPUS_VERDICTS.values()) or 1
    vmix = "".join(f'<div class="stat"><div class="n">{CORPUS_VERDICTS.get(k,0):,}</div>'
                   f'<div class="l">{e(k)} signals ({round(100*CORPUS_VERDICTS.get(k,0)/tot_sig)}%)</div></div>'
                   for k in ["win", "partial", "miss", "neutral"])
    rung_order = cfg.stage_order or sorted(FUNNEL, key=lambda k: -FUNNEL[k])
    frows = "".join(f"<tr><td>{e(k)}</td><td class='num'>{FUNNEL.get(k,0):,}</td></tr>"
                    for k in rung_order if k in FUNNEL)
    cav = "".join(f"<li>{e(c)}</li>" for c in cfg.caveats)
    sl = e(STALL.lower())
    body = f"""
<p class="lead">This report reads what happened when a prospect put a problem, a cost, or a deadline on the table, and whether the rep made it the spine of the call or moved past it. The behaviour is scored per opportunity across its full call timeline. How the rep sold is kept apart from what happened to the deal.</p>

<h2>Verification gates</h2>
<p class="lead">These four counts are printed first so the data layer can be checked before any reading is trusted.</p>
<div class="grid g4">{g}</div>

<h2>The funnel and the {e(STALL)} problem</h2>
<div class="grid g2">
<div class="card"><h3>Distinct deals ever at each stage</h3>
<p class="meta">Stage history, distinct deals per rung. Not current-stage occupancy.</p>
<table><tr><th>Stage</th><th class="num">Deals</th></tr>{frows}</table></div>
<div>
<div class="grid g2">
<div class="stat"><div class="n">{STALL_COUNT:,}</div><div class="l">deals that ever {sl}</div></div>
<div class="stat"><div class="n">{STALL_WON}</div><div class="l">of those later won</div></div>
<div class="stat"><div class="n">{STALL_REC*100:.1f}%</div><div class="l">{e(STALL)} recovery rate</div></div>
<div class="stat"><div class="n">{len(STALL_UNITS)}</div><div class="l">{sl} opportunities with calls read</div></div>
</div>
<div class="card" style="margin-top:14px"><p>{e(STALL)} is where most of the pipeline comes to rest. Once a deal reaches it the deal almost never returns. The <a class="unit" href="stall-autopsy.html">{sl} autopsy</a> reads the calls behind these deals, and the <a class="unit" href="council.html">council</a> diagnoses the cause.</p></div>
</div></div>

<h2>What the calls show, in aggregate</h2>
<p class="lead">Across {len(narr)} opportunities, each prospect signal was judged win, partial, miss, or neutral. The mix is shown below.</p>
<div class="grid g4">{vmix}</div>

<h2>Mandatory caveats</h2>
<div class="card caveats"><ul>{cav}</ul></div>
"""
    return body

# ---------- shared unit card ----------
def unit_card(n, anchor=True):
    ui = n["unit_index"]; idx = opp_index.get(ui, {})
    crm = '<span class="badge crm">CRM</span>' if n.get("is_crm") else '<span class="badge nocrm">no CRM deal</span>'
    stallb = f'<span class="badge hold">{e(STALL)}</span>' if is_stall(n) else ""
    vc = Counter((x.get("verdict") or "").lower() for x in (n.get("signal_events") or []))
    mix = " ".join(f'{vbadge(k)}<span class="meta"> {vc.get(k,0)}</span>' for k in ["win", "partial", "miss", "neutral"] if vc.get(k))
    reps = "".join(f'<span class="tag">{e(r)}</span>' for r in (n.get("rep_names") or []))
    ft = n.get("followthrough") or {}
    events = "".join(render_event(x) for x in (n.get("signal_events") or []))
    aid = f' id="u{ui}"' if anchor else ""
    sn = stall_note(n)
    stall_block = f'<div class="col"><h4>Why it stalled</h4><p>{e(sn)}</p></div>' if sn else ""
    dis = f'<p class="meta"><b>Lens disagreement.</b> {e(n.get("lens_disagreements"))}</p>' if n.get("lens_disagreements") else ""
    flg = f'<p class="meta"><b>Provenance flag.</b> {e(n.get("attachment_flags"))}</p>' if n.get("attachment_flags") else ""
    return f"""<div class="card"{aid}>
<h3>{e(n.get("account") or n.get("company"))} {crm} {stallb}</h3>
<p class="meta">{idx.get("call_count",0)} call(s), {n.get("deal_count",0)} deal(s). Signals: {mix or "none recorded"}. Confidence {e(n.get("confidence"))}.</p>
<div>{reps}</div>
<div class="cols">
<div class="col craft"><h4>Craft (how the rep sold)</h4><p>{e(n.get("craft_read"))}</p></div>
<div class="col outcome"><h4>Outcome (what happened to the deal)</h4><p>{e(n.get("outcome_read"))}</p>
<p class="meta"><b>Current state.</b> {e(n.get("current_state"))}</p></div>
</div>
<div class="cols">
<div class="col"><h4>Follow-through</h4><p>{e(ft.get("summary"))}</p>
<p class="meta">Stage movement: {e(ft.get("stage_movement"))} {vbadge(ft.get("verdict"))}</p></div>
{stall_block}
</div>
{dis}{flg}
<h4 style="margin-top:14px">Signal-by-signal evidence</h4>
{events or '<p class="meta">No stakes-level signals were recorded for this opportunity.</p>'}
</div>"""

# ---------- stall autopsy ----------
def page_stall():
    sl = e(STALL.lower())
    cards = "".join(unit_card(n) for n in STALL_UNITS)
    body = f"""
<h2>{e(STALL)} autopsy</h2>
<p class="lead">{STALL_COUNT:,} deals have {sl} and {STALL_WON} later closed won, a recovery rate of {STALL_REC*100:.1f} percent. Below are the {len(STALL_UNITS)} {sl} opportunities whose calls were read, ordered by how many calls they contain. Each card keeps how the rep sold apart from what happened to the deal, and links every quote to its recording.</p>
{cards}
"""
    return body

# ---------- opportunities ----------
def page_opps():
    units = sorted(narr.values(), key=lambda n: (-(opp_index.get(n["unit_index"], {}).get("call_count", 0)),
                                                  n.get("account") or n.get("company")))
    cards = []
    for n in units:
        idx = opp_index.get(n["unit_index"], {})
        cls = ["crm" if n.get("is_crm") else "nocrm"]
        if is_stall(n): cls.append("hold")
        cls.append("multi" if idx.get("call_count", 0) >= 2 else "single")
        cards.append(f'<div data-cls="{" ".join(cls)}">{unit_card(n)}</div>')
    js = """
<script>
function flt(k,btn){var on=btn.classList.toggle('on');document.querySelectorAll('[data-cls]').forEach(function(d){
var s=window._f||(window._f={});s[k]=on?k:null;var show=Object.values(s).every(function(v){return !v||d.dataset.cls.split(' ').indexOf(v)>=0;});d.style.display=show?'':'none';});}
</script>"""
    body = f"""
<h2>All opportunities</h2>
<p class="lead">Every opportunity that had at least one customer call, {len(units)} in total. Filter by type. Opportunities with no call are not scored as selling and are excluded here.</p>
<div class="controls">
<button onclick="flt('hold',this)">{e(STALL)}-touching</button>
<button onclick="flt('crm',this)">CRM-matched</button>
<button onclick="flt('nocrm',this)">No CRM deal</button>
<button onclick="flt('multi',this)">Multi-call</button>
</div>
<p class="hint">Filters combine. Click again to clear a filter.</p>
{''.join(cards)}
{js}
"""
    return body

# ---------- per-rep dimension ----------
def page_reps():
    reps = [r for r in rollup.get("reps", []) if (r.get("moments_total") or 0) >= 1]
    listed = [r for r in reps if (r.get("moments_total") or 0) >= 10]
    rows = []
    for r in sorted(listed, key=lambda r: -(r["engaged_share"] or 0)):
        flags = " ".join(f'<span class="tag">{e(f)}</span>' for f in r.get("flags", []))
        su = r.get("stall_units", r.get("hold_units", 0))
        rows.append(f"""<tr>
<td><a class="unit" href="#r{e(r['rep']).replace(' ','_')}">{e(r['rep'])}</a></td>
<td class="num">{r['moments_total']}</td>
<td class="num">{int((r['engaged_share'] or 0)*100)}%</td>
<td class="num">{int((r['missed_share'] or 0)*100)}%</td>
<td class="num">{r['distinct_calls_with_signals']}</td>
<td class="num">{r['crm_deals_owned']}</td>
<td class="num">{su}</td>
<td>{flags}</td></tr>""")
    table = f"""<table>
<tr><th>Rep</th><th class="num">Signal moments</th><th class="num">Engaged</th><th class="num">Squandered</th>
<th class="num">Calls</th><th class="num">Deals owned</th><th class="num">{e(STALL)} units</th><th>Flags</th></tr>
{''.join(rows)}</table>"""
    cards = []
    for r in sorted(listed, key=lambda r: -(r["engaged_share"] or 0)):
        tot = r["moments_total"] or 1
        be = int(100*r["moments_engaged"]/tot); bw = int(100*r["moments_weak"]/tot); bm = 100-be-bw
        ft = r.get("followthrough") or {}
        ftxt = ", ".join(f"{e(k)} {v}" for k, v in ft.items()) or "n/a"
        su = r.get("stall_units", r.get("hold_units", 0))
        ex = []
        for tag, lst in [("Engaged a stake", r.get("example_engaged", [])),
                         ("Squandered a stake", r.get("example_missed", []))]:
            for s in lst[:1]:
                ex.append(f'<div class="evt"><div class="qlabel">{tag} ({e(s.get("response_class"))}) {readai(s.get("report_url"))}</div>'
                          f'<span class="verbatim prospect">{e(s.get("prospect_quote"))}</span>'
                          + (f'<span class="verbatim rep">{e(s.get("rep_quote"))}</span>' if s.get("rep_quote") else "") + "</div>")
        flags = " ".join(f'<span class="tag">{e(f)}</span>' for f in r.get("flags", []))
        rid = e(r['rep']).replace(' ', '_')
        cards.append(f"""<div class="card" id="r{rid}">
<h3>{e(r['rep'])}</h3>
<p class="meta">{r['distinct_calls_with_signals']} calls with stakes signals, {r['moments_total']} signal moments, {r['units_on']} opportunities ({su} touched {e(STALL)}). Owns {r['crm_deals_owned']} CRM deals. {flags}</p>
<div class="bar"><i class="e" style="width:{be}%"></i><i class="w" style="width:{bw}%"></i><i class="m" style="width:{bm}%"></i></div>
<p class="meta">{be}% engaged (made central, deepened, or locked a next step), {bw}% acknowledged only, {bm}% squandered (generic, talked past, deferred, or dropped). Follow-through verdicts across opportunities: {ftxt}.</p>
{''.join(ex)}
</div>""")
    method = e(rollup.get("method", ""))
    orphan = (rollup.get("totals", {}) or {}).get("orphan_moments_no_rep", 0)
    cons = rollup.get("name_consolidations", {}) or {}
    consrows = "".join(f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in cons.items() if v)
    body = f"""
<h2>Per-rep dimension</h2>
<p class="lead">This dimension aggregates by consolidated rep. The craft column (share of prospect signals the rep engaged) is kept apart from the outcome column (deals owned and how their opportunities resolved). A strong-craft rep on a deal that died for price or politics is not marked down.</p>
<div class="card"><p class="meta"><b>Method.</b> {method}</p>
<p class="meta">{orphan} signal moments came from in-room or speaker-labelled lines that could not be tied to one named rep; they are excluded from per-rep counts rather than guessed. Reps with fewer than 10 signal moments are omitted from the table.</p></div>
<h3>Roster ordered by signal engagement, strongest first</h3>
{table}
<h2>Rep detail</h2>
{''.join(cards)}
<h2>Name consolidation</h2>
<p class="lead">Every merge applied to reconcile transcript spellings and CRM owner names. Distinct people who share a first name were kept separate.</p>
<div class="card"><table><tr><th>Recorded as</th><th>Counted as</th></tr>{consrows}</table></div>
"""
    return body

# ---------- council ----------
def render_evidence_list(evs):
    out = []
    for ev in (evs or []):
        out.append(f'<div class="evt"><div class="qlabel">{e(ev.get("account"))} {readai(ev.get("report_url"))}</div>'
                   f'<span class="verbatim">{e(ev.get("quote"))}</span>'
                   f'<div class="rationale">{e(ev.get("what_it_shows"))}</div></div>')
    return "".join(out)

def render_claims(claims):
    out = []
    for c in (claims or []):
        out.append(f'<div class="card"><h3>{e(c.get("claim"))} <span class="badge neutral">{e(c.get("confidence"))}</span></h3>'
                   f'<p><b>Mechanism.</b> {e(c.get("mechanism"))}</p>{render_evidence_list(c.get("evidence"))}</div>')
    return "".join(out)

def seat_q1(s): return s.get("q1_stall_root_causes") or s.get("q1_hold_root_causes")

def page_council():
    if not council:
        return '<h2>Council diagnosis</h2><p class="lead">The council output is not yet available. Re-run the report generator once council_output.json exists.</p>'
    syn = council.get("synthesis") or {}
    seats = council.get("seats") or []
    q3 = syn.get("q3_solutioning_onus") or {}
    cfs = "".join(f'<div class="card"><h3>{e(c.get("archetype"))} <span class="badge neutral">{e(c.get("confidence"))}</span></h3>'
                  f'<p><b>The one change.</b> {e(c.get("one_change"))}</p>'
                  f'<p><b>Plausible effect.</b> {e(c.get("plausible_effect"))}</p>'
                  f'<p class="meta">Example: {e(c.get("example_account"))}</p></div>'
                  for c in (syn.get("q4_counterfactuals") or []))
    dis = "".join(f'<div class="card"><h3>{e(d.get("topic"))}</h3>'
                  + "".join(f'<p><b>{e(p.get("seat"))}.</b> {e(p.get("position"))}</p>' for p in (d.get("positions") or []))
                  + f'<p class="meta"><b>Resolution.</b> {e(d.get("my_call"))}</p></div>'
                  for d in (syn.get("seat_disagreements") or []))
    seatblocks = []
    for s in seats:
        q3s = s.get("q3_solutioning_onus") or {}
        seatblocks.append(f"""<div class="card"><h3>{e(s.get("seat"))}</h3>
<p class="meta"><b>Onus of solutioning.</b> {e(q3s.get("falls_on"))}. Who is thinking: {e(q3s.get("who_is_thinking"))}. {e(q3s.get("reasoning"))}</p>
<p class="meta"><b>Seat caveats.</b> {e(s.get("seat_caveats"))}</p>
<details><summary class="readai">Root causes and gaps from this seat</summary>
<h4>Why deals reach {e(STALL)}</h4>{render_claims(seat_q1(s))}
<h4>Systematic gaps</h4>{render_claims(s.get("q2_systematic_gaps"))}</details></div>""")
    body = f"""
<h2>Council diagnosis</h2>
<p class="lead">Four consultant seats read the opportunity narratives, the funnel, and the {e(STALL.lower())} pile independently and blind to each other. A synthesis seat then reconciled them and was told to show disagreement rather than average it. Confidence overall: {e(syn.get("confidence_overall"))}.</p>
<div class="card" style="border-left:4px solid var(--accent)"><h3>Bottom line</h3><p>{e(syn.get("headline_diagnosis"))}</p></div>

<h2>1. Why most deals end up {e(STALL.lower())}</h2>
{render_claims(syn.get("q1_stall_root_causes") or syn.get("q1_hold_root_causes"))}

<h2>2. What reps are systematically not doing</h2>
{render_claims(syn.get("q2_systematic_gaps"))}

<h2>3. Where the onus of solutioning falls</h2>
<div class="card"><h3>{e(q3.get("falls_on"))}</h3>
<p><b>Who is doing the thinking.</b> {e(q3.get("who_is_thinking"))}</p>
<p>{e(q3.get("reasoning"))}</p>{render_evidence_list(q3.get("evidence"))}</div>

<h2>4. Counterfactuals by stalled-deal archetype</h2>
{cfs}

<h2>Where the seats disagreed</h2>
{dis or '<p class="lead">The synthesis recorded no material disagreement between seats.</p>'}

<h2>Seat appendix</h2>
<p class="lead">Each seat's own read, with its caveats.</p>
{''.join(seatblocks)}
"""
    return body

# ---------- run ----------
if __name__ == "__main__":
    paths = []
    paths.append(write("index.html", f"{ORG} analysis: overview", page_index()))
    paths.append(write("council.html", "Council diagnosis", page_council()))
    paths.append(write("stall-autopsy.html", f"{STALL} autopsy", page_stall()))
    paths.append(write("opportunities.html", "Opportunities", page_opps()))
    paths.append(write("reps.html", "Per-rep dimension", page_reps()))
    print("=" * 64); print("PHASE 8 REPORT"); print("=" * 64)
    for p in paths:
        print(f"  {os.path.getsize(p)//1024:4} KB  {p}")
    print(f"council wired: {bool(council)}")
    print("=" * 64)
