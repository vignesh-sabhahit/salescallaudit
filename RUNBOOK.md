# RUNBOOK — running the sales-call audit

This is the step-by-step procedure. Read it once before you start. The invariants in `SKILL.md`
hold throughout. Scripts are stdlib-only Python 3.9+; no install step.

Set the run directory once and keep it set for the whole run:

```bash
export AUDIT_WORKDIR=/abs/path/to/this-run     # every script reads this (or pass --workdir)
```

A run directory looks like this when finished:

```
$AUDIT_WORKDIR/
  config.json            filled in Phase 0
  company_context.md     filled in Phase 0
  raw/                   operator's export, READ ONLY, never committed
    crm/deals.csv  crm/stage_history.csv  transcripts/**  notes/**
  canonical/             Phase 1 output
  analysis/              Phases 2–7 output (incl. syn_out/unit_NNN.json)
  reports/               Phase 8 output — the five HTML pages
```

---

## Phase 0 — intake and setup

Ask the operator for, and confirm you have:

1. **Call transcripts** (required). A folder of files in any of: `.json` (Gong/Chorus/Fireflies/
   Read.ai/Zoom exports), `.vtt`/`.srt` (captions), `.md`/`.txt` (Read.ai-style or plain
   speaker-labelled). Nesting is fine.
2. **CRM opportunity export** (required) **with stage history**. The deals export plus, ideally, a
   separate stage-change log keyed by deal id. Stage history is what makes the funnel real; without
   it the funnel degrades to a current-stage snapshot (see degradation tiers).
3. **Rep notes / CRM activity** (optional). Improves follow-through reads.
4. **Company context** (optional but valuable). The website, a one-pager, or let the host fetch and
   summarize the site into `company_context.md`. The judgment prompts read it to know what good
   discovery and a credible value claim look like for this product.

Then:

- `mkdir -p "$AUDIT_WORKDIR/raw"` and place the export under `raw/` (convention:
  `raw/crm/deals.csv`, `raw/crm/stage_history.csv`, `raw/transcripts/`, `raw/notes/`). Override any
  path in `config.ingest` if the layout differs.
