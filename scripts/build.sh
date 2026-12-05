#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
VERSION="${VERSION:-1.0.0}"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Use an Apple Silicon Mac." >&2; exit 1; }
export DEVELOPER_DIR="${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APP="$WORK/Mellon.app"
REL="$APP/Contents"
mkdir -p "$REL/MacOS" "$REL/Resources" "$REL/PlugIns" "$ROOT/dist"
cp Sources/MellonWidget/MellonWidget.swift "$WORK/Widget.swift"
/usr/bin/python3 scripts/bundle-metadata.py "$WORK" "$VERSION"
xcodebuild -project "$WORK/MellonWidget.xcodeproj" -target MellonWidget -configuration Release -sdk macosx ARCHS=arm64 ONLY_ACTIVE_ARCH=YES BUILD_DIR="$WORK/build" OBJROOT="$WORK/obj" SYMROOT="$WORK/build" build > "$ROOT/dist/widget-build.log" 2>&1 || { tail -60 "$ROOT/dist/widget-build.log"; exit 1; }
/usr/bin/ditto "$WORK/build/Release/MellonWidget.appex" "$REL/PlugIns/MellonWidget.appex"
xcrun swiftc -parse-as-library -O -target arm64-apple-macos26.0 Sources/Mellon/Mellon.swift -o "$REL/MacOS/Mellon"
install -m 644 backend/lecture.py backend/audio_route.py "$REL/Resources/"
for f in silence.py avvisi.py; do
  [[ ! -f "backend/$f" ]] || install -m 644 "backend/$f" "$REL/Resources/"
done
if [[ -f assets/MellonLogo.icns ]]; then install -m 644 assets/MellonLogo.icns "$REL/Resources/"; fi
codesign --force --sign - "$APP"
codesign --verify --deep --strict "$APP"
STAGE="$WORK/release"
mkdir "$STAGE"
ditto "$APP" "$STAGE/Mellon.app"
install -m 755 scripts/setup.sh "$STAGE/Install Backend.command"
install -m 644 requirements.txt README.md CHANGELOG.md "$STAGE/"
ZIP="$ROOT/dist/Mellon-macOS-arm64.zip"
ditto -c -k --sequesterRsrc "$STAGE" "$WORK/Mellon-macOS-arm64.zip"
unzip -tq "$WORK/Mellon-macOS-arm64.zip"
rm -rf -- "$ROOT/dist/Mellon.app"
mv "$APP" "$ROOT/dist/Mellon.app"
mv -f "$WORK/Mellon-macOS-arm64.zip" "$ZIP"
(cd "$ROOT/dist"; shasum -a 256 Mellon-macOS-arm64.zip > SHA256SUMS)
printf 'Built and signature-checked %s\n' "$ZIP"
