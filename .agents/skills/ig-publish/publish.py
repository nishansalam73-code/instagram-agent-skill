#!/usr/bin/env python3
"""publish.py - schedule and publish finished Reels with Meta's official API.

Reads the ig-plan calendar, finds the ig-script script and its ig-caption caption
for each Reel day, attaches the final MP4, checks the file against Meta's Reels
specification, and only then queues it. It starts in dry-run: with no `--live`
it makes no network request at all, it prints the calls it would make.

Usage
  python3 publish.py --connect
  python3 publish.py --exchange CODE --state STATE
  python3 publish.py --verify-account
  python3 publish.py --validate ../../videos/2026-12-07-boring-is-the-program.mp4
  python3 publish.py --schedule --plan ../../plans/2026-12-07-30-day.md
  python3 publish.py --attach 2026-12-07=../../videos/final.mp4
  python3 publish.py --list
  python3 publish.py --run                     # dry run, the default
  python3 publish.py --run --live              # needs --authorize-live first
  python3 publish.py --watch --interval 60
  python3 publish.py --log --tail 20

Nothing here is an unofficial endpoint, a scraped token or an invented URL. The
video URL is the one thing this cannot supply: Instagram curls the file itself,
so the MP4 has to be reachable over public HTTPS before a live publish.

The code is split by concern: store.py (state, token, lock, notify), checks.py
(video and input gates), schedule.py (Kolkata clock and calendar) and pipeline.py
(preflight to publish). This file is the CLI.
"""
import argparse
import hmac
import json
import pathlib
import signal
import sys
import time
import urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import igapi  # noqa: E402
from checks import blocking, input_checks, validate_video  # noqa: E402
from pipeline import (MAX_ATTEMPTS, describe_live, fail, mark, preflight,  # noqa: E402
                      process_item, reconcile, retry_later, video_public_url)
from schedule import (SCRIPT_IMPORT_ERROR, build_schedule, due_items, fmt,  # noqa: E402
                      now_ist, parse_attach, scheduled_at, script_mod)
from store import (AGENTS, CONNECT_FILE, ConfigError, LOCK_FILE, LOG_FILE,  # noqa: E402
                   NOTE_FILE, STATE_DIR, STATE_FILE, TZ, TOKEN_FILE, access_token,
                   acquire_lock, app_credentials, clear_connect_state, connect_state,
                   env, load_secret_file, load_state, load_token, log_event,
                   make_client, new_connect_state, notify, read_log, redirect_uri,
                   release_lock, save_state, save_token, token_expiry, token_state)


def build_cfg(args):
    load_secret_file()
    return {"live": bool(getattr(args, "live", False)),
            "now": now_ist(getattr(args, "now", None)),
            "http": None,
            "sleep": None,
            "webhook": env("IG_NOTIFY_WEBHOOK"),
            "scripts_dir": args.scripts,
            "max_attempts": MAX_ATTEMPTS,
            "user_id": env("IG_USER_ID"),
            "token_override": env("IG_ACCESS_TOKEN")}


def cmd_connect(args):
    app_id, _ = app_credentials()
    nonce = new_connect_state()
    url = igapi.authorize_url(app_id, redirect_uri(), nonce)
    print("Open this URL as the Instagram account you publish from, approve the two\n"
          "permissions, then run --exchange with the `code` value from the redirect.\n")
    print(url)
    print(f"\nstate:      {nonce}\nredirect:   {redirect_uri()}\n"
          f"scopes:     {', '.join(igapi.SCOPES)}")
    return 0


def cmd_exchange(args):
    app_id, app_secret = app_credentials()
    expected = connect_state()
    supplied = (args.state or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        print("OAuth state is missing or invalid. Start again with --connect.",
              file=sys.stderr)
        return 2
    code = args.exchange.strip()
    if code.startswith("http"):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(code).query)
        code = (query.get("code") or [""])[0]
        if not code:
            print("that URL has no code parameter", file=sys.stderr)
            return 2
    try:
        short = igapi.exchange_code(app_id, app_secret, redirect_uri(), code)
        long_lived = igapi.exchange_long_lived(app_secret, short["access_token"])
    except (igapi.ApiError, igapi.NetworkError) as exc:
        print(f"could not connect the account: {exc}", file=sys.stderr)
        return 1
    obtained = datetime.now(TZ)
    expires = obtained + timedelta(seconds=int(long_lived.get("expires_in") or 60 * 24 * 3600))
    payload = {"access_token": long_lived["access_token"], "user_id": str(short.get("user_id") or ""),
               "obtained_at": obtained.isoformat(timespec="seconds"),
               "expires_at": expires.isoformat(timespec="seconds"),
               "scopes": igapi.SCOPES}
    save_token(payload)
    clear_connect_state()
    print("CONNECTED")
    print(f"user id:    {payload['user_id']}")
    print(f"expires:    {fmt(expires)} (60 days, refreshable after 24 hours)")
    print(f"stored:     {TOKEN_FILE} (chmod 600, gitignored)")
    print("next:       --verify-account")
    return 0


