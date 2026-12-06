#!/usr/bin/env bash
set -euo pipefail
FDIR="$(cd "$(dirname "$0")/.." && pwd)/resources/fonts"
mkdir -p "$FDIR"
BASE="https://raw.githubusercontent.com/google/fonts/main"
curl -fsSL "$BASE/ofl/librecaslontext/LibreCaslonText%5Bwght%5D.ttf"        -o "$FDIR/LibreCaslonText-Var.ttf"
curl -fsSL "$BASE/ofl/librecaslontext/LibreCaslonText-Italic%5Bwght%5D.ttf" -o "$FDIR/LibreCaslonText-Italic-Var.ttf"
curl -fsSL "$BASE/apache/permanentmarker/PermanentMarker-Regular.ttf"       -o "$FDIR/PermanentMarker-Regular.ttf"
curl -fsSL "$BASE/apache/specialelite/SpecialElite-Regular.ttf"             -o "$FDIR/SpecialElite-Regular.ttf"
curl -fsSL "$BASE/ofl/anton/Anton-Regular.ttf"                              -o "$FDIR/Anton-Regular.ttf"
echo "Installed Google Fonts into $FDIR"
