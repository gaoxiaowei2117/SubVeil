#!/bin/bash
# 编译并打包成「SubVeil.app」
set -euo pipefail
cd "$(dirname "$0")"
APP="SubVeil.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
# 同时支持 Apple 芯片和 Intel，最低 macOS 12
MIN=12.0
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
for ARCH in arm64 x86_64; do
  swiftc -O -swift-version 5 -target "$ARCH-apple-macos$MIN" src/main.swift -o "$TMP/$ARCH"
done
lipo -create "$TMP/arm64" "$TMP/x86_64" -output "$APP/Contents/MacOS/SubVeil"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>SubVeil</string>
<key>CFBundleIdentifier</key><string>local.subveil</string>
<key>CFBundleName</key><string>SubVeil</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>12.0</string>
<key>LSUIElement</key><true/>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$APP"
ditto -c -k --keepParent "$APP" SubVeil.zip
echo "完成：$APP 和 SubVeil.zip"