def cmd_verify(args):
    cfg = build_cfg(args)
    cfg["live"] = True
    client = make_client(cfg)
    me = client.me()
    limit = {}
    try:
        limit = client.publishing_limit()
    except (igapi.ApiError, igapi.NetworkError) as exc:
        log_event("account", "limit_unreadable", str(exc))
    state = load_state()
    state["account"] = {"user_id": str(me.get("user_id") or me.get("id")),
                        "username": me.get("username"),
                        "account_type": me.get("account_type"),
                        "checked_at": cfg["now"].isoformat(timespec="seconds")}
    token = load_token() or {}
    if me.get("user_id") and token:
        token["user_id"] = str(me["user_id"])
        save_token(token)
    save_state(state)
    usage = (limit.get("data") or [{}])[0] if isinstance(limit, dict) else {}
    quota = (usage.get("config") or {}).get("quota_total")
    print("ACCOUNT OK")
    print(f"handle:     @{me.get('username')}")
    print(f"user id:    {me.get('user_id') or me.get('id')}")
    print(f"type:       {me.get('account_type')}  (must be BUSINESS or CREATOR)")
    print(f"published:  {usage.get('quota_usage', '?')} of {quota or '?'} in the last 24h")
    print(f"saved:      {STATE_FILE}")
    return 0 if str(me.get("account_type", "")).upper() in ("BUSINESS", "CREATOR") else 1


def cmd_validate(args):
    checks, info = validate_video(args.validate)
    for check in checks:
        print(f"{check['status']:<4} {check['check']}: {check['detail']}")
    bad = blocking(checks)
    print(f"\n{'NOT PUBLISHABLE' if bad else 'VIDEO OK'}: "
          f"{len(checks) - len(bad)}/{len(checks)} checks passed"
          + (f", {len(bad)} blocking" if bad else ""))
    if info and args.json:
        print(json.dumps(info, indent=2))
    return 1 if bad else 0


def cmd_schedule(args):
    load_secret_file()
    state = load_state()
    attach = parse_attach(args.attach)
    state, counts = build_schedule(args.plan, args.scripts, args.videos, attach, state)
    save_state(state)
    for item in state["items"]:
        log_event(item["key"], "scheduled", f"{fmt(datetime.fromisoformat(item['scheduled_at']))}"
                  + (f" video {item['video']}" if item["video"] else " no video yet"))
    missing = [i for i in state["items"] if not i.get("video")]
    print("SCHEDULE BUILT")
    print(f"plan:       {args.plan}")
    print(f"reels:      {counts['total']} ({counts['added']} new, {counts['kept']} already known)")
    print(f"videos:     {counts['total'] - len(missing)} attached, {len(missing)} still waiting")
    print(f"timezone:   Asia/Kolkata (UTC+05:30), first slot {fmt(datetime.fromisoformat(state['items'][0]['scheduled_at']))}")
    print(f"saved:      {STATE_FILE}")
    if missing:
        print(f"waiting:    {', '.join(i['date'] for i in missing)} - attach with --attach DATE=PATH")
    return 0


def cmd_list(args):
    state = load_state()
    if not state["items"]:
        print("nothing scheduled yet: run --schedule with the plan")
        return 0
    now = now_ist(args.now)
    print(f"{'when (IST)':<20} {'key':<16} {'status':<11} {'tries':<6} video")
    for item in state["items"]:
        when = datetime.fromisoformat(item["scheduled_at"])
        mark_ = "due" if when <= now and item["status"] == "scheduled" else ""
        video = pathlib.Path(item["video"]).name if item.get("video") else "-"
        print(f"{fmt(when):<20} {item['key']:<16} {item['status']:<11} "
              f"{item.get('attempts', 0):<6} {video} {mark_}".rstrip())
    statuses = [i["status"] for i in state["items"]]
    print(f"\n{len(state['items'])} reels, {len(due_items(state, now))} due now, "
          f"{statuses.count('published')} published, {statuses.count('failed')} failed")
    return 0


def _plan_days(state, default_plan):
    if script_mod is None:
        raise ConfigError(f"ig-script is required to read the calendar: {SCRIPT_IMPORT_ERROR}")
    plan = state.get("plan") or default_plan
    if not plan:
        return {}
    try:
        text = pathlib.Path(plan).read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read the plan {plan}: {exc}")
    return {d["date"]: d for d in script_mod.parse_plan(text)}


