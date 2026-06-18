#!/usr/bin/env python3
"""Phase 5 council digest. Plumbing only, no new judgment about call content.

Consolidate the per-opportunity narratives + funnel + stall pile + rep craft spread into ONE
reading file each council seat reads. Stall-touching and multi-call units carry full autopsy detail
(stall_note, craft vs outcome, follow-through, and the most diagnostic signal events with verbatim
quotes + recording links). Single-call non-stall units carry a one-line summary so coverage is total
without bloating the file. Everything the council cites traces back to a recording.

Reads:  analysis/opp_index.json, analysis/funnel_and_hold.json, analysis/rep_rollup.json,
        analysis/syn_out/unit_*.json
Writes: analysis/council_digest.json
"""
import os, sys, glob, json
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import audit  # noqa: E402

def fnl(funnel, *keys):
    for k in keys:
        if k in funnel:
            return funnel[k]
    return None

def main():
    cfg = audit.load()
    opp_index = {i["unit_index"]: i for i in (audit.read_json(cfg.analysis("opp_index.json"), []) or [])}
    funnel = audit.read_json(cfg.analysis("funnel_and_hold.json"), {}) or {}
    rollup = audit.read_json(cfg.analysis("rep_rollup.json"), {}) or {}

    narr = {}
    for fp in sorted(glob.glob(cfg.analysis("syn_out/unit_*.json"))):
        n = json.load(open(fp))
        narr[n["unit_index"]] = n

    corpus_verdicts = Counter()
    unit_mix = {}
    for ui, n in narr.items():
        vc = Counter((e.get("verdict") or "").strip().lower() for e in (n.get("signal_events") or []))
        unit_mix[ui] = dict(vc)
        corpus_verdicts.update(vc)

    def any_stall(n):
        return bool(n.get("any_stall") if n.get("any_stall") is not None else n.get("any_hold"))

    def stall_note(n):
        return n.get("stall_note") or n.get("hold_note") or ""

    def diagnostic_events(n, cap_miss=4, cap_other=2):
        evs = n.get("signal_events") or []
        misses = [e for e in evs if (e.get("verdict") or "").lower() == "miss"]
        others = [e for e in evs if (e.get("verdict") or "").lower() in ("win", "partial")]
        out = []
        for e in misses[:cap_miss] + others[:cap_other]:
            out.append({"verdict": e.get("verdict"), "datetime": e.get("datetime", ""),
                        "prospect_quote": (e.get("prospect_quote") or "")[:300],
                        "rep_quote": (e.get("rep_quote") or "")[:300],
                        "rationale": (e.get("rationale") or "")[:220],
                        "report_url": e.get("report_url", ""), "call_id": e.get("call_id", "")})
        return out

    full_units, stall_units, line_units = [], [], []
    for ui in sorted(narr):
        n = narr[ui]
        idx = opp_index.get(ui, {})
        is_stall = any_stall(n)
        is_multi = (idx.get("call_count", 0) or 0) >= 2
        base = {"unit_index": ui, "account": n.get("account") or n.get("company"),
                "is_crm": n.get("is_crm"), "deal_count": n.get("deal_count"),
                "call_count": idx.get("call_count", 0), "reps": n.get("rep_names", []),
                "verdict_mix": unit_mix.get(ui, {}), "confidence": n.get("confidence", "")}
        if is_stall or is_multi:
            rec = {**base, "stall_note": stall_note(n), "current_state": n.get("current_state", ""),
                   "craft_read": n.get("craft_read", ""), "outcome_read": n.get("outcome_read", ""),
                   "followthrough": n.get("followthrough", {}),
                   "lens_disagreements": n.get("lens_disagreements", ""),
                   "attachment_flags": n.get("attachment_flags", ""),
                   "signal_events": diagnostic_events(n)}
            (stall_units if is_stall else full_units).append(rec)
        else:
            line_units.append({"unit_index": ui, "account": base["account"], "is_crm": base["is_crm"],
                               "verdict_mix": unit_mix.get(ui, {}),
                               "followthrough_verdict": (n.get("followthrough", {}) or {}).get("verdict", "")})

    reps_vol = [r for r in rollup.get("reps", []) if (r.get("moments_total") or 0) >= 20]
    reps_vol_sorted = sorted(reps_vol, key=lambda r: (r["engaged_share"] if r["engaged_share"] is not None else 0))
    craft_spread = [{"rep": r["rep"], "moments": r["moments_total"], "engaged_share": r["engaged_share"],
                     "missed_share": r["missed_share"], "calls": r["distinct_calls_with_signals"],
                     "deals_owned": r["crm_deals_owned"], "followthrough": r["followthrough"],
                     "stall_units": r.get("stall_units", r.get("hold_units", 0)), "flags": r["flags"]}
                    for r in reps_vol_sorted]

    digest = {
        "stall_label": cfg.stall_label,
        "corpus_overview": {
            "funnel_distinct_deals_ever_at_stage": fnl(funnel, "funnel_distinct_deals_ever_at_stage") or {},
            "stall_pile_count": fnl(funnel, "stall_pile_count", "hold_pile_count"),
            "stall_then_won_count": fnl(funnel, "stall_then_won_count", "hold_then_won_count"),
            "stall_recovery_rate": fnl(funnel, "stall_recovery_rate", "hold_recovery_rate"),
            "total_units_analysed": len(narr),
            "stall_touching_units": len(stall_units),
            "multi_call_nonstall_units": len(full_units),
            "single_call_summary_units": len(line_units),
            "signal_event_verdict_distribution": dict(corpus_verdicts),
            "rep_craft_method": rollup.get("method", ""),
            "rep_roster_orphan_moments": (rollup.get("totals", {}) or {}).get("orphan_moments_no_rep", 0),
        },
        "rep_craft_spread_weakest_to_strongest": craft_spread,
        "stall_touching_units_full_detail": stall_units,
        "multi_call_nonstall_units_full_detail": full_units,
        "single_call_nonstall_units_aggregate": {
            "count": len(line_units),
            "verdict_mix_total": dict(sum((Counter(u["verdict_mix"]) for u in line_units), Counter())),
            "followthrough_verdict_distribution": dict(Counter(u["followthrough_verdict"] or "unstated" for u in line_units)),
            "note": "Single-call non-stall opportunities. Listed by index+account+verdict mix only; "
                    "open syn_out/unit_NNN.json for any one you want to cite.",
            "units": line_units,
        },
    }
    audit.write_json(cfg.analysis("council_digest.json"), digest)

    size = os.path.getsize(cfg.analysis("council_digest.json"))
    print("=" * 64); print("PHASE 5 COUNCIL DIGEST"); print("=" * 64)
    print(f"units total              : {len(narr)}")
    print(f"  stall-touching (full)  : {len(stall_units)}")
    print(f"  multi-call non-stall   : {len(full_units)}")
    print(f"  single-call summaries  : {len(line_units)}")
    print(f"corpus verdict mix       : {dict(corpus_verdicts)}")
    print(f"rep craft spread (>=20 moments): {len(craft_spread)} reps")
    if craft_spread:
        fmt = lambda rs: ", ".join("{} {}%".format(r["rep"], int((r["engaged_share"] or 0) * 100)) for r in rs)
        print("  weakest 3:   " + fmt(craft_spread[:3]))
        print("  strongest 3: " + fmt(craft_spread[-3:]))
    print(f"digest size              : {size / 1024:.0f} KB -> council_digest.json")
    print("=" * 64)

if __name__ == "__main__":
    main()
