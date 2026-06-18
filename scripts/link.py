#!/usr/bin/env python3
"""Phase 2 link. Canonical -> join/funnel/units. PLUMBING ONLY, no judgment about call content.

From canonical/deals.json + canonical/transcripts.json this builds:
    analysis/stage_paths.json        per deal: ordered stage sequence from stage_history
    analysis/funnel_and_hold.json    distinct deals ever at each stage + the stall pile and recovery
    analysis/owner_deal_counts.json  raw CRM owner -> deal count (names consolidated later in rollup)
    analysis/opp_index.json          one record per opportunity unit (account-grouped calls + deals)
    analysis/customer_calls.json     per call: company, recording url, rep/prospect participants
    analysis/call_final_states.json  per call: its resolved unit + CRM match

STALL DETECTION (auto-detect + confirm). If config.stalled_definition.stage_names is empty or
derived_from is 'auto', this script computes the biggest funnel leak (the non-terminal stage the
most deals enter and never win) and uses it, printing the full leak table so the operator can
confirm or override in config.json. If stage_names is set, those stages are used verbatim.

Calls are joined to deals by account name (normalized). A call with no CRM-account match becomes a
company-keyed unit and is still read; it is never dropped. No call is filtered by type or keyword:
the number of calls handed to the lens reads equals the number of canonical transcripts.
"""
import os, sys, datetime
from collections import defaultdict, Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import audit  # noqa: E402

def build_stage_paths(deals):
    paths = {}
    stage_ever = defaultdict(set)
    for d in deals:
        did = d["deal_id"]
        hist = sorted(d.get("stage_history") or [], key=lambda r: r.get("entered_at", ""))
        seq = [r["stage"] for r in hist if r.get("stage")]
        if not seq and d.get("current_stage"):
            seq = [d["current_stage"]]
        paths[did] = {"sequence": seq, "rows": hist,
                      "current_or_terminal": seq[-1] if seq else d.get("current_stage", "")}
        for s in set(seq):
            stage_ever[s].add(did)
    return paths, stage_ever

def won_stages(cfg):
    return {raw for raw, cls in cfg.stage_map.items() if cls == "won"}

def terminal_stages(cfg):
    return {raw for raw, cls in cfg.stage_map.items() if cls in ("won", "lost")}

def auto_detect_stall(cfg, paths, stage_ever):
    """The stall stage = the non-terminal stage with the most deals that entered it and never won.
    Returns (chosen_stage_names, leak_table)."""
    won = won_stages(cfg)
    term = terminal_stages(cfg)
    leak = []
    for stage, ids in stage_ever.items():
        if stage in term:
            continue
        ever = len(ids)
        won_after = sum(1 for did in ids if any(s in won for s in paths[did]["sequence"]))
        leaked = ever - won_after
        leak.append({"stage": stage, "deals_ever": ever, "later_won": won_after,
                     "leaked": leaked, "recovery": round(won_after / ever, 4) if ever else 0.0})
    leak.sort(key=lambda r: (-r["leaked"], r["recovery"]))
    chosen = [leak[0]["stage"]] if leak else []
    return chosen, leak

def compute_stall_pile(cfg, paths, stall_stages):
    won = won_stages(cfg)
    sd = cfg.stalled_definition
    inactivity = sd.get("inactivity_days")
    as_of = _parse_date(cfg.as_of_date)
    term = terminal_stages(cfg)
    pile, then_won = set(), set()
    for did, p in paths.items():
        seq = p["sequence"]
        is_stall = any(s in stall_stages for s in seq)
        if not is_stall and inactivity and as_of and seq and seq[-1] not in term:
            last_when = _parse_date((p["rows"][-1].get("entered_at") if p["rows"] else "") or "")
            if last_when and (as_of - last_when).days >= int(inactivity):
                is_stall = True
        if is_stall:
            pile.add(did)
            if any(s in won for s in seq):
                then_won.add(did)
    return pile, then_won

def _parse_date(s):
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.datetime.strptime(s.strip()[:len(fmt) + 4].strip(), fmt)
        except ValueError:
            continue
    try:
        return datetime.datetime.fromisoformat(s.strip()[:19])
    except ValueError:
        return None

def build_units(cfg, deals, transcripts):
    deals_by_acct = defaultdict(list)
    for d in deals:
        deals_by_acct[audit.norm(d.get("account"))].append(d["deal_id"])
    # optional judgment overlay: {call_id: company} a model wrote for calls with no account hint
    overlay = audit.read_json(cfg.analysis("call_company.json"), {}) or {}

    units = defaultdict(lambda: {"account": "", "company": "", "is_crm": False,
                                 "deal_ids": set(), "calls": []})
    customer_calls, final_states = [], []
    for t in transcripts:
        cid = t["call_id"]
        company = (overlay.get(cid) or t.get("account") or t.get("title") or cid).strip()
        acct_norm = audit.norm(company)
        matched = deals_by_acct.get(acct_norm, [])
        is_crm = bool(matched)
        reps = [p["name"] for p in (t.get("participants") or []) if p.get("side") == "rep"]
        prospects = [p["name"] for p in (t.get("participants") or []) if p.get("side") == "prospect"]
        if is_crm:
            account = next((d["account"] for d in deals if d["deal_id"] == matched[0]), company)
            key = "ACCT::" + acct_norm
        else:
            account = ""
            key = "NOCRM::" + (acct_norm or cid)
        cc = {"file": cid, "meeting_id": cid, "report_url": t.get("recording_url", ""),
              "company": company, "datetime": t.get("datetime", ""),
              "rep_participants": reps, "prospect_participants": prospects,
              "call_type": "", "crm_join": "account-exact" if is_crm else "none",
              "crm_deal_candidates": matched}
        customer_calls.append(cc)
        final_states.append({"file": cid, "is_crm": is_crm, "account": account,
                             "company": company, "deal_ids": matched, "unit": key})
        u = units[key]
        u["is_crm"] = u["is_crm"] or is_crm
        u["account"] = u["account"] or account
        u["company"] = u["company"] or company
        for rid in matched:
            u["deal_ids"].add(rid)
        u["calls"].append(cc)
    return units, customer_calls, final_states

