# Bitaxe Sweet Spot Finder — Release Packaging

## Version
- Packaging target: `1.0.1` (update via workflow input/tag before release)

## Supported / Generated Packages
| Platform | Package | Status |
|---|---|---|
| Windows 10/11 x64 | Portable EXE (`Bitaxe-Sweetspot-<version>-windows-x64-portable.exe`) | Buildable in CI; local smoke build tested |
| Windows 10/11 x64 | Installer (`Bitaxe-Sweetspot-<version>-windows-x64-installer.exe`, Inno Setup) | Buildable in CI; not locally tested (Inno Setup not installed) |
| Windows 10/11 x64 | Portable ZIP | Buildable in CI |
| macOS | Unsigned `.app.zip` and unsigned `.dmg` | Buildable in CI; **unsigned/not notarized** |
| Linux x64 | `.tar.gz`, `.deb`, AppImage (best effort) | Buildable in CI |
| Android | — | **Unsupported / not genuine**. This is a LAN miner tuning desktop tool; no Android codebase exists. No fake APK. |

## Installation Instructions

### Windows Portable EXE
1. Download `Bitaxe-Sweetspot-<version>-windows-x64-portable.exe`.
2. Place it in a writable folder (not `C:\Program Files`).
3. Double-click the EXE. Allow private-network firewall access if prompted.
4. Enter miner IP and follow on-screen prompts.

### Windows Installer
1. Download `Bitaxe-Sweetspot-<version>-windows-x64-installer.exe`.
2. Run installer and follow wizard.
3. Launch from Start Menu/Desktop shortcut.

### macOS (UNSIGNED / NOT NOTARIZED)
1. Download `Bitaxe-Sweetspot-<version>-macos-unsigned.dmg` or `.app.zip`.
2. Open/copy `Bitaxe-Sweetspot.app` to Applications.
3. **Gatekeeper warning expected** because package is unsigned and not notarized.
4. If blocked: right-click app > **Open** > **Open**, or System Settings > Privacy & Security > allow the app.
5. Paid Apple Developer ID signing + notarization are required for frictionless public Mac distribution. Do not claim unrestricted public Mac readiness.

### Linux
- **tar.gz**: extract and run `./bitaxe-sweetspot --help` / run binary. Ensure executable bit set.
- **DEB**: `sudo dpkg -i bitaxe-sweetspot_<version>_amd64.deb` then run `/opt/bitaxe-sweetspot/Bitaxe-Sweetspot` or desktop entry.
- **AppImage**: `chmod +x Bitaxe-Sweetspot-<version>-linux-x64.AppImage` then run it.

## Checksums
Each CI build generates SHA256 checksum files per platform. Verify before running:

Windows PowerShell:
```powershell
Get-FileHash .\Bitaxe-Sweetspot-<version>-windows-x64-portable.exe -Algorithm SHA256
```

macOS/Linux:
```bash
shasum -a 256 Bitaxe-Sweetspot-<version>-macos-unsigned.dmg
sha256sum Bitaxe-Sweetspot-<version>-linux-x64.tar.gz
```

## Smoke Tests / Known Limits
- Local smoke-tested on Windows 11: PyInstaller portable build launched and `--help` returned expected flags (`--ip`, `--serve`). No real miner sweep, no networked Bitaxe, no installer test, no clean VM test.
- macOS/Linux/AppImage/DEB/installer require GitHub Actions runner validation. Do not claim untested platform works until CI artifacts are smoke-tested.
- Unsigned macOS packages will trigger Gatekeeper. No paid Apple signing/notarization performed.

## Build Source / Safety
- Build from clean repository source/CI checkout.
- Do not bundle secrets. No paid services used.
- Existing app functionality/design preserved; packaging files/workflows added only.