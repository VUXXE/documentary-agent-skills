#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENTS_DIR="$HOME/.agents/skills"
CLAUDE_DIR="$HOME/.claude/skills"
GEMINI_DIR="$HOME/.gemini/config/skills"

mkdir -p "$AGENTS_DIR" "$CLAUDE_DIR" "$GEMINI_DIR" "$HOME/.claude/youtube"

for d in "$REPO_DIR"/skills/*; do
  [ -d "$d" ] || continue
  name="$(basename "$d")"
  rm -rf "$AGENTS_DIR/$name"
  cp -r "$d" "$AGENTS_DIR/$name"
  ln -sfn "$AGENTS_DIR/$name" "$GEMINI_DIR/$name"
  ln -sfn "$AGENTS_DIR/$name" "$CLAUDE_DIR/$name"
  echo "Installed skill: $name"
done

if [ ! -f "$HOME/.claude/youtube/voice.md" ]; then
  cp "$REPO_DIR/templates/voice.template.md" "$HOME/.claude/youtube/voice.md"
  echo "Created starter voice profile: $HOME/.claude/youtube/voice.md"
else
  echo "Keeping existing voice profile: $HOME/.claude/youtube/voice.md"
fi

echo ""
echo "Done! All skills installed into:"
echo "  - $AGENTS_DIR"
echo "  - $CLAUDE_DIR (symlinks)"
echo "  - $GEMINI_DIR (symlinks)"
echo ""
echo "Optional (recommended): build the reusable 8K engraved world maps (~15s):"
echo "  python3 \"$AGENTS_DIR/kaz-documentary/scripts/map_maker.py\" --global-master"
