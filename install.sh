#!/usr/bin/env bash
# salescallaudit — installer
#
# Installs the skill into your agent's skills directory by copying the whole
# tree (this is a multi-file skill: SKILL.md + RUNBOOK.md + prompts/ + scripts/
# + schema/). Works from a local clone or straight from GitHub.
#
#   One-liner (from GitHub):
#     curl -fsSL https://raw.githubusercontent.com/vignesh-sabhahit/salescallaudit/main/install.sh | bash
#
#   From a local clone:
#     ./install.sh
#
#   Custom location:
#     SKILLS_DIR="$HOME/.config/codex/skills" ./install.sh
#
set -euo pipefail

REPO="https://github.com/vignesh-sabhahit/salescallaudit.git"
NAME="salescallaudit"
SKILLS_DIR="${SKILLS_DIR:-$HOME/.claude/skills}"
DEST="$SKILLS_DIR/$NAME"

say() { printf '  %s\n' "$*"; }

printf '\nInstalling %s → %s\n\n' "$NAME" "$DEST"
mkdir -p "$SKILLS_DIR"

# Are we already inside a checkout of the skill? (has SKILL.md + scripts/ingest.py)
SRC=""
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$SELF_DIR" ] && [ -f "$SELF_DIR/SKILL.md" ] && [ -f "$SELF_DIR/scripts/ingest.py" ]; then
  SRC="$SELF_DIR"
fi

copy_tree() {
  # $1 = source dir. Copy only the skill's own files; never copy run data.
  local src="$1"
  rm -rf "$DEST"
  mkdir -p "$DEST"
  for item in SKILL.md RUNBOOK.md README.md agent.json LICENSE .gitignore prompts schema scripts examples; do
    [ -e "$src/$item" ] && cp -R "$src/$item" "$DEST/"
  done
  # strip any stray pyc / run artifacts that a local checkout might carry
  find "$DEST" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
  rm -rf "$DEST"/raw "$DEST"/canonical "$DEST"/analysis "$DEST"/reports 2>/dev/null || true
}

if [ -n "$SRC" ]; then
  say "Found a local checkout — copying from $SRC"
  copy_tree "$SRC"
elif command -v git >/dev/null 2>&1; then
  say "Cloning $REPO"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT
  git clone --depth 1 "$REPO" "$TMP/$NAME" >/dev/null 2>&1
  copy_tree "$TMP/$NAME"
else
  say "git not found — downloading tarball"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT
  curl -fsSL "https://github.com/vignesh-sabhahit/salescallaudit/archive/refs/heads/main.tar.gz" \
    | tar -xz -C "$TMP"
  copy_tree "$TMP/$NAME-main"
fi

# Sanity check
if [ -f "$DEST/SKILL.md" ] && [ -f "$DEST/RUNBOOK.md" ] && [ -f "$DEST/scripts/ingest.py" ]; then
  printf '\n✓ Installed.\n\n'
  say "Files: $(find "$DEST" -type f | wc -l | tr -d ' ') under $DEST"
  printf '\nNext:\n'
  say "• In Claude Code / Codex / any agent that loads ~/.claude/skills, invoke:  /salescallaudit"
  say "• Or point your agent at $DEST/SKILL.md and it will follow RUNBOOK.md."
  say "• Needs Python 3.9+ (stdlib only) and a model the host already provides."
  printf '\n'
else
  printf '\n✗ Install incomplete — %s is missing core files.\n\n' "$DEST" >&2
  exit 1
fi