def cmd_run(args):
    cfg = build_cfg(args)
    state = load_state()
    if args.live:
        if not state.get("live_authorized_at"):
            print("REFUSED: live publishing is not authorized.\n"
                  "Dry run is the default. When you are ready, run:\n"
                  "  python3 publish.py --authorize-live --confirm AUTHORIZE LIVE\n"
                  "Nothing was sent.", file=sys.stderr)
            return 3
        cfg["live"] = True
        access_token(cfg)  # fail closed before any request
    if not acquire_lock():
        print("another publish.py run holds the lock; nothing to do", file=sys.stderr)
        return 1
    try:
        days = _plan_days(state, args.plan)
        for item in state["items"]:
            if item["status"] == "publishing" and cfg["live"]:
                reconcile(state, item, cfg)
        now = cfg["now"]
        results = {}
        for item in due_items(state, now):
            if args.only and args.only not in (item["key"], item["date"]):
                continue
            outcome = process_item(state, item, days.get(item["date"]), cfg)
            results[item["key"]] = outcome
            print(f"{item['date']} {item['key']:<10} {outcome}")
        counts = {}
        for outcome in results.values():
            counts[outcome] = counts.get(outcome, 0) + 1
        print("\n" + "-" * 62)
        print(f"mode:       {'LIVE' if cfg['live'] else 'DRY RUN - nothing was sent'}")
        print(f"when:       {fmt(now)}")
        print(f"processed:  {len(results)}  " + "  ".join(f"{k}:{v}" for k, v in sorted(counts.items())))
        print(f"state:      {STATE_FILE}")
        print(f"log:        {LOG_FILE}")
        return 1 if counts.get("failed") else 0
    finally:
        release_lock()


def cmd_watch(args):
    stop = {"flag": False}

    def _stop(signum, frame):
        stop["flag"] = True
        print(f"signal {signum}: finishing this cycle, then stopping")

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    resumed = len([i for i in load_state()["items"] if i["status"] == "publishing"])
    print(f"SCHEDULER RUNNING every {args.interval}s, Asia/Kolkata, "
          f"{'LIVE' if args.live else 'dry run'}")
    if resumed:
        print(f"note:      {resumed} reel(s) were mid-publish when this stopped; they are "
              "reconciled against the container before anything else happens")
    while not stop["flag"]:
        try:
            cmd_run(args)
        except ConfigError as exc:
            print(f"config:    {exc}", file=sys.stderr)
            if not args.live:
                return 2
        except Exception as exc:  # a scheduler must survive one bad cycle
            print(f"cycle failed: {igapi.redact(exc)}", file=sys.stderr)
        print(f"sleeping {args.interval}s - {fmt(datetime.now(TZ))}")
        for _ in range(int(max(1, args.interval))):
            if stop["flag"]:
                break
            time.sleep(1)
    print("scheduler stopped")
    return 0


def cmd_log(args):
    records = read_log(args.tail)
    if not records:
        print("no events yet")
        return 0
    for record in records:
        extra = f" {record.get('media_id')}" if record.get("media_id") else ""
        print(f"{record['ts']}  {record['event']:<18} {record.get('key') or '-':<16} "
              f"{(record.get('detail') or '')[:110]}{extra}")
    counts = {}
    for record in read_log(None):
        counts[record["event"]] = counts.get(record["event"], 0) + 1
    print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
    return 0


def cmd_authorize(args):
    state = load_state()
    if args.revoke:
        state["live_authorized_at"] = None
        save_state(state)
        log_event("account", "live_revoked", "live publishing switched back off")
        print("LIVE PUBLISHING OFF: --run is a dry run again")
        return 0
    if (args.confirm or "").strip() != "AUTHORIZE LIVE":
        print("refusing: pass --confirm 'AUTHORIZE LIVE' to authorize the first live test",
              file=sys.stderr)
        return 2
    state["live_authorized_at"] = now_ist(args.now).isoformat(timespec="seconds")
    save_state(state)
    log_event("account", "live_authorized", "user authorized live publishing")
    print("LIVE PUBLISHING ON")
    print(f"authorized: {state['live_authorized_at']}")
    print("next:       --verify-account, then --run --live --only <date>")
    print("revoke:     --authorize-live --revoke")
    return 0


