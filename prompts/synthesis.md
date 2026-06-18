# Phase 4 — per-opportunity synthesis

For each opportunity unit in `analysis/opp_index.json` that has at least one call, a model stitches
the four lens reads across the unit's call timeline into ONE deal-centric narrative, and writes it
to `analysis/syn_out/unit_NNN.json` (NNN = `unit_index`, zero-padded to 3). Opportunities with no
call get a CRM-only line and are marked transcript-uncovered, never scored as bad selling.

The behavior under study (state it to the model): when a prospect states what they want to change
and what it costs them, does the rep make it the spine of the call, deepen it (why it matters, who
feels it, what it costs), and lock a concrete next step, or stay generic, talk past it, or defer it
to a follow-up that never happens?

Placeholders: `{ORG_NAME}`, `{PRODUCT_ONELINER}`, `{STALL_LABEL}` (from `config.terminology`).

## Inputs the model reads for each unit

- The unit's CRM deals from `canonical/deals.json` (with `stage_history`, `outcome`, `stalled`,
  `next_step`, qualification fill) joined via `opp_index`.
- Every call in the unit with its four lens reads from `analysis/lens_merged_by_call.json` (each
  lens carrying verbatim signals and rep moves with timestamps and the `report_url`).

## The narrative object to WRITE (one per unit)

```
{
  "unit_index": 0, "unit_key": "", "account": "", "company": "",
  "is_crm": true/false, "deal_count": 0, "any_stall": true/false,
  "rep_names": ["consolidated reps across this unit's calls"],
  "signal_events": [{
    "call_id": "", "datetime": "", "report_url": "copied from the call",
    "prospect_quote": "VERBATIM, copied exactly from a lens signal",
    "rep_quote": "VERBATIM rep response or rep-initiated move, or '' if none",
    "verdict": "win | miss | partial | neutral",
    "rationale": "one or two plain sentences on why win or miss",
    "lenses_saw": ["which of inductive/four/open/gap recorded this moment"]
  }],
  "followthrough": {
    "summary": "did promised next steps happen across calls",
    "stage_movement": "what the CRM stage_history shows",
    "verdict": "happened | partial | did_not_happen | unstated"
  },
  "current_state": "where the opportunity stands now, plain",
  "stall_note": "if any_stall, what the calls suggest about why it stalled; else ''",
  "lens_disagreements": "where the lenses disagree on whether the rep engaged, stated not averaged; else ''",
  "craft_read": "quality of the rep's selling on this axis, SEPARATE from outcome",
  "outcome_read": "the deal's stage / terminal status, SEPARATE from craft",
  "attachment_flags": "note any call whose company disagrees with this account, or low match confidence; else ''",
  "confidence": "high | medium | low"
}
```

## Hard rules

- Work ONLY from the lens reads. Do NOT re-read transcripts. Every quote must already appear
  verbatim in a lens read (`signals[].prospect_quote`, `signals[].rep_response_quote`, or
  `rep_initiated_moves[].rep_quote`). Never invent or paraphrase a quote.
- Every `signal_event` must carry the `report_url` from its call so each claim traces to the recording.
- Keep `craft_read` and `outcome_read` genuinely separate. A strong rep on a deal that died for
  price, timing, or politics is NOT marked down on craft.
- A deferral with no later follow-up is a **miss**, not neutral. Check `stage_history` for whether
  the deal actually moved.
- No sycophancy, no filler. Plain declarative sentences. Avoid em dashes, the "not X but Y"
  construction, and the words delve, underscore, showcase, pivotal, crucial, leverage, robust,
  seamless, landscape.
- If the rep never engaged the prospect's cost/value/urgency anywhere in this unit, say so plainly
  and set most verdicts to miss with a short explanation.
