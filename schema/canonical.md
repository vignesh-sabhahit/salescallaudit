# Canonical schema and run layout

Every org's raw data is normalized into these shapes before any analysis runs. The judgment
prompts and the plumbing scripts only ever read these canonical shapes, never the raw exports.
This is what makes the skill org / CRM / transcript-source agnostic: write one adapter per source
format into these shapes and everything downstream is unchanged.

## Run directory layout

A single audit lives in one working directory (`--workdir`, or `$AUDIT_WORKDIR`). Nothing is
written outside it. The customer's raw data is read-only.

```
<workdir>/
  config.json            # filled by the Phase 0 setup interview (see config.template.json)
  company_context.md     # what the org sells, ICP, competitors, value props (Phase 0)
  raw/                   # the team drops their exports here; READ-ONLY, never mutated
  canonical/             # Phase 1 output: transcripts.json, deals.json, notes.json
  analysis/              # intermediate JSON (see below) + syn_out/unit_*.json narratives
  reports/               # Phase 7 output: the five HTML pages
```

## `canonical/transcripts.json`  — array

```
{
  "call_id":      "stable unique id (hash of file path or vendor meeting id)",
  "account":      "prospect company name as best known at ingest",
  "datetime":     "ISO 8601, or '' if unknown",
  "title":        "meeting title",
  "source_format":"gong | chorus | fireflies | readai | zoom | vtt | text | json | csv-row",
  "recording_url":"deep link to the recording/playback, or '' if the source has none",
  "participants": [{ "name": "", "side": "rep | prospect | unknown", "role": "" }],
  "turns":        [{ "speaker": "", "text": "", "ts": "mm:ss or ISO or ''" }]
}
```

## `canonical/deals.json`  — array

`stage_history` is mandatory and is the backbone of the funnel, the stall autopsy, and every
outcome read. A current-stage snapshot alone is not sufficient.

```
{
  "deal_id":       "stable unique id",
  "account":       "company name (join key to transcripts.account)",
  "owner":         "deal owner / rep name as in CRM",
  "amount":        number or null,
  "currency":      "INR | USD | ...",
  "current_stage": "raw CRM stage label",
  "created_at":    "ISO 8601 or ''",
  "closed_at":     "ISO 8601 or '' (open deals)",
  "stage_history": [{ "stage": "raw CRM stage label", "entered_at": "ISO 8601" }],
  "loss_reason":   "free text or ''",
  "region":        "free text or ''",
  "type":          "New Business | Existing Business | '' ",
  "next_step":     "CRM next-step note or ''",
  "meddic_fill":   { "field": true/false }   // optional: which qualification fields are populated
}
```

Derived at link time (do not hand-author): `outcome` (won|lost|open from `stage_map`),
`stalled` (bool, from the confirmed stall definition).

## `canonical/notes.json`  — array (optional input)

```
{ "deal_id": "" or "account": "", "author": "", "datetime": "", "text": "" }
```

## Intermediate analysis artifacts

Produced partly by scripts (plumbing) and partly by the host agent (judgment). Keys are stable;
join by id, never by array index.

| File | Producer | Shape (summary) |
|---|---|---|
| `analysis/opp_index.json` | `link.py` | `[{unit_index, unit_key, account, company, is_crm, call_count, deal_count, calls[], deals[]}]` |
| `analysis/funnel_and_hold.json` | `link.py` | `{funnel_distinct_deals_ever_at_stage{stage:count}, stage_order[], demo_stage, stall_pile_count, stall_then_won_count, stall_recovery_rate}` |
| `analysis/owner_deal_counts.json` | `link.py` | `[[owner_name, deal_count], ...]` |
| `analysis/customer_calls.json` | `link.py` | `[{call_id, account, rep_participants[], prospect_participants[]}]` (sales calls only; non-sales flagged-dropped) |
| `analysis/stage_paths.json` | `link.py` | `{deal_id: {sequence:[stage,...], current, days_in_stage{}}}` |
| `analysis/lens_merged_by_call.json` | host agent (Phase 3) | `{call_id: {inductive{}, four{}, open{}, gap{}}}` — each lens read uses the per-call contract in `prompts/lenses.md` |
| `analysis/syn_out/unit_NNN.json` | host agent (Phase 4) | one per opportunity unit; the narrative object in `prompts/synthesis.md` |
| `analysis/rep_rollup.json` | `rollup.py` | per-rep craft spread + ownership + follow-through + name-consolidation audit |
| `analysis/council_digest.json` | `digest.py` | the single reading file the council seats consume |
| `analysis/council_output.json` | host agent (Phase 6) | `{seats:[...], synthesis:{...}}` from `prompts/council.md` |

## Terminology note

Internally the schema always uses **stall** for the parked / no-decision state (`any_stall`,
`stall_note`, `stall_pile_count`, ...). The user-facing label is `config.terminology.stall_label`
(e.g. set it to `"Hold"` for an org whose CRM names the stage "Hold", `"Stalled"` otherwise). One
concept, one config knob, no code edits.
