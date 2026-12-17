#!/usr/bin/env python3
"""store.py - what ig-publish keeps on this machine, and nothing else.

The publishing state, the append-only log, the OAuth token, the live gate flag,
the OAuth state nonce, the pid lock and the notification log all live under
.agents/.state/, which is gitignored. Secrets come from the environment or
.agents/.secrets/ig.env and are never printed.
"""
import json
import os
import pathlib
import time
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import igapi

HERE = pathlib.Path(__file__).resolve().parent
SKILLS = HERE.parent
AGENTS = SKILLS.parent

STATE_DIR = pathlib.Path(os.environ.get("IG_STATE_DIR") or (AGENTS / ".state"))
STATE_FILE = STATE_DIR / "publish-state.json"
LOG_FILE = STATE_DIR / "publish-log.jsonl"
TOKEN_FILE = STATE_DIR / "ig-token.json"
NOTE_FILE = STATE_DIR / "notifications.log"
LOCK_FILE = STATE_DIR / "publish.lock"
CONNECT_FILE = STATE_DIR / "connect.json"

TZ = ZoneInfo("Asia/Kolkata")  # the account's posting timezone, not the server's


class ConfigError(Exception):
    pass


# ---------------------------------------------------------------- state, log


def _mkdir(path):
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _write_private(path, text):
    _mkdir(STATE_DIR)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def empty_state():
    return {"version": 1, "timezone": "Asia/Kolkata", "live_authorized_at": None,
            "account": None, "items": []}


def load_state():
    if not STATE_FILE.exists():
        return empty_state()
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigError(f"{STATE_FILE} is not valid JSON: {exc}")
    state.setdefault("items", [])
    return state


def save_state(state):
    _write_private(STATE_FILE, json.dumps(state, indent=2) + "\n")


def log_event(key, event, detail="", **extra):
    _mkdir(STATE_DIR)
    record = {"ts": datetime.now(TZ).isoformat(timespec="seconds"), "key": key,
              "event": event, "detail": igapi.redact(detail)}
    record.update({k: v for k, v in extra.items() if v is not None})
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_log(tail=None):
    if not LOG_FILE.exists():
        return []
    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    if tail:
        lines = lines[-tail:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


# ---------------------------------------------------------------- secrets, token


def load_secret_file():
    """Optional `.agents/.secrets/ig.env`, KEY=VALUE, chmod 600, gitignored.
    Values are never printed."""
    path = pathlib.Path(os.environ.get("IG_SECRET_FILE") or (AGENTS / ".secrets" / "ig.env"))
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env(name):
    return os.environ.get(name) or None


def app_credentials():
    app_id, app_secret = env("IG_APP_ID"), env("IG_APP_SECRET")
    if not app_id or not app_secret:
        raise ConfigError("set IG_APP_ID and IG_APP_SECRET (Meta app dashboard -> "
                          "Instagram -> API setup with Instagram login). "
                          "See SETUP.md in this skill folder.")
    return app_id, app_secret


def redirect_uri():
    return env("IG_REDIRECT_URI") or "https://localhost:8788/ig-callback"


def load_token():
    if not TOKEN_FILE.exists():
        return None
    try:
        return json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    except ValueError:
        return None


def save_token(payload):
    _write_private(TOKEN_FILE, json.dumps(payload, indent=2) + "\n")


def token_expiry(token):
    if not token or not token.get("expires_at"):
        return None
    try:
        return datetime.fromisoformat(token["expires_at"])
    except ValueError:
        return None


def token_state(token, now=None):
    now = now or datetime.now(TZ)
    expiry = token_expiry(token)
    if not token or not token.get("access_token"):
        return "missing"
    if not expiry:
        return "unknown"
    if expiry <= now:
        return "expired"
    if expiry - now < timedelta(days=7):
        return "expiring"
    return "valid"


def access_token(cfg):
    if cfg.get("token_override"):
        return cfg["token_override"]
    token = load_token()
    status = token_state(token, cfg.get("now"))
    if status == "missing":
        raise ConfigError("no Instagram token. Run --connect, open the URL, then --exchange CODE")
    if status == "expired":
        raise ConfigError("the Instagram token has expired. Reconnect with --connect / --exchange")
    return token["access_token"]


def ig_user_id(cfg):
    if cfg.get("user_id"):
        return cfg["user_id"]
    token = load_token() or {}
    if token.get("user_id"):
        return token["user_id"]
    if env("IG_USER_ID"):
        return env("IG_USER_ID")
    raise ConfigError("no Instagram user id. Run --verify-account after connecting")


def make_client(cfg):
    return igapi.Client(access_token(cfg), ig_user_id(cfg),
                        http=cfg.get("http") or igapi.default_http,
                        sleep=cfg.get("sleep") or time.sleep)


def new_connect_state():
    nonce = os.urandom(16).hex()
    _write_private(CONNECT_FILE, json.dumps({"state": nonce,
                                             "created_at": datetime.now(TZ).isoformat()}))
    return nonce


def connect_state():
    if not CONNECT_FILE.exists():
        return None
    try:
        return json.loads(CONNECT_FILE.read_text(encoding="utf-8")).get("state")
    except ValueError:
        return None


def clear_connect_state():
    try:
        CONNECT_FILE.unlink()
    except OSError:
        pass


# ---------------------------------------------------------------- lock, notify


def acquire_lock():
    _mkdir(STATE_DIR)
    if LOCK_FILE.exists():
        try:
            pid = int(LOCK_FILE.read_text().strip() or 0)
        except ValueError:
            pid = 0
        if pid and pid != os.getpid():
            try:
                os.kill(pid, 0)
                return False
            except OSError:
                pass
    LOCK_FILE.write_text(str(os.getpid()))
    return True


def release_lock():
    try:
        if LOCK_FILE.exists() and LOCK_FILE.read_text().strip() == str(os.getpid()):
            LOCK_FILE.unlink()
    except OSError:
        pass


def notify(title, body, key=None, cfg=None, event="published"):
    """Written to a local log always; sent to the webhook only on a live run, so
    a dry run never messages the user about something that did not happen."""
    _mkdir(STATE_DIR)
    record = {"ts": datetime.now(TZ).isoformat(timespec="seconds"), "event": event,
              "key": key, "title": title, "body": body}
    with NOTE_FILE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    webhook = (cfg or {}).get("webhook")
    if not webhook:
        return "saved locally (no IG_NOTIFY_WEBHOOK set)"
    if not (cfg or {}).get("live"):
        return "would POST to the webhook (dry run)"
    payload = json.dumps({"text": f"{title}\n{body}", "key": key}).encode()
    request = urllib.request.Request(webhook, data=payload, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return f"webhook HTTP {response.status}"
    except Exception as exc:  # a failed notification must not fail the publish
        return f"webhook failed: {igapi.redact(exc)}"
