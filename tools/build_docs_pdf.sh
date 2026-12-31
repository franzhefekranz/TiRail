#!/usr/bin/env bash
# TiRail – baut die Dokumentation als PDF:  tools/build_docs_pdf.sh [ausgabe.pdf]
# Benötigt: pandoc, Google Chrome oder Chromium (headless), Schrift DejaVu.
set -euo pipefail
export LC_ALL=C.UTF-8 LANG=C.UTF-8

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/build/TiRail-Dokumentation.pdf}"
BUILD="$ROOT/build"
mkdir -p "$BUILD" "$(dirname "$OUT")"

VERSION="$(git -C "$ROOT" describe --tags --always --dirty 2>/dev/null || echo dev)"
DATE="$(date +%d.%m.%Y)"

CHROME=""
for c in google-chrome google-chrome-stable chromium chromium-browser; do
  if command -v "$c" >/dev/null 2>&1; then CHROME="$c"; break; fi
done
[ -n "$CHROME" ] || { echo "Kein Chrome/Chromium gefunden" >&2; exit 1; }

echo "Pandoc: Markdown → HTML (Version $VERSION)"
pandoc "$ROOT/docs/anleitung.md" "$ROOT/docs/testkreis.md" "$ROOT/docs/anlage.md" "$ROOT/docs/zubehoer.md" "$ROOT/API.md" \
  --from markdown --to html5 --standalone --embed-resources \
  --resource-path="$ROOT/docs:$ROOT" \
  --css "$ROOT/docs/pdf.css" \
  --toc --toc-depth=2 --number-sections --no-highlight \
  --metadata date="Stand $DATE · Version $VERSION" \
  --metadata pagetitle="TiRail – Anleitung" \
  --output "$BUILD/TiRail-Dokumentation.html"

echo "Chrome ($CHROME): HTML → PDF"
"$CHROME" --headless=new --no-sandbox --disable-gpu \
  --no-pdf-header-footer --print-to-pdf-no-header \
  --print-to-pdf="$OUT" "file://$BUILD/TiRail-Dokumentation.html" 2>/dev/null

[ -s "$OUT" ] || { echo "PDF wurde nicht erzeugt" >&2; exit 1; }
echo "Fertig: $OUT ($(du -h "$OUT" | cut -f1))"
