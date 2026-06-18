#!/usr/bin/env python3
"""Anti-slop gate. Scans report prose for banned LLM-tell constructs and exits non-zero with a
line-cited list if any are found. Run against the final HTML before shipping.

Verbatim cited evidence (prospect/rep quotes) is exempt: it is data, not authored prose. Anything in
a <blockquote>, a <q>, or an element with class containing "verbatim" is removed before scanning, so
a banned word a prospect actually said never trips the gate. The report generator must put only raw
text inside those elements.

Usage: python3 antislop_check.py <file> [<file> ...]
"""
import sys, re, html

BANNED_WORDS = ["delve", "underscore", "underscores", "underscoring", "showcase", "showcases",
    "showcasing", "pivotal", "crucial", "landscape", "tapestry", "testament", "realm", "beacon",
    "foster", "fosters", "bolster", "bolsters", "garner", "garners", "meticulous", "vibrant",
    "intricate", "seamless", "seamlessly", "robust", "leverage", "leverages", "leveraging"]

PARTICIPLE_TAILS = ["highlighting", "underscoring", "emphasizing", "reflecting", "symbolizing",
    "showcasing", "demonstrating that", "illustrating that"]

def _blank(m):
    return "\n" * m.group(0).count("\n")

def drop_verbatim(s):
    s = re.sub(r"<blockquote\b[^>]*>.*?</blockquote>", _blank, s, flags=re.S | re.I)
    s = re.sub(r"<q\b[^>]*>.*?</q>", _blank, s, flags=re.S | re.I)
    s = re.sub(r'<(\w+)[^>]*class="[^"]*verbatim[^"]*"[^>]*>.*?</\1>', _blank, s, flags=re.S | re.I)
    return s

def strip_html(s):
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = drop_verbatim(s)
    s = re.sub(r"<[^>]+>", " ", s)
    return html.unescape(s)

def check(path):
    raw = open(path, encoding="utf-8", errors="ignore").read()
    is_html = path.lower().endswith((".html", ".htm"))
    text = strip_html(raw) if is_html else raw
    violations = []
    for n, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if "—" in line or "–" in line:
            violations.append((n, "em/en dash", line.strip()[:90]))
        if "“" in line or "”" in line or "‘" in line or "’" in line:
            violations.append((n, "curly quote", line.strip()[:90]))
        if re.search(r"\bnot just\b.*\bbut\b", low) or re.search(r"\bit'?s not\b.*\bit'?s\b", low) \
           or re.search(r"\bnot\b[^.,;]{0,40}\bbut rather\b", low):
            violations.append((n, "not-X-but-Y", line.strip()[:90]))
        for w in BANNED_WORDS:
            if re.search(r"\b" + re.escape(w) + r"\b", low):
                violations.append((n, f"banned word: {w}", line.strip()[:90]))
        for p in PARTICIPLE_TAILS:
            if re.search(r",\s*" + re.escape(p), low):
                violations.append((n, f"participle tail: {p}", line.strip()[:90]))
        if re.search(r"\b(experts (say|argue|believe)|studies show|research shows|it is widely)\b", low):
            violations.append((n, "vague attribution", line.strip()[:90]))
        if re.search(r"have you ever (wondered|thought|imagined)", low):
            violations.append((n, "opening hook", line.strip()[:90]))
    return violations

def main():
    files = sys.argv[1:]
    if not files:
        print("usage: antislop_check.py <file> ..."); sys.exit(2)
    total = 0
    for f in files:
        v = check(f)
        total += len(v)
        print(f"\n=== {f}: {len(v)} violation(s) ===")
        for n, kind, snip in v[:200]:
            print(f"  L{n:5}  {kind:22}  {snip}")
    print(f"\nTOTAL VIOLATIONS: {total}")
    sys.exit(1 if total else 0)

if __name__ == "__main__":
    main()
