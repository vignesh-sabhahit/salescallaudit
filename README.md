# salescallaudit

**Read every sales call in your corpus, fuse it with CRM stage history, and find out why deals
stall — with evidence.**

A portable agent skill. Point it at a folder of call transcripts and a CRM opportunity export, and
it reads *every call front to back with a model* (no grep, no keyword scoring), joins each call to
the pipeline, computes where deals go to die, and writes five linked HTML reports where every claim
cites a verbatim quote and links to the source recording.

It runs in **Claude Code, Codex, DeepSeek, or any agentic CLI** that can read files, write files,
run Python, and loop a prompt over many inputs. The judgment lives in plain-language prompt
templates; the plumbing is stdlib-only Python; the orchestration is a plain-language runbook the host
agent follows. Nothing is tied to one vendor's workflow engine.

---

## What it produces

Five linked HTML pages in `<workdir>/reports/`:

| Page | What's on it |
|------|--------------|
| `index.html` | Verification gates, the funnel, the stall pile, the aggregate signal mix, caveats. |
| `council.html` | Four blind consultant seats + a synthesis seat: why deals stall, what reps systematically miss, who is actually doing the solutioning, and the one change per stalled-deal archetype. |
| `stall-autopsy.html` | Every stalled opportunity whose calls were read — craft vs. outcome, each quote linked to its recording. |
| `opportunities.html` | Every opportunity that had a call, filterable. |
| `reps.html` | The per-rep **craft** dimension (how well they sold), kept separate from deal outcome, with a fully audited name-consolidation table. |

## The method (and what makes it different)

Most "call analytics" tools rank calls by keyword density and summarize the top few. This does the
opposite, and the difference is the whole point:

1. **Every call is read in full, by a model.** No grep, no keyword list, no "read the top N", no
   signal-density ranking decides which calls matter or what they contain. The number of calls fed
   to the reading step equals the number of canonical transcripts — it's a checked invariant.
2. **Code is plumbing only.** Scripts parse files, join on ids, count, dedupe, and render HTML. A
   script never reads a transcript for meaning, never scores a call, never pre-classifies by title.
3. **Craft is kept separate from outcome.** A strong rep on a deal lost to price or politics is not
   marked down. How well someone sold and what happened to the deal are different columns.
4. **Four blind lenses per call.** Inductive (build the taxonomy from the calls themselves),
   deductive (four value/consequence levers), open (zero-rubric), and Gap-Selling / Challenger — plus
   an optional fifth lens for your own methodology. They read independently, then get stitched per
   opportunity.
5. **No AI slop, no sycophancy.** An anti-slop gate runs on every page and must pass with zero
   violations before anything is handed over. Verbatim quotes are exempt — they're data; authored
   prose is held to plain declarative English.
6. **Your data stays put.** Raw transcripts are read-only and never leave the run directory; the
   `.gitignore` excludes all run data and reports from version control by default.

## Install

One line (installs into `~/.claude/skills/salescallaudit/`):

```bash
curl -fsSL https://raw.githubusercontent.com/vignesh-sabhahit/salescallaudit/main/install.sh | bash
```

Different skills directory (e.g. Codex):

```bash
SKILLS_DIR="$HOME/.config/codex/skills" \
  bash -c "$(curl -fsSL https://raw.githubusercontent.com/vignesh-sabhahit/salescallaudit/main/install.sh)"
```

Manual:

```bash
git clone https://github.com/vignesh-sabhahit/salescallaudit.git
cd salescallaudit && ./install.sh
```

Requirements: Python 3.9+ (standard library only — nothing to `pip install`) and a capable
chat/reasoning model the host already provides.

## Use

In Claude Code, Codex, or any agent that loads `~/.claude/skills`:

```
/salescallaudit /path/to/your/call-data-folder
```

Or just `/salescallaudit` and it will ask for the inputs. The agent then walks
[`RUNBOOK.md`](RUNBOOK.md) phase by phase and stops at the gates to show you numbers — the data-layer
verification after the join, the stall-stage confirmation, and the anti-slop gate before handover.

### What you give it

- **Required:** a folder of call transcripts (Gong / Chorus / Fireflies / Read.ai / Zoom JSON,
  `.vtt`/`.srt` captions, or `.md`/`.txt`), and a **CRM opportunity export with stage history**.
