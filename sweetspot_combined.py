#!/usr/bin/env python3
"""
Bitaxe Sweet Spot Finder - Combined Version
==========================================
Combines the interactive questions from the C-drive version with the
live HTML dashboard from the D-drive version.

Gamma 601 / 602 (BM1370)
"""

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from collections import deque
from datetime import datetime

import sys
if getattr(sys, 'frozen', False):
    # Running as compiled EXE (PyInstaller).  Bundled data files live in
    # the temp extraction folder (sys._MEIPASS); outputs go next to the exe.
    SCRIPT_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    OUTPUT_DIR = os.path.dirname(sys.executable)
else:
    # Running as Python script
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    OUTPUT_DIR = SCRIPT_DIR
LIVE_FILE = os.path.join(OUTPUT_DIR, "LIVE_REPORT.html")
LOG_FILE = os.path.join(OUTPUT_DIR, "live.log")

def set_live_file(ip):
    global LIVE_FILE, LOG_FILE
    safe_ip = ip.replace(".", "_")
    LIVE_FILE = os.path.join(OUTPUT_DIR, f"LIVE_REPORT_{safe_ip}.html")
    LOG_FILE = os.path.join(OUTPUT_DIR, f"live_{safe_ip}.log")
_LOG_LINES = deque(maxlen=500)
_LIVE_TELEM = {
    "hash_ghs": 0.0,
    "hash_1m_ghs": 0.0,
    "hash_10m_ghs": 0.0,
    "hash_1h_ghs": 0.0,
    "expected_ghs": 0.0,
    "error_pct": 0.0,
    "err_poly": 0.0,
    "power_w": 0.0,
    "temp_c": 0.0,
    "vr_temp_c": 0.0,
    "freq": 0.0,
    "volt": 0.0,
    "input_volt": 0.0,
    "nominal_volt": 0.0,
    "fan_pct": 0.0,
    "fan_rpm": 0.0,
    "current_a": 0.0,
    "rssi": 0.0,
    "free_heap": 0.0,
    "response_ms": 0.0,
}

# True while the miner's own live socket (/api/ws/live) is connected. The
# Gamma's web UI uses that socket, and so do we: it pushes the same numbers
# about twice a second, which is what makes the hashrate box move exactly
# like the miner's own page.
_WS_LIVE = False
_WS_STAMP = 0.0

_MINER_LOGS = []
_MINER_LOGS_STAMP = ""

# The miner writes ANSI colour escapes into its log buffer; strip them so the
# dashboard shows readable text.
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

def _log_color(line):
    """Match the miner's own log colours: I=green, W=yellow, E=red."""
    s = line.lstrip()
    if s[:2] == "E " or s[:6].lower().startswith("error"):
        return "#f87171"
    if s[:2] == "W " or s[:8].lower().startswith("warning"):
        return "#fbbf24"
    if s[:2] == "I ":
        return "#4ade80"
    return "#d4d4d4"

# While this timestamp is in the future the miner-log poller stays quiet, so
# a setting change is never queued behind a 500 KB log download.
_LOG_QUIET_UNTIL = 0.0

_RESTORE = None

# Latest rendered dashboard, served straight from memory to phones so the
# web server never competes with the sweep for the report file.
_LIVE_HTML = None

# Content key for the live page: changes when a point completes / status moves,
# so the page reloads only then (not while a point is just settling).
_LIVE_KEY = ""

# Address the dashboard is reachable on from a phone, e.g.
# http://192.168.0.216:8080/ - shown in the dashboard itself.
_WEB_URL = None

# Run configuration shown on the dashboard (label, value) - the same facts
# the console prints before the sweep starts.
_SETUP = []

# GIF (ensure it exists in script dir, resized to 64x64)
GIF_FILENAME = "royal_R_3d_loop.gif"
GIF_PATH = os.path.join(OUTPUT_DIR, GIF_FILENAME)
LOGO_FILENAME = "logo.jpg"
LOGO_PATH = os.path.join(SCRIPT_DIR, LOGO_FILENAME)

# Find source GIF
_GIF_SOURCE = None
for _p in [r"%USERPROFILE%\OneDrive\Desktop\royal_R_3d_loop.gif",
           os.path.join(SCRIPT_DIR, "royal_R_3d_loop_source.gif"),
           os.path.join(getattr(sys, "_MEIPASS", ""), "royal_R_3d_loop.gif")]:
    if _p and os.path.exists(_p):
        _GIF_SOURCE = _p
        break

try:
    if not os.path.exists(GIF_PATH):
        if _GIF_SOURCE:
            from PIL import Image as _GifImg
            _gif = _GifImg.open(_GIF_SOURCE)
            _frames = []
            try:
                while True:
                    _frame = _gif.copy().resize((64, 64), _GifImg.LANCZOS)
                    _frames.append(_frame)
                    _gif.seek(_gif.tell() + 1)
            except EOFError:
                pass
            if _frames:
                _frames[0].save(GIF_PATH, format="GIF", save_all=True,
                                append_images=_frames[1:], duration=50, loop=0)
except Exception:
    GIF_FILENAME = ""


# --------------------------------------------------------------- browser open
def _visible_browser_exes():
    """Browsers that currently have a real window open, best first."""
    names = ["chrome", "msedge", "firefox", "brave", "opera"]
    try:
        ps = (
            "Get-Process " + ",".join(names) + " -ErrorAction SilentlyContinue | "
            "Where-Object { $_.MainWindowTitle -ne '' } | "
            "Select-Object -ExpandProperty Path -Unique; exit 0"
        )
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True, errors="ignore", timeout=25,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        return [l.strip() for l in (r.stdout or "").splitlines()
                if l.strip().lower().endswith(".exe")]
    except Exception:
        return []


def _known_exes():
    import shutil
    found = []
    for name in ("chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe"):
        w = shutil.which(name)
        if w:
            found.append(w)
    known = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
    ]
    for k in known:
        if os.path.exists(k) and k not in found:
            found.append(k)
    return found


def open_in_browser(path):
    full = os.path.abspath(path)
    seen = set()
    for exe in _visible_browser_exes() + _known_exes():
        key = exe.lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            if "chrome" in key or "msedge" in key or "brave" in key:
                subprocess.Popen([exe, "--new-window", "--allow-file-access-from-files", full], close_fds=True)
            else:
                subprocess.Popen([exe, full], close_fds=True)
            time.sleep(2)
            # Do NOT call focus_report_window() - it steals focus from the console
            return True
        except Exception:
            continue
    try:
        os.startfile(full)
        return True
    except Exception:
        pass
    try:
        return webbrowser.open("file:///" + full.replace(chr(92), "/"))
    except Exception:
        return False


