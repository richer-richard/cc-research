#!/usr/bin/env bash
# cc-research: install the bare /research command into the user commands dir.
#
# The single source for the command is plugin/commands/research.md. This script
# exposes it as ~/.claude/commands/research.md so a bare `/research` works in any
# session, in addition to the plugin form `/cc-research:research`.
#
# Default: symlink (edits to the source propagate automatically).
# Use --copy for a static copy (re-run after editing the source).
#
# NOTE: the bare /research alias still requires the cc-research PLUGIN to be
# enabled, since the plugin supplies the shared researcher/local-researcher/
# synthesizer agents and the research-method skill.
set -euo pipefail

MODE="symlink"
for arg in "$@"; do
  case "$arg" in
    --copy) MODE="copy" ;;
    --symlink) MODE="symlink" ;;
    -h|--help)
      cat <<'EOF'
Usage: scripts/sync.sh [--symlink|--copy]

Installs <repo>/plugin/commands/research.md -> ~/.claude/commands/research.md
(honors $CLAUDE_CONFIG_DIR if set).

  --symlink   (default) link so source edits propagate
  --copy      static copy; re-run this script after editing the source
EOF
      exit 0 ;;
    *) echo "error: unknown argument: $arg (try --help)" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC="$REPO_DIR/plugin/commands/research.md"
DEST_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/commands"
DEST="$DEST_DIR/research.md"

[ -f "$SRC" ] || { echo "error: source command not found: $SRC" >&2; exit 1; }
mkdir -p "$DEST_DIR"

if [ -L "$DEST" ] && [ "$MODE" = "symlink" ] && [ "$(readlink "$DEST")" = "$SRC" ]; then
  echo "already linked: $DEST -> $SRC"
  exit 0
fi

if [ -e "$DEST" ] || [ -L "$DEST" ]; then
  echo "replacing existing: $DEST"
  rm -f "$DEST"
fi

if [ "$MODE" = "copy" ]; then
  cp "$SRC" "$DEST"
  echo "copied: $SRC -> $DEST (static; re-run after editing the source)"
else
  ln -s "$SRC" "$DEST"
  echo "linked: $DEST -> $SRC"
fi

echo
echo "Bare /research installed. Enable the plugin too (for the shared agents + skill):"
echo "  claude --plugin-dir \"$REPO_DIR/plugin\"      # this session"
echo "  # or install cc-research from a marketplace for all sessions"