def cmd_requeue(args):
    cfg = build_cfg(args)
    state = load_state()
    matches = [i for i in state["items"] if args.requeue in (i["key"], i["date"])]
    if not matches:
        print(f"no item matches {args.requeue}", file=sys.stderr)
        return 1
    for item in matches:
        if item["status"] == "published":
            print(f"{item['key']}: already published ({item.get('media_id')}); left alone")
            continue
        if item.get("publish_attempted_at") and item.get("container_id"):
            outcome = reconcile(state, item, cfg)
            if outcome == "published":
                print(f"{item['key']}: the earlier publish did go through; marked published")
                continue
            if outcome == "unknown":
                print(f"{item['key']}: could not read the container; not requeued. "
                      "Try again when the network is back.", file=sys.stderr)
                return 1
        item.update({"status": "scheduled", "attempts": 0, "next_attempt_at": None,
                     "last_error": None, "publish_attempted_at": None})
        save_state(state)
        log_event(item["key"], "requeued", "manual requeue")
        print(f"{item['key']}: back in the queue")
    return 0


def cmd_token(args):
    load_secret_file()
    token = load_token()
    status = token_state(token, now_ist(args.now))
    print(f"token:      {status}")
    if token:
        print(f"user id:    {token.get('user_id') or 'unknown'}")
        print(f"expires:    {fmt(token_expiry(token))}")
        print(f"file:       {TOKEN_FILE} (mode {oct(TOKEN_FILE.stat().st_mode)[-3:]})")
    if args.refresh:
        if status not in ("valid", "expiring"):
            print("refresh needs a token that is not expired", file=sys.stderr)
            return 1
        _, secret = app_credentials()
        try:
            fresh = igapi.refresh_long_lived(token["access_token"])
        except (igapi.ApiError, igapi.NetworkError) as exc:
            print(f"refresh failed: {exc}", file=sys.stderr)
            return 1
        now = datetime.now(TZ)
        token["access_token"] = fresh["access_token"]
        token["obtained_at"] = now.isoformat(timespec="seconds")
        token["expires_at"] = (now + timedelta(seconds=int(fresh.get("expires_in") or 60 * 24 * 3600))
                               ).isoformat(timespec="seconds")
        save_token(token)
        print(f"refreshed to {fmt(token_expiry(token))}")
    return 0 if status in ("valid", "expiring") else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", default=str(AGENTS / "plans" / "2026-12-07-30-day.md"))
    ap.add_argument("--scripts", default=str(AGENTS / "scripts"))
    ap.add_argument("--videos", default=str(AGENTS / "videos"))
    ap.add_argument("--now", help="treat this time as now, ISO 8601 (tests use this)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--state", help="OAuth state value returned with the code")

    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--connect", action="store_true", help="print the Instagram login URL")
    action.add_argument("--exchange", help="authorization code or the whole redirect URL")
    action.add_argument("--verify-account", action="store_true")
    action.add_argument("--refresh", action="store_true", help="refresh the 60-day token")
    action.add_argument("--validate", help="check one MP4 against Meta's Reels spec")
    action.add_argument("--schedule", action="store_true", help="read the plan into the schedule")
    action.add_argument("--list", action="store_true")
    action.add_argument("--run", action="store_true", help="process every due Reel (dry run)")
    action.add_argument("--watch", action="store_true", help="keep running on a timer")
    action.add_argument("--log", action="store_true")
    action.add_argument("--authorize-live", action="store_true")
    action.add_argument("--requeue", metavar="KEY_OR_DATE")
    action.add_argument("--token-status", action="store_true")
    ap.add_argument("--live", action="store_true", help="actually call the API")
    ap.add_argument("--confirm", help="typing AUTHORIZE LIVE is the live-test gate")
    ap.add_argument("--revoke", action="store_true")
    ap.add_argument("--attach", action="append", metavar="DATE=PATH",
                    help="attach the final MP4 to a day when --schedule runs")
    ap.add_argument("--only", help="one key or date")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--tail", type=int, default=25)
    args = ap.parse_args(argv)

    try:
        if args.connect:
            return cmd_connect(args)
        if args.exchange:
            return cmd_exchange(args)
        if args.verify_account:
            return cmd_verify(args)
        if args.refresh or args.token_status:
            return cmd_token(args)
        if args.validate:
            return cmd_validate(args)
        if args.schedule:
            return cmd_schedule(args)
        if args.list:
            return cmd_list(args)
        if args.run:
            return cmd_run(args)
        if args.watch:
            return cmd_watch(args)
        if args.log:
            return cmd_log(args)
        if args.authorize_live:
            return cmd_authorize(args)
        if args.requeue:
            return cmd_requeue(args)
        ap.error("nothing to do")
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    except igapi.ApiError as exc:
        print(f"instagram: {exc}", file=sys.stderr)
        return 1
    except igapi.NetworkError as exc:
        print(f"network: {igapi.redact(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
