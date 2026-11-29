============================================================
  BITAXE SWEET SPOT FINDER - README
  Gamma 601 / 602 (BM1370)
============================================================

WHAT IT DOES
------------
Finds the most efficient frequency + voltage for your Bitaxe
miner by actually running it at each combination, measuring
hashrate / power / temperature, and reporting the winner.

REQUIREMENTS
------------
- Windows 10 or 11
- A Bitaxe Gamma 601 or 602 (BM1370 chip)
- Miner connected to the same network as your PC
- Python 3.10+ installed (https://www.python.org/downloads/)

FILES
-----
  Run-Sweetspot.bat      - Main launcher (double-click this)
  sweetspot_combined.py  - The program itself
  config.json            - Configuration (keep in the same folder)
  royal_R_3d_loop.gif    - Animation for the dashboard (keep with the program)
  icon-192.png           - Phone app icon (auto-generated)
  icon-512.png           - Phone app icon, large (auto-generated)
  Open-Dashboard.bat     - Re-opens the HTML dashboard manually
  Serve-Phone.bat        - Serves the last dashboard to your phone only
  Run-Multiple-Miners.bat - Launch multiple miners at once
  README.txt             - This file

QUICK START
-----------
1. Install Python 3 (tick "Add python.exe to PATH" during setup)
2. Double-click Run-Sweetspot.bat
3. Enter your miner's IP address (e.g. 192.168.0.154)
4. Choose sweep length:
   [1] QUICK   - about 1 hour   (8 points)
   [2] FULL    - about 6 hours  (45 points)
   [3] DEEP    - about 15 hours (120 points)
   [4] CUSTOM  - enter your own frequencies/voltages
5. Choose priority:
   [1] Most EFFICIENT  (lowest J/TH - cheapest to run)
   [2] Most HASHRATE   (highest TH/s)
   [3] Let me pick at the end
6. Confirm with 'y' to start
7. Browser opens with the live dashboard, and the black console
   window minimises itself to the taskbar - from here you watch the
   phone/PC dashboard instead

   The window comes back by itself if something goes wrong, so you can
   always read the error. It also stays visible at the very end only
   when it has something to tell you.

MULTIPLE MINERS
---------------
Double-click Run-Multiple-Miners.bat
Enter IPs separated by commas: 192.168.0.154,192.168.0.155
Each miner gets its own window, its own sweep, and its own dashboard.

Each window prints its own phone address, one port apart:

    miner 192.168.0.154 -> http://192.168.0.216:8080/
    miner 192.168.0.155 -> http://192.168.0.216:8081/

The same address is shown inside each dashboard, so open the one that
belongs to the miner you want to watch. Every dashboard has its own
"Run setup" panel, its own progress, and its own live miner log.

Each window asks its own sweep-length / priority questions and starts
its own sweep. Closing one window (or Ctrl+C in it) does not affect the
others.

PHONE DASHBOARD (iPhone / Android)
----------------------------------
The sweep keeps running on the PC; your phone is the remote screen.

1. Start a sweep as usual (Run-Sweetspot.bat)
2. The console prints something like:
      http://192.168.0.216:8080/
3. Open that address in the phone's browser (same Wi-Fi as the PC)
4. Add it to the home screen:
      iPhone  : Share button  > Add to Home Screen
      Android : 3-dot menu    > Add to Home screen

It updates every 5 seconds and can be installed as an icon. No app
store, nothing to install.

The same address is printed in the dashboard itself, on the right-hand
side of the "Now" box - so you can always find it without the console.

WHAT THE DASHBOARD SHOWS
------------------------
  Run setup     - everything the console printed before the sweep
                  started: IP, sweep length, priority, device, range,
                  stage 1 / stage 2, per point, results folder, model,
                  board version, and the miner's freq / voltage /
                  hashrate / power / temps / power cap / error rate at
                  the moment the run began.
  Live hashrate - current TH/s, error %, expected, and 1m/10m/1h averages
  Now           - power, temps, fan, frequency, voltage
  Progress      - point X of Y and a percentage bar
  Best so far   - most efficient, most hashrate, balanced
  Measured pts  - every point measured so far
  Miner Logs    - the miner's own log, straight from the miner.
                  It refreshes by itself (about every 1.5 s on screen,
                  new data every few seconds) and has a green dot while
                  it is live. No page reload needed.

"Run setup" and the measured-points table stay filled in from the
start of the sweep, so you never have to go back to the console.

Notes:
- If Windows asks about firewall access for Python, click Allow
  (private networks). python.exe already has rules on this PC.
- The page is read-only: it cannot change your miner's settings.
- Change the port in config.json ("web_port"), or set "web_ui": false
  to disable the phone dashboard entirely.
- On iPhone the home-screen icon opens fullscreen. On Android, plain
  http means it opens as a normal browser shortcut - if you want a
  true fullscreen install there, the page needs https (a tunnel), which
  this tool does not do.

WANT TO TRY IT WITHOUT STARTING A SWEEP?
----------------------------------------
Double-click Serve-Phone.bat

It shows the newest dashboard file on your phone and does nothing
else - no sweep, no changes to the miner. Press Ctrl+C (or close the
window) to stop it.

This is also the way to watch a sweep that is already running, if the
window with the address was closed.

RE-OPENING DASHBOARD
--------------------
If you close the dashboard during a sweep:
  Open-Dashboard.bat 192.168.0.154

SAFETY LIMITS (config.json)
---------------------------
  max_asic_temp_c  : 75 C   (ASIC temperature limit)
  max_vr_temp_c    : 87 C   (VR temperature limit)
  max_error_pct    : 2.0 %  (hardware error rate limit)
  max_power        : miner's own maxPower cap

The sweep stops immediately if any limit is exceeded.

DASHBOARD / CONSOLE OPTIONS (config.json)
-----------------------------------------
  web_ui                  : true    phone/PC dashboard on or off
  web_port                : 8080    port the dashboard listens on
  hide_console            : true    minimise the black window once the
                                    sweep starts (only when
                                    auto_apply_best is also true, so it
                                    can never hide an input prompt)
  miner_log_poll_seconds  : 3       how often the miner's log is
                                    fetched. Each fetch downloads the
                                    miner's whole log buffer (500 KB+),
                                    so lower is not free - 3 s is a good
                                    balance on the ESP32. The page itself
                                    redraws the panel every 1.5 s.

WHAT HAPPENS AT THE END
-----------------------
The most EFFICIENT point with no errors is written to the miner
automatically and left running. "No errors" means the point passed the
max_error_pct check above - unstable points are never chosen, even if
their J/TH looks better.

  auto_apply_best : true    set to false to pick 1/2/3 manually instead

The chosen setting is saved in the run folder as APPLIED.txt, and the
console reads the miner back afterwards to show what is really stored.

RESULTS
-------
Each run creates a folder: results\<IP>_<date>_<time>\
  sweep.csv              - raw data, every point
  TOP3_SWEETSPOTS.txt   - top 3 results, plain text
  LIVE_REPORT_<IP>.html  - live dashboard (auto-opens in browser)

The miner's original settings are restored if you interrupt a run
(Ctrl+C) or it crashes. When a sweep finishes normally, the most
efficient point is applied and kept.

TROUBLESHOOTING
---------------
"config.json not found"
  -> Make sure config.json sits next to sweetspot_combined.py

Program closes or stops mid-sweep
  -> Check crash_<date>_<time>.log next to the program. That file has the
     full error. The window now stays open on an error so you can read it.

Stopping a sweep
  -> After you answer 'y' the console window goes to the taskbar. Click
     its taskbar button to bring it back, then press Ctrl+C - that
     restores the miner's original settings.
  -> Closing that window (the X on the taskbar button) also restores
     the original settings now. Windows gives the program a few seconds
     to do it, which is enough for one settings request.
  -> Only a forced kill (Task Manager > End task) cannot restore, because
     the process gets no warning. If that happens, set the frequency and
     voltage manually in AxeOS.

"Could not reach http://IP/"
  -> Check the IP address. Open it in a browser first.
  -> Make sure the miner is on and on the same network.

Miner goes offline mid-sweep
  -> It rebooted on a settings change. Re-run; starts fresh.

Settings look wrong afterwards
  -> A sweep restores original settings at the end.
  -> If it crashed, set them manually in AxeOS.

Everything reports 0 TH/s
  -> Pool not connected. Fix the pool first.

NOTES
-----
- This changes real settings on real hardware.
- Hashrate needs a working pool to measure.
- Results are the best point of the range you swept.
- Overclocking voids warranties.

============================================================
LIVE HASHRATE CARD (Gamma style)
--------------------------------
The "Live Hashrate" box now mirrors the Gamma miner's own Hashrate card and
is fed from the miner's websocket (/api/ws/live) instead of a page reload:
  * Hashrate title with a green live dot
  * big value in Th/s (2 decimals)
  * mini table: Error (as reported by the ASIC) and Expected (3 decimals)
  * averages table with 1m / 10m / 1h columns
  * sibling cards: Power (power, input voltage, frequency, measured voltage)
    and Heat & Fan (ASIC temp, VR temp, fan speed)

The numbers update about twice a second without reloading the page. A full
page reload now happens only when a measured point finishes or the sweep
status moves on, so the screen no longer flickers every few seconds.
/live.json exposes the same payload for scripting.
