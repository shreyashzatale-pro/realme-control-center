#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v brew >/dev/null; then
  echo "Install Homebrew from https://brew.sh first, then run Install.command again."
  exit 1
fi
command -v adb >/dev/null || brew install --cask android-platform-tools
command -v scrcpy >/dev/null || brew install scrcpy
if ! brew list --versions python@3.12 >/dev/null 2>&1; then
  brew install python@3.12
fi
PY="$(brew --prefix python@3.12)/bin/python3.12"
SUPPORT="$HOME/Library/Application Support/Realme 5i Control Center"
APP="$HOME/Applications/Realme 5i Control Center.app"
mkdir -p "$SUPPORT" "$APP/Contents/MacOS"
cp main.py backend.py requirements.txt "$SUPPORT/"
"$PY" -m venv "$SUPPORT/venv"
"$SUPPORT/venv/bin/python" -m pip install -r "$SUPPORT/requirements.txt"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>Launch</string>
<key>CFBundleIdentifier</key><string>local.realme.controlcenter</string>
<key>CFBundleName</key><string>Realme 5i Control Center</string>
<key>CFBundleDisplayName</key><string>Realme 5i Control Center</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>2</string>
<key>CFBundleShortVersionString</key><string>1.1</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cat > "$APP/Contents/MacOS/Launch" <<'LAUNCH'
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
SUPPORT="$HOME/Library/Application Support/Realme 5i Control Center"
exec "$SUPPORT/venv/bin/python" "$SUPPORT/main.py"
LAUNCH
chmod +x "$APP/Contents/MacOS/Launch"
# Sign the locally-created launcher with an ad-hoc signature; no security changes.
if command -v codesign >/dev/null; then codesign --force --sign - "$APP" || echo "Optional local signing failed; the source can still be launched from Terminal."; fi
echo "Installed in $APP"
echo "Drag the app from ~/Applications to your Dock."
open "$APP"
