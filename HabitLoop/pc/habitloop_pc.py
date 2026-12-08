"""Habit Loop for PC.

Runs the same Habit Loop app in a desktop window and acts as the sync hub for your phone:
the phone app sends its data here over your Wi-Fi, this program merges it with the PC's copy
and sends the merged result back. Data lives in %APPDATA%/HabitLoop (Windows) or ~/.habitloop.

Only the Python standard library is needed:  python habitloop_pc.py
"""
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8765
APP_NAME = "Habit Loop for PC"
DATA_DIR = os.path.join(os.environ["APPDATA"], "HabitLoop") if os.environ.get("APPDATA") else os.path.expanduser("~/.habitloop")
DATA_FILE = os.path.join(DATA_DIR, "data.json")
CONF_FILE = os.path.join(DATA_DIR, "config.json")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
MAX_BODY = 8 * 1024 * 1024
lock = threading.Lock()


def html_path():
    if hasattr(sys, "_MEIPASS"):  # inside the PyInstaller .exe
        return os.path.join(sys._MEIPASS, "index.html")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "main", "assets", "index.html")


# ---------- storage ----------
def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)  # atomic: a crash never leaves a half-written file


def backup_daily(data):
    """Keep one snapshot per day for the last 14 days."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    path = os.path.join(BACKUP_DIR, time.strftime("%Y-%m-%d") + ".json")
    if not os.path.exists(path):
        write_json(path, data)
    for old in sorted(os.listdir(BACKUP_DIR))[:-14]:
        os.remove(os.path.join(BACKUP_DIR, old))


def config():
    conf = read_json(CONF_FILE, {})
    if not conf.get("token"):
        conf["token"] = new_token()
        write_json(CONF_FILE, conf)
    return conf


def new_token():
    n = secrets.randbelow(10**8)
    return f"{n // 10**4:04d}-{n % 10**4:04d}"


# ---------- merge (mirror of the app's stamp(): u per item, lu per log cell, del tombstones) ----------
def _list(d, k):
    v = d.get(k)
    return [x for x in v if isinstance(x, dict) and isinstance(x.get("id"), str)] if isinstance(v, list) else []


def _dict(d, k):
    v = d.get(k)
    return v if isinstance(v, dict) else {}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def merge(a, b):
    """Merge two Habit Loop states. Newest edit wins per habit, task and day-cell; deletions win over older edits."""
    dels = {}
    for src in (_dict(a, "del"), _dict(b, "del")):
        for k, v in src.items():
            dels[k] = max(dels.get(k, 0), _num(v))

    def items(key):
        out = {}
        for x in _list(a, key) + _list(b, key):
            cur = out.get(x["id"])
            if cur is None or _num(x.get("u")) > _num(cur.get("u")):
                out[x["id"]] = x
        return [x for x in out.values() if _num(x.get("u")) > dels.get(x["id"], 0)]

    la, lb, ua, ub = _dict(a, "log"), _dict(b, "log"), _dict(a, "lu"), _dict(b, "lu")
    cells = set(ua) | set(ub)
    for lg in (la, lb):
        for day, row in lg.items():
            if isinstance(row, dict):
                cells.update(f"{day}|{hid}" for hid in row)
    log, lu = {}, {}
    for c in cells:
        day, _, hid = c.partition("|")
        ta, tb = _num(ua.get(c)), _num(ub.get(c))
        va = _num(_dict(la, day).get(hid)) if isinstance(la.get(day), dict) else 0
        vb = _num(_dict(lb, day).get(hid)) if isinstance(lb.get(day), dict) else 0
        v = (va if ta >= tb else vb) if (ta or tb) else max(va, vb)
        if ta or tb:
            lu[c] = max(ta, tb)
        if v:
            log.setdefault(day, {})[hid] = 1 if v >= 1 else 0.5

    sessions = {}
    for x in _list(a, "sessions") + _list(b, "sessions"):
        sessions.setdefault(x["id"], x)

    return {"habits": items("habits"), "tasks": items("tasks"), "log": log, "lu": lu,
            "sessions": list(sessions.values()), "del": dels}


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "HabitLoop"

    def log_message(self, *args):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            if not self._local():  # the app UI is only for this PC; phones use their own app
                return self._send(403, {"error": "forbidden"})
            with open(html_path(), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/api/ping":
            return self._send(200, {"app": "habitloop", "ok": True})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/sync":
            return self._send(404, {"error": "not found"})
        if not self._local() and self.headers.get("X-Token", "") != config()["token"]:
            return self._send(401, {"error": "wrong pairing code"})
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = 0
        if not 0 < n <= MAX_BODY:
            return self._send(413, {"error": "bad size"})
        try:
            incoming = json.loads(self.rfile.read(n))
            if not isinstance(incoming, dict) or not isinstance(incoming.get("habits"), list):
                raise ValueError
        except ValueError:
            return self._send(400, {"error": "bad data"})
        with lock:
            current = read_json(DATA_FILE, {})
            merged = merge(current, incoming)
            write_json(DATA_FILE, merged)
            backup_daily(merged)
            STATUS["last"] = time.strftime("%H:%M:%S") + ("" if self._local() else f" from {self.client_address[0]}")
        self._send(200, merged)


STATUS = {"last": "not yet"}


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; this just picks the Wi-Fi/LAN interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def open_app_window():
    url = f"http://127.0.0.1:{PORT}/"
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        shutil.which("microsoft-edge") or "", shutil.which("google-chrome") or "", shutil.which("chromium") or "",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            # --app gives a clean standalone window without tabs or address bar
            subprocess.Popen([exe, f"--app={url}", "--window-size=520,920"])
            return
    webbrowser.open(url)


def already_running():
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=0.5):
            return True
    except OSError:
        return False


def main():
    if already_running():
        open_app_window()
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    open_app_window()

    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("430x400")
    root.configure(bg="#ff2e6e")
    root.resizable(False, False)
    big = ("Segoe UI", 22, "bold")
    tk.Label(root, text="Habit Loop for PC", font=("Segoe UI", 18, "bold"), fg="white", bg="#ff2e6e").pack(pady=(18, 2))
    tk.Label(root, text="Running · keep this window open to sync", fg="white", bg="#ff2e6e").pack()
    card = tk.Frame(root, bg="white", padx=18, pady=14)
    card.pack(fill="x", padx=18, pady=14)
    tk.Label(card, text="On your phone: Settings (gear on Today) → Sync with PC", bg="white", fg="#6d6075").pack(anchor="w")
    tk.Label(card, text="PC address", bg="white", fg="#6d6075").pack(anchor="w", pady=(10, 0))
    addr = tk.Label(card, text=f"{lan_ip()}:{PORT}", font=big, bg="white", fg="#1d1424")
    addr.pack(anchor="w")
    tk.Label(card, text="Pairing code", bg="white", fg="#6d6075").pack(anchor="w", pady=(8, 0))
    code = tk.Label(card, text=config()["token"], font=big, bg="white", fg="#ff2e6e")
    code.pack(anchor="w")
    last = tk.Label(root, text="", fg="white", bg="#ff2e6e")
    last.pack()

    def new_code():
        conf = config()
        conf["token"] = new_token()
        write_json(CONF_FILE, conf)
        code.config(text=conf["token"])

    def open_data():
        if sys.platform.startswith("win"):
            os.startfile(DATA_DIR)
        else:
            webbrowser.open("file://" + DATA_DIR)

    row = tk.Frame(root, bg="#ff2e6e")
    row.pack(pady=8)
    ttk.Button(row, text="Open Habit Loop", command=open_app_window).pack(side="left", padx=4)
    ttk.Button(row, text="New pairing code", command=new_code).pack(side="left", padx=4)
    ttk.Button(row, text="Data folder", command=open_data).pack(side="left", padx=4)
    tk.Label(root, text="If Windows asks, allow access on private networks so your phone can connect.",
             fg="white", bg="#ff2e6e", wraplength=390, font=("Segoe UI", 8)).pack(pady=(4, 0))

    def tick():
        last.config(text=f"Last sync: {STATUS['last']}")
        addr.config(text=f"{lan_ip()}:{PORT}")  # follows Wi-Fi changes
        root.after(3000, tick)

    tick()
    root.protocol("WM_DELETE_WINDOW", lambda: (httpd.shutdown(), root.destroy()))
    root.mainloop()


if __name__ == "__main__":
    main()
