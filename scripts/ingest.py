#!/usr/bin/env python3
"""Phase 1 ingest. Raw export -> canonical JSON. PLUMBING ONLY.

This script parses STRUCTURE: it splits a transcript into speaker turns, reads CRM columns, and
joins stage-history rows. It never reads a transcript for meaning, never scores, never decides which
calls matter. Every call that parses into >=1 turn is carried forward in full.

Reads from <workdir>/raw/ (operator's untouched export) and writes <workdir>/canonical/:
    transcripts.json   one record per call, with full turns
    deals.json         one record per CRM opportunity, with stage_history
    notes.json         rep notes / CRM activity text (optional)

Layout it looks for (override any path in config.ingest):
    raw/transcripts/**    transcript files (.json .vtt .md .txt) in any nesting
    raw/crm/deals.csv     CRM opportunity export (or .json)        [or config.ingest.deals_file]
    raw/crm/stage_history.csv  stage-change log keyed by deal id   [optional]
    raw/notes/**          rep notes (.csv .json .txt .md)          [optional]

CRM column names are resolved by synonym heuristics; override with config.ingest.crm_columns and
config.ingest.stage_columns when the export uses unusual headers. Prints a coverage report so the
operator can confirm nothing was silently dropped before any reading begins.
"""
import csv, json, os, re, sys, glob
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import audit  # noqa: E402

csv.field_size_limit(10_000_000)

# ---------------------------------------------------------------------------
# CRM column synonym map. First matching header (case-insensitive) wins.
CRM_SYNONYMS = {
    "deal_id":      ["record id", "deal id", "opportunity id", "id", "opp id"],
    "deal_name":    ["deal name", "opportunity name", "name", "deal"],
    "account":      ["account name", "account", "company", "company name", "customer"],
    "owner":        ["deal owner", "owner", "opportunity owner", "account owner", "sales rep", "rep"],
    "current_stage":["stage", "deal stage", "sales stage", "current stage"],
    "amount":       ["annual recurring revenue", "arr", "amount", "deal value", "value", "acv", "tcv"],
    "currency":     ["currency", "currency code"],
    "created_at":   ["created time", "created date", "create date", "created", "open date"],
    "closed_at":    ["closing date", "close date", "closed date", "won/lost date"],
    "loss_reason":  ["loss reason", "lost reason", "reason lost", "closed lost reason"],
    "region":       ["region", "territory", "geo"],
    "type":         ["type", "deal type", "opportunity type"],
    "next_step":    ["next step", "next steps"],
}
MEDDIC_SYNONYMS = {
    "identify_pain":    ["identify pain", "pain", "implicate the pain"],
    "champion":         ["champion"],
    "economic_buyer":   ["economic buyer", "eb"],
    "metric":           ["metric", "metrics"],
    "decision_process": ["decision making process", "decision process"],
    "decision_criteria":["decision making criteria", "decision criteria"],
}
STAGE_SYNONYMS = {
    "deal_id":   ["record id", "deal id", "opportunity id", "id"],
    "stage":     ["stage (stage history)", "stage", "to stage", "new stage", "moved to"],
    "entered_at":["modified time (stage history)", "modified time", "changed at", "date", "timestamp", "entered"],
}

def _resolve_cols(fieldnames, synonyms, overrides):
    """Return {canonical_key: actual_header}. overrides win, then synonym substring match."""
    fn = list(fieldnames or [])
    low = {h.lower().strip(): h for h in fn}
    out = {}
    for key, cands in synonyms.items():
        if overrides.get(key) and overrides[key] in fn:
            out[key] = overrides[key]; continue
        for c in cands:
            # exact, then substring
            if c in low:
                out[key] = low[c]; break
        else:
            for c in cands:
                hit = next((h for lh, h in low.items() if c in lh), None)
                if hit:
                    out[key] = hit; break
    return out