# ----------------------------------------------------------------- HTTP layer
def api_get(ip, path, timeout=8):
    with urllib.request.urlopen(f"http://{ip}{path}", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def api_patch(ip, payload, path="/api/system", timeout=15):
    req = urllib.request.Request(
        f"http://{ip}{path}", data=json.dumps(payload).encode(), method="PATCH")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def api_post(ip, path, timeout=15):
    try:
        req = urllib.request.Request(f"http://{ip}{path}", data=b"{}", method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except Exception:
        return 0


# ------------------------------------------------------------------- helpers
def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        _LOG_LINES.append(line)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _esc(v):
    return (str(v).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _setup(label, value):
    """Record one run-setting row for the dashboard's setup panel."""
    _SETUP.append((str(label), str(value)))


# ------------------------------------------------------------ console window
_CONSOLE_AWAY = False


def _console_hwnd():
    try:
        import ctypes
        return ctypes.windll.kernel32.GetConsoleWindow()
    except Exception:
        return 0


def _minimize_console():
    """Get the black window out of the way once the sweep is running."""
    global _CONSOLE_AWAY
    if sys.platform != "win32" or _CONSOLE_AWAY:
        return False
    hwnd = _console_hwnd()
    if not hwnd:
        return False
    try:
        import ctypes
        ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        _CONSOLE_AWAY = True
        return True
    except Exception:
        return False


def _restore_console():
    """Bring the window back when there is something the user must read."""
    global _CONSOLE_AWAY
    if sys.platform != "win32" or not _CONSOLE_AWAY:
        return False
    hwnd = _console_hwnd()
    if not hwnd:
        return False
    try:
        import ctypes
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        _CONSOLE_AWAY = False
        return True
    except Exception:
        return False


_CLOSE_HANDLER = None


def _install_close_handler():
    """Put the miner's settings back if the console window is closed.

    With the window minimised the natural way to stop a sweep is to close
    its taskbar button, and that kills Python without running any cleanup.
    Windows gives a close handler a few seconds to finish, which is enough
    for one settings request.
    """
    global _CLOSE_HANDLER
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        HandlerRoutine = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def handler(event):
            # 2 = CTRL_CLOSE_EVENT, 5 = logoff, 6 = shutdown
            if event in (2, 5, 6):
                try:
                    if _RESTORE is not None:
                        _RESTORE()
                except Exception:
                    pass
            return False

        _CLOSE_HANDLER = HandlerRoutine(handler)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_CLOSE_HANDLER, True)
        return True
    except Exception:
        return False


def _apply_info(d, from_ws=False):
    """Merge one miner info frame into the live telemetry.

    The miner's live socket sends the whole info block on connect and then
    small partial frames (only the fields that changed), exactly what its
    own web UI receives.  Every field is therefore optional here.
    """
    global _WS_STAMP
    if not isinstance(d, dict):
        return
    t = _LIVE_TELEM
    if "hashRate" in d:
        t["hash_ghs"] = num(d["hashRate"])
    if "hashRate_1m" in d:
        t["hash_1m_ghs"] = num(d["hashRate_1m"])
    if "hashRate_10m" in d:
        t["hash_10m_ghs"] = num(d["hashRate_10m"])
    if "hashRate_1h" in d:
        t["hash_1h_ghs"] = num(d["hashRate_1h"])
    if "expectedHashrate" in d:
        t["expected_ghs"] = num(d["expectedHashrate"])
    if "errorPercentage" in d:
        t["error_pct"] = num(d["errorPercentage"])
    poly = num(d.get("errorPercentage_1m")) or num(d.get("errorPercentage_10m"))
    if poly:
        t["err_poly"] = poly
    if "power" in d:
        t["power_w"] = num(d["power"])
    if "temp" in d:
        t["temp_c"] = num(d["temp"])
    if "vrTemp" in d:
        t["vr_temp_c"] = num(d["vrTemp"])
    if "actualFrequency" in d or "frequency" in d:
        t["freq"] = num(d.get("actualFrequency")) or num(d.get("frequency"))
    if "coreVoltageActual" in d or "coreVoltage" in d:
        t["volt"] = num(d.get("coreVoltageActual")) or num(d.get("coreVoltage"))
    if "voltage" in d:
        # board input voltage, reported in millivolts
        v = num(d["voltage"])
        t["input_volt"] = v / 1000.0 if v > 100 else v
    if "nominalVoltage" in d:
        v = num(d["nominalVoltage"])
        t["nominal_volt"] = v / 1000.0 if v > 100 else v
    if "fanspeed" in d:
        t["fan_pct"] = num(d["fanspeed"])
    if "fanrpm" in d:
        t["fan_rpm"] = num(d["fanrpm"])
    if "current" in d:
        t["current_a"] = num(d["current"])
    if "rssi" in d or "wifiRSSI" in d:
        t["rssi"] = num(d.get("rssi", d.get("wifiRSSI")))
    if "freeHeap" in d:
        t["free_heap"] = num(d["freeHeap"])
    if "responseTime" in d:
        t["response_ms"] = num(d["responseTime"])
    if from_ws:
        _WS_STAMP = time.time()


def _poll_live(ip):
    """Plain HTTP fallback, used only when the live socket is not running."""
    try:
        d = api_get(ip, "/api/system/info")
    except Exception:
        return
    _apply_info(d)


def _ws_send(sock, opcode, payload=b""):
    """Write one masked client frame (clients must mask, servers must not)."""
    import struct
    mask = os.urandom(4)
    ln = len(payload)
    hdr = bytes([0x80 | opcode])
    if ln < 126:
        hdr += bytes([0x80 | ln])
    elif ln < 65536:
        hdr += bytes([0x80 | 126]) + struct.pack(">H", ln)
    else:
        hdr += bytes([0x80 | 127]) + struct.pack(">Q", ln)
    sock.sendall(hdr + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(payload)))


class _WSReader:
    """Minimal websocket frame reader - no third-party packages needed."""

    def __init__(self, sock, buf=b""):
        self.sock = sock
        self.buf = buf

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self.buf)))
            if not chunk:
                raise OSError("websocket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def frame(self):
        import struct
        b1, b2 = self._read(2)
        op = b1 & 0x0F
        masked = b2 & 0x80
        ln = b2 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self._read(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self._read(8))[0]
        mask = self._read(4) if masked else b""
        data = self._read(ln) if ln else b""
        if masked:
            data = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
        return op, data


def _ws_connect(ip, timeout=10):
    """Open ws://<ip>/api/ws/live - the same feed the Gamma's own page uses."""
    import base64
    import socket

    sock = socket.create_connection((ip, 80), timeout=timeout)
    try:
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall((
            f"GET /api/ws/live HTTP/1.1\r\nHost: {ip}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
            f"Origin: http://{ip}\r\n\r\n"
        ).encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise OSError("closed during handshake")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if b" 101" not in head.split(b"\r\n")[0]:
            raise OSError("handshake refused: " + head.split(b"\r\n")[0].decode("latin-1"))
        return sock, rest
    except Exception:
        try:
            sock.close()
        except Exception:
            pass
        raise


def _ws_live_loop(ip):
    """Keep the miner's live socket open and feed _LIVE_TELEM from it."""
    global _WS_LIVE
    while True:
        sock = None
        try:
            sock, rest = _ws_connect(ip)
            sock.settimeout(30)
            reader = _WSReader(sock, rest)
            _WS_LIVE = True
            while True:
                op, data = reader.frame()
                if op == 1:  # text
                    try:
                        msg = json.loads(data.decode("utf-8", "ignore"))
                    except Exception:
                        continue
                    if isinstance(msg, dict):
                        _apply_info(msg.get("data"), from_ws=True)
                elif op == 9:  # ping -> pong
                    _ws_send(sock, 0x8A, data)
                elif op == 8:  # close
                    break
        except Exception:
            pass
        finally:
            _WS_LIVE = False
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
        time.sleep(2.0)


def _start_ws_live(ip):
    import threading
    t = threading.Thread(target=_ws_live_loop, args=(ip,), daemon=True,
                         name=f"ws-live-{ip}")
    t.start()
    return t


def _fmt_hash(ghs, dp=2):
    """GH/s -> ("1.11", "Th/s"), the way the Gamma card shows it."""
    v = num(ghs)
    if v <= 0:
        return "--", "Th/s"
    if v >= 1000:
        return f"{v / 1000.0:.{dp}f}", "Th/s"
    return f"{v:.0f}", "Gh/s"


def _live_payload():
    """The numbers the Live Hashrate card needs, already formatted."""
    t = _LIVE_TELEM
    main, unit = _fmt_hash(t["hash_ghs"], 2)
    exp, exp_unit = _fmt_hash(t["expected_ghs"], 3)
    h1m, u1 = _fmt_hash(t["hash_1m_ghs"], 2)
    h10m, u10 = _fmt_hash(t["hash_10m_ghs"], 2)
    h1h, u1h = _fmt_hash(t["hash_1h_ghs"], 2)

    def th(v):
        a, b = _fmt_hash(v, 2)
        return f"{a} {b}" if a != "--" else "--"

    return {
        "hash": main,
        "hunit": unit,
        "err": f"{t['error_pct']:.2f}%" if t["error_pct"] else "--",
        "exp": f"{exp} {exp_unit}" if exp != "--" else "--",
        "h1m": th(t["hash_1m_ghs"]),
        "h10m": th(t["hash_10m_ghs"]),
        "h1h": th(t["hash_1h_ghs"]),
        "power": f"{t['power_w']:.1f} W" if t["power_w"] else "--",
        "ivolt": f"{t['input_volt']:.1f} V" if t["input_volt"] else "--",
        "freq": f"{t['freq']:.0f} MHz" if t["freq"] else "--",
        "volt": f"{t['volt'] / 1000.0:.2f} V" if t["volt"] else "--",
        "temp": f"{t['temp_c']:.0f} \u00b0C" if t["temp_c"] else "--",
        "vr": f"{t['vr_temp_c']:.0f} \u00b0C" if t["vr_temp_c"] else "--",
        "fan": f"{t['fan_pct']:.1f} %" if t["fan_pct"] else "--",
        "current": f"{t['current_a']:.3f} A" if t["current_a"] else "--",
        "rssi": f"{t['rssi']:.0f} dBm" if t["rssi"] else "--",
        "heap": f"{t['free_heap']:.0f}" if t["free_heap"] else "--",
        "resp": f"{t['response_ms']:.1f} ms" if t["response_ms"] else "--",
        "live": bool(_WS_LIVE),
        "stamp": (time.strftime("%H:%M:%S", time.localtime(_WS_STAMP))
                  if _WS_STAMP else ""),
        "key": _LIVE_KEY or "",
        "raw": {
            "hr": (t["hash_ghs"] * 1e6) if t["hash_ghs"] else 0.0,
            "temp": t["temp_c"],
            "volt": (t["volt"] / 1000.0) if t["volt"] else 0.0,
            "power": t["power_w"],
            "current": t["current_a"],
            "fan": t["fan_rpm"],
            "err": t["error_pct"],
            "rssi": t["rssi"],
            "heap": t["free_heap"],
            "resp": t["response_ms"],
        },
    }


def _poll_miner_logs(ip):
    """Grab the miner's log buffer.

    /api/system/logs always returns the whole buffer (500 KB+ on a long
    uptime) - there is no tail or limit parameter on the miner - so this
    is the smallest possible fetch.  It is polled on its own thread and
    never twice at once, and it pauses briefly around setting changes so
    the sweep's own requests are never queued behind it.
    """
    global _MINER_LOGS, _MINER_LOGS_STAMP
    if time.time() < _LOG_QUIET_UNTIL:
        return
    try:
        with urllib.request.urlopen(f"http://{ip}/api/system/logs", timeout=25) as r:
            text = r.read().decode("utf-8", "ignore")
        lines = [_ANSI_RE.sub("", l).rstrip() for l in text.splitlines() if l.strip()]
        _MINER_LOGS = lines[-300:]
        _MINER_LOGS_STAMP = datetime.now().strftime("%H:%M:%S")
    except Exception:
        pass


def _start_poller(ip, interval=2.5, log_interval=3.0):
    import threading
    _poll_live(ip)
    _start_ws_live(ip)

    # Fallback poller.  The live socket pushes about twice a second; this
    # only fills in when that socket is down, so the card never freezes.
    def run_live():
        while True:
            if time.time() - _WS_STAMP > 5:
                _poll_live(ip)
            time.sleep(interval)
    t1 = threading.Thread(target=run_live, daemon=True, name=f"live-poll-{ip}")
    t1.start()

    # Miner log poller - one fetch at a time, as fast as the miner allows
    def run_logs():
        while True:
            _poll_miner_logs(ip)
            time.sleep(log_interval)
    t2 = threading.Thread(target=run_logs, daemon=True, name=f"miner-logs-poll-{ip}")
    t2.start()

    return t1


def banner(msg):
    print("\n" + "=" * 70)
    print(f"  {msg}")
    print("=" * 70, flush=True)


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def clean_ip(raw):
    ip = (raw or "").strip()
    for pre in ("http://", "https://"):
        if ip.startswith(pre):
            ip = ip[len(pre):]
    return ip.split("/")[0].strip()


def read_point(ip):
    d = api_get(ip, "/api/system/info")
    return {
        "hashrate_ghs": num(d.get("hashRate")),
        "power_w": num(d.get("power")),
        "temp_c": num(d.get("temp")),
        "vr_temp_c": num(d.get("vrTemp")),
        "freq_actual": num(d.get("actualFrequency")),
        "volt_actual": num(d.get("coreVoltageActual")),
        "error_pct": num(d.get("errorPercentage")),
        "fan_rpm": num(d.get("fanrpm")),
        "max_power": num(d.get("maxPower")),
    }


def measure(ip, seconds, samples, tick=None):
    n = max(int(samples), int(max(1, seconds) // 10))
    gap = max(1.0, seconds / max(1, n))
    out = []
    for i in range(n):
        try:
            out.append(read_point(ip))
        except Exception:
            pass
        if tick:
            try:
                tick(i + 1, n)
            except Exception:
                pass
        if i < n - 1:
            time.sleep(gap)
    return out


def summarise(rows):
    if not rows:
        return None
    tail = rows[len(rows) // 2:] if len(rows) >= 4 else rows

    def avg(k):
        vals = [r[k] for r in tail if r[k]]
        return sum(vals) / len(vals) if vals else 0.0

    th = avg("hashrate_ghs") / 1000.0
    pw = avg("power_w")
    return {
        "hashrate_th": th,
        "power_w": pw,
        "j_per_th": (pw / th) if th > 0 else 9999.0,
        "temp_c": avg("temp_c"),
        "vr_temp_c": avg("vr_temp_c"),
        "fan_rpm": avg("fan_rpm"),
        "freq_actual": avg("freq_actual"),
        "volt_actual": avg("volt_actual"),
        "error_pct": avg("error_pct"),
    }


# ------------------------------------------------------------ phone dashboard
_SW_JS = """// Bitaxe Sweetspot - offline shell
self.addEventListener('install', function (e) { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', function (e) { /* always fresh from the network */ });
"""


def _lan_ip():
    """Best guess at this PC's LAN address."""
    import socket
    for target in (("8.8.8.8", 80), ("1.1.1.1", 80)):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(target)
                return s.getsockname()[0]
            finally:
                s.close()
        except Exception:
            continue
    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return "127.0.0.1"


def _solid_png(size, rgb=(245, 158, 11)):
    """Tiny dependency-free PNG, used only if Pillow is unavailable."""
    import struct
    import zlib
    raw = (b"\x00" + bytes(rgb) * size) * size

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _make_icons():
    """Home-screen icons, generated once next to the script."""
    out = []
    src = os.path.join(SCRIPT_DIR, "app_icon.ico")
    if not os.path.exists(src):
        src = GIF_PATH
    for size in (192, 512):
        name = f"icon-{size}.png"
        path = os.path.join(SCRIPT_DIR, name)
        if not os.path.exists(path):
            try:
                from PIL import Image
                img = Image.open(src).convert("RGBA")
                w, h = img.size
                side = min(w, h)
                img = img.crop(((w - side) // 2, (h - side) // 2,
                                (w + side) // 2, (h + side) // 2))
                img.resize((size, size), Image.LANCZOS).save(path, "PNG")
            except Exception:
                try:
                    with open(path, "wb") as f:
                        f.write(_solid_png(size))
                except Exception:
                    continue
        out.append((size, name))
    return out


def _manifest(icons):
    return json.dumps({
        "name": "Bitaxe Sweetspot",
        "short_name": "Sweetspot",
        "description": "Live Bitaxe frequency / voltage sweep dashboard",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#0a0a0a",
        "theme_color": "#0a0a0a",
        "icons": [{"src": "/" + name, "sizes": f"{s}x{s}", "type": "image/png"}
                  for s, name in icons],
    }, indent=2)


def start_web_ui(port=8080):
    """Serve the live report over the LAN so phones can watch the sweep.

    Read-only: only a fixed list of paths is served, so this never exposes
    the miner's control API.
    """
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse
    import threading

    class _Server(ThreadingHTTPServer):
        # On Windows SO_REUSEADDR lets a second process bind a port that is
        # already in use, without any error.  With several miners running
        # (Run-Multiple-Miners.bat) that made two dashboards share one
        # address.  Turning it off makes the bind fail properly, so the
        # port scan moves on to the next free port.
        allow_reuse_address = sys.platform != "win32"

    manifest = _manifest(_make_icons()).encode()
    gif = GIF_PATH if os.path.exists(GIF_PATH) else None

    class Handler(BaseHTTPRequestHandler):
        server_version = "SweetspotUI"

        def log_message(self, *args):
            pass

        def _send(self, body, ctype, cache="no-store"):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path in ("/", "/index.html", "/report"):
                    if _LIVE_HTML is not None:
                        self._send(_LIVE_HTML.encode(), "text/html; charset=utf-8")
                    else:
                        self._send(_read_report(), "text/html; charset=utf-8")
                elif path == "/minerlogs.json":
                    self._send(json.dumps({
                        "lines": _MINER_LOGS[-300:],
                        "stamp": _MINER_LOGS_STAMP,
                    }).encode(), "application/json")
                elif path == "/live.json":
                    self._send(json.dumps(_live_payload()).encode(), "application/json")
                elif path == "/manifest.webmanifest":
                    self._send(manifest, "application/manifest+json")
                elif path == "/sw.js":
                    self._send(_SW_JS.encode(), "application/javascript")
                elif path.startswith("/icon-") and path.endswith(".png"):
                    icon_path = os.path.join(SCRIPT_DIR, os.path.basename(path))
                    if os.path.exists(icon_path):
                        with open(icon_path, "rb") as f:
                            self._send(f.read(), "image/png", "max-age=86400")
                    else:
                        self.send_error(404)
                elif path == "/logo.jpg":
                    lp = os.path.join(SCRIPT_DIR, "logo.jpg")
                    if os.path.exists(lp):
                        with open(lp, "rb") as f:
                            self._send(f.read(), "image/jpeg", "max-age=86400")
                elif path == "/royal_R_3d_loop.gif" and gif:
                    with open(gif, "rb") as f:
                        self._send(f.read(), "image/gif", "max-age=86400")
                elif path == "/healthz":
                    self._send(b"ok", "text/plain")
                else:
                    self.send_error(404)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                try:
                    self.send_error(500)
                except Exception:
                    pass

    last = None
    for p in range(port, port + 10):
        try:
            srv = _Server(("0.0.0.0", p), Handler)
        except OSError as e:
            last = e
            continue
        threading.Thread(target=srv.serve_forever, daemon=True,
                         name=f"web-ui-{p}").start()
        return p
    log(f"phone dashboard : could not start ({last})")
    return None


def _pwa_head():
    return (
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="theme-color" content="#0a0a0a">'
        '<meta name="apple-mobile-web-app-capable" content="yes">'
        '<meta name="apple-mobile-web-app-title" content="Sweetspot">'
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">'
        '<link rel="manifest" href="/manifest.webmanifest">'
        '<link rel="apple-touch-icon" href="/icon-192.png">'
        '<link rel="icon" href="/icon-192.png">'
        '<style>@media (max-width:640px){body{padding:14px}h1{font-size:22px}'
        '.hnum{font-size:34px}.grid,.hashbar{grid-template-columns:1fr}'
        'table{display:block;overflow-x:auto;white-space:nowrap}'
        'th,td{padding:9px 10px}}</style>'
    )


def _read_report():
    """Read the report from disk, adding phone tags if it predates them."""
    last = None
    for _ in range(10):
        try:
            with open(LIVE_FILE, "r", encoding="utf-8", errors="ignore") as f:
                body = f.read()
            break
        except OSError as e:
            last = e
            time.sleep(0.1)
    else:
        raise last
    if 'name="viewport"' not in body:
        head = _pwa_head()
        body = (body.replace("</head>", head + "</head>", 1)
                if "</head>" in body else head + body)
    return body.encode()


def serve_existing(port=8080):
    """Serve the newest live report to phones, without running a sweep.

    Read-only and independent of the sweep: handy for testing the phone
    page, and for watching a sweep that is already running.
    """
    import glob
    global LIVE_FILE
    reports = sorted(glob.glob(os.path.join(OUTPUT_DIR, "LIVE_REPORT*.html")),
                     key=os.path.getmtime, reverse=True)
    if not reports:
        print("\n  No live report yet - start a sweep first.\n")
        return 1
    LIVE_FILE = reports[0]

    port = start_web_ui(port)
    if not port:
        return 1
    lan = _lan_ip()
    global _WEB_URL
    _WEB_URL = f"http://{lan}:{port}/"
    print("\n" + "=" * 70)
    print("  PHONE DASHBOARD (read-only)")
    print(f"     {_WEB_URL}")
    print(f"     serving: {os.path.basename(LIVE_FILE)}")
    print("     iPhone : Safari > Share > Add to Home Screen")
    print("     Ctrl+C to stop")
    print("=" * 70, flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\n  stopped.")
    return 0


# ----------------------------------------------------------------- live HTML
def render_live(status, done, total, best_eff, best_hr, best_bal, rows, note="",
                current=""):
    global _LIVE_HTML, _LIVE_KEY
    pct = (done / total * 100.0) if total else 0.0
    ts = datetime.now().strftime("%H:%M:%S")

    t = _LIVE_TELEM
    live_gh = t["hash_ghs"]
    live_th = live_gh / 1000.0 if live_gh else 0.0
    err = t["err_poly"] or t["error_pct"]
    exp_gh = t["expected_ghs"]
    h1m_th = t["hash_1m_ghs"] / 1000.0 if t["hash_1m_ghs"] else 0.0
    h10m_th = t["hash_10m_ghs"] / 1000.0 if t["hash_10m_ghs"] else 0.0
    h1h_th = t["hash_1h_ghs"] / 1000.0 if t["hash_1h_ghs"] else 0.0

    def fmt_th(v):
        if v <= 0:
            return "--"
        if v >= 1.0:
            return f"{v:.2f} Th/s"
        return f"{v * 1000:.0f} Gh/s"

    def fmt_th_raw(v):
        if v <= 0:
            return "--"
        if v >= 1.0:
            return f"{v:.2f}"
        return f"{v * 1000:.0f}"

    live_main = fmt_th_raw(live_th)
    live_unit = "Th/s" if live_th >= 1.0 and live_gh >= 1000 else "Gh/s"
    if live_unit == "Gh/s":
        live_main = f"{live_gh:.0f}"
    exp_main = fmt_th_raw(exp_gh / 1000.0) if exp_gh else "--"
    exp_unit = "Th/s" if exp_gh and exp_gh >= 1000 else "Gh/s"
    if exp_unit == "Gh/s" and exp_gh:
        exp_main = f"{exp_gh:.0f}"

    log_body = ""
    lines = list(_LOG_LINES)
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            fl = [l.rstrip() for l in f.readlines()[-80:]]
        if len(fl) > len(lines):
            lines = fl
    except Exception:
        pass
    for line in lines[-80:]:
        log_body += f"<div class=\"logline\">{line.replace('<', '&lt;').replace('>', '&gt;')}</div>"

    def card(title, r, cls=""):
        if not r:
            return (f'<div class="card {cls}"><div class="label">{title}</div>'
                    f'<div class="big">&ndash;</div><div class="row">&nbsp;</div></div>')
        return (f'<div class="card {cls}"><div class="label">{title}</div>'
                f'<div class="big">{r["freq_set"]} MHz / {r["volt_set"]} mV</div>'
                f'<div class="row"><span>{r["hashrate_th"]:.2f} TH/s</span>'
                f'<span>{r["power_w"]:.0f} W</span>'
                f'<span>{r["j_per_th"]:.1f} J/TH</span>'
                f'<span>{r["temp_c"]:.0f}&deg;C</span></div></div>')

    body = ""
    for r in sorted(rows, key=lambda x: x["j_per_th"]):
        cls = {"OK": "", "HOT": ' class="warn"', "ERR": ' class="err"'}.get(r["verdict"], "")
        body += (f"<tr{cls}><td>{r['freq_set']}</td><td>{r['volt_set']}</td>"
                 f"<td>{r['hashrate_th']:.2f}</td><td>{r['power_w']:.0f}</td>"
                 f"<td>{r['j_per_th']:.1f}</td><td>{r['temp_c']:.0f}</td>"
                 f"<td>{r['vr_temp_c']:.0f}</td><td>{r['error_pct']:.2f}</td>"
                 f"<td>{r['verdict']}</td></tr>")

    sim_now = current or status
    _LIVE_KEY = f"{status}|{done}|{total}|{len(rows)}|{note}"
    
    # Header image: prefer the animated GIF, fall back to the still logo.
    if os.path.exists(GIF_PATH):
        gif_html = f'<img src="{GIF_FILENAME}" alt="Logo" width="64" height="64" style="width:64px;height:64px;display:block;border-radius:8px;">'
    elif os.path.exists(LOGO_PATH):
        gif_html = f'<img src="{LOGO_FILENAME}" alt="Logo" width="64" height="64" style="width:64px;height:64px;display:block;border-radius:8px;">'
    else:
        gif_html = ""

    # Phone address, shown on the right of the "Now" box so it is easy to
    # find on screen without going back to the console.
    phone_html = ""
    if _WEB_URL:
        phone_html = f"""<div class="phone">
      <div class="label">Watch from your phone &middot; same Wi-Fi</div>
      <a class="phoneurl" href="{_WEB_URL}">{_WEB_URL}</a>
      <div class="phonehint">iPhone: Share &gt; Add to Home Screen<br>
        Android: menu &gt; Add to Home screen</div>
    </div>"""

    # Run setup: the same facts the console prints before the sweep starts.
    setup_html = ""
    if _SETUP:
        setup_rows = "".join(
            f'<div class="srow"><span>{_esc(k)}</span><strong>{_esc(v)}</strong></div>'
            for k, v in _SETUP)
        setup_html = f"""<section class="setupbox">
  <div class="setuphead"><span>Run setup</span>
    <span class="logsub">choices and readings taken before the sweep</span></div>
  <div class="setupgrid">{setup_rows}</div>
</section>"""

    hash_html = f"""<section class="hashbar">
      <div class="hashwrap">
        <div class="hlabel">Live Hashrate</div>
        <div class="hbig"><span class="hnum" id="lv-hash">{live_main}</span> <span class="hunit" id="lv-hunit">{live_unit}</span></div>
        <div class="hsub">Error: <span class="herr" id="lv-err">{t['error_pct']:.2f}%</span> &nbsp; Expected: <span class="hexp" id="lv-exp">{exp_main} {exp_unit if exp_main != '--' else ''}</span></div>
      </div>
      <div class="hashwrap">
        <div class="hlabel">Averages</div>
        <div class="avrow"><span>1m</span><strong id="lv-1m">{fmt_th(h1m_th)}</strong></div>
        <div class="avrow"><span>10m</span><strong id="lv-10m">{fmt_th(h10m_th)}</strong></div>
        <div class="avrow"><span>1h</span><strong id="lv-1h">{fmt_th(h1h_th)}</strong></div>
      </div>
      <div class="hashwrap">
        <div class="hlabel">Now</div>
        <div class="avrow"><span>Power</span><strong id="lv-power">{t['power_w']:.0f} W</strong></div>
        <div class="avrow"><span>Temp</span><strong id="lv-temp">{t['temp_c']:.0f} &deg;C</strong></div>
        <div class="avrow"><span>VR</span><strong id="lv-vr">{t['vr_temp_c']:.0f} &deg;C</strong></div>
      </div>
    </section>"""

    chart_html = """<section class="hashbar" style="margin-top:0">
  <div class="chartcard">
    <div class="chartrow">
      <div class="chartdd"><span>Hashrate (H/s)</span><span class="chartarrow">&#9662;</span></div>
      <div class="chartdd"><span>Temperature (&deg;C)</span><span class="chartarrow">&#9662;</span></div>
    </div>
    <div class="chartwrap"><canvas id="hrchart"></canvas></div>
  </div>
</section>"""





    # Use JavaScript-based refresh instead of meta refresh to avoid focus stealing
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0a0a0a">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Sweetspot">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta http-equiv="refresh" content="5">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/icon-192.png">
<link rel="icon" href="/icon-192.png">
<title>Bitaxe Sweetspot Live</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box;
   font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
body{{background:#0a0a0a;color:#f5f5f5;padding:32px}}
header{{display:flex;justify-content:space-between;align-items:flex-start;
        gap:20px;margin-bottom:24px;flex-wrap:wrap}}
h1{{font-size:28px;font-weight:600}}
h2{{font-size:18px;font-weight:600;margin:30px 0 14px}}
.sub{{color:#737373;margin-top:6px;font-size:14px}}
.status{{background:#141414;border:1px solid #262626;border-radius:8px;
         padding:10px 16px;color:#d4d4d4;font-size:13px;min-width:230px}}
.clock{{color:#f59e0b;font-variant-numeric:tabular-nums;font-weight:600}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;
      background:#22c55e;margin-right:8px;animation:pulse 1.1s infinite}}
@keyframes pulse{{0%,100%{{opacity:1;transform:scale(1)}}
                  50%{{opacity:.25;transform:scale(.7)}}}}
.now{{background:linear-gradient(90deg,#1a1405,#141414);border:1px solid #3f3108;
      border-radius:12px;padding:18px 20px;display:flex;justify-content:space-between;
      align-items:center;gap:20px;flex-wrap:wrap}}
.now .label{{color:#a16207}}
.nowleft{{flex:1 1 auto;min-width:0}}
.nowline{{font-size:20px;font-weight:600;margin-top:8px;color:#fbbf24;
          font-variant-numeric:tabular-nums}}
.phone{{flex:0 0 auto;border-left:1px solid #3f3108;padding-left:20px;text-align:right}}
.phone .label{{color:#a16207}}
.phoneurl{{display:inline-block;margin-top:6px;font-family:Consolas,Menlo,monospace;
           font-size:15px;color:#fbbf24;text-decoration:none;word-break:break-all}}
.phoneurl:hover{{text-decoration:underline}}
.phonehint{{color:#737373;font-size:11px;margin-top:6px;line-height:1.6}}
.setupbox{{background:#101010;border:1px solid #262626;border-radius:12px;
           margin-top:20px;overflow:hidden}}
.setuphead{{display:flex;justify-content:space-between;align-items:baseline;
            gap:14px;padding:12px 18px;background:#1a1a1a;
            border-bottom:1px solid #262626;font-weight:600;font-size:15px}}
.setupgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));
            gap:0 30px;padding:6px 18px 14px;min-width:0}}
.srow{{display:flex;justify-content:space-between;gap:16px;padding:6px 0;
       border-bottom:1px solid #171717;font-size:13px;min-width:0}}
.srow span{{color:#737373;white-space:nowrap;flex:0 0 auto}}
.srow strong{{color:#f5f5f5;font-weight:600;text-align:right;
              font-variant-numeric:tabular-nums;flex:1 1 auto;min-width:0;
              overflow-wrap:anywhere}}
.livedot{{display:inline-block;width:8px;height:8px;border-radius:50%;
          background:#22c55e;margin-left:6px;vertical-align:middle;
          animation:pulse 1.1s infinite}}
.bar-outer{{height:8px;background:#1a1a1a;border-radius:999px;overflow:hidden;margin-top:14px}}
.bar-inner{{height:100%;width:{pct:.1f}%;
            background:linear-gradient(90deg,#f59e0b,#fbbf24);transition:width .4s}}
.prog-head{{display:flex;justify-content:space-between;color:#a3a3a3;
            font-size:14px;margin-top:14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));
       gap:16px;margin-top:26px}}
.card{{background:#141414;border:1px solid #262626;border-radius:12px;padding:20px}}
.card.best{{border-color:#f59e0b;box-shadow:0 0 0 1px rgba(245,158,11,.25)}}
.label{{color:#737373;font-size:11px;text-transform:uppercase;letter-spacing:.09em}}
.big{{font-size:24px;font-weight:600;margin:10px 0 12px}}
.row{{display:flex;gap:18px;color:#d4d4d4;font-size:14px;flex-wrap:wrap}}
table{{width:100%;border-collapse:collapse;background:#141414;
       border-radius:12px;overflow:hidden;border:1px solid #262626}}
th{{text-align:left;padding:12px 16px;background:#1a1a1a;color:#737373;
    font-size:11px;text-transform:uppercase;letter-spacing:.09em}}
td{{padding:11px 16px;border-top:1px solid #1f1f1f;font-size:14px}}
tr:hover td{{background:#181818}}
tr.warn td{{color:#fbbf24}}
tr.err td{{color:#f87171}}
.note{{color:#737373;font-size:13px;margin-top:16px}}
.logwrap{{margin-top:34px;background:#101010;border:1px solid #262626;border-radius:12px;
          overflow:hidden}}
.loghead{{display:flex;justify-content:space-between;align-items:center;
         padding:12px 18px;background:#1a1a1a;border-bottom:1px solid #262626}}
.logtitle{{font-weight:600;font-size:15px}}
.logsub{{color:#737373;font-size:12px}}
.logbody{{max-height:340px;overflow:auto;padding:14px 18px;
          font-family:Consolas,Menlo,monospace;font-size:12px;line-height:1.9}}
.logline{{color:#d4d4d4;white-space:pre-wrap;word-break:break-word}}
.logbody::-webkit-scrollbar{{width:10px}}
.logbody::-webkit-scrollbar-track{{background:#101010}}
.logbody::-webkit-scrollbar-thumb{{background:#2a2a2a;border-radius:6px}}
.hashbar{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin:22px 0 26px}}
.hashwrap{{background:radial-gradient(600px 200px at top left,rgba(245,158,11,.12),transparent),#141414;border:1px solid #2a2414;border-radius:12px;padding:18px 22px}}
.hlabel{{color:#a16207;font-size:11px;text-transform:uppercase;letter-spacing:.12em}}
.hbig{{display:flex;align-items:baseline;gap:10px;margin:10px 0 6px}}
.hnum{{font-size:46px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-1px}}
.hunit{{color:#d4d4d4;font-size:18px}}
.hsub{{color:#a3a3a3;font-size:13px}}
.herr{{color:#fbbf24}}
.hexp{{color:#f5f5f5}}
.avrow{{display:flex;justify-content:space-between;padding:4px 0;color:#a3a3a3;font-size:13px}}
.avrow strong{{color:#f5f5f5;font-variant-numeric:tabular-nums}}
.chartcard{{background:#0b1219;border:1px solid #1a2632;border-radius:2px;padding:26.6px;
           box-shadow:0 2px 1px -1px rgba(0,0,0,.2),0 1px 1px 0 rgba(0,0,0,.14),0 1px 3px 0 rgba(0,0,0,.12)}}
.chartrow{{display:flex;flex-wrap:nowrap;justify-content:space-between;margin-bottom:12px;gap:8px}}
.chartdd{{width:160px;font-size:13px;background:#0b1219;border:1px solid #1a2632;border-radius:4px;
          padding:6px 10px;color:#fff;display:flex;align-items:center;justify-content:space-between;cursor:pointer}}
.chartarrow{{font-size:10px}}
.chartwrap{{position:relative;width:100%;height:401px}}
@media (max-width:640px){{
  body{{padding:14px}}
  h1{{font-size:22px}}
  h2{{font-size:16px;margin:22px 0 10px}}
  .hnum{{font-size:34px}}
  .hbig{{margin:4px 0 4px}}
  .status{{min-width:0;width:100%}}
  .now{{align-items:flex-start}}
  .phone{{border-left:0;border-top:1px solid #3f3108;padding-left:0;padding-top:12px;
          text-align:left;width:100%}}
  .phoneurl{{font-size:14px}}
  .setuphead{{flex-direction:column;align-items:flex-start;gap:2px}}
  .setupgrid{{grid-template-columns:1fr;padding:6px 14px 12px}}
  .srow{{font-size:12px}}
  .big{{font-size:20px}}
  .grid{{grid-template-columns:1fr}}
  .hashbar{{grid-template-columns:1fr;margin:16px 0 18px}}
  table{{display:block;overflow-x:auto;white-space:nowrap}}
  th,td{{padding:9px 10px}}
  .logbody{{max-height:210px;font-size:11px}}
}}
</style></head>
<body>
<header>
  <div style="display:flex;align-items:center;gap:14px;">
    {gif_html}
    <div>
    <h1>Bitaxe Sweetspot &mdash; Live</h1>
    <div class="sub">Gamma 601 / 602 &middot; BM1370</div>
  </div>
  <div class="status">
    <span class="dot"></span>{status}<br>
    <span class="clock" id="clk">{ts}</span>
  </div>
</header>

{hash_html}

{chart_html}

<div class="now">
  <div class="nowleft">
    <div class="label">Now</div>
    <div class="nowline">{sim_now}</div>
  </div>
  {phone_html}
</div>

<div class="prog-head"><span>Point {done} of {total}</span><span>{pct:.1f}%</span></div>
<div class="bar-outer"><div class="bar-inner"></div></div>

{setup_html}

<div class="grid">
  {card("Best so far &mdash; most efficient", best_eff, "best")}
  {card("Best so far &mdash; most hashrate", best_hr)}
  {card("Best so far &mdash; balanced", best_bal)}
</div>

<h2>Measured points ({len(rows)})</h2>
<table>
<thead><tr><th>Freq MHz</th><th>Volt mV</th><th>TH/s</th><th>W</th>
<th>J/TH</th><th>ASIC &deg;C</th><th>VR &deg;C</th><th>Err %</th><th>Status</th></tr></thead>
<tbody>{body or '<tr><td colspan="9" style="color:#737373">No points measured yet.</td></tr>'}</tbody>
</table>
{f'<p class="note">{note}</p>' if note else ''}

<section class="logwrap">
  <div class="loghead">
    <div>
      <div class="logtitle">Live Log</div>
      <div class="logsub">live.log &middot; scrolling view</div>
    </div>
    <div class="logsub">auto-refreshes every 5 s</div>
  </div>
  <div class="logbody" id="logbody">
    {log_body or '<div class="logline">[--:--:--] Waiting...</div>'}
  </div>
</section>

<section class="logwrap" style="margin-top:20px;">
  <div class="loghead">
    <div>
      <div class="logtitle">Miner Logs <span class="livedot"></span></div>
      <div class="logsub">straight from the miner &middot; /api/system/logs</div>
    </div>
    <div class="logsub" id="minerstamp">live &middot; {_MINER_LOGS_STAMP or 'waiting'}</div>
  </div>
  <div class="logbody" id="minerlogbody">
    {"".join(f'<div class="logline" style="color:{_log_color(l)}">{_esc(l)}</div>' for l in _MINER_LOGS[-60:]) or '<div class="logline">Waiting for miner logs...</div>'}
  </div>
</section>

<script>
// Clock update
setInterval(function(){{
  var d = new Date();
  var c = document.getElementById('clk');
  if (c) c.textContent = d.toLocaleTimeString([], {{hour12:false}});
}}, 1000);
</script>
</body></html>"""

    _hr_val = live_main
    _temp_val = ("%.1f" % t['temp_c'])
    _power_val = ("%.1f" % t['power_w'])
    _chart_js = '<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>\n<script>\n(function() {\n  var KEY = \'ss_hr_history_v2\';\n  var UNITS = [\'Hashrate (H/s)\',\'Temperature (°C)\',\'Voltage (V)\',\'Power (W)\',\'Current (A)\',\'Fan Speed (RPM)\',\'Percentage (%)\',\'Wi-Fi RSSI (dBm)\',\'Free Heap (Bytes)\',\'Response Time (ms)\',\'None\'];\n  var mapMetric = {\n    \'Hashrate (H/s)\': \'hr\',\n    \'Temperature (°C)\': \'temp\',\n    \'Voltage (V)\': \'volt\',\n    \'Power (W)\': \'power\',\n    \'Current (A)\': \'current\',\n    \'Fan Speed (RPM)\': \'fan\',\n    \'Percentage (%)\': \'err\',\n    \'Wi-Fi RSSI (dBm)\': \'rssi\',\n    \'Free Heap (Bytes)\': \'heap\',\n    \'Response Time (ms)\': \'resp\',\n    \'None\': null\n  };\n  var hist = [];\n  try { hist = JSON.parse(localStorage.getItem(KEY) || \'[]\'); } catch (e) { hist = []; }\n\n  function rawFromD(d) {\n    var r = (d && d.raw) ? d.raw : {};\n    return {\n      hr: (typeof r.hr === \'number\') ? r.hr : (parseFloat(d && d.hash)||0)*1e12,\n      temp: (typeof r.temp === \'number\') ? r.temp : (parseFloat((d && d.temp)||\'\')||0),\n      volt: (typeof r.volt === \'number\') ? r.volt : 0,\n      power: (typeof r.power === \'number\') ? r.power : (parseFloat((d && d.power)||\'\')||0),\n      current: (typeof r.current === \'number\') ? r.current : 0,\n      fan: (typeof r.fan === \'number\') ? r.fan : 0,\n      err: (typeof r.err === \'number\') ? r.err : 0,\n      rssi: (typeof r.rssi === \'number\') ? r.rssi : 0,\n      heap: (typeof r.heap === \'number\') ? r.heap : 0,\n      resp: (typeof r.resp === \'number\') ? r.resp : 0,\n    };\n  }\n\n  function fmtTime(ts) {\n    var d = new Date(ts);\n    return d.toLocaleTimeString([], {hour12:false});\n  }\n\n  var serverHr = @@HR@@;\n  var serverTemp = @@TEMP@@;\n  var serverPower = @@POWER@@;\n  try { serverHr = parseFloat(serverHr); } catch (e) { serverHr = 0; }\n  try { serverTemp = parseFloat(serverTemp); } catch (e) { serverTemp = 0; }\n  try { serverPower = parseFloat(serverPower); } catch (e) { serverPower = 0; }\n  var last = hist.length ? hist[hist.length-1] : null;\n  var stale = !last || (Date.now() - (last.ts||0)) > 3000;\n  if (stale) {\n    var base = last || {};\n    hist.push({\n      hr: serverHr * 1e12,\n      temp: serverTemp,\n      volt: base.volt || 0,\n      power: serverPower || base.power || 0,\n      current: base.current || 0,\n      fan: base.fan || 0,\n      err: base.err || 0,\n      rssi: base.rssi || 0,\n      heap: base.heap || 0,\n      resp: base.resp || 0,\n      ts: Date.now()\n    });\n    if (hist.length > 60) hist = hist.slice(hist.length - 60);\n    try { localStorage.setItem(KEY, JSON.stringify(hist)); } catch (e) {}\n  }\n\n  var y1Unit = \'Hashrate (H/s)\';\n  var y2Unit = \'Temperature (°C)\';\n\n  function makeDropdown(parent, initial, onChange) {\n    var wrap = document.createElement(\'div\');\n    wrap.className = \'chartdd\';\n    var label = document.createElement(\'span\');\n    label.textContent = initial;\n    var arrow = document.createElement(\'span\');\n    arrow.className = \'chartarrow\';\n    arrow.innerHTML = \'&#9662;\';\n    wrap.appendChild(label);\n    wrap.appendChild(arrow);\n    var panel = document.createElement(\'div\');\n    panel.style.cssText = \'display:none;position:absolute;top:100%;left:0;right:0;background:#0b1219;border:1px solid #1a2632;border-radius:4px;margin-top:2px;max-height:240px;overflow:auto;z-index:10;\';\n    UNITS.forEach(function(u){\n      var item = document.createElement(\'div\');\n      item.style.cssText = \'padding:6px 10px;cursor:pointer;font-size:13px;color:#fff;\';\n      item.textContent = u;\n      item.addEventListener(\'mouseenter\', function(){ item.style.background=\'#1a2632\'; });\n      item.addEventListener(\'mouseleave\', function(){ item.style.background=\'transparent\'; });\n      item.addEventListener(\'click\', function(e){\n        e.stopPropagation();\n        label.textContent = u;\n        panel.style.display = \'none\';\n        onChange(u);\n      });\n      panel.appendChild(item);\n    });\n    wrap.style.position = \'relative\';\n    wrap.appendChild(panel);\n    wrap.addEventListener(\'click\', function(e){\n      e.stopPropagation();\n      panel.style.display = panel.style.display === \'block\' ? \'none\' : \'block\';\n    });\n    document.addEventListener(\'click\', function(){ panel.style.display = \'none\'; });\n    parent.appendChild(wrap);\n    return { wrap: wrap, label: label };\n  }\n\n  var row = document.querySelector(\'.chartrow\');\n  row.innerHTML = \'\';\n  var d1 = makeDropdown(row, y1Unit, function(u){ y1Unit = u; updateChart(); });\n  var d2 = makeDropdown(row, y2Unit, function(u){ y2Unit = u; updateChart(); });\n\n  function metricValues(key) {\n    if (!key) return null;\n    var m = mapMetric[key];\n    if (!m) return null;\n    return hist.map(function(x){ return x[m]; });\n  }\n\n  var ctx = document.getElementById(\'hrchart\');\n  if (!ctx) return;\n  var chart = new Chart(ctx, {\n    type: \'line\',\n    data: { labels: hist.map(function(x){return fmtTime(x.ts);}), datasets: [\n      { label: y1Unit, data: metricValues(y1Unit) || [], borderColor: \'#1976D2\', backgroundColor: \'rgba(25,118,210,0.15)\', tension: 0.3, yAxisID: \'y1\', pointRadius: 2, borderWidth: 2, hoverRadius: 5 },\n      { label: y2Unit, data: metricValues(y2Unit) || [], borderColor: \'#ff7043\', backgroundColor: \'rgba(255,112,67,0.1)\', tension: 0.3, yAxisID: \'y2\', pointRadius: 2, borderWidth: 2, hoverRadius: 5 }\n    ]},\n    options: { responsive: true, maintainAspectRatio: false,\n      plugins: {\n        legend: { display: false },\n        tooltip: { enabled: true, mode: \'index\', intersect: false }\n      },\n      scales: {\n        x: { ticks: { color: \'rgba(255,255,255,0.6)\', maxTicksLimit: 6, maxRotation: 0 }, grid: { color: \'rgba(255,255,255,0.05)\' } },\n        y1: { position: \'left\', title: { display: true, text: y1Unit, color: \'rgba(255,255,255,0.6)\' }, ticks: { color: \'rgba(255,255,255,0.6)\' }, grid: { color: \'rgba(255,255,255,0.05)\' } },\n        y2: { position: \'right\', title: { display: true, text: y2Unit, color: \'rgba(255,255,255,0.6)\' }, ticks: { color: \'rgba(255,255,255,0.6)\' }, grid: { display: false } }\n      } }\n  });\n\n  function updateChart() {\n    chart.data.labels = hist.map(function(x){return fmtTime(x.ts);});\n    chart.data.datasets[0].data = metricValues(y1Unit) || [];\n    chart.data.datasets[1].data = metricValues(y2Unit) || [];\n    chart.data.datasets[0].label = y1Unit;\n    chart.data.datasets[1].label = y2Unit;\n    chart.options.scales.y1.title.text = y1Unit;\n    chart.options.scales.y2.title.text = y2Unit;\n    chart.update(\'none\');\n  }\n\n  function pushPoint(d) {\n    var r = rawFromD(d);\n    hist.push({ hr: r.hr, temp: r.temp, volt: r.volt, power: r.power, current: r.current, fan: r.fan, err: r.err, rssi: r.rssi, heap: r.heap, resp: r.resp, ts: Date.now() });\n    if (hist.length > 60) hist = hist.slice(hist.length - 60);\n    try { localStorage.setItem(KEY, JSON.stringify(hist)); } catch (e) {}\n    updateChart();\n  }\n\n  setInterval(function() {\n    fetch(\'/live.json\', { cache: \'no-store\' })\n      .then(function (r) { return r.json(); })\n      .then(function (d) { if (d) pushPoint(d); })\n      .catch(function () {});\n  }, 2000);\n})();\n</script>'
    _chart_js = _chart_js.replace("@@HR@@", str(_hr_val)).replace("@@TEMP@@", str(_temp_val)).replace("@@POWER@@", str(_power_val))
    html = html.replace("</body></html>", _chart_js + "</body></html>", 1)

    tmp = LIVE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    _LIVE_HTML = html
    # Something is usually reading the report at the same moment - the
    # open dashboard reloads it, and the phone dashboard serves it.  Windows
    # then fails the swap with a sharing violation, and can even report
    # "file not found" *after* it has already moved the file.  Untreated,
    # that single error killed whole sweeps, so retry and treat a vanished
    # temp file as success.
    last = None
    for _ in range(15):
        try:
            os.replace(tmp, LIVE_FILE)
            return LIVE_FILE
        except FileNotFoundError as e:
            last = e
            if not os.path.exists(tmp) and os.path.exists(LIVE_FILE):
                return LIVE_FILE
        except OSError as e:
            last = e
        time.sleep(0.1)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise last


# ---------------------------------------------------------------------- main
def refine_points(best_rows, cfg):
    sf, ef = cfg["start_freq"], cfg["end_freq"]
    sv, ev = cfg["start_voltage"], cfg["end_voltage"]
    span_f = cfg.get("refine_span_mhz", 50)
    span_v = cfg.get("refine_span_mv", 50)
    step_f = cfg.get("refine_freq_step", 10)
    step_v = cfg.get("refine_volt_step", 10)
    pts = set()
    for r in best_rows:
        f0, v0 = int(r["freq_set"]), int(r["volt_set"])
        lo_f, hi_f = max(sf, f0 - span_f), min(ef, f0 + span_f)
        lo_v, hi_v = max(sv, v0 - span_v), min(ev, v0 + span_v)
        for f in range(lo_f, hi_f + step_f, step_f):
            for v in range(lo_v, hi_v + step_v, step_v):
                pts.add((f, v))
    return sorted(pts, key=lambda p: (p[0], p[1]))


def pick_top3(good):
    best_eff = min(good, key=lambda r: r["j_per_th"])
    best_hr = max(good, key=lambda r: r["hashrate_th"])
    top_th = best_hr["hashrate_th"]
    near = [r for r in good if r["hashrate_th"] >= top_th * 0.90]
    best_bal = min(near, key=lambda r: r["j_per_th"])
    triples = [
        ("MOST EFFICIENT (lowest J/TH)", best_eff),
        ("MOST HASHRATE (highest TH/s)", best_hr),
        ("BALANCED (best mix)", best_bal),
    ]
    out, seen = [], set()
    for label, r in triples:
        k = (r["freq_set"], r["volt_set"])
        if k in seen:
            continue
        seen.add(k)
        out.append((label, r))
    for r in sorted(good, key=lambda x: x["j_per_th"]):
        if len(out) >= 3:
            break
        k = (r["freq_set"], r["volt_set"])
        if k in seen:
            continue
        seen.add(k)
        out.append(("RUNNER UP", r))
    return out


def valid(results):
    return [r for r in results
            if r.get("verdict") == "OK"
            and 0 < r.get("j_per_th", 0) < 9999
            and r.get("hashrate_th", 0) > 0]


def pick_pair(results):
    good = valid(results)
    if not good:
        return None, None, None
    be = min(good, key=lambda r: r["j_per_th"])
    bh = max(good, key=lambda r: r["hashrate_th"])
    top = bh["hashrate_th"]
    near = [r for r in good if r["hashrate_th"] >= top * 0.90]
    bb = min(near, key=lambda r: r["j_per_th"]) if near else be
    return be, bh, bb


def interactive_setup():
    """Drive C style interactive questions."""
    print()
    ip = input("  Enter the IP address of your Bitaxe (e.g. 192.168.0.154): ").strip()
    if not ip:
        print("  No IP entered. Exiting.")
        sys.exit(1)
    
    # Clean the IP
    for pre in ("http://", "https://"):
        if ip.startswith(pre):
            ip = ip[len(pre):]
    ip = ip.split("/")[0].strip()
    
    print()
    print("  Choose a sweep length:")
    print()
    print("   [1]  QUICK   - about 1 hour   (8 points,  rough idea)")
    print("   [2]  FULL    - about 6 hours  (45 points, reliable sweet spot)")
    print("   [3]  DEEP    - about 15 hours (120 points, very thorough)")
    print("   [4]  CUSTOM  - enter your own frequencies/voltages")
    print()
    choice = input("  Choice [1-4, default 2]: ").strip() or "2"

    if choice == "1":
        freqs = [550, 600, 650, 700, 750, 800, 850, 900]
        volts = [1150, 1200, 1250, 1300]
    elif choice == "2":
        freqs = [550, 600, 650, 700, 750, 800, 850, 900, 950]
        volts = [1150, 1200, 1250, 1300, 1350]
    elif choice == "3":
        freqs = list(range(500, 1001, 50))
        volts = list(range(1100, 1401, 50))
    else:
        f_str = input("  Frequencies (comma separated, e.g. 700,750,800): ").strip()
        v_str = input("  Voltages (comma separated, e.g. 1200,1250,1300): ").strip()
        freqs = [int(x.strip()) for x in f_str.split(",") if x.strip()]
        volts = [int(x.strip()) for x in v_str.split(",") if x.strip()]

    print()
    print("  Priority:")
    print("   [1]  Most EFFICIENT  (lowest J/TH - cheapest to run)")
    print("   [2]  Most HASHRATE   (highest TH/s)")
    print("   [3]  Let me pick at the end")
    print()
    prio_choice = input("  Choice [1-3, default 1]: ").strip() or "1"

    if prio_choice == "1":
        priority = "efficiency"
    elif prio_choice == "2":
        priority = "hashrate"
    else:
        priority = None

    return ip, freqs, volts, priority, choice


def _sweep_label(choice, freqs, volts):
    return {
        "1": "QUICK - about 1 hour (8 points, rough idea)",
        "2": "FULL - about 6 hours (45 points, reliable)",
        "3": "DEEP - about 15 hours (120 points, thorough)",
    }.get(choice, f"CUSTOM - {len(freqs)} frequencies x {len(volts)} voltages")


def _priority_label(priority):
    return {
        "efficiency": "Most EFFICIENT (lowest J/TH)",
        "hashrate": "Most HASHRATE (highest TH/s)",
    }.get(priority, "Pick at the end")


def main():
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW("Bitaxe-Sweetspot")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", required=False, default=None)
    ap.add_argument("--serve", action="store_true",
                    help="just serve the newest live report to your phone; "
                         "does not touch the miner or start a sweep")
    args = ap.parse_args()

    # When run without --ip, ask for one or more IPs.  A single IP runs a
    # sweep in this window; several IPs spawn one window per miner (so the
    # .exe can be used on its own, without Run-Multiple-Miners.bat).
    if not args.ip and not args.serve:
        try:
            raw = input("\n  Enter IP(s) (comma separated, e.g. 192.168.0.154,192.168.0.155): ").strip()
        except EOFError:
            raw = ""
        ips = [clean_ip(x) for x in raw.split(",") if clean_ip(x)]
        if not ips:
            print("\n  No valid IP given.")
            sys.exit(2)
        if len(ips) == 1:
            args.ip = ips[0]
        else:
            import subprocess
            for ip in ips:
                try:
                    subprocess.Popen([sys.executable, "--ip", ip],
                                     creationflags=0x00000010)  # CREATE_NEW_CONSOLE
                except Exception as e:
                    print(f"  could not launch {ip}: {e}")
            print(f"\n  Launched {len(ips)} miners: {', '.join(ips)}")
            sys.exit(0)

    # utf-8-sig so a config.json saved by Notepad (which adds a BOM) still loads
    _cfg_path = os.path.join(OUTPUT_DIR, "config.json")
    if not os.path.exists(_cfg_path):
        _cfg_path = os.path.join(SCRIPT_DIR, "config.json")
    with open(_cfg_path, "r", encoding="utf-8-sig") as f:
        cfg = json.load(f)

    if args.serve:
        sys.exit(serve_existing(int(cfg.get("web_port", 8080))))

    # If IP provided via command line, skip interactive IP entry
    if args.ip:
        ip = clean_ip(args.ip)
        ip_source = "from command line"
        print(f"\n  Using IP from command line: {ip}")
        # Still ask for sweep length and priority interactively
        print()
        print("  Choose a sweep length:")
        print()
        print("   [1]  QUICK   - about 1 hour   (8 points,  rough idea)")
        print("   [2]  FULL    - about 6 hours  (45 points, reliable sweet spot)")
        print("   [3]  DEEP    - about 15 hours (120 points, very thorough)")
        print("   [4]  CUSTOM  - enter your own frequencies/voltages")
        print()
        choice = input("  Choice [1-4, default 2]: ").strip() or "2"
        if choice == "1":
            freqs = [550, 600, 650, 700, 750, 800, 850, 900]
            volts = [1150, 1200, 1250, 1300]
        elif choice == "2":
            freqs = [550, 600, 650, 700, 750, 800, 850, 900, 950]
            volts = [1150, 1200, 1250, 1300, 1350]
        elif choice == "3":
            freqs = list(range(500, 1001, 50))
            volts = list(range(1100, 1401, 50))
        else:
            f_str = input("  Frequencies (comma separated, e.g. 700,750,800): ").strip()
            v_str = input("  Voltages (comma separated, e.g. 1200,1250,1300): ").strip()
            freqs = [int(x.strip()) for x in f_str.split(",") if x.strip()]
            volts = [int(x.strip()) for x in v_str.split(",") if x.strip()]
        
        print()
        print("  Priority:")
        print("   [1]  Most EFFICIENT  (lowest J/TH - cheapest to run)")
        print("   [2]  Most HASHRATE   (highest TH/s)")
        print("   [3]  Let me pick at the end")
        print()
        prio_choice = input("  Choice [1-3, default 1]: ").strip() or "1"
        if prio_choice == "1":
            priority = "efficiency"
        elif prio_choice == "2":
            priority = "hashrate"
        else:
            priority = None
    else:
        # Interactive setup (drive C style) - includes IP address
        ip, freqs, volts, priority, choice = interactive_setup()
        ip = clean_ip(ip)
        ip_source = "typed in"

    _setup("IP address", f"{ip}  ({ip_source})")
    _setup("Sweep length", _sweep_label(choice, freqs, volts))
    _setup("Priority", _priority_label(priority))
    
    if not ip:
        log("No valid IP given.")
        sys.exit(2)

    # Set per-miner live file and log file
    set_live_file(ip)

    # Update config with user choices
    cfg["start_freq"] = min(freqs)
    cfg["end_freq"] = max(freqs)
    cfg["start_voltage"] = min(volts)
    cfg["end_voltage"] = max(volts)
    cfg["coarse_freq_step"] = freqs[1] - freqs[0] if len(freqs) > 1 else 50
    cfg["coarse_volt_step"] = volts[1] - volts[0] if len(volts) > 1 else 50

    try:
        asic_info = api_get(ip, "/api/system/asic")
        info = api_get(ip, "/api/system/info")
    except Exception as e:
        log(f"Cannot reach the miner: {type(e).__name__}: {e}")
        sys.exit(2)

    board = str(info.get("boardVersion") or asic_info.get("deviceModel") or "")
    chip = str(asic_info.get("ASICModel") or "")

    settle = cfg["settle_time_seconds"]
    measure_s = cfg["measure_time_seconds"]
    samples = cfg["samples_per_point"]
    max_temp = cfg["max_asic_temp_c"]
    max_vr = cfg["max_vr_temp_c"]
    max_err = cfg["max_error_pct"]
    max_power = num(info.get("maxPower")) or 999

    if chip != "BM1370" or board not in ("601", "602"):
        banner("UNSUPPORTED DEVICE")
        log(f"board {board or '?'} | asic {chip or '?'}")
        log("This tool is only for Gamma 601 / 602 (BM1370). Stopping.")
        sys.exit(3)

    sf, ef = cfg["start_freq"], cfg["end_freq"]
    sv, ev = cfg["start_voltage"], cfg["end_voltage"]
    cf = cfg.get("coarse_freq_step", 50)
    cv = cfg.get("coarse_volt_step", 50)
    adaptive = cfg.get("adaptive", True)

    coarse_freqs = freqs
    coarse_volts = volts
    stage1 = [(f, v) for f in coarse_freqs for v in coarse_volts]
    total = len(stage1)
    per_point = settle + measure_s

    run_id = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    outdir = os.path.join(OUTPUT_DIR, "results", f"{ip}_{run_id}")
    os.makedirs(outdir, exist_ok=True)
    csv_path = os.path.join(outdir, "sweep.csv")

    original = {
        "frequency": int(info.get("frequency") or 900),
        "coreVoltage": int(info.get("coreVoltage") or 1200),
    }
    with open(os.path.join(outdir, "original_settings.json"), "w", encoding="utf-8") as f:
        json.dump(original, f, indent=2)

    global _RESTORE

    def _restore_original():
        try:
            api_patch(ip, original)
            log(f"Restored original {original['frequency']} MHz @ {original['coreVoltage']} mV")
        except Exception as e:
            log(f"restore failed: {e}")

    _RESTORE = _restore_original
    _install_close_handler()

    banner("Bitaxe Sweet Spot Finder")
    log(f"device       : Gamma {board}  /  {chip}")
    _setup("Device", f"Gamma {board} / {chip}")
    log(f"range        : {sf}-{ef} MHz   x   {sv}-{ev} mV")
    _setup("Range", f"{sf}-{ef} MHz x {sv}-{ev} mV")
    log(f"stage 1      : {len(stage1)} points")
    _setup("Stage 1", f"{len(stage1)} points")
    if adaptive:
        n_f = 2 * cfg.get("refine_span_mhz", 50) // cfg.get("refine_freq_step", 10) + 1
        n_v = 2 * cfg.get("refine_span_mv", 50) // cfg.get("refine_volt_step", 10) + 1
        fine_cap = 3 * n_f * n_v
        log(f"stage 2      : {cfg['refine_freq_step']} MHz / {cfg['refine_volt_step']} mV "
            f"around the top 3  (+/-{cfg['refine_span_mhz']} MHz / +/-{cfg['refine_span_mv']} mV)"
            f"   (up to {fine_cap} points)")
        _setup("Stage 2", f"{cfg['refine_freq_step']} MHz / {cfg['refine_volt_step']} mV "
                          f"around the top 3 (+/-{cfg['refine_span_mhz']} MHz / "
                          f"+/-{cfg['refine_span_mv']} mV), up to {fine_cap} points")
    else:
        _setup("Stage 2", "off (coarse only)")
    log(f"per point    : {settle}s settle + {measure_s}s measure")
    _setup("Per point", f"{settle}s settle + {measure_s}s measure")
    log(f"results dir  : {outdir}")
    _setup("Results dir", outdir)

    banner("Connected")
    log(f"model           : {asic_info.get('deviceModel', '?')} ({chip})")
    _setup("Model", f"{asic_info.get('deviceModel', '?')} ({chip})")
    log(f"board version   : {board}")
    _setup("Board version", board)
    log(f"current freq    : {original['frequency']} MHz")
    _setup("Current freq", f"{original['frequency']} MHz")
    log(f"current voltage : {original['coreVoltage']} mV "
        f"(actual {num(info.get('coreVoltageActual')):.0f} mV)")
    _setup("Current voltage", f"{original['coreVoltage']} mV "
                              f"(actual {num(info.get('coreVoltageActual')):.0f} mV)")
    log(f"current hash    : {num(info.get('hashRate')) / 1000:.2f} TH/s")
    _setup("Current hash", f"{num(info.get('hashRate')) / 1000:.2f} TH/s")
    log(f"current power   : {num(info.get('power')):.1f} W")
    _setup("Current power", f"{num(info.get('power')):.1f} W")
    log(f"asic temp       : {num(info.get('temp')):.0f} C   VR temp: {num(info.get('vrTemp')):.0f} C")
    _setup("ASIC / VR temp", f"{num(info.get('temp')):.0f} C / {num(info.get('vrTemp')):.0f} C")
    log(f"max power cap   : {max_power:.0f} W")
    _setup("Max power cap", f"{max_power:.0f} W")
    log(f"hw error rate   : {num(info.get('errorPercentage')):.2f} %")
    _setup("HW error rate", f"{num(info.get('errorPercentage')):.2f} %")

    print()
    try:
        ans = input("Start the sweep? This will change your miner's settings. [y/N] ")
    except EOFError:
        ans = "n"
    if ans.strip().lower() not in ("y", "yes"):
        log("Aborted by user.")
        sys.exit(1)

    # start poller first
    _start_poller(ip, log_interval=float(cfg.get("miner_log_poll_seconds", 3)))
    try:
        open(LOG_FILE, "w", encoding="utf-8").close()
    except Exception:
        pass
    _LOG_LINES.clear()
    log("report poller started")

    # The dashboard is the interface from here on: get the black window out
    # of the way. It comes back by itself if anything needs reading.
    if cfg.get("hide_console", True) and cfg.get("auto_apply_best", True):
        if _minimize_console():
            log("console minimised - watch the dashboard from now on")

    web_port = None
    if cfg.get("web_ui", True):
        web_port = start_web_ui(int(cfg.get("web_port", 8080)))
        if web_port:
            lan = _lan_ip()
            global _WEB_URL
            _WEB_URL = f"http://{lan}:{web_port}/"
            log(f"phone dashboard : {_WEB_URL}")
            print("\n" + "=" * 70)
            print("  WATCH FROM YOUR PHONE (same Wi-Fi)")
            print(f"     http://{lan}:{web_port}/")
            print("     iPhone : Share > Add to Home Screen")
            print("     Android: menu > Add to Home screen")
            print("=" * 70, flush=True)

    render_live("starting", 0, total, None, None, None, [],
                current="Starting sweep - applying the first point...")
    print("\n" + "=" * 70)
    print("  LIVE REPORT READY")
    print("  Opening in browser...")
    print("=" * 70)
    # Open browser AFTER all input is collected (console not waiting for input)
    time.sleep(1)
    log("opening dashboard in browser...")
    opened = open_in_browser(LIVE_FILE)
    log(f"dashboard open: {opened}")
    if not opened:
        print(f"  Could not auto-open. Open manually: {LIVE_FILE}")

    fields = ["stage", "freq_set", "volt_set", "freq_actual", "volt_actual", "hashrate_th",
              "power_w", "j_per_th", "temp_c", "vr_temp_c", "fan_rpm",
              "error_pct", "verdict"]
    results = []
    stop_reason = None
    idx = 0
    started = time.time()
    measured = set()

    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        log("csv ready - starting sweep")

        def run_points(points, stage_name):
            nonlocal idx, total, stop_reason
            for freq, volt in points:
                if stop_reason:
                    return
                idx += 1
                measured.add((freq, volt))
                banner(f"Point {idx}/{total}  -  {freq} MHz @ {volt} mV")

                try:
                    global _LOG_QUIET_UNTIL
                    _LOG_QUIET_UNTIL = time.time() + 8
                    api_patch(ip, {"frequency": freq, "coreVoltage": volt})
                    log(f"applied {freq} MHz @ {volt} mV, settling...")
                except Exception as e:
                    log(f"could not apply settings: {type(e).__name__}")
                    continue

                waited = 0
                tripped = None
                while waited < settle:
                    time.sleep(10)
                    waited += 10
                    try:
                        cur = read_point(ip)
                    except Exception:
                        continue
                    if cur["temp_c"] >= max_temp:
                        tripped = f"ASIC {cur['temp_c']:.0f}C >= {max_temp}C"
                    elif cur["vr_temp_c"] >= max_vr:
                        tripped = f"VR {cur['vr_temp_c']:.0f}C >= {max_vr}C"
                    elif cur["power_w"] > max_power:
                        tripped = f"power {cur['power_w']:.0f}W > {max_power}W"
                    if tripped:
                        log(f"SAFETY STOP: {tripped}")
                        break
                    log(f"settling {waited}/{settle}s  ({cur['temp_c']:.0f}C, {cur['power_w']:.0f}W)")
                    render_live(f"settling - point {idx} of {total}", idx - 1, total,
                                *pick_pair(results), results,
                                current=f"Settling {freq} MHz @ {volt} mV  -  {waited}/{settle} s  "
                                        f"({cur['temp_c']:.0f} C, {cur['power_w']:.0f} W)")

                if tripped:
                    rec = {k: 0 for k in fields}
                    rec.update({"stage": stage_name, "freq_set": freq, "volt_set": volt, "verdict": "STOP"})
                    results.append(rec)
                    w.writerow(rec)
                    fh.flush()
                    stop_reason = tripped
                    return

                log("measuring...")

                def tick(i, n):
                    render_live(f"measuring - point {idx} of {total}", idx - 1, total,
                                *pick_pair(results), results,
                                current=f"Measuring {freq} MHz @ {volt} mV  -  sample {i}/{n}")

                s = summarise(measure(ip, measure_s, samples, tick))
                if not s:
                    log("no data, skipping")
                    continue

                verdict = "OK"
                if s["temp_c"] >= max_temp - 3:
                    verdict = "HOT"
                if s["error_pct"] > max_err:
                    verdict = "ERR"

                rec = {
                    "stage": stage_name,
                    "freq_set": freq, "volt_set": volt,
                    "freq_actual": round(s["freq_actual"], 1),
                    "volt_actual": round(s["volt_actual"], 1),
                    "hashrate_th": round(s["hashrate_th"], 3),
                    "power_w": round(s["power_w"], 1),
                    "j_per_th": round(s["j_per_th"], 2),
                    "temp_c": round(s["temp_c"], 1),
                    "vr_temp_c": round(s["vr_temp_c"], 1),
                    "fan_rpm": int(s["fan_rpm"]),
                    "error_pct": round(s["error_pct"], 3),
                    "verdict": verdict,
                }
                results.append(rec)
                w.writerow(rec)
                fh.flush()

                log(f"{rec['hashrate_th']:.2f} TH/s | {rec['power_w']:.0f} W | {rec['j_per_th']:.1f} J/TH | {rec['temp_c']:.0f}C | {verdict}")

                be, bh, bb = pick_pair(results)
                elapsed = time.time() - started
                eta = ""
                if idx:
                    remain = (elapsed / idx) * (total - idx)
                    eta = f"~{remain/3600:.1f}h left"
                render_live(f"{stage_name} - {eta}", idx, total, be, bh, bb, results,
                            current=f"Finished {freq} MHz @ {volt} mV  ->  {rec['hashrate_th']:.2f} TH/s, {rec['j_per_th']:.1f} J/TH  ({verdict})")

        run_points(stage1, "coarse")

        if adaptive and not stop_reason:
            good = valid(results)
            if good:
                top = pick_top3(good)
                fine = [p for p in refine_points([r for _, r in top], cfg) if p not in measured]
                if fine:
                    total += len(fine)
                    banner("STAGE 2 - FINE SWEEP")
                    log(f"{len(fine)} points around the top 3 coarse results")
                    render_live("stage 1 complete - starting fine sweep", idx, total,
                                *pick_pair(results), results,
                                current=f"Stage 1 done - starting {len(fine)} fine points")
                    run_points(fine, "fine")

    banner("SWEEP COMPLETE")
    good = valid(results)
    if not good:
        log("No valid measurements. Nothing to report.")
        log(f"CSV: {csv_path}")
        _pause_before_exit(alert=True)
        sys.exit(4)

    top3 = pick_top3(good)
    if stop_reason:
        log(f"stopped early: {stop_reason}")

    lines = ["=" * 70, "TOP 3 SWEET SPOTS", "=" * 70, ""]
    for i, (label, r) in enumerate(top3, 1):
        lines += [
            f"[{i}] {label}",
            f"    Frequency : {r['freq_set']} MHz",
            f"    Voltage   : {r['volt_set']} mV",
            f"    Hashrate  : {r['hashrate_th']:.2f} TH/s",
            f"    Power     : {r['power_w']:.0f} W",
            f"    J/TH      : {r['j_per_th']:.1f}",
            f"    ASIC temp : {r['temp_c']:.0f} C",
            f"    VR temp   : {r['vr_temp_c']:.0f} C",
            f"    Errors    : {r['error_pct']:.2f} %",
            "",
        ]
    if cfg.get("auto_apply_best", True):
        lines += [
            "AUTO-APPLY: the MOST EFFICIENT point above (no errors) is written",
            "to the miner at the end of the run and left running.",
            "",
        ]
    lines += ["=" * 70, f"Valid points measured: {len(good)}", ""]
    text = "\n".join(lines)
    print("\n" + text)

    with open(os.path.join(outdir, "TOP3_SWEETSPOTS.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")

    be, bh, bb = pick_pair(results)
    auto_apply = bool(cfg.get("auto_apply_best", True))
    best_label, best_row = top3[0]
    render_live("sweep complete - saving the most efficient point" if auto_apply
                else "sweep complete - choose a setting in the console",
                len(results), total, be, bh, bb, results,
                current=(f"Sweep complete - saving {best_row['freq_set']} MHz @ "
                         f"{best_row['volt_set']} mV (most efficient, no errors)"
                         if auto_apply else
                         "Sweep complete - choose from the three best points below"))

    if cfg.get("do_restart_after_sweep", True):
        banner("RESTARTING MINER")
        api_post(ip, "/api/system/restart")
        log("restart sent, waiting 90s...")
        time.sleep(90)

    banner("APPLY A SWEET SPOT")
    if auto_apply:
        choice = "1"
        print("  Auto-apply is ON - saving the most efficient point with no errors")
        print(f"  {best_row['freq_set']} MHz @ {best_row['volt_set']} mV  |  "
              f"{best_row['hashrate_th']:.2f} TH/s  |  "
              f"{best_row['j_per_th']:.1f} J/TH  |  "
              f"{best_row['error_pct']:.2f}% errors  ({best_label})")
        print("  (set \"auto_apply_best\": false in config.json to choose manually)")
        log(f"auto-apply: {best_row['freq_set']} MHz @ {best_row['volt_set']} mV "
            f"(most efficient, {best_row['error_pct']:.2f}% errors)")
    else:
        for i, (label, r) in enumerate(top3, 1):
            print(f"  [{i}] {r['freq_set']} MHz @ {r['volt_set']} mV  |  "
                  f"{r['hashrate_th']:.2f} TH/s  |  {r['j_per_th']:.1f} J/TH  ({label})")
        print("  [4] exit without applying")
        try:
            choice = input("\nChoose 1, 2, 3 or 4: ").strip()
        except EOFError:
            choice = "4"

    if choice in ("1", "2", "3"):
        label, r = top3[int(choice) - 1]
        try:
            api_patch(ip, {"frequency": int(r["freq_set"]), "coreVoltage": int(r["volt_set"])})
            _RESTORE = None
            log(f"APPLIED {r['freq_set']} MHz @ {r['volt_set']} mV - left running")
            with open(os.path.join(outdir, "APPLIED.txt"), "w", encoding="utf-8") as f:
                f.write(f"APPLIED: {r['freq_set']} MHz @ {r['volt_set']} mV\n")
                f.write(f"Source : {label}\n")
                f.write(f"{r['hashrate_th']:.2f} TH/s, {r['power_w']:.0f} W, {r['j_per_th']:.1f} J/TH\n")
                f.write(f"Errors : {r['error_pct']:.2f} %\n")
                f.write("Chosen : automatic (most efficient with no errors)\n"
                        if auto_apply else "Chosen : manual\n")
            # Read the miner back so the console shows what is really stored.
            try:
                time.sleep(3)
                chk = api_get(ip, "/api/system/info")
                log(f"miner now reports {num(chk.get('frequency')):.0f} MHz @ "
                    f"{num(chk.get('coreVoltage')):.0f} mV")
            except Exception as e:
                log(f"could not read setting back: {type(e).__name__}")
            render_live(f"APPLIED {r['freq_set']} MHz @ {r['volt_set']} mV",
                        len(results), total, be, bh, bb, results,
                        current=f"Applied {r['freq_set']} MHz @ {r['volt_set']} mV - left running")
        except Exception as e:
            log(f"apply failed: {type(e).__name__}: {e}")
    else:
        log("Nothing applied. See TOP3_SWEETSPOTS.txt")

    log(f"Done. Results: {outdir}")
    _pause_before_exit()
    sys.exit(0)


def _log_crash():
    """Persist a traceback so a silent console close never hides a failure."""
    import traceback
    tb = traceback.format_exc()
    path = os.path.join(
        OUTPUT_DIR, "crash_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".log")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"Bitaxe Sweetspot Finder - crash report\n")
            f.write(f"time   : {datetime.now():%Y-%m-%d %H:%M:%S}\n")
            f.write(f"python : {sys.version.split()[0]}\n")
            f.write(f"frozen : {getattr(sys, 'frozen', False)}\n")
            f.write(f"cwd    : {os.getcwd()}\n\n")
            f.write(tb)
    except Exception:
        path = "(could not write crash log)"
    return path


def _pause_before_exit(alert=False):
    """Keep the console window open when launched by double-click."""
    # When the window is minimised the sweep finished on its own - never wait
    # for a keypress nobody can see. Errors bring the window back instead.
    if _CONSOLE_AWAY:
        if not alert:
            return
        _restore_console()
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input("\nPress Enter to close this window...")
    except Exception:
        pass


def run():
    try:
        main()
    except KeyboardInterrupt:
        _restore_console()
        print("\n\nInterrupted.")
        if _RESTORE is not None:
            try:
                _RESTORE()
            except Exception as e:
                print(f"  could not restore original settings: {e}")
        sys.exit(130)
    except SystemExit:
        raise
    except EOFError:
        print("\n  No keyboard input available (the prompt was closed).")
        if _RESTORE is not None:
            try:
                _RESTORE()
            except Exception as e:
                print(f"  could not restore original settings: {e}")
        _pause_before_exit(alert=True)
        sys.exit(1)
    except BaseException:
        path = _log_crash()
        print("\n" + "=" * 70)
        print("  UNEXPECTED ERROR - the sweep stopped.")
        print("=" * 70)
        traceback.print_exc()
        if _RESTORE is not None:
            try:
                _RESTORE()
                print("  Original miner settings were restored.")
            except Exception as e:
                print(f"  could not restore original settings: {e}")
        print(f"\n  Details saved to:\n    {path}")
        print("=" * 70)
        _pause_before_exit(alert=True)
        sys.exit(1)


if __name__ == "__main__":
    run()
