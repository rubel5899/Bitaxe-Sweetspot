# Bitaxe Sweet Spot Finder — Draft Release Notes (v1.0.1)

## Summary
Packaging/release automation update for Bitaxe Sweet Spot Finder. Existing application functionality and design preserved.

## Assets (expected)
- `Bitaxe-Sweetspot-1.0.1-windows-x64-portable.exe`
- `Bitaxe-Sweetspot-1.0.1-windows-x64-portable.zip`
- `Bitaxe-Sweetspot-1.0.1-windows-x64-installer.exe`
- `Bitaxe-Sweetspot-1.0.1-macos-unsigned.app.zip` (**unsigned/not notarized**)
- `Bitaxe-Sweetspot-1.0.1-macos-unsigned.dmg` (**unsigned/not notarized**)
- `Bitaxe-Sweetspot-1.0.1-linux-x64.tar.gz`
- `bitaxe-sweetspot_1.0.1_amd64.deb`
- `Bitaxe-Sweetspot-1.0.1-linux-x64.AppImage` (best effort)
- `*-sha256.txt` checksum files

## Install
See `docs/RELEASE_PACKAGING.md`.

## macOS Gatekeeper Warning
macOS packages are unsigned and not notarized. Gatekeeper may block them. Right-click > Open or use Privacy & Security settings. Paid Apple Developer signing/notarization is required for frictionless public Mac distribution.

## Limitations
- Android not supported (no genuine Android app; no fake APK).
- Local Windows portable smoke test only; full miner/network behavior not retested in this packaging pass.
- CI platform smoke tests required before claiming cross-platform readiness.

## Checksums
See generated `*-sha256.txt` assets. Verify SHA256 before install.