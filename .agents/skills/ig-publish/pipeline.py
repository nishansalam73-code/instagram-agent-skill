#!/usr/bin/env python3
"""pipeline.py - take one scheduled Reel from preflight to published.

The rules that keep it safe live here: no unfinished video is offered, a
container is checked before it is published, transient failures get a bounded
retry, and a publish with an unknown result is reconciled against the container
instead of being sent again.
"""
import pathlib
from datetime import timedelta

import igapi
from checks import blocking, input_checks, validate_video
from store import ConfigError, env, log_event, make_client, notify, save_state

MAX_ATTEMPTS = 3
RETRY_BASE_SECONDS = 60
LIMIT_DEFER = timedelta(hours=3)


def describe_live(item):
    url = video_public_url(item)
    return (f"POST /{igapi.API_VERSION}/{{ig-id}}/media "
            f"media_type=REELS video_url={url or 'NOT SET'} "
            f"caption={len(item.get('caption_text') or '')} chars "
            f"share_to_feed=true -> container; poll status_code; then media_publish")


def video_public_url(item):
    base = env("IG_VIDEO_BASE_URL")
    if item.get("public_url"):
        return item["public_url"]
    if not base or not item.get("video"):
        return None
    return base.rstrip("/") + "/" + pathlib.Path(item["video"]).name


def preflight(item, day, cfg):
    """Video rules plus the script and caption. Returns (checks, caption_text)."""
    checks = []
    caption_text = ""
    if item.get("caption") and pathlib.Path(item["caption"]).exists():
        caption_text = pathlib.Path(item["caption"]).read_text(encoding="utf-8").strip()
    video_checks, _ = validate_video(item.get("video"))
    checks.extend(video_checks)
    checks.extend(input_checks(item, day, cfg["scripts_dir"]))
    item["caption_text"] = caption_text
    return checks, caption_text


def mark(state, item, status, detail=""):
    item["status"] = status
    save_state(state)
    if detail:
        log_event(item["key"], status, detail, media_id=item.get("media_id"))


def fail(state, item, message):
    item["status"] = "failed"
    item["last_error"] = igapi.redact(message)
    save_state(state)
    log_event(item["key"], "failed", message, attempts=item.get("attempts"))


def retry_later(state, item, message, cfg, delay=None):
    item["attempts"] = int(item.get("attempts") or 0) + 1
    if item["attempts"] >= int(cfg.get("max_attempts", MAX_ATTEMPTS)):
        fail(state, item, f"gave up after {item['attempts']} attempts: {message}")
        return "failed"
    wait = delay or timedelta(seconds=RETRY_BASE_SECONDS * 2 ** (item["attempts"] - 1))
    item["status"] = "scheduled"
    item["next_attempt_at"] = (cfg["now"] + wait).isoformat()
    item["last_error"] = igapi.redact(message)
    save_state(state)
    log_event(item["key"], "retry", message, attempts=item["attempts"],
              next_attempt_at=item["next_attempt_at"])
    return "retry"


def _reel_line(item):
    return f"{item['date']} {item['time']} IST - #{item['idea_id']} {item['title']}"


def _finish(state, item, cfg, detail, body, title="Reel published"):
    """Record a Reel that is now live, and notify the user once."""
    item["media_id"] = item.get("media_id") or "unrecorded"
    item["published_at"] = item.get("published_at") or cfg["now"].isoformat()
    item["next_attempt_at"] = None
    item["attempts"] = 0
    mark(state, item, "published", detail)
    result = notify(title, body, key=item["key"], cfg=cfg)
    log_event(item["key"], "notified", result)
    return result


def reconcile(state, item, cfg):
    """An interrupted publish must never turn into a second Reel.

    If media_publish was attempted and no media id came back, the truth is on
    Meta's side: ask the container. PUBLISHED means it went through. Anything
    else means a human decides, because publishing twice is worse than
    publishing late.
    """
    if item.get("media_id"):
        return "published"
    if not item.get("container_id") or not item.get("publish_attempted_at"):
        return None
    try:
        code = make_client(cfg).container_status(item["container_id"])
    except (igapi.ApiError, igapi.NetworkError, ConfigError) as exc:
        log_event(item["key"], "reconcile_failed", str(exc))
        return "unknown"
    if code == "PUBLISHED":
        _finish(state, item, cfg,
                "container reported PUBLISHED after an interrupted publish",
                f"{item['date']} #{item['idea_id']} {item['title']}\n"
                "The earlier publish call timed out but Instagram has it. Not republishing.",
                title="Reel published (reconciled)")
        return "published"
    fail(state, item, f"publish outcome unknown (container status {code}); "
                      "check the account, then --requeue if it is not there")
    return "failed"


