#!/usr/bin/env python3
"""Phase 6 per-rep roll-up. Plumbing only, no judgment about call content.

Aggregate the four-lens signal reads by consolidated rep to produce a signal-response profile (the
CRAFT dimension: who engaged the stakes a prospect put on the table), kept separate from deal
ownership (the OUTCOME dimension, from CRM). Name consolidation is conservative and fully printed so
a human can audit every merge. Follow-through is attributed at the unit level and flagged shared
when a unit had multiple reps.

Reads:  analysis/lens_merged_by_call.json, analysis/customer_calls.json,
        analysis/owner_deal_counts.json, analysis/syn_out/unit_*.json, analysis/opp_index.json
Writes: analysis/rep_rollup.json
"""
import os, sys, glob, json, re
from collections import defaultdict, Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import audit  # noqa: E402

ENGAGED = {"central", "deepened", "next_step_secured"}
WEAK = {"acknowledged_only"}
BUCKET_RANK = {"missed": 0, "weak": 1, "engaged": 2}  # tie-break picks the lower (more conservative)
ROLE_WORDS = r"rep|reps|sales|ae|sdr|bdr|account executive|presales|se|host|seller"

def bucket(rc):
    rc = (rc or "").strip().lower()
    if rc in ENGAGED: return "engaged"
    if rc in WEAK: return "weak"
    return "missed"

