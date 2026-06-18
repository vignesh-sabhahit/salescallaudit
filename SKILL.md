---
name: salescallaudit
description: Audit a sales org's calls end to end. Point it at a folder of call transcripts plus a CRM opportunity export (with stage history) and it reads every call in full with a model, joins them to the pipeline, finds where deals stall, and produces five linked HTML reports: an overview, an independent consultant council diagnosis, a stall autopsy, a per-opportunity ledger, and a per-rep craft dimension. Company and CRM agnostic. Runs in Claude Code, Codex, DeepSeek, or any agentic CLI that can read files, write files, run Python, and loop a prompt over many inputs.
argument-hint: "[<path-to-data-folder>]"
user-invocable: true
---

# Sales-call audit

You are running a full evidence-grounded audit of a sales organization's calls. The operator gives
you a folder of call transcripts and a CRM opportunity export. You read every call, join them to the
pipeline, find where deals go to die, and write five linked HTML reports where every claim cites a
verbatim quote and links to the source recording.

This file is the orchestrator. The exact per-phase commands, degradation tiers, and cost notes are
in **RUNBOOK.md** — read it before you start. The judgment is in **prompts/** (model-run templates).
The plumbing is in **scripts/** (deterministic Python, stdlib only). The output schema is in
**schema/**.

## Non-negotiables (these define the method — never relax them)

1. **Every call is read in full, front to back, by a model.** No grep, no keyword list, no
   signal-density ranking, no "read the top N", no sampling decides which calls matter or what they
   contain. The one allowed sample is Lens A's ~60-call taxonomy pass, and even then Lens A still
   reads every call afterward.
2. **Code is plumbing only.** Scripts parse files, join on ids, count, deduplicate, and render HTML.
   A script never reads a transcript for meaning, never scores a call, never pre-classifies by title
   or keyword. Verifiable: the number of calls handed to the lens reads equals the number of
   canonical transcripts minus id-duplicates. Check it.
3. **Craft is kept separate from outcome.** How well a rep sold is reported in a different column
   from what happened to the deal. A strong rep on a deal lost to price, timing, or politics is not
   marked down.
4. **No AI slop, no sycophancy.** Plain declarative prose. The anti-slop gate runs on every page and
   must pass with zero violations before you hand anything over. Verbatim quotes are exempt (they are
   data); authored prose is not.
5. **The customer's raw data is read-only and never leaves the run directory.** Never edit a file
   under `raw/`. Never commit run data to git (`.gitignore` already excludes it). Do not send
   transcripts to any external service the operator did not authorize.

## What you produce

Five linked HTML pages in `<workdir>/reports/`:

- `index.html` — verification gates, the funnel, the stall pile, the aggregate signal mix, caveats.
- `council.html` — four blind consultant seats plus a synthesis seat answering four questions about
  why deals stall, what reps systematically miss, who is doing the solutioning, and the one change
  per stalled-deal archetype.
- `stall-autopsy.html` — every stalled opportunity whose calls were read, craft vs outcome, every
  quote linked to its recording.
- `opportunities.html` — every opportunity with a call, filterable.
- `reps.html` — the per-rep craft dimension, with a fully audited name-consolidation table.

## Phase map

Plumbing phases run a script. Judgment phases run a prompt template over the calls or units (the
host parallelizes if it can; otherwise sequentially).

| Phase | Kind | What | Command / prompt |
|------:|------|------|------------------|
| 0 | setup | intake, fill `config.json` + `company_context.md`, confirm the stall stage | RUNBOOK §0 |
| 1 | plumbing | raw export → `canonical/` (format adapters, structure only) | `scripts/ingest.py` |
| 2 | plumbing | join calls↔deals, build funnel, auto-detect stall, group units | `scripts/link.py` |
| 3 | judgment | read EVERY call under four blind lenses | `prompts/lenses.md` |
| 4 | judgment | stitch each opportunity's lens reads into one narrative | `prompts/synthesis.md` |
| 5 | plumbing | build the council digest | `scripts/digest.py` |
| 6 | plumbing | per-rep craft roll-up + name consolidation | `scripts/rollup.py` |
| 7 | judgment | the consultant council | `prompts/council.md` |
| 8 | plumbing | render the five HTML pages, then run the gate | `scripts/report.py`, `scripts/antislop_check.py` |

Every script reads its run directory from the `AUDIT_WORKDIR` environment variable (or `--workdir`).
Set it once at the start of the run.

## How to start

1. If the operator gave a data folder as the argument, use it. Otherwise ask for: the folder of
   transcripts, the CRM opportunity export (CSV/JSON with stage history), and optionally rep notes
   and the company website or a one-pager.
2. Create the run directory, copy `schema/config.template.json` to `<workdir>/config.json` and
   `schema/company_context.template.md` to `<workdir>/company_context.md`, and put the operator's
   export under `<workdir>/raw/`.
3. Follow **RUNBOOK.md** phase by phase. Stop at the gates it names (verification counts after Phase
   2, stall-stage confirmation, the anti-slop gate after Phase 8) and show the operator the numbers.

The Enmovil reference run that this skill is generalized from is described in `examples/README.md`.