def process_item(state, item, day, cfg):
    if item["status"] == "published":
        log_event(item["key"], "skipped", "already published")
        return "published"

    # A failed item is terminal until a human requeues it, and a publish that was
    # attempted with no id back is never re-sent by a timer. Duplicates cannot be
    # undone; a late Reel can.
    if item["status"] == "failed":
        if item.get("publish_attempted_at") and not item.get("media_id"):
            log_event(item["key"], "skipped", "needs review: an earlier publish has no recorded result")
        else:
            log_event(item["key"], "skipped", "failed; waiting for --requeue")
        return "failed"

    if not item.get("video") or not pathlib.Path(item["video"]).exists():
        log_event(item["key"], "skipped", "no video file attached yet")
        return "no-video"

    checks, caption_text = preflight(item, day, cfg)
    item["last_checks"] = checks
    bad = blocking(checks)
    if bad:
        fail(state, item, "not publishable: " + "; ".join(
            f"{c['check']} - {c['detail']}" for c in bad))
        return "failed"

    if not cfg["live"]:
        log_event(item["key"], "dry_run", describe_live(item))
        return "dry-run"

    url = video_public_url(item)
    if not url:
        fail(state, item, "IG_VIDEO_BASE_URL is not set, so there is no public video URL. "
                          "Instagram downloads the file itself: host the MP4 over HTTPS first.")
        return "failed"

    client = make_client(cfg)
    container = item.get("container_id")
    if container:
        try:
            code = client.container_status(container)
        except (igapi.ApiError, igapi.NetworkError) as exc:
            return retry_later(state, item, f"could not read the old container: {exc}", cfg)
        if code == "PUBLISHED":
            _finish(state, item, cfg, "container was already published",
                    _reel_line(item) + "\ncontainer was already published; not republishing")
            return "published"
        if code in ("ERROR", "EXPIRED"):
            log_event(item["key"], "container_replaced", f"old container {code}")
            container = None
            item["container_id"] = None

    if not container:
        try:
            container = client.create_reel(url, caption_text or "")
        except igapi.ApiError as exc:
            if exc.auth:
                fail(state, item, f"authorization failed: {exc}. Reconnect the account.")
                return "failed"
            if exc.limit:
                return _defer_limit(state, item, cfg, str(exc))
            if exc.transient:
                return retry_later(state, item, f"container creation failed: {exc}", cfg)
            fail(state, item, f"container creation failed: {exc}")
            return "failed"
        except igapi.NetworkError as exc:
            return retry_later(state, item, f"container creation did not return: {exc}", cfg)
        item["container_id"] = container
        save_state(state)
        log_event(item["key"], "container_created", container)

    try:
        status = client.wait_ready(container)
    except (igapi.ApiError, igapi.NetworkError) as exc:
        return retry_later(state, item, f"container status unreadable: {exc}", cfg)
    log_event(item["key"], "container_status", status, container_id=container)
    if status == "PUBLISHED":
        _finish(state, item, cfg, "container already published",
                _reel_line(item) + "\ncontainer was already published; not republishing")
        return "published"
    if status in ("ERROR", "EXPIRED"):
        item["container_id"] = None
        fail(state, item, f"Instagram could not process the video (container {status})")
        return "failed"
    if status != "FINISHED":
        return retry_later(state, item, "container still IN_PROGRESS after 5 minutes", cfg)

    # Persist the intent before the call. If this process dies between here and
    # the response, the next run reconciles instead of publishing again.
    item["publish_attempted_at"] = cfg["now"].isoformat()
    mark(state, item, "publishing", f"media_publish creation_id={container}")
    try:
        media_id = client.publish(container)
    except igapi.ApiError as exc:
        if exc.subcode == 2207027:  # "media not ready": poll, then one retry
            try:
                client.wait_ready(container, tries=2, pause=30)
                media_id = client.publish(container)
            except (igapi.ApiError, igapi.NetworkError) as again:
                return _after_publish_error(state, item, again, cfg)
        else:
            return _after_publish_error(state, item, exc, cfg)
    except igapi.NetworkError as exc:
        return _after_publish_error(state, item, exc, cfg)

    item["media_id"] = media_id
    _finish(state, item, cfg, f"media {media_id}", _reel_line(item) + f"\nmedia id {media_id}")
    return "published"


def _defer_limit(state, item, cfg, message):
    item["status"] = "scheduled"
    item["attempts"] = 0
    item["next_attempt_at"] = (cfg["now"] + LIMIT_DEFER).isoformat()
    item["last_error"] = igapi.redact(message)
    save_state(state)
    log_event(item["key"], "deferred", "publishing limit reached; waiting for the 24h window",
              next_attempt_at=item["next_attempt_at"])
    return "deferred"


def _after_publish_error(state, item, exc, cfg):
    if isinstance(exc, igapi.ApiError):
        if exc.auth:
            fail(state, item, f"authorization failed: {exc}. Reconnect the account.")
            return "failed"
        if exc.limit:
            return _defer_limit(state, item, cfg, str(exc))
        max_attempts = int(cfg.get("max_attempts", MAX_ATTEMPTS))
        if exc.transient and item.get("attempts", 0) < max_attempts - 1:
            return retry_later(state, item, f"publish failed: {exc}", cfg)
    # Unknown or permanent: the container may or may not have published.
    return reconcile(state, item, cfg) or "failed"
