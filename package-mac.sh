#!/bin/sh
set -eu
cd "$(dirname "$0")"

version=$(sed -n 's/^ *version: "\(.*\)"$/\1/p' package.blood)
blood_version=$(sed -n 's/^ *toolchain: "\(.*\)"$/\1/p' package.blood)
blood_notices="$HOME/.blood/toolchains/v$blood_version"
app="dist/Stream Buffer.app"
zip="dist/stream-buffer-$version-mac-arm64.zip"

rm -rf "$app" "$zip"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/licenses/blood"
blood build sbe.main -o dist/stream-buffer
cp dist/stream-buffer "$app/Contents/MacOS/stream-buffer"
iconset=$(mktemp -d)/icon.iconset
mkdir "$iconset"
swift icon.swift "$iconset"
iconutil -c icns "$iconset" -o "$app/Contents/Resources/icon.icns"
cp LICENSE "$app/Contents/Resources/licenses/"
cp "$blood_notices/LICENSE" "$blood_notices/THIRD-PARTY-NOTICES.md" "$blood_notices/UNICODE-LICENSE.txt" "$app/Contents/Resources/licenses/blood/"

cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CFBundleExecutable</key><string>stream-buffer</string>
	<key>CFBundleIconFile</key><string>icon</string>
	<key>CFBundleIdentifier</key><string>io.github.elmir39.stream-buffer</string>
	<key>CFBundleName</key><string>Stream Buffer</string>
	<key>CFBundlePackageType</key><string>APPL</string>
	<key>CFBundleShortVersionString</key><string>$version</string>
	<key>CFBundleVersion</key><string>$version</string>
	<key>LSMinimumSystemVersion</key><string>15.0</string>
	<key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

codesign --force --sign - "$app"
codesign --verify --strict "$app"
ditto -c -k --keepParent "$app" "$zip"
echo "$zip"
