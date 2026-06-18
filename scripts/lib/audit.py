#!/usr/bin/env python3
"""Shared config + path helpers for the sales-call audit scripts. Plumbing only.

Every script resolves its run directory the same way: the AUDIT_WORKDIR environment variable, or a
--workdir argument, in that order. Inside the run directory the layout is fixed:

    <workdir>/
      config.json            run configuration (from schema/config.template.json, filled in Phase 0)
      company_context.md      what the company sells (read by the judgment prompts, not by code)
      raw/                    operator's untouched export (read only, never written, never committed)
      canonical/              ingest.py output: transcripts.json, deals.json, notes.json
      analysis/               intermediate plumbing + judgment artifacts
      reports/                the five HTML pages

No script in this kit reads a transcript for meaning. Code parses, joins, counts, and renders. All
judgment about what a call contains happens in the prompt templates, run by a model.
"""
import json, os, re, sys

# ---------------------------------------------------------------------------
def resolve_workdir(argv=None):
    """AUDIT_WORKDIR env var, or --workdir <path> on the command line."""
    argv = argv if argv is not None else sys.argv[1:]
    if "--workdir" in argv:
        i = argv.index("--workdir")
        if i + 1 < len(argv):
            return os.path.abspath(os.path.expanduser(argv[i + 1]))
    env = os.environ.get("AUDIT_WORKDIR")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    sys.exit("No run directory. Set AUDIT_WORKDIR or pass --workdir <path>.")

def _strip_docs(obj):
    """Drop __doc__ keys and the leading __doc__ string in arrays, so the template's inline
    documentation never leaks into computed output."""
    if isinstance(obj, dict):
        return {k: _strip_docs(v) for k, v in obj.items() if k != "__doc__"}
    if isinstance(obj, list):
        return [_strip_docs(v) for v in obj
                if not (isinstance(v, str) and v.startswith("__doc__"))]
    return obj

class Config:
    """Thin typed view over config.json. Generalizes everything the Enmovil run hard-coded."""
    def __init__(self, workdir):
        self.workdir = workdir
        with open(os.path.join(workdir, "config.json"), encoding="utf-8") as f:
            self.raw = _strip_docs(json.load(f))

    # --- org identity ---
    @property
    def org_name(self):          return self.raw.get("org_name", "the company")
    @property
    def product_oneliner(self):  return self.raw.get("product_oneliner", "")
    @property
    def as_of_date(self):        return self.raw.get("as_of_date", "")
    @property
    def recording_link_label(self): return self.raw.get("recording_link_label", "recording")
    @property
    def stall_label(self):       return (self.raw.get("terminology", {}) or {}).get("stall_label", "Stalled")

    # --- stage model ---
    @property
    def stage_map(self):         return self.raw.get("stage_map", {}) or {}
    @property
    def stage_order(self):       return self.raw.get("stage_order", []) or []
    @property
    def demo_stage(self):        return self.raw.get("demo_stage", "")
    @property
    def stalled_definition(self):return self.raw.get("stalled_definition", {}) or {}
    @property
    def caveats(self):           return self.raw.get("caveats", []) or []
    @property
    def partner_domains(self):   return set(d.lower() for d in (self.raw.get("partner_domains", []) or []))
    @property
    def name_fixes(self):        return self.raw.get("name_fixes", {}) or {}
    @property
    def custom_lens(self):       return self.raw.get("custom_lens")
    @property
    def scope(self):             return self.raw.get("scope", {}) or {}

    def stage_class(self, raw_stage):
        """Map a raw CRM stage label to one of open|won|lost|stalled. Unknown -> 'open'."""
        return (self.stage_map.get((raw_stage or "").strip()) or "open").strip().lower()

    # --- canonical path helpers ---
    def raw_dir(self):           return os.path.join(self.workdir, "raw")
    def canonical(self, name=""):return os.path.join(self.workdir, "canonical", name)
    def analysis(self, name=""): return os.path.join(self.workdir, "analysis", name)
    def reports(self, name=""):  return os.path.join(self.workdir, "reports", name)
    def context_md(self):        return os.path.join(self.workdir, "company_context.md")

    def ensure_dirs(self):
        for d in ("canonical", "analysis", "reports", os.path.join("analysis", "syn_out")):
            os.makedirs(os.path.join(self.workdir, d), exist_ok=True)

def load(argv=None):
    """Standard entry: resolve the workdir and return a Config."""
    return Config(resolve_workdir(argv))

# ---------------------------------------------------------------------------
def norm(s):
    """Normalize an account/company string for joining: lowercase, alphanumerics + single spaces."""
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    return path
