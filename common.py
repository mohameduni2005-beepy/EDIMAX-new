import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, time as dtime, timedelta

# ---------- Settings ----------
ROUTER = "http://192.168.2.1"
USER = "admin"
PASS = "112233"        # Router login
SSID = "Guest"
PSK = "2005610@2005"   # Guest Wi-Fi password
RESTART_SECONDS = 60
WINDOW_MINUTES = 60    # how late (after the set time) an action may still run
MAX_SLEEP = 3600       # the service wakes at least once an hour
RETRY_SECONDS = 300    # retry delay after a failed attempt
# ------------------------------

auth = base64.b64encode(f"{USER}:{PASS}".encode()).decode()
HEADERS = {
    "Authorization": f"Basic {auth}",
    "Origin": ROUTER,
    "Referer": f"{ROUTER}/guest_wireless_basic.asp",
    "Content-Type": "application/x-www-form-urlencoded",
}


def data_dir():
    """Folder shared by the app and its background service."""
    try:
        from android.storage import app_storage_path
        return app_storage_path()
    except Exception:
        return os.path.dirname(os.path.abspath(__file__))


CFG_FILE = os.path.join(data_dir(), "schedule.json")
STATE_FILE = os.path.join(data_dir(), "schedule_state.json")
STATUS_FILE = os.path.join(data_dir(), "schedule_status.json")


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    try:
        with open(path, "w") as f:
            json.dump(data, f)
    except Exception:
        pass


def set_status(text):
    save_json(STATUS_FILE, {"text": text})


def get_status():
    return load_json(STATUS_FILE, {}).get("text", "")


def send(page, body):
    """Send a form to the router. Returns None on success or an error text."""
    req = urllib.request.Request(
        f"{ROUTER}/goform/{page}", data=body.encode(), headers=HEADERS, method="POST"
    )
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except urllib.error.URLError as e:
        # Real connection problem (not on router Wi-Fi, router off, ...)
        return str(e.reason)
    except Exception:
        # The router sends a non-standard reply that Python may reject.
        # The request itself still reaches the router, so ignore it.
        pass
    return None


def apply_settings(enable):
    val = "yes" if enable else "no"
    psk = urllib.parse.quote(PSK, safe="")
    err = send("formWlEnable", f"wlanEnbled={val}&isApply=&submit-url=%2Fguest_wireless_basic.asp")
    if err:
        return err
    body = (
        f"wlanswEnabled=no&ssid={SSID}&hiddenSSID=no&method=2&method1=2&method2=2&method3=2"
        f"&length=1&format=1&defaultTxKeyId=1&key1=*****&hidewep=ON&key1_1=&wepEnabled=ON"
        f"&wpaCipher=3%3B&wpaCipher1=3&wpaCipher3=2&pskFormat=0&pskValue={psk}&hidePsk=ON"
        f"&pskValue_1={psk}&radiusIP=&radiusPort=&radiusPass="
        f"&submit-url=%2Fguest_wireless_basic.asp&isApply=ok"
    )
    return send("formguestWlbasic", body)


TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def valid_time(text):
    return bool(text) and bool(TIME_RE.match(text))


def _minutes(text):
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def due_events(cfg, state, now, window=WINDOW_MINUTES):
    """Return [(key, enable)] for events that should run right now."""
    if not cfg.get("enabled"):
        return []
    today = now.strftime("%Y-%m-%d")
    now_min = now.hour * 60 + now.minute
    out = []
    for key, enable in (("off_time", False), ("on_time", True)):
        t = cfg.get(key)
        if not valid_time(t):
            continue
        diff = now_min - _minutes(t)
        if 0 <= diff < window and state.get(key) != today:
            out.append((key, enable))
    return out


def seconds_until_next(cfg, state, now, window=WINDOW_MINUTES):
    """Seconds until the next pending event (0 if one is due now), or None if nothing is set."""
    if not cfg.get("enabled"):
        return None
    best = None
    today = now.strftime("%Y-%m-%d")
    for key in ("off_time", "on_time"):
        t = cfg.get(key)
        if not valid_time(t):
            continue
        h, m = (int(x) for x in t.split(":"))
        target = datetime.combine(now.date(), dtime(h, m))
        if state.get(key) == today or now >= target + timedelta(minutes=window):
            target += timedelta(days=1)
        secs = max(0.0, (target - now).total_seconds())
        best = secs if best is None else min(best, secs)
    return best