def main():
    cfg = audit.load()
    lens_by_call = audit.read_json(cfg.analysis("lens_merged_by_call.json"), {}) or {}
    cust = audit.read_json(cfg.analysis("customer_calls.json"), []) or []
    owners = dict(audit.read_json(cfg.analysis("owner_deal_counts.json"), []) or [])
    name_fixes = cfg.name_fixes
    org_token = re.escape((cfg.org_name or "").split()[0]) if cfg.org_name else ""

    # trailing role/org parenthetical, e.g. "(Acme rep)" or "(sales)"
    tail_paren = re.compile(rf"\s*\((?:[^)]*\b(?:{ROLE_WORDS}{('|' + org_token) if org_token else ''})\b[^)]*)\)\s*$", re.I)

    def clean(name):
        name = re.sub(r"\s+", " ", (name or "").strip())
        name = tail_paren.sub("", name)
        name = re.sub(r"(?<=[A-Za-z])\d+\b", "", name)  # transcription suffix "Singh1" -> "Singh"
        name = re.sub(r"\s+", " ", name).strip()
        return name_fixes.get(name, name)

    def is_full(name):
        toks = name.split()
        return len(toks) >= 2 and len(toks[-1].strip(".")) >= 2

    participant_counts = Counter()
    for c in cust:
        for r in (c.get("rep_participants") or []):
            participant_counts[clean(r)] += 1

    raw_pool = {n for n in participant_counts if is_full(n)} | {clean(o) for o in owners if is_full(clean(o))}
    groups = defaultdict(list)
    for n in raw_pool:
        t = n.split()
        groups[(t[0].lower(), t[-1].lower())].append(n)
    pool_rep, identity_pool = {}, set()
    for key, names in groups.items():
        rep = min(names, key=lambda s: (len(s.split()), len(s)))
        identity_pool.add(rep)
        for n in names:
            pool_rep[n] = rep

    def base_resolve(name):
        name = clean(name)
        if not name:
            return ""
        if name in pool_rep:
            return pool_rep[name]
        toks = name.split()
        first = toks[0].lower()
        if len(toks) == 1:
            cands = {p for p in identity_pool if p.split()[0].lower() == first}
            return next(iter(cands)) if len(cands) == 1 else ""
        if len(toks) == 2 and len(toks[1].strip(".")) == 1:
            init = toks[1].strip(".").lower()
            cands = {p for p in identity_pool
                     if p.split()[0].lower() == first and p.split()[-1][:1].lower() == init}
            return next(iter(cands)) if len(cands) == 1 else ""
        return ""

    ROOMY = re.compile(r"(?i)conference room|meeting room|speaker\s*\d")

    def canon(name):
        name = clean(name)
        if not name:
            return ""
        direct = base_resolve(name)
        if direct:
            return direct
        if ROOMY.search(name):
            cands = [name.split("/")[0]] + re.findall(r"\(([^)]+)\)", name)
            hits = {r for c in cands for r in [base_resolve(c)] if r}
            return next(iter(hits)) if len(hits) == 1 else ""
        return name

    roster_full = identity_pool
    consolidation = {}
    for nm in set(participant_counts.keys()):
        c = canon(nm)
        if c != nm:
            consolidation[nm] = c

    moments = defaultdict(lambda: {"reps": Counter(), "buckets": Counter(), "classes": Counter()})
    raw_obs_by_rep = defaultdict(Counter)
    unmatched_obs = Counter()
    examples = defaultdict(lambda: {"engaged": [], "missed": []})

    for call, lenses in lens_by_call.items():
        for lk, v in lenses.items():
            if not isinstance(v, dict):
                continue
            url = v.get("report_url", "")
            for s in (v.get("signals") or []):
                ts = (s.get("timestamp") or "").strip()
                rn = canon(s.get("rep_name"))
                rc = (s.get("response_class") or "").strip().lower()
                key = (call, ts)
                if rn:
                    moments[key]["reps"][rn] += 1
                moments[key]["buckets"][bucket(rc)] += 1
                moments[key]["classes"][rc] += 1
                if rn:
                    raw_obs_by_rep[rn][rc] += 1
                    pq = (s.get("prospect_quote") or "").strip()
                    rq = (s.get("rep_response_quote") or "").strip()
                    b = bucket(rc)
                    if b == "engaged" and pq and rq:
                        examples[rn]["engaged"].append({"call_id": call, "report_url": url, "timestamp": ts,
                            "prospect_quote": pq, "rep_quote": rq, "response_class": rc, "lens": lk})
                    elif b == "missed" and pq:
                        examples[rn]["missed"].append({"call_id": call, "report_url": url, "timestamp": ts,
                            "prospect_quote": pq, "rep_quote": rq, "response_class": rc, "lens": lk})
                else:
                    unmatched_obs[rc] += 1

    for rn, ex in examples.items():
        ex["engaged"] = sorted(ex["engaged"], key=lambda e: -(len(e["prospect_quote"]) + len(e["rep_quote"])))[:2]
        ex["missed"] = sorted(ex["missed"], key=lambda e: -len(e["prospect_quote"]))[:2]

    rep_moments = defaultdict(lambda: {"engaged": 0, "weak": 0, "missed": 0, "calls": set()})
    orphan_moments = 0
    for (call, ts), m in moments.items():
        if not m["reps"]:
            orphan_moments += 1
            continue
        rep = m["reps"].most_common(1)[0][0]
        top = m["buckets"].most_common()
        best_n = top[0][1]
        tied = [b for b, n in top if n == best_n]
        cons = min(tied, key=lambda b: BUCKET_RANK[b])
        rep_moments[rep][cons] += 1
        rep_moments[rep]["calls"].add(call)

    rep_ft = defaultdict(lambda: {"verdicts": Counter(), "units": [], "stall_units": 0,
                                  "shared_units": 0, "solo_units": 0})
    for fp in sorted(glob.glob(cfg.analysis("syn_out/unit_*.json"))):
        n = json.load(open(fp))
        reps = sorted(set(r for r in (canon(r) for r in (n.get("rep_names") or []) if r and r.strip()) if r))
        ft = (n.get("followthrough") or {})
        verdict = (ft.get("verdict") or "").strip().lower() or "unstated"
        is_stall = bool(n.get("any_stall") if n.get("any_stall") is not None else n.get("any_hold"))
        shared = len(reps) > 1
        for r in reps:
            rf = rep_ft[r]
            rf["verdicts"][verdict] += 1
            rf["units"].append({"unit_index": n.get("unit_index"), "account": n.get("account") or n.get("company"),
                                "verdict": verdict, "any_stall": is_stall, "shared": shared})
            if is_stall: rf["stall_units"] += 1
            if shared: rf["shared_units"] += 1
            else: rf["solo_units"] += 1

    all_reps = set(rep_moments) | set(rep_ft) | {canon(o) for o in owners}
    records = []
    for rep in sorted(all_reps):
        mm = rep_moments.get(rep, {"engaged": 0, "weak": 0, "missed": 0, "calls": set()})
        tot = mm["engaged"] + mm["weak"] + mm["missed"]
        rf = rep_ft.get(rep)
        owned = sum(cnt for onm, cnt in owners.items() if canon(onm) == rep)
        rec = {
            "rep": rep,
            "on_calls": participant_counts.get(rep, 0) or sum(participant_counts[p] for p in participant_counts if canon(p) == rep),
            "moments_total": tot, "moments_engaged": mm["engaged"], "moments_weak": mm["weak"],
            "moments_missed": mm["missed"],
            "engaged_share": round(mm["engaged"] / tot, 3) if tot else None,
            "missed_share": round(mm["missed"] / tot, 3) if tot else None,
            "distinct_calls_with_signals": len(mm["calls"]),
            "raw_class_distribution": dict(raw_obs_by_rep.get(rep, {})),
            "crm_deals_owned": owned,
            "followthrough": (dict(rf["verdicts"]) if rf else {}),
            "units_on": (len(rf["units"]) if rf else 0),
            "stall_units": (rf["stall_units"] if rf else 0),
            "shared_units": (rf["shared_units"] if rf else 0),
            "solo_units": (rf["solo_units"] if rf else 0),
            "example_engaged": examples.get(rep, {}).get("engaged", []),
            "example_missed": examples.get(rep, {}).get("missed", []),
        }
        flags = []
        if tot and tot < 15: flags.append("low_signal_volume")
        if rec["on_calls"] == 0 and tot > 0: flags.append("signals_without_call_participant_record")
        if owned > 0 and tot == 0: flags.append("owns_deals_no_call_signals")
        if rec["on_calls"] > 0 and owned == 0: flags.append("runs_calls_not_deal_owner")
        rec["flags"] = flags
        records.append(rec)

    records.sort(key=lambda r: (-(r["moments_total"]), r["rep"]))

    report = {
        "method": ("Signals from the lenses deduped to (call,timestamp) moments; each moment attributed "
                   "to its modal rep and a conservative consensus engagement bucket (ties resolve to the "
                   "weaker class). Craft (signal engagement) is reported separately from outcome (CRM "
                   "ownership and unit follow-through). Names consolidated conservatively; every merge listed."),
        "buckets": {"engaged": sorted(ENGAGED), "weak": sorted(WEAK),
                    "missed": ["generic", "talked_past", "deferred", "dropped"]},
        "totals": {"distinct_reps_reported": len(records), "roster_full_names": len(roster_full),
                   "total_moments": sum(r["moments_total"] for r in records),
                   "orphan_moments_no_rep": orphan_moments,
                   "unmatched_signal_observations": dict(unmatched_obs)},
        "name_consolidations": consolidation,
        "reps": records,
    }
    audit.write_json(cfg.analysis("rep_rollup.json"), report)

    print("=" * 70); print("PHASE 6 PER-REP ROLL-UP"); print("=" * 70)
    print(f"distinct reps reported : {len(records)}")
    print(f"roster full names      : {len(roster_full)}")
    print(f"total deduped moments  : {report['totals']['total_moments']}")
    print(f"orphan moments (no rep): {orphan_moments}")
    print(f"name consolidations    : {len(consolidation)}")
    print("\ntop reps by signal-moment volume (engaged% | missed% | calls | deals owned | flags):")
    print(f"  {'rep':28} {'mom':>4} {'eng%':>5} {'miss%':>6} {'calls':>5} {'deals':>5}  flags")
    for r in records[:24]:
        e = f"{r['engaged_share'] * 100:.0f}" if r["engaged_share"] is not None else "-"
        m = f"{r['missed_share'] * 100:.0f}" if r["missed_share"] is not None else "-"
        print(f"  {r['rep'][:28]:28} {r['moments_total']:>4} {e:>5} {m:>6} "
              f"{r['distinct_calls_with_signals']:>5} {r['crm_deals_owned']:>5}  {','.join(r['flags'])}")
    print("=" * 70); print("rep_rollup.json written")

if __name__ == "__main__":
    main()
