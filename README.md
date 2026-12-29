# Realme 5i Control Center — v1.1

A desktop Android companion for Apple Silicon MacBooks, using Python/PySide6, the installed ADB tools, and scrcpy. It has a distinct graphical interface with a storage sidebar, searchable/sortable file table, icon grid, file details, PDF/image previews, downloads and uploads, and two screen-mirroring presets. No separate camera or lock-screen modes.

## Install on your MacBook Air M4

1. Download and unzip the package. Keep the files together.
2. Open Terminal and type `cd ` (including the space), then drag the extracted **Realme5iControlCenter** folder into Terminal and press Return.
3. Run:
   ```bash
   bash Install.command
   ```
   Homebrew is required (you already installed scrcpy with it). The installer uses your existing adb/scrcpy if available; otherwise installs them. It installs Homebrew Python 3.12 if necessary and creates an isolated Python virtual environment, then installs PySide6 from PyPI. An internet connection is required for missing dependencies. It does not use sudo or alter Gatekeeper settings.
4. The application opens. In Finder press Command+Shift+G, enter `~/Applications`, and drag **Realme 5i Control Center.app** to the Dock. You can launch it again from there.

If the app wrapper does not launch, run directly in Terminal:
```bash
"$HOME/Library/Application Support/Realme 5i Control Center/venv/bin/python" "$HOME/Library/Application Support/Realme 5i Control Center/main.py"
```

## Upgrade from version 1.0

Close the old application, extract this updated ZIP and run bash Install.command from the extracted folder again. It updates the existing files in place and preserves the configured destination, theme and other QSettings. The same Dock launcher should continue to work.

## Connect

Initial address: **192.168.43.1:5555** (your Realme 5i hotspot). Connect Mac to that hotspot and open the app. If Android has restarted or disabled TCP/IP ADB, connect USB, authorize your Mac on the phone and run `scrcpy --tcpip` once. Close the old mirroring window and launch the Control Center; unplug USB after verifying wireless works.

**New: Auto Detect Hotspot IP** is available when the Mac is directly connected to the Realme 5i hotspot. Stop mirroring if active, click the button and confirm the network. It reads the macOS default IPv4 gateway, tries only that private address on port 5555, and checks that the authorized Android device reports RMX2030 or Realme 5i before saving the address. It then opens Downloads. It does not scan networks or permanently enable ADB. If a VPN or another router provides the default gateway, use manual Address… instead.

When changing networks, both devices must be on a trusted, reachable network. In Realme Wi-Fi settings, inspect the phone's new IPv4 address. Click **Address…** and enter the IP with port 5555; click Connect. If ADB is still listening on port 5555, a USB cable is unnecessary. Some hotspots isolate clients, block ADB, or change the IP: the app cannot bypass those restrictions. If using the phone's own hotspot, its gateway address is often 192.168.43.1. Do not expose port 5555 to the internet. Android 10 generally requires a new USB initialization after reboot.

## Use

- **Screen mirroring:** High Quality (60 FPS maximum, 8 Mbps, 20 ms buffer) or Maximum Performance (60 FPS maximum, 12 Mbps, 10 ms buffer). Click Start mirroring. Both phone and laptop are usable. Closing the scrcpy window normally stops it. Failed launches/disconnections reported with nonzero exit codes retry up to five times at 300 ms intervals; actual connection time varies. Stop mirroring before changing mode or IP.
- **Files:** Select a sidebar location; double-click a folder. Use back/up, search current folder, and switch Grid/List. Click table headings to sort. Command-click multiple files and choose Download selected. Folder selection is for browsing, not bulk copying.
- **Upload:** Navigate to an existing phone folder, select Upload files, then select one or more Mac files. Existing names are preserved; duplicate filenames get a numbered suffix. Downloaded files go to ~/Downloads/Realme 5i by default; change the destination if desired.
- **Progress:** Progress is shown when the ADB CLI emits percentages; otherwise an indeterminate indicator shows that work is active. Cancel interrupts the current transfer; already completed transfers remain. Incomplete downloads are removed and interrupted uploads attempt to clean up temporary files. A disconnected phone may retain a hidden .realme-upload-* temporary file.
- **Preview/Open:** downloads a temporary local copy. Common images show in the details panel; PDF first page renders if QtPdf supports the file, and opens in the system PDF viewer. Other supported media/documents open in their associated app; executable formats are not opened automatically. Preview only trusted files. Temporary copies are cleaned on normal app exit.
- **Theme:** System (startup system/device appearance), Light, Dark. The address, theme, destination persist locally.
- **Security:** only shared storage beneath /sdcard is listed; symlinks and special files are skipped. Private/protected Android files may not be accessible. No automatic deletion of source files, cloud uploads, root, or permanent phone modifications. File transfer can use local bandwidth without using internet. Wireless ADB remains enabled after closing the app. To return to USB-only mode, use `adb -s 192.168.43.1:5555 usb` (replace the IP if changed); you may need USB for the next wireless session.

## Troubleshooting
- Device not connected: verify hotspot/Wi-Fi, check IP, confirm debugging authorization. Terminal: `adb devices` and `adb connect IP:5555`.
- Invalid/empty folder: some directories may not exist or be accessible. Click Internal storage and browse.
- Slow scrolling: use High Quality or reduce hotspot congestion; 60 FPS is a cap, not a guarantee. Scrcpy audio forwarding is unsupported on Android 10.
- No percent progress: ADB sometimes emits only completion output. The app still indicates activity.
- If upload fails, check target folder write permission and free space. Duplicate protection uses Android toybox `mv -n` and checks whether the temporary upload remains; a device-specific implementation may not support this. The application does not fall back to an overwriting move.

## Source and validation
- main.py — PySide6 GUI, asynchronous operations and scrcpy process handling.
- backend.py — ADB listing, duplicate handling and transfer helpers.
- requirements.txt — PySide6 dependency.
- Install.command — local installation and Dock launcher.
- test_backend.py — unit checks, using simulated directory listing/transfer commands.

The source is intended for macOS Apple Silicon and Android 10. Python syntax, shell syntax and backend tests can be verified without a phone. The actual macOS graphical runtime, wireless ADB and transfer behavior still require a device test. The app is locally installed, not notarized/distributed through the App Store.


## License and status

Original source: All Rights Reserved. PySide6, ADB, scrcpy and other dependencies retain their own terms. Source-level validation does not guarantee all hardware or mirroring modes. Do not expose ADB to the internet.
