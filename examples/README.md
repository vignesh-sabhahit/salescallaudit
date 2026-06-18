# Reference run

This skill was generalized from a real audit of a B2B logistics-SaaS sales organization. That run is
the golden reference — the templates, the lenses, the council questions, and the five-page report
shape all come from it. **No customer data ships in this repo.** Raw transcripts, the CRM export, and
the generated reports stayed in their run directory and were never committed (the `.gitignore`
excludes `raw/`, `canonical/`, `analysis/`, and `reports/` precisely so a real run can never leak
into version control). What follows is the *shape* of that run, with identifying data removed, so you
know what to expect.

## What it looked like

- **Corpus:** ~1,100 call transcripts in Read.ai-style `.md` exports, plus a CRM opportunity export
  with full stage history and rep ownership.
- **Stall stage:** the funnel's biggest leak was a parking stage the org called "Hold" — deals
  entered it and overwhelmingly never came back. `link.py` auto-detected it; the operator confirmed
  it. (`config.terminology.stall_label` was set to `"Hold"`, which is why the autopsy page can be
  titled "Hold autopsy" for one org and "Stalled autopsy" for the next — the label is config, not
  code.)
- **Reading:** every call in scope was read in full through the four blind lenses. The checked
  invariant held — lens reads == canonical transcripts minus id-duplicates.
- **Output:** the five pages — `index`, `council`, `stall-autopsy` (rendered as "Hold autopsy"),
  `opportunities`, `reps` — all generated, all passing the anti-slop gate with zero violations, every
  cited claim carrying a verbatim quote and a recording link.

## What each page answered

- **index** — the verification gates first (deals parsed, distinct deals that ever reached the demo
  stage, stage-history rows, transcript count, stall-pile size and recovery rate), then the funnel,
  the aggregate signal mix, and the caveats. The gates come before any reading-derived claim so the
  data layer is trusted before the narrative is.
- **council** — four independent consultants (discovery/qualification, value/economic-buyer,
  deal-progression, sales-leadership), each blind to the others, answering: *why do most deals end up
  stalled, what are reps systematically not doing to raise interest, where does the onus of
  solutioning fall (rep / prospect / presales), and what one counterfactual change would have moved
  each stalled-deal archetype* — then a synthesis seat reconciling them and surfacing their
  disagreements.
- **stall-autopsy** — every stalled opportunity whose calls were read, with craft scored separately
  from outcome, so a well-run deal that stalled for reasons outside the rep's control reads
  differently from one the rep let drift.
- **opportunities** — the full filterable ledger of every opportunity that had a call.
- **reps** — the craft dimension per consolidated rep (share of prospect signals each engaged), with
  the name-consolidation table fully shown so every merge is auditable.

## Reproducing the shape on your own data

You don't need this customer's data to see the same structure. Run the skill on your own corpus
([`../RUNBOOK.md`](../RUNBOOK.md)); the only org-specific inputs are `config.json` (your stages, your
stall label, your rep domains) and `company_context.md` (what you sell). Everything else — the
lenses, the council, the gates, the anti-slop discipline — is identical to the reference run.
