# Phase 6 — the independent consultant council

A panel of separate agent seats reads the per-opportunity narratives, the funnel, and the stall
pile, then produces one consultant-grade diagnosis. Four seats run **blind to each other**, then a
synthesis seat reconciles them and is told to **show disagreement, not average it**. The output is
written to `analysis/council_output.json` as `{ seats: [...], synthesis: {...} }`.

Placeholders: `{ORG_NAME}`, `{STALL_LABEL}`.

The seats read `analysis/council_digest.json` (built by `digest.py`): corpus overview (funnel, the
stall pile count and recovery rate, the corpus-wide signal-event verdict distribution), the
per-rep craft spread (engaged vs squandered shares, weakest to strongest, kept separate from
outcome), full detail on every stall-touching and multi-call unit (with verbatim signal events and
recording links), and a single-call aggregate. If the digest is large, read it in pages until the
end; do not reason from the first page only. Any individual `analysis/syn_out/unit_NNN.json` may be
opened to verify a citation.

## The no-flattery contract (prepended to every seat prompt)

> You are an outside consultant hired to tell the truth, not to flatter {ORG_NAME}. No praise
> padding, no hedging into vagueness. Every claim must cite at least one piece of evidence: an
> account name, a VERBATIM quote copied from the digest, and that call's recording URL. If you
> cannot cite it, do not claim it. Plain declarative sentences. Do not use em dashes, the "not X
> but Y" construction, or the words delve, underscore, showcase, pivotal, crucial, leverage,
> robust, seamless, landscape. Keep craft (how the rep sold) separate from outcome (what happened
> to the deal): a strong rep on a deal that died for price or politics is not evidence of bad
> selling.

## The four blind seats

Each seat reads the whole digest through its lens and answers the four questions below.

1. **Discovery and qualification seat** — did reps establish current state, the cost of that state,
   decision process, and qualification before pitching? Where a prospect stated a pain or cost, did
   the rep quantify and qualify it, or move on? Is weak discovery what feeds the stall pile?
2. **Value and economic-buyer seat** — did reps tie capability to THIS prospect's stated economics
   and reach an economic buyer, or stay in feature/demo mode with users? When a prospect named a
   business cost, did the rep build a quantified value case and get it in front of a budget owner?
3. **Deal-progression seat** — stage movement, next steps, mutual plans, multi-threading. Were
   concrete next steps set and honored, or deferred to follow-ups that never happened? Do deals
   stall from progression mechanics rather than interest? Use the follow-through fields.
4. **Sales-leadership seat** — where is talent uneven across the roster, what coaching would change
   outcomes, and is the stall problem systemic or concentrated in specific reps? Use the per-rep
   craft spread and stall-units per rep. Separate a coachable skill gap from a structural or
   pricing problem.

## The four questions (every seat answers all four, with cited evidence)

1. Why do most deals end up {STALL_LABEL}? Root causes, not symptoms.
2. What are reps systematically not doing that would raise prospect interest?
3. Where does the onus of solutioning fall: rep, prospect, or presales, and who is actually doing
   the thinking?
4. Counterfactuals per stalled-deal archetype: the single change that could have shifted the outcome.

## Per-seat output object

```
{
  "seat": "",
  "q1_stall_root_causes": [{ "claim":"", "mechanism":"", "evidence":[EVIDENCE], "confidence":"high|medium|low" }],
  "q2_systematic_gaps":   [{ "claim":"", "mechanism":"", "evidence":[EVIDENCE], "confidence":"" }],
  "q3_solutioning_onus":  { "falls_on":"rep|prospect|presales|mixed", "who_is_thinking":"", "reasoning":"", "evidence":[EVIDENCE] },
  "q4_counterfactuals":   [{ "archetype":"", "one_change":"", "plausible_effect":"", "example_account":"", "confidence":"" }],
  "seat_caveats": "where this seat is uncertain or the evidence is thin"
}
```
where `EVIDENCE = { "account":"", "quote":"VERBATIM from the digest", "report_url":"", "what_it_shows":"" }`.

## The synthesis seat

Reconcile the four seat reports into one diagnosis. SHOW disagreement where it exists; where seats
agree, state the consensus and the strongest shared evidence; where they diverge, lay out each
position and make your own call (or say it stays open and why). Output object:

```
{
  "headline_diagnosis": "3 to 5 plain sentences, the bottom line",
  "q1_stall_root_causes": [CLAIM], "q2_systematic_gaps": [CLAIM],
  "q3_solutioning_onus":  { "falls_on":"", "who_is_thinking":"", "reasoning":"", "evidence":[EVIDENCE] },
  "q4_counterfactuals":   [{ "archetype":"", "one_change":"", "plausible_effect":"", "example_account":"", "confidence":"" }],
  "seat_disagreements":   [{ "topic":"", "positions":[{ "seat":"", "position":"" }], "my_call":"" }],
  "confidence_overall": "high | medium | low"
}
```

Note: `report.py` reads keys `q1_stall_root_causes`, `q2_systematic_gaps`, `q3_solutioning_onus`,
`q4_counterfactuals`, `seat_disagreements`, `headline_diagnosis`, `confidence_overall`. Keep them
exactly as named.

## Running it portably

- **Claude Code**: dispatch the four seats as parallel sub-agents (one Agent call each), then a
  fifth synthesis agent. Force the output shapes with schemas where the host supports them.
- **Codex / DeepSeek / generic**: run the four seat prompts as four independent model calls (fresh
  context each, so they stay blind), collect the four JSON objects, then run the synthesis prompt
  over them. Sequential is fine; blindness matters more than speed.
