#!/usr/bin/env bash
# TiRail – Debian-Pakete bauen:  tools/build_deb.sh [VERSION] [ARCH ...]
#   VERSION  z. B. 0.2.0 (Standard: aus server/__init__.py, plus Git-Stand)
#   ARCH     arm64 amd64 (Standard: beide)
# Ergebnis: dist/tirail_<VERSION>_<ARCH>.deb
#
# TiRail ist reines Python: der Inhalt ist für alle Architekturen gleich.
set -euo pipefail
export LC_ALL=C.UTF-8

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PKG="$ROOT/packaging/deb"
DIST="$ROOT/dist"

BASE_VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/server/__init__.py")"
VERSION="${1:-}"
if [ -z "$VERSION" ]; then
  if TAG="$(git -C "$ROOT" describe --tags --exact-match 2>/dev/null)"; then
    VERSION="${TAG#v}"
  else
    SHA="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
    VERSION="${BASE_VERSION}~git${SHA}"
  fi
fi
shift || true
ARCHS=("$@")
[ ${#ARCHS[@]} -gt 0 ] || ARCHS=(arm64 amd64)

mkdir -p "$DIST"
for ARCH in "${ARCHS[@]}"; do
  STAGE="$(mktemp -d)"
  trap 'rm -rf "$STAGE"' EXIT

  # Programmdateien
  install -d "$STAGE/usr/lib/tirail"
  cp -r "$ROOT/server" "$ROOT/client" "$ROOT/assets" "$STAGE/usr/lib/tirail/"
  cp "$ROOT/config.example.json" "$ROOT/layout.example.json" "$STAGE/usr/lib/tirail/"
  cp -r "$ROOT/examples" "$STAGE/usr/lib/tirail/"
  find "$STAGE/usr/lib/tirail" -name "__pycache__" -type d -prune -exec rm -rf {} +

  # Starter, Menüeintrag, Symbol, Dienste, Doku
  install -D -m 755 "$PKG/tirail-server" "$STAGE/usr/bin/tirail-server"
  install -D -m 755 "$PKG/tirail" "$STAGE/usr/bin/tirail"
  install -D -m 644 "$PKG/tirail.desktop" "$STAGE/usr/share/applications/tirail.desktop"
  install -D -m 644 "$ROOT/assets/tirail.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/tirail.svg"
  install -D -m 644 "$ROOT/assets/tirail.png" "$STAGE/usr/share/icons/hicolor/256x256/apps/tirail.png"
  install -D -m 644 "$PKG/tirail.service" "$STAGE/lib/systemd/system/tirail.service"
  install -D -m 644 "$PKG/tirail-can0.service" "$STAGE/lib/systemd/system/tirail-can0.service"
  install -d "$STAGE/usr/share/doc/tirail"
  cp "$ROOT/README.md" "$ROOT/API.md" "$STAGE/usr/share/doc/tirail/"
  [ -d "$ROOT/docs" ] && cp -r "$ROOT/docs" "$STAGE/usr/share/doc/tirail/"
  printf 'TiRail\nCopyright (c) 2026 Taxis Instruments\n' > "$STAGE/usr/share/doc/tirail/copyright"

  # Steuerdateien
  install -d "$STAGE/DEBIAN"
  SIZE="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
  sed -e "s/@VERSION@/$VERSION/" -e "s/@ARCH@/$ARCH/" -e "s/@SIZE@/$SIZE/" \
      "$PKG/control.in" > "$STAGE/DEBIAN/control"
  install -m 755 "$PKG/postinst" "$PKG/prerm" "$PKG/postrm" "$STAGE/DEBIAN/"

  # Rechte normalisieren
  find "$STAGE" -type d -exec chmod 755 {} +
  find "$STAGE/usr/lib/tirail" "$STAGE/usr/share" -type f -exec chmod 644 {} +

  OUT="$DIST/tirail_${VERSION}_${ARCH}.deb"
  dpkg-deb --root-owner-group --build -Zxz "$STAGE" "$OUT" >/dev/null
  echo "gebaut: $OUT"
  rm -rf "$STAGE"
  trap - EXIT
done
