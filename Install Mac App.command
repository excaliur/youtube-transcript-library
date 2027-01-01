#!/bin/zsh
# Builds "Transcript Library" and puts it in Applications. Run it again after moving this folder.
# The transcripts stay in this folder: the app only opens them.
set -e
here="${0:A:h}"
dest="${1:-/Applications}"
if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "Apple's command line tools are missing. Run: xcode-select --install"
  exit 1
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
app="$tmp/Transcript Library.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
xcrun swiftc -O -swift-version 5 "$here/mac/main.swift" -o "$app/Contents/MacOS/Transcript Library"
xcrun swiftc "$here/mac/icon.swift" -o "$tmp/icon"
"$tmp/icon" "$tmp/AppIcon.iconset"
iconutil -c icns "$tmp/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"
plist="$app/Contents/Info.plist"
plutil -create xml1 "$plist"
set_key() { plutil -insert "$1" "-$2" "$3" "$plist" }
set_key CFBundleName string "Transcript Library"
set_key CFBundleDisplayName string "Transcript Library"
set_key CFBundleIdentifier string "local.transcript-library"
set_key CFBundleExecutable string "Transcript Library"
set_key CFBundleIconFile string AppIcon
set_key CFBundlePackageType string APPL
set_key CFBundleShortVersionString string 1.0
set_key CFBundleVersion string 1
set_key LSMinimumSystemVersion string 12.0
set_key NSHighResolutionCapable bool true
set_key NSAppTransportSecurity json '{"NSAllowsLocalNetworking":true}'
set_key NSDocumentsFolderUsageDescription string "Your transcript library is kept in this folder."
set_key NSDownloadsFolderUsageDescription string "Transcripts you download are saved here."
set_key LibraryFolder string "$here"
codesign --force --sign - "$app"
rm -rf "$dest/Transcript Library.app"
ditto "$app" "$dest/Transcript Library.app"
echo "Installed: $dest/Transcript Library.app"