# ---------------------------------------------------------------------------
def ingest_deals(cfg):
    ing = cfg.raw.get("ingest", {}) or {}
    deals_file = ing.get("deals_file") or _first_existing(cfg, ["crm/deals.csv", "crm/deals.json",
                                                                "crm/Deals.csv", "deals.csv"])
    if not deals_file:
        print("  no CRM deals file found; deals.json will be empty (CRM is required for the full run)")
        return []
    path = deals_file if os.path.isabs(deals_file) else os.path.join(cfg.raw_dir(), deals_file)
    rows = _load_rows(path)
    if not rows:
        return []
    cols = _resolve_cols(rows[0].keys(), CRM_SYNONYMS, ing.get("crm_columns", {}) or {})
    mcols = _resolve_cols(rows[0].keys(), MEDDIC_SYNONYMS, ing.get("meddic_columns", {}) or {})
    if "deal_id" not in cols:
        print(f"  WARNING: no deal-id column resolved in {os.path.basename(path)}; using row order")
    deals = {}
    for i, row in enumerate(rows):
        did = (row.get(cols.get("deal_id", ""), "") or "").strip() or f"row{i}"
        deals[did] = {
            "deal_id": did,
            "deal_name": _g(row, cols, "deal_name"),
            "account": _g(row, cols, "account"),
            "owner": _g(row, cols, "owner"),
            "amount": _g(row, cols, "amount"),
            "currency": _g(row, cols, "currency"),
            "current_stage": _g(row, cols, "current_stage"),
            "created_at": _g(row, cols, "created_at"),
            "closed_at": _g(row, cols, "closed_at"),
            "loss_reason": _g(row, cols, "loss_reason"),
            "region": _g(row, cols, "region"),
            "type": _g(row, cols, "type"),
            "next_step": _g(row, cols, "next_step"),
            "stage_history": [],
            "meddic_fill": {k: bool(_g(row, mcols, k)) for k in MEDDIC_SYNONYMS if k in mcols},
        }
    _attach_stage_history(cfg, ing, deals)
    return list(deals.values())

def _attach_stage_history(cfg, ing, deals):
    sh_file = ing.get("stage_history_file") or _first_existing(
        cfg, ["crm/stage_history.csv", "crm/Deal Stage History — Full.csv",
              "crm/stage_history.json", "stage_history.csv"])
    if not sh_file:
        # No separate log: synthesize a single-rung history from current_stage so the funnel still
        # has something to read. The operator is told in the report that stage history was thin.
        for d in deals.values():
            if d["current_stage"]:
                d["stage_history"] = [{"stage": d["current_stage"], "entered_at": d.get("created_at", "")}]
        print("  no stage-history file; deriving single-rung history from current stage")
        return
    path = sh_file if os.path.isabs(sh_file) else os.path.join(cfg.raw_dir(), sh_file)
    rows = _load_rows(path)
    if not rows:
        return
    cols = _resolve_cols(rows[0].keys(), STAGE_SYNONYMS, ing.get("stage_columns", {}) or {})
    by_deal = defaultdict(list)
    for row in rows:
        did = (row.get(cols.get("deal_id", ""), "") or "").strip()
        stage = (row.get(cols.get("stage", ""), "") or "").strip()
        when = (row.get(cols.get("entered_at", ""), "") or "").strip()
        if did and stage:
            by_deal[did].append({"stage": stage, "entered_at": when})
    for did, hist in by_deal.items():
        hist.sort(key=lambda r: r["entered_at"])  # ISO-ish strings sort chronologically
        if did in deals:
            deals[did]["stage_history"] = hist
        else:
            deals[did] = {"deal_id": did, "account": "", "owner": "", "current_stage": hist[-1]["stage"],
                          "amount": "", "currency": "", "created_at": "", "closed_at": "",
                          "loss_reason": "", "region": "", "type": "", "next_step": "",
                          "stage_history": hist, "meddic_fill": {}}

# ---------------------------------------------------------------------------
def ingest_transcripts(cfg):
    ing = cfg.raw.get("ingest", {}) or {}
    root = ing.get("transcripts_dir")
    root = (root if root and os.path.isabs(root) else os.path.join(cfg.raw_dir(), root or "transcripts"))
    files = [p for p in glob.glob(os.path.join(root, "**", "*"), recursive=True)
             if os.path.isfile(p) and not os.path.basename(p).startswith("_")
             and p.lower().endswith((".json", ".vtt", ".md", ".txt", ".srt"))]
    out, seen_ids, dropped = [], set(), []
    for fp in sorted(files):
        try:
            rec = parse_transcript(fp, cfg)
        except Exception as ex:  # a single malformed file must not abort the whole ingest
            dropped.append((os.path.basename(fp), f"parse error: {ex}"))
            continue
        if not rec or not rec.get("turns"):
            dropped.append((os.path.basename(fp), "no speaker turns parsed"))
            continue
        cid = rec["call_id"]
        if cid in seen_ids:        # id-duplicate: the ONLY kind of call we drop
            dropped.append((os.path.basename(fp), f"duplicate call_id {cid}"))
            continue
        seen_ids.add(cid)
        out.append(rec)
    return out, dropped, len(files)

