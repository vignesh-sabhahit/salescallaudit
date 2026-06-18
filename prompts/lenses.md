# Phase 3 — the four blind lens reads

Every customer call in `canonical/transcripts.json` (after Phase 2 classification keeps only sales
calls) is read **in full, front to back, by a model**, four times, once per lens. The lenses are
run **independent and blind to each other**. No grep, no keyword pre-filter, no "read the top N"
ever decides which calls are read or what they contain. The number of calls sent to the lenses
equals the number of customer-call transcripts, minus only id-duplicates.

Placeholders the host fills before running: `{ORG_NAME}`, `{PRODUCT_ONELINER}` (from `config.json`),
and the contents of `company_context.md`. Give every lens the company context so it knows what good
discovery and a credible value claim look like for this product.

## Shared per-call output contract

Every lens returns this object for each call it reads. Merge the four lens objects per call into
`analysis/lens_merged_by_call.json` as `{ call_id: { inductive:{}, four:{}, open:{}, gap:{} } }`.

```
{
  "lens_name":   "inductive | four | open | gap",
  "call_id":     "",
  "report_url":  "the recording deep link, copied from transcripts.recording_url",
  "company":     "",
  "rep_participants":      ["..."],
  "prospect_participants": ["..."],
  "signals": [{
    "prospect_quote":     "VERBATIM, copied exactly, never paraphrased",
    "timestamp":          "mm:ss or the turn ts",
    "type":               "pain | desired_change | cost_stated | deadline | competitor | budget | blocker | other",
    "rep_response_quote": "VERBATIM rep line, or '' if the rep did not respond",
    "response_class":     "central | deepened | next_step_secured | acknowledged_only | generic | talked_past | deferred | dropped",
    "rep_name":           "the rep who responded"
  }],
  "rep_initiated_moves": [{
    "rep_quote":  "VERBATIM, a time the REP raised consequence/value/urgency unprompted",
    "timestamp":  "",
    "what_it_did":"plain free text",
    "rep_name":   ""
  }],
  "call_read":     "3 to 5 plain sentences, no flattery",
  "nothing_found": true/false
}
```

`response_class` maps to engagement buckets downstream: ENGAGED = {central, deepened,
next_step_secured}; WEAK = {acknowledged_only}; MISSED = everything else (generic, talked_past,
deferred, dropped). Be conservative: only mark central/deepened/next_step_secured when the rep
visibly made the prospect's stake the spine of the moment.

## Hard rules for every lens

- Quote verbatim with timestamps. Never paraphrase a quote. Never invent a quote.
- Attribute every quote to the correct side (rep vs prospect).
- If the rep did nothing on this axis in the call, say so plainly: `nothing_found = true`. Absence
  is recorded, not inferred away.
- No sycophancy. Plain declarative sentences. Do not use em dashes, the "not X but Y" construction,
  or the words delve, underscore, showcase, pivotal, crucial, leverage, robust, seamless, landscape.

---

## Lens A — INDUCTIVE (corpus-pure). Runs in two steps.

**A1 (taxonomy).** Read a random sample of roughly 60 customer calls and surface, in the reps' OWN
terms, the actual ways {ORG_NAME} reps engage or fail to engage a prospect's pain, cost, urgency,
and value. Import no external sales framework or vocabulary. Cluster what you see into an emergent
taxonomy of moves, naming each move from the behavior itself (for example "borrows another
customer's number", "asks the prospect to size their own loss", "drops the pain and resumes the
feature tour"). Output the taxonomy.

**A2 (score).** Read EVERY customer call and tag each signal and rep move against the emergent
taxonomy from A1, plus the shared per-call contract above. No outside framework touches this lens.
It is the anti-bias anchor.

## Lens B — DEDUCTIVE, the four consequence levers

Score each call for these four, each judged against the corpus's own positive and negative examples:

- **GRAVITY**: the rep amplifies how serious or painful THIS prospect's specific problem is.
- **FOMO**: the rep invokes competitors moving, peers already live, a closing window, falling behind.
- **COST_OF_IGNORING**: the rep states or asks the cost/consequence of NOT solving (money, time, risk, leakage).
- **REWARD_OF_FIXING**: the rep quantifies or frames the upside of solving, tied to THIS prospect's situation.

Generic marketing numbers ("we save 8 to 10 percent") count ONLY when tied to this prospect's own
stated baseline. Use the shared per-call contract; set `response_class` by how the rep handled each
signal.

## Lens C — OPEN READ, zero rubric

No categories. Read the call and report any moment where the rep meaningfully engaged the
prospect's cost, value, or urgency, verbatim, plus the shared per-call contract. If the rep stayed
in feature/demo mode and never engaged the prospect's stakes, say so (`nothing_found = true`).
Resist forcing structure.

## Lens D — GAP SELLING / CHALLENGER (external framework, labelled)

Read through the lens of Gap Selling and Challenger: did the rep establish the prospect's current
state versus desired future state and make the gap (and its cost) explicit; did the rep reframe or
teach the prospect something about their own problem; did the rep create constructive urgency. This
lens is allowed to be opinionated about technique. Keep it out of Lens A. Use the shared per-call
contract.

## Optional Lens E — the org's own methodology

If `config.custom_lens` is set, run a fifth lens applying the org's own named sales methodology
(MEDDIC, SPIN, Sandler, Command of the Message, etc.) under the same per-call contract. Store it
under key `custom` in the merged file. Skip if `custom_lens` is null.