- **Recommended:** your company website or a one-pager (so the lenses know what good discovery and a
  credible value claim look like for *your* product), the rep roster, and CRM rep notes.

It degrades gracefully — thin CRM, no recording URLs, or no separate stage-history file each lose a
specific feature, and the runbook tells the agent to say plainly what was degraded.

## How it works

Eight phases — plumbing phases run a script, judgment phases run a prompt template over the calls or
opportunities:

```
0 setup     intake, fill config.json + company_context.md, confirm the stall stage
1 ingest    raw export → canonical/ (format adapters; structure only)          [plumbing]
2 link      join calls↔deals, build funnel, auto-detect the stall stage         [plumbing]
3 lenses    read EVERY call under four blind lenses                             [judgment]
4 synthesis stitch each opportunity's lens reads into one narrative             [judgment]
5 digest    build the council digest                                           [plumbing]
6 rollup    per-rep craft roll-up + audited name consolidation                 [plumbing]
7 council   the consultant council (4 blind seats + synthesis)                  [judgment]
8 report    render the five HTML pages, then run the anti-slop gate             [plumbing]
```

Repository layout:

```
SKILL.md             orchestrator entry the host reads first
RUNBOOK.md           the step-by-step procedure, gates, and degradation tiers
agent.json           machine-readable skill manifest
prompts/             judgment — model-run prompt templates (lenses, synthesis, council)
scripts/             plumbing — deterministic Python (ingest, link, digest, rollup, report, gate)
schema/              config + company-context templates, canonical data shapes
examples/            the reference run this skill was generalized from
```

## Port to another agentic CLI

The skill assumes only four host capabilities: read a file, write a file, run a shell command
(`python3 …`), and run a prompt over many inputs. To run it under a host that isn't Claude Code:

- **Invocation.** Drop the folder into that host's skills directory (`SKILLS_DIR=… ./install.sh`),
  or just hand the host `SKILL.md` and tell it to follow `RUNBOOK.md`.
- **The judgment phases (3, 4, 7).** Where the runbook says "dispatch calls in parallel to
  subagents," a host without sub-agents just loops: run the prompt template per call/opportunity and
  append to the named JSON file. Same files, same result, slower. The council's four seats stay blind
  by running in fresh contexts.
- **Everything else is plain Python and plain JSON** — no host-specific APIs.

## Running in Claude cowork / cloud sandboxes

It runs unmodified, and the cloud sandbox is actually the *good* environment for it: it has Python
and the sub-agent tool, so the judgment phases (3, 4, 7) take the fast fan-out path — calls read in
parallel, the council's four seats run as parallel blind sub-agents — rather than the sequential
loop a thinner host falls back to.

Two practical notes:

- **Data in / reports out.** Upload your data folder into the session workdir and run the phases as
  in [`RUNBOOK.md`](RUNBOOK.md); download the five HTML pages from `reports/` at the end. The
  `.gitignore` keeps `raw/`, `canonical/`, `analysis/`, and `reports/` out of any commit, so nothing
  customer-specific lands in the repo even when the workspace is git-backed.
- **Scale across sessions.** A full run is roughly `4 × calls` lens reads, which can outlast one
  session. The skill is resumable — every phase writes to disk and the judgment phases skip work
  already in `lens_merged_by_call.json` / `syn_out/` — so you can pick up where a session left off,
  or scope a pilot first with `config.scope`.

On data residency: a model reads every transcript, so the call content goes to the model provider on
every lens read **in any host** — local Claude Code included. Running in Anthropic's cloud sandbox
therefore adds no new recipient for an Anthropic-hosted run; it just also keeps the files at rest in
the sandbox. The only case where the sandbox changes who sees the data is if you would otherwise run
the lenses on a *local or self-hosted* model — then keep the run local.

## License

MIT — see [LICENSE](LICENSE).

---

*Keywords: sales enablement, call audit, deal review, win-loss analysis, value selling, consequence
selling, Gap Selling, Challenger sale, CRM stage history, stalled deals, pipeline review, rep
coaching, transcript analysis, portable agent skill, Claude Code skill, Claude cowork, Codex skill.*