def parse_transcript(fp, cfg):
    ext = os.path.splitext(fp)[1].lower()
    stem = os.path.splitext(os.path.basename(fp))[0]
    if ext == ".json":
        return _parse_json_transcript(fp, stem, cfg)
    if ext in (".vtt", ".srt"):
        return _parse_vtt(fp, stem, cfg)
    return _parse_text(fp, stem, cfg)

def _parse_json_transcript(fp, stem, cfg):
    data = json.load(open(fp, encoding="utf-8", errors="ignore"))
    d = data[0] if isinstance(data, list) and data else data
    if not isinstance(d, dict):
        return None
    cid = str(_first(d, ["id", "call_id", "meeting_id", "callId", "meetingId"]) or stem)
    title = _first(d, ["title", "name", "subject", "topic"]) or stem
    account = _first(d, ["account", "account_name", "company", "customer"]) or _account_from_name(title)
    when = _first(d, ["datetime", "date", "started_at", "start_time", "scheduled_at", "created"]) or ""
    url = _first(d, ["recording_url", "url", "report_url", "share_url", "permalink", "link"]) or ""
    parts = _json_participants(d, cfg)
    turns = _json_turns(d)
    return {"call_id": cid, "account": account, "datetime": when, "title": title,
            "source_format": "json", "recording_url": url, "participants": parts, "turns": turns}

def _json_turns(d):
    """Pull a turn list out of the common transcript JSON shapes."""
    for key in ["turns", "transcript", "segments", "sentences", "messages", "entries"]:
        seq = d.get(key)
        if isinstance(seq, list) and seq and isinstance(seq[0], dict):
            turns = []
            for s in seq:
                # gong-style: a monologue with nested sentences
                if isinstance(s.get("sentences"), list):
                    spk = _first(s, ["speakerName", "speaker", "speaker_name"]) or ""
                    for sub in s["sentences"]:
                        turns.append({"speaker": spk,
                                      "text": _first(sub, ["text", "raw"]) or "",
                                      "ts": str(_first(sub, ["start", "ts", "startTime"]) or "")})
                else:
                    turns.append({
                        "speaker": _first(s, ["speaker", "speaker_name", "speakerName", "name", "from"]) or "",
                        "text": _first(s, ["text", "raw", "content", "sentence", "value"]) or "",
                        "ts": str(_first(s, ["ts", "start", "startTime", "start_time", "timestamp", "offset"]) or "")})
            turns = [t for t in turns if (t["text"] or "").strip()]
            if turns:
                return turns
    return []

def _json_participants(d, cfg):
    out = []
    seq = None
    for key in ["participants", "attendees", "speakers", "parties", "people"]:
        if isinstance(d.get(key), list):
            seq = d[key]; break
    for p in (seq or []):
        if isinstance(p, str):
            out.append({"name": p, "side": "unknown", "role": ""})
        elif isinstance(p, dict):
            name = _first(p, ["name", "speaker", "displayName", "full_name"]) or ""
            email = _first(p, ["email", "emailAddress"]) or ""
            side = _first(p, ["side", "affiliation"]) or _side_from_email(email, cfg)
            out.append({"name": name, "side": _norm_side(side), "role": _first(p, ["role", "title"]) or ""})
    return out