- Copy `schema/config.template.json` → `$AUDIT_WORKDIR/config.json` and fill: `org_name`,
  `product_oneliner`, `as_of_date`, `org_domains` (your reps' email domains), `terminology.stall_label`
  (the operator's word for the parking stage — "Hold", "Stalled", "Nurture", "Parked"),
  `recording_link_label`. Leave `stage_map`/`stage_order` to fill after you see the real stage labels
  in Phase 2's output, then rerun Phase 2.
- Copy `schema/company_context.template.md` → `$AUDIT_WORKDIR/company_context.md` and fill it.
- **Privacy.** Confirm the operator is OK with a model reading the transcripts. Nothing under `raw/`
  is ever modified or committed. If they want a local-only model, the judgment phases run on whatever
  model the host is configured with.
- **Cost.** Estimate before running: roughly `4 × (number of calls)` lens reads + `1 × (number of
  opportunities with a call)` synthesis runs + 5 council runs. For a few hundred calls this is a
  large but routine batch; for thousands, do a scoped pilot first via `config.scope` (a date range,
  a segment, or `sample_n`) and tell the operator exactly what you narrowed to.

Stall stage is confirmed in Phase 2 (it needs the funnel), not here.

---

## Phase 1 — ingest (plumbing)

```bash
python3 scripts/ingest.py
```

Parses `raw/` into `canonical/transcripts.json`, `canonical/deals.json`, `canonical/notes.json`. It
splits transcripts into speaker turns and reads CRM columns by synonym; it reads structure only,
never meaning. Read the printed coverage report. **Every transcript that parses into at least one
turn is carried forward** — the only files dropped are exact id-duplicates and genuinely unparseable
ones, and each dropped file is listed with a reason. If a real call was dropped or a CRM column was
misread, fix `config.ingest.crm_columns` / `stage_columns` / `transcripts_dir` and rerun. Do not
proceed until the call count matches what the operator expects.

---

## Phase 2 — link + stall detection (plumbing)

```bash
python3 scripts/link.py
```

Builds the funnel from stage history, joins calls to deals by account, groups opportunity units, and
**auto-detects the stall stage** as the non-terminal stage the most deals enter and never win. It
prints a leak table.

**Confirm the stall stage with the operator.** If the auto-detected stage is right, continue. If
not, set `config.stalled_definition.stage_names` to the correct raw stage label(s) (and optionally
`inactivity_days` to also count deals that sat untouched too long), set `derived_from` to `config`,
and rerun. Also confirm `stage_map` and `stage_order` now that you can see the real stage labels;
fix them in `config.json` and rerun Phase 2 if needed.

**Verification gates** (show these to the operator): deals parsed, distinct deals ever at the demo
stage, stage-history rows, transcripts, and the size + recovery rate of the stall pile. These prove
the data layer before any reading is trusted.

If many calls land as "company-only (no CRM)" because account names in transcripts do not match the
CRM, run the optional account-naming pass: have a model read each unjoined call and name the customer
company, write `analysis/call_company.json` as `{ "<call_id>": "<company>" }`, and rerun Phase 2.
This is judgment (a model reading the call), not a keyword rule.

---

## Phase 3 — the four blind lens reads (judgment)

Prompt template: `prompts/lenses.md`. Fill `{ORG_NAME}` and `{PRODUCT_ONELINER}` from `config.json`
and prepend `company_context.md`.

For **every** call in `canonical/transcripts.json`, run all four lenses (A inductive, B four levers,
C open, D Gap/Challenger; plus E if `config.custom_lens` is set). Each lens returns the shared
per-call object. Merge the lenses per call into `analysis/lens_merged_by_call.json`:

```json
{ "<call_id>": { "inductive": {…}, "four": {…}, "open": {…}, "gap": {…} } }
```

- **Claude Code / Agent-capable hosts:** dispatch calls in parallel to subagents (one call → one
  agent that runs the four lenses and returns the merged per-call object). Batch to your concurrency
  limit. Lens A step A1 (the ~60-call taxonomy) runs once first; feed its taxonomy into A2.
- **Codex / DeepSeek / sequential hosts:** loop over calls, four model calls each, append to the
  merged file. Slower, same result.

**Check the invariant before moving on:** number of keys in `lens_merged_by_call.json` ==
number of canonical transcripts (minus id-dupes). If it is short, calls were skipped — find them and
read them.

---

## Phase 4 — per-opportunity synthesis (judgment)

Prompt template: `prompts/synthesis.md`. Fill `{ORG_NAME}`, `{PRODUCT_ONELINER}`, `{STALL_LABEL}`.

For each unit in `analysis/opp_index.json` **with `call_count ≥ 1`**, assemble its input and run the
synthesis prompt:

- its deals = the records in `canonical/deals.json` whose `deal_id` is in `unit.deal_ids` (carry
  each deal's `stage_history`);
- its lens reads = `lens_merged_by_call.json[call_id]` for each `call_id` in `unit.call_ids`.

Write the narrative to `analysis/syn_out/unit_NNN.json` where `NNN` is `unit_index` zero-padded to 3.
Units with no call are CRM-only; skip them (they are never scored as selling). Parallelize per unit
on Agent-capable hosts.

---

## Phase 5 — council digest (plumbing)

```bash
python3 scripts/digest.py
```

Folds the narratives + funnel + stall pile + rep craft spread into `analysis/council_digest.json`,
the single file each council seat reads.

---

## Phase 6 — per-rep roll-up (plumbing)

```bash
python3 scripts/rollup.py
```

Aggregates the lens signals by consolidated rep into `analysis/rep_rollup.json`: the craft dimension
(share of prospect signals each rep engaged), kept separate from CRM ownership and unit
follow-through. Name consolidation is conservative; every merge is printed and ends up in the report.
Review the consolidation list — if two distinct people were merged or one person was split, add a
correction to `config.name_fixes` and rerun. (Phases 5 and 6 are independent; run in either order.)

---

## Phase 7 — the consultant council (judgment)

Prompt template: `prompts/council.md`. Fill `{ORG_NAME}` and `{STALL_LABEL}`.

Run the four seats **blind to each other** over `analysis/council_digest.json` (read it in pages if
large), then the synthesis seat over the four seat outputs. Write
`analysis/council_output.json` as `{ "seats": [ … 4 … ], "synthesis": { … } }`. Keep the JSON keys
exactly as the template names them; `report.py` reads them directly.

- **Agent-capable hosts:** four seats as parallel subagents, then one synthesis agent.
- **Sequential hosts:** four independent model calls (fresh context each, so they stay blind), then
  the synthesis call.

---

## Phase 8 — render + gate (plumbing)

```bash
REPORT_DATE="$(date +%Y-%m-%d)" python3 scripts/report.py
python3 scripts/antislop_check.py "$AUDIT_WORKDIR"/reports/*.html
```

`report.py` writes the five HTML pages. `antislop_check.py` must exit 0 (zero violations). If it
flags authored prose, the offending text is in a script's prose string — fix it there and rerun
`report.py`. If it flags a verbatim quote, that quote was not wrapped in a `verbatim` element; that
is a generator bug, not a prose problem. Quotes are data and are exempt.

Show the operator: `reports/index.html` first (the gates), then `council.html`.

---

## Degradation tiers

The run still completes with thinner inputs; say plainly in the handover what was degraded.

- **No separate stage-history file:** `ingest.py` derives a single-rung history from current stage.
  The funnel becomes a snapshot, not a true funnel; stall auto-detect is weaker. Note it; the
  current-stage caveat in `config.caveats` already covers this.
- **No recording URLs:** cited calls render "no link". Everything else works. If the source has share
  links, map them in `config.ingest` and rerun Phase 1.
- **No rep notes:** follow-through reads lean only on stage movement and call content. Fine.
- **Thin CRM (no owner / no amounts):** the per-rep "deals owned" column and ARR drop out; the craft
  dimension (from call signals) still stands.
- **Huge corpus:** scope a pilot with `config.scope` (date range / segment / `sample_n`) and tell the
  operator exactly what you narrowed to. Never silently sample — the only sanctioned sample is Lens
  A1's taxonomy pass, and A2 still reads everything in scope.

## Resuming

Every phase writes its full output to disk, so a run resumes from the last completed phase. The
judgment phases are the long ones: before re-running them, check what already exists
(`lens_merged_by_call.json` keys, `syn_out/unit_*.json` files) and only do the missing calls/units.

## Verifying the method held

Before handover, confirm:

- `len(lens_merged_by_call) == len(canonical/transcripts.json)` minus id-dupes — every call was read.
- every `syn_out/unit_*.json` exists for every `opp_index` unit with `call_count ≥ 1`.
- `antislop_check.py` exits 0 on all five pages.
- spot-check three cited quotes against their recordings — they should be verbatim and the link
  should resolve.
