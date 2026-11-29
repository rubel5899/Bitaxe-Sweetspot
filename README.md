# Bitaxe Sweet Spot Finder

Find the most efficient frequency + voltage for a **Bitaxe Gamma 601 / 602 (BM1370)** by actually running the miner at each point and measuring hashrate, power, and temperature.

> **Warning:** this tool changes real settings on real hardware and can reboot your miner. Overclocking may void your warranty. Use it at your own risk.

## Download (Windows 10 / 11)

Go to the [latest release](../../releases/latest) and download either file:

| File | Use it when |
| --- | --- |
| `Bitaxe-Sweetspot.exe` | You want the standalone app. No Python install needed. |
| `Bitaxe-Sweetspot-v1.0.0.zip` | You want the EXE **and** the source, config, docs and launchers. |

Unzip, double-click `Bitaxe-Sweetspot.exe`, enter your miner's IP, and a live dashboard opens in your browser.

To run straight from source instead, download this repository, install Python 3.10+, and double-click `Run-Sweetspot.bat`.

## What it does

- Two-stage adaptive sweep: a coarse pass followed by a fine pass around the best point.
- Measures real hashrate, power, ASIC/VR temperature, fan speed and hardware error rate at every point.
- Ranks results by efficiency (J/TH), hashrate (TH/s), or lets you pick at the end.
- Live dashboard for your PC and phone, including the miner's own log stream.
- Hard safety limits stop the sweep immediately if temperature or error rate is exceeded.
- Saves every run to `results\`, and restores the miner's original settings if you interrupt the sweep.
- Can tune several miners at once, each in its own window and dashboard.

## Quick start

1. Connect the Bitaxe to the same network as your PC and note its IP (e.g. `192.168.0.154`).
2. Double-click `Bitaxe-Sweetspot.exe`.
3. Enter the miner IP.
4. Choose a sweep: **Quick** (~1 hour, 8 points), **Full** (~6 hours, 45 points), **Deep** (~15 hours, 120 points), or **Custom**.
5. Choose the priority: **Most efficient**, **Most hashrate**, or **pick at the end**.
6. Confirm with `y`. The dashboard opens in your browser.
7. At the end, the best stable point is written to the miner automatically.

If Windows asks for firewall permission for Python or the EXE, allow it on **private networks**.

## Multiple miners

Double-click `Run-Multiple-Miners.bat` and enter IPs separated by commas:

```
192.168.0.154,192.168.0.155
```

Each miner gets its own window, sweep and dashboard port (8080, 8081, ...).

## Phone dashboard

The sweep keeps running on your PC; your phone is just a remote screen.

1. Start a sweep. The console prints a URL such as `http://192.168.0.216:8080/`.
2. Open it on your phone on the same Wi-Fi.
3. Add it to the home screen: iPhone **Share > Add to Home Screen**, Android **3-dot menu > Add to Home screen**.

It refreshes every 5 seconds and needs no app. `Serve-Phone.bat` shows the newest report without starting a sweep. The dashboard is read-only â€” it cannot change miner settings.

## Configuration (`config.json`)

| Setting | Default | Meaning |
| --- | --- | --- |
| `start_freq` / `end_freq` | 400 / 1000 | Frequency sweep range (MHz) |
| `start_voltage` / `end_voltage` | 1000 / 1400 | Voltage sweep range (mV) |
| `adaptive` | `true` | Coarse pass, then fine pass around the winner |
| `settle_time_seconds` | 150 | Wait after each setting change |
| `measure_time_seconds` | 300 | Measurement window per point |
| `samples_per_point` | 6 | Samples averaged per point |
| `max_asic_temp_c` / `max_vr_temp_c` | 75 / 87 | Thermal limits (degrees C) |
| `max_error_pct` | 2.0 | Hardware error limit (%) |
| `auto_apply_best` | `true` | Apply the winning point at the end |
| `ask_before_apply` | `true` | Confirm before writing settings |
| `restore_original` | `false` | Restore original settings after a normal finish |
| `web_ui` / `web_port` | `true` / 8080 | Enable dashboard and set its port |
| `hide_console` | `true` | Minimise the console during a sweep |
| `miner_log_poll_seconds` | 3 | How often the miner log is fetched |

## Files in this repository

| File | Purpose |
| --- | --- |
| `Bitaxe-Sweetspot.exe` | Ready-to-run Windows build |
| `sweetspot_combined.py` | The program (Python standard library only) |
| `config.json` | Sweep and safety settings |
| `Run-Sweetspot.bat` | Launcher for the Python script |
| `Run-Multiple-Miners.bat` | Launch a sweep per miner |
| `Open-Dashboard.bat` | Re-open the last report |
| `Serve-Phone.bat` | Serve the newest report without a sweep |
| `Bitaxe-Sweetspot-TMP.spec` | PyInstaller build recipe |
| `LIVE_REPORT_*.html`, `live_*.log`, `results/` | Anonymized example outputs |

The sample HTML, logs and CSVs come from real runs with wallet addresses and worker names replaced by `YOUR_WALLET_ADDRESS` and `bitaxeWorker`.

## Build the EXE yourself

```
pip install pyinstaller
pyinstaller Bitaxe-Sweetspot-TMP.spec
```

The spec bundles `config.json`, the icons, the logo and the animation into `dist\Bitaxe-Sweetspot-TMP.exe`.

## Troubleshooting

- **"config.json not found"** â€” keep `config.json` next to the script.
- **Program stops mid-sweep** â€” look for `crash_<date>_<time>.log`; the window stays open on errors.
- **No hashrate** â€” the miner needs a working pool connection.
- **Settings look wrong afterwards** â€” a forced Task Manager kill cannot restore them; set frequency/voltage manually in AxeOS.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). Released under the [MIT License](LICENSE).