# header keys recognized in markdown/text transcripts (Enmovil/Read.ai style and generic)
_HDR = {
    "datetime": [r"date/?time[^:]*", r"date", r"meeting date"],
    "mid":      [r"meeting id", r"call id", r"id"],
    "report":   [r"report", r"recording", r"recording url", r"link", r"share link"],
    "title":    [r"title", r"meeting", r"subject", r"topic"],
    "attended": [r"attended", r"attendees", r"participants"],
    "invited":  [r"invited[^:]*"],
}
def _parse_text(fp, stem, cfg):
    txt = open(fp, encoding="utf-8", errors="ignore").read()
    head = txt[:3000]
    hv = {}
    for key, pats in _HDR.items():
        for pat in pats:
            m = re.search(r"(?im)^\**\s*" + pat + r"\s*:?\**\s*[:\-]\s*(.+)$", head)
            if m:
                hv[key] = m.group(1).strip().strip("*").strip(); break
    cid = hv.get("mid") or stem
    if not hv.get("title"):
        h1 = re.search(r"(?m)^#\s+(.+?)\s*$", head)  # fall back to the first markdown H1 heading
        if h1:
            hv["title"] = h1.group(1).strip()
    title = hv.get("title") or stem
    account = _account_from_name(title)
    emails = sorted(set(e.lower() for e in re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", head)))
    parts = []
    for nm in re.split(r"[;,]", hv.get("attended", "")) + re.split(r"[;,]", hv.get("invited", "")):
        nm = re.sub(r"\([^)]*\)", "", nm).strip()
        if nm and len(nm) > 1:
            parts.append({"name": nm, "side": "unknown", "role": ""})
    for em in emails:
        parts.append({"name": em, "side": _side_from_email(em, cfg), "role": ""})
    turns = _parse_text_turns(txt)
    return {"call_id": cid, "account": account, "datetime": hv.get("datetime", ""), "title": title,
            "source_format": "text", "recording_url": hv.get("report", ""),
            "participants": _dedup_parts(parts), "turns": turns}

_TURN = re.compile(r"^\s*([A-Z0-9][\w .'&/-]{0,48}?)\s*(?:\(([0-9:.]+)\))?\s*:\s+(.*\S)\s*$")
def _parse_text_turns(txt):
    turns = []
    for line in txt.splitlines():
        if line.lstrip().startswith(("#", "**", ">", "---", "|")):
            continue
        m = _TURN.match(line)
        if m and " " not in m.group(1).strip()[:1]:  # speaker label, not prose with a colon
            turns.append({"speaker": m.group(1).strip(), "ts": (m.group(2) or "").strip(),
                          "text": m.group(3).strip()})
    return turns

_VTT_TS = re.compile(r"(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?)\s*-->")
_VTT_SPK = re.compile(r"^\s*(?:<v\s+([^>]+)>|([A-Z][\w .'&/-]{0,40}?):)\s*(.*)$")
def _parse_vtt(fp, stem, cfg):
    turns, cur_ts = [], ""
    for line in open(fp, encoding="utf-8", errors="ignore"):
        line = line.rstrip("\n")
        if not line.strip() or line.strip().upper() in ("WEBVTT",) or line.strip().isdigit():
            continue
        m = _VTT_TS.search(line)
        if m:
            cur_ts = m.group(1); continue
        sm = _VTT_SPK.match(line)
        if sm:
            spk = (sm.group(1) or sm.group(2) or "").strip()
            text = re.sub(r"</?v[^>]*>", "", sm.group(3) or "").strip()
            if text:
                turns.append({"speaker": spk, "ts": cur_ts, "text": text})
        elif turns:
            turns[-1]["text"] += " " + line.strip()
    return {"call_id": stem, "account": _account_from_name(stem), "datetime": "", "title": stem,
            "source_format": "vtt", "recording_url": "", "participants": [], "turns": turns}

# ---------------------------------------------------------------------------
def ingest_notes(cfg):
    ing = cfg.raw.get("ingest", {}) or {}
    root = ing.get("notes_dir")
    root = (root if root and os.path.isabs(root) else os.path.join(cfg.raw_dir(), root or "notes"))
    if not os.path.isdir(root):
        return []
    out = []
    for fp in sorted(glob.glob(os.path.join(root, "**", "*"), recursive=True)):
        if not os.path.isfile(fp):
            continue
        low = fp.lower()
        if low.endswith((".csv",)):
            for row in _load_rows(fp):
                text = " ".join(str(v) for v in row.values() if v)
                out.append({"account": _first(row, ["Account Name", "account", "Company"]) or "",
                            "deal_id": _first(row, ["Record Id", "deal id", "Related To"]) or "",
                            "author": _first(row, ["owner", "Created By", "author"]) or "",
                            "datetime": _first(row, ["Created Time", "date"]) or "", "text": text})
        elif low.endswith((".json",)):
            data = json.load(open(fp, encoding="utf-8", errors="ignore"))
            for n in (data if isinstance(data, list) else [data]):
                if isinstance(n, dict):
                    out.append({"account": _first(n, ["account", "company"]) or "",
                                "deal_id": _first(n, ["deal_id", "record_id"]) or "",
                                "author": _first(n, ["author", "owner"]) or "",
                                "datetime": _first(n, ["datetime", "date"]) or "",
                                "text": _first(n, ["text", "note", "body", "content"]) or ""})
        elif low.endswith((".txt", ".md")):
            out.append({"account": _account_from_name(os.path.basename(fp)), "deal_id": "", "author": "",
                        "datetime": "", "text": open(fp, encoding="utf-8", errors="ignore").read()})
    return out

# ---------------------------------------------------------------------------
def _load_rows(path):
    if path.lower().endswith(".json"):
        data = json.load(open(path, encoding="utf-8", errors="ignore"))
        return data if isinstance(data, list) else [data]
    with open(path, newline="", encoding="utf-8-sig", errors="ignore") as f:
        return list(csv.DictReader(f))

def _first_existing(cfg, rels):
    for r in rels:
        p = os.path.join(cfg.raw_dir(), r)
        if os.path.exists(p):
            return r
    return None

def _g(row, cols, key):
    return (row.get(cols.get(key, ""), "") or "").strip() if cols.get(key) else ""

def _first(d, keys):
    for k in keys:
        for kk in (k, k.lower(), k.replace(" ", "_")):
            if isinstance(d, dict) and d.get(kk) not in (None, ""):
                return d[kk]
    return None

def _account_from_name(title):
    """Best-effort account from a meeting title like 'Acme <> OurCo - Demo'. Plumbing heuristic; the
    authoritative account join happens in link.py against the CRM. Empty is fine."""
    t = re.split(r"\s*[<>|/]+\s*|\s+[-–]\s+", title or "")
    return (t[0].strip() if t else "").strip()

def _norm_side(s):
    s = (s or "").strip().lower()
    if s in ("rep", "internal", "host", "seller", "sales"): return "rep"
    if s in ("prospect", "customer", "external", "buyer", "guest"): return "prospect"
    if s in ("partner", "consultant", "advisor"): return "partner"
    return "unknown"

def _side_from_email(email, cfg):
    dom = (email.split("@", 1)[1].lower() if "@" in (email or "") else "")
    if not dom:
        return "unknown"
    if dom in set(d.lower() for d in (cfg.raw.get("org_domains", []) or [])):
        return "rep"
    if dom in cfg.partner_domains:
        return "partner"
    return "prospect"

def _dedup_parts(parts):
    seen, out = set(), []
    for p in parts:
        k = (p["name"].lower(), "@" in p["name"])
        if p["name"] and k not in seen:
            seen.add(k); out.append(p)
    return out

# ---------------------------------------------------------------------------
def main():
    cfg = audit.load()
    cfg.ensure_dirs()
    print("=" * 70); print("PHASE 1 INGEST  (raw -> canonical, structure only)"); print("=" * 70)

    deals = ingest_deals(cfg)
    audit.write_json(cfg.canonical("deals.json"), deals)

    transcripts, dropped, n_files = ingest_transcripts(cfg)
    audit.write_json(cfg.canonical("transcripts.json"), transcripts)

    notes = ingest_notes(cfg)
    audit.write_json(cfg.canonical("notes.json"), notes)

    total_turns = sum(len(t["turns"]) for t in transcripts)
    with_url = sum(1 for t in transcripts if t.get("recording_url"))
    with_acct = sum(1 for t in transcripts if t.get("account"))
    print(f"CRM deals parsed            : {len(deals)}")
    print(f"  with stage_history rows   : {sum(1 for d in deals if d.get('stage_history'))}")
    print(f"transcript files seen       : {n_files}")
    print(f"  parsed to canonical calls : {len(transcripts)}  (every one carried forward in full)")
    print(f"  dropped (only id-dupes /  : {len(dropped)}")
    print(f"   unparseable files)")
    print(f"  total speaker turns       : {total_turns:,}")
    print(f"  calls with recording url  : {with_url}/{len(transcripts)}")
    print(f"  calls with an account hint: {with_acct}/{len(transcripts)}")
    print(f"rep notes parsed            : {len(notes)}")
    if dropped:
        print("\ndropped files (review these — none should be a real, unique call):")
        for name, why in dropped[:40]:
            print(f"   {name}  -> {why}")
        if len(dropped) > 40:
            print(f"   ... and {len(dropped) - 40} more")
    if with_url < len(transcripts):
        print("\nNOTE: calls without a recording url will render 'no link' in the report. If your "
              "source has share links, map them via config.ingest before reading.")
    print("=" * 70)
    print(f"canonical written to {cfg.canonical()}")

if __name__ == "__main__":
    main()