def main():
    cfg = audit.load()
    cfg.ensure_dirs()
    deals = audit.read_json(cfg.canonical("deals.json"), []) or []
    transcripts = audit.read_json(cfg.canonical("transcripts.json"), []) or []
    print("=" * 70); print("PHASE 2 LINK  (join + funnel + stall detection)"); print("=" * 70)

    paths, stage_ever = build_stage_paths(deals)
    audit.write_json(cfg.analysis("stage_paths.json"), paths)

    # --- stall stage selection ---
    sd = cfg.stalled_definition
    auto_stages, leak_table = auto_detect_stall(cfg, paths, stage_ever)
    if sd.get("stage_names") and sd.get("derived_from") != "auto":
        stall_stages = set(sd["stage_names"])
        chosen_via = "config"
    else:
        stall_stages = set(auto_stages)
        chosen_via = "auto-detected (biggest funnel leak)"

    pile, then_won = compute_stall_pile(cfg, paths, stall_stages)
    funnel = {s: len(ids) for s, ids in stage_ever.items()}
    audit.write_json(cfg.analysis("funnel_and_hold.json"), {
        "funnel_distinct_deals_ever_at_stage": funnel,
        "stall_stage_names": sorted(stall_stages),
        "stall_chosen_via": chosen_via,
        "stall_leak_table": leak_table,
        "stall_pile_count": len(pile),
        "stall_then_won_count": len(then_won),
        "stall_recovery_rate": round(len(then_won) / len(pile), 4) if pile else None,
        "stall_pile_ids": sorted(pile),
        # legacy aliases so any older reader still resolves
        "hold_pile_count": len(pile), "hold_then_won_count": len(then_won),
        "hold_recovery_rate": round(len(then_won) / len(pile), 4) if pile else None,
        "hold_pile_ids": sorted(pile),
    })

    owner_counts = Counter((d.get("owner") or "").strip() for d in deals if (d.get("owner") or "").strip())
    audit.write_json(cfg.analysis("owner_deal_counts.json"), owner_counts.most_common())

    units, customer_calls, final_states = build_units(cfg, deals, transcripts)
    audit.write_json(cfg.analysis("customer_calls.json"), customer_calls)
    audit.write_json(cfg.analysis("call_final_states.json"), final_states)

    index, n = [], 0
    deals_by_id = {d["deal_id"]: d for d in deals}
    for key, u in sorted(units.items(), key=lambda kv: (-len(kv[1]["calls"]), kv[0])):
        dids = sorted(u["deal_ids"])
        any_stall = any(did in pile for did in dids)
        index.append({"unit_index": n, "unit_key": key,
                      "account": u["account"], "company": u["company"], "is_crm": u["is_crm"],
                      "deal_count": len(dids), "deal_ids": dids,
                      "any_stall": any_stall, "any_hold": any_stall,
                      "call_count": len(u["calls"]),
                      "call_ids": [c["file"] for c in u["calls"]]})
        n += 1
    audit.write_json(cfg.analysis("opp_index.json"), index)

    matched_calls = sum(1 for s in final_states if s["is_crm"])
    print(f"CRM deals                  : {len(deals)}")
    print(f"stall stage(s)             : {sorted(stall_stages)}  [{chosen_via}]")
    print(f"stall pile                 : {len(pile)} deals; recovery "
          f"{(len(then_won) / len(pile) * 100):.1f}% ({len(then_won)} later won)" if pile else
          "stall pile                 : 0 deals")
    print(f"customer calls             : {len(transcripts)}")
    print(f"  joined to a CRM account  : {matched_calls}")
    print(f"  company-only (no CRM)    : {len(transcripts) - matched_calls}")
    print(f"opportunity units          : {n}  (touching stall: {sum(1 for i in index if i['any_stall'])})")
    print("\nfunnel leak table (confirm the stall stage, override in config.stalled_definition.stage_names):")
    print(f"  {'stage':40} {'ever':>6} {'won':>5} {'leaked':>7} {'recov':>6}")
    for r in leak_table[:12]:
        mark = "  <- chosen" if r["stage"] in stall_stages else ""
        print(f"  {r['stage'][:40]:40} {r['deals_ever']:>6} {r['later_won']:>5} "
              f"{r['leaked']:>7} {r['recovery'] * 100:>5.0f}%{mark}")
    print("=" * 70)
    print(f"analysis artifacts written to {cfg.analysis()}")

if __name__ == "__main__":
    main()
