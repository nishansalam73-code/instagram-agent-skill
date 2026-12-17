#!/usr/bin/env python3
"""Tests for ig-publish. No network, no Meta account, no ffmpeg.

    cd .agents/skills/ig-publish && python3 -m unittest test_publish -v

The MP4 fixtures are built box by box here rather than exported, so the parser
is tested against files whose duration, size, codec and box order are known.
The Graph transport is a fake callable, so retries, the container poll and
duplicate prevention are tested without an Instagram account.
"""
import json
import os
import shutil
import stat
import struct
import sys
import tempfile
import unittest
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

STATE_DIR = Path(tempfile.mkdtemp(prefix="igpublish-state-"))
os.environ["IG_STATE_DIR"] = str(STATE_DIR)
os.environ.setdefault("IG_VIDEO_BASE_URL", "https://media.example.test/reels")
os.environ.pop("IG_ACCESS_TOKEN", None)

HERE = Path(__file__).resolve().parent
AGENTS = HERE.parent.parent
sys.path.insert(0, str(HERE))

import igapi  # noqa: E402
import mp4  # noqa: E402
import publish  # noqa: E402

PLAN = AGENTS / "plans" / "2026-12-07-30-day.md"
SCRIPTS = AGENTS / "scripts"
GOOD_SCRIPT = SCRIPTS / "2026-12-07-boring-is-the-program.json"
GOOD_CAPTION = SCRIPTS / "2026-12-07-boring-is-the-program.caption.txt"


# ---------------------------------------------------------------- mp4 fixtures


def _box(kind, payload):
    return struct.pack(">I", 8 + len(payload)) + kind.encode() + payload


def _full(kind, version, flags, payload):
    return _box(kind, bytes([version]) + flags.to_bytes(3, "big") + payload)


def _mvhd(timescale, duration):
    payload = struct.pack(">IIII", 0, 0, timescale, duration)
    payload += struct.pack(">I", 0x00010000)
    payload += struct.pack(">H", 0x0100) + b"\x00" * 10
    payload += struct.pack(">9i", 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    payload += b"\x00" * 24 + struct.pack(">I", 2)
    return _full("mvhd", 0, 0, payload)


def _tkhd(track_id, duration, width, height, rotation=0):
    payload = struct.pack(">IIIII", 0, 0, track_id, 0, duration) + b"\x00" * 8
    payload += struct.pack(">hhhh", 0, 0, 0x0100, 0)
    if rotation == 90:
        matrix = (0, -(1 << 16), 0, 1 << 16, 0, 0, 0, 0, 1 << 30)
    elif rotation == 270:
        matrix = (0, 1 << 16, 0, -(1 << 16), 0, 0, 0, 0, 1 << 30)
    else:
        matrix = (1 << 16, 0, 0, 0, 1 << 16, 0, 0, 0, 1 << 30)
    payload += struct.pack(">9i", *matrix)
    payload += struct.pack(">II", width << 16, height << 16)
    return _full("tkhd", 0, 0, payload)


def _mdhd(timescale, duration):
    return _full("mdhd", 0, 0, struct.pack(">IIII", 0, 0, timescale, duration)
                 + struct.pack(">HH", 0x55C4, 0))


def _hdlr(handler):
    return _full("hdlr", 0, 0, struct.pack(">I", 0) + handler.encode() + b"\x00" * 12 + b"h\x00")


def _video_entry(fourcc, width, height):
    body = b"\x00" * 6 + struct.pack(">H", 1) + b"\x00" * 16
    body += struct.pack(">HH", width, height) + b"\x00" * 28
    return struct.pack(">I", 8 + len(body)) + fourcc + body


def _audio_entry(fourcc, rate, channels):
    body = b"\x00" * 6 + struct.pack(">H", 1) + struct.pack(">HH", 0, 0) + struct.pack(">I", 0)
    body += struct.pack(">HH", channels, 16) + struct.pack(">HH", 0, 0)
    body += struct.pack(">I", (rate << 16) & 0xFFFFFFFF) + b"\x00" * 8
    return struct.pack(">I", 8 + len(body)) + fourcc + body


def _stbl(entry, sample_count, delta):
    stsd = _full("stsd", 0, 0, struct.pack(">I", 1) + entry)
    stts = _full("stts", 0, 0, struct.pack(">I", 1) + struct.pack(">II", sample_count, delta))
    return _box("stbl", stsd + stts)


def _track(handler, timescale, duration, entry, width=0, height=0, rotation=0,
           samples=0, delta=0, edts=False, track_id=1):
    mdia = _box("mdia", _mdhd(timescale, duration) + _hdlr(handler)
                + _box("minf", _stbl(entry, samples, delta)))
    extra = _box("edts", _full("elst", 0, 0, struct.pack(">I", 0))) if edts else b""
    return _box("trak", _tkhd(track_id, duration, width, height, rotation) + extra + mdia)


def make_mp4(path, width=1080, height=1920, seconds=30, fps=30, vcodec=b"avc1",
             audio=True, acodec=b"mp4a", rate=48000, channels=2,
             faststart=True, edts=False, rotation=0):
    path = Path(path)
    ms = int(seconds * 1000)
    vscale, vsamples = 30000, int(seconds * fps)
    video = _track("vide", vscale, ms, _video_entry(vcodec, width, height),
                   width, height, rotation, vsamples, vscale // fps, edts, track_id=1)
    traks = video
    if audio:
        traks += _track("soun", 48000, ms, _audio_entry(acodec, rate, channels),
                        samples=1, delta=1024, track_id=2)
    ftyp = _box("ftyp", b"isom" + struct.pack(">I", 512) + b"isomiso2avc1mp41")
    moov = _box("moov", _mvhd(1000, ms) + traks)
    mdat = _box("mdat", b"\x00" * 512)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ftyp + (moov + mdat if faststart else mdat + moov))
    return path


# ---------------------------------------------------------------- fake graph


class FakeGraph:
    """Stands in for graph.instagram.com. Records every call."""

    def __init__(self, statuses=None, create_errors=None, publish_errors=None,
                 extra_status=None):
        self.calls = []
        self.statuses = {c: deque(s) for c, s in (statuses or {}).items()}
        self.default_statuses = deque(["IN_PROGRESS", "FINISHED"])
        self.create_errors = deque(create_errors or [])
        self.publish_errors = deque(publish_errors or [])
        self.extra_status = dict(extra_status or {})
        self.created = 0
        self.publish_calls = 0
        self.publishes = 0
        self.me = {"user_id": "17841400000000000", "username": "riseup1275",
                   "account_type": "BUSINESS"}

    def __call__(self, method, url, data=None, headers=None, timeout=None):
        parsed = urllib_parse(url)
        path = [p for p in parsed.split("/") if p]
        self.calls.append((method, "/".join(path), dict(data or {})))
        tail = path[-1]
        endpoint = path[-1] if path[-1] in ("media", "media_publish") else None
        ident = path[-2] if endpoint else path[-1]

        if tail == "me":
            return 200, self.me
        if tail == "content_publishing_limit":
            return 200, {"data": [{"quota_usage": 2, "config": {"quota_total": 100}}]}
        if endpoint == "media" and method == "POST":
            if self.create_errors:
                error = self.create_errors.popleft()
                if isinstance(error, Exception):
                    raise error
                return error
            self.created += 1
            cid = f"C{self.created}"
            self.statuses.setdefault(cid, deque(self.default_statuses))
            return 200, {"id": cid}
        if endpoint == "media_publish":
            self.publish_calls += 1
            if self.publish_errors:
                error = self.publish_errors.popleft()
                if isinstance(error, Exception):
                    raise error
                return error
            self.publishes += 1
            cid = (data or {}).get("creation_id")
            self.statuses.setdefault(cid, deque(["PUBLISHED"]))
            return 200, {"id": f"M{self.publishes}"}
        # container status
        queue = self.statuses.setdefault(ident, deque(self.default_statuses))
        if self.extra_status.get(ident):
            return 200, {"status_code": self.extra_status[ident]}
        if len(queue) > 1:
            return 200, {"status_code": queue.popleft()}
        return 200, {"status_code": queue[0]}


def urllib_parse(url):
    return igapi.urllib.parse.urlparse(url).path


# ---------------------------------------------------------------- helpers


def fresh_state_dir():
    if STATE_DIR.exists():
        for child in STATE_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()


def base_cfg(http=None, live=False, now="2026-12-07T19:31:00+05:30", attach=None):
    return {
        "live": live,
        "now": publish.now_ist(now),
        "http": http,
        "sleep": lambda _s: None,
        "webhook": None,
        "scripts_dir": str(SCRIPTS),
        "video_dir": str(STATE_DIR / "videos"),
        "max_attempts": 3,
        "user_id": "17841400000000000",
        "token_override": "IGAA-test-token",
    }


def schedule_one(video, now="2026-12-07T18:00:00+05:30"):
    state = publish.load_state()
    state, _ = publish.build_schedule(PLAN, SCRIPTS, STATE_DIR / "videos",
                                      {"2026-12-07": str(video)}, state)
    publish.save_state(state)
    return state, state["items"][0]


def day_for(date):
    days = publish.script_mod.parse_plan(PLAN.read_text(encoding="utf-8"))
    return next(d for d in days if d["date"] == date)


# ---------------------------------------------------------------- tests


class TestTimezone(unittest.TestCase):
    def test_slot_is_kolkata_not_server_time(self):
        when = publish.scheduled_at("2026-12-07", "19:30")
        self.assertEqual(when.isoformat(), "2026-12-07T19:30:00+05:30")
        self.assertEqual(when.astimezone(publish.ZoneInfo("UTC")).strftime("%H:%M"), "14:00")

    def test_midnight_ist_is_the_previous_day_in_utc(self):
        when = publish.scheduled_at("2026-12-08", "00:15")
        self.assertEqual(when.isoformat(), "2026-12-08T00:15:00+05:30")
        self.assertEqual(when.astimezone(publish.ZoneInfo("UTC")).isoformat(),
                         "2026-12-07T18:45:00+00:00")
        self.assertEqual(when.date().isoformat(), "2026-12-08")

    def test_naive_now_is_read_as_ist(self):
        self.assertEqual(publish.now_ist("2026-12-07T19:30:00").isoformat(),
                         "2026-12-07T19:30:00+05:30")
        self.assertEqual(publish.now_ist("2026-12-07T14:00:00+00:00").isoformat(),
                         "2026-12-07T19:30:00+05:30")

    def test_not_due_one_minute_early_and_due_on_the_minute(self):
        fresh_state_dir()
        video = make_mp4(STATE_DIR / "videos" / "x.mp4")
        state, _ = schedule_one(video)
        early = publish.now_ist("2026-12-07T19:29:00+05:30")
        on_time = publish.now_ist("2026-12-07T19:30:00+05:30")
        self.assertEqual(publish.due_items(state, early), [])
        self.assertEqual([i["key"] for i in publish.due_items(state, on_time)],
                         ["2026-12-07#14"])

    def test_utc_clock_against_ist_schedule(self):
        fresh_state_dir()
        video = make_mp4(STATE_DIR / "videos" / "x.mp4")
        state, _ = schedule_one(video)
        # 14:00 UTC is 19:30 IST: due. 13:59 UTC is not.
        self.assertEqual(publish.due_items(state, publish.now_ist("2026-12-07T13:59:00+00:00")), [])
        self.assertEqual(len(publish.due_items(state, publish.now_ist("2026-12-07T14:00:00+00:00"))), 1)

    def test_backoff_holds_an_item_out_of_the_queue(self):
        fresh_state_dir()
        video = make_mp4(STATE_DIR / "videos" / "x.mp4")
        state, item = schedule_one(video)
        item["next_attempt_at"] = "2026-12-07T20:00:00+05:30"
        publish.save_state(state)
        self.assertEqual(publish.due_items(state, publish.now_ist("2026-12-07T19:45:00+05:30")), [])
        self.assertEqual(len(publish.due_items(state, publish.now_ist("2026-12-07T20:01:00+05:30"))), 1)


class TestScheduling(unittest.TestCase):
    def test_schedule_reads_every_reel_in_the_plan(self):
        fresh_state_dir()
        state = publish.load_state()
        state, counts = publish.build_schedule(PLAN, SCRIPTS, STATE_DIR / "videos", {}, state)
        self.assertEqual(counts["total"], 13)
        self.assertEqual(counts["added"], 13)
        keys = [item["key"] for item in state["items"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(state["items"][0]["key"], "2026-12-07#14")
        self.assertEqual(state["items"][0]["scheduled_at"], "2026-12-07T19:30:00+05:30")
        self.assertTrue(all(i["timezone"] == "Asia/Kolkata" for i in state["items"]))
        self.assertEqual(state["items"][0]["script"].split("/")[-1],
                         "2026-12-07-boring-is-the-program.md")
        self.assertTrue(state["items"][0]["caption"].endswith(".caption.txt"))

    def test_rescheduling_never_duplicates_or_resets_published(self):
        fresh_state_dir()
        video = make_mp4(STATE_DIR / "videos" / "x.mp4")
        state, item = schedule_one(video)
        item["status"] = "published"
        item["media_id"] = "M9"
        publish.save_state(state)
        state, counts = publish.build_schedule(PLAN, SCRIPTS, STATE_DIR / "videos",
                                               {"2026-12-07": str(video)}, state)
        self.assertEqual(counts["total"], 13)
        self.assertEqual(counts["kept"], 13)
        first = state["items"][0]
        self.assertEqual(first["status"], "published")
        self.assertEqual(first["media_id"], "M9")

    def test_video_is_found_by_slug_after_filming(self):
        fresh_state_dir()
        video_dir = STATE_DIR / "videos"
        make_mp4(video_dir / "2026-12-07-boring-is-the-program.mp4")
        state = publish.load_state()
        state, _ = publish.build_schedule(PLAN, SCRIPTS, video_dir, {}, state)
        self.assertTrue(state["items"][0]["video"].endswith("boring-is-the-program.mp4"))
        self.assertIsNone(state["items"][1]["video"])

    def test_attach_refuses_a_missing_file(self):
        with self.assertRaises(publish.ConfigError):
            publish.parse_attach(["2026-12-07=/nope/none.mp4"])

    def test_plan_mismatch_is_blocking(self):
        fresh_state_dir()
        video = make_mp4(STATE_DIR / "videos" / "x.mp4")
        state, item = schedule_one(video)
        day = dict(day_for("2026-12-07"), idea_id=99)
        checks = publish.input_checks(item, day, SCRIPTS)
        self.assertTrue(publish.blocking(checks))


class TestVideoValidation(unittest.TestCase):
    def setUp(self):
        fresh_state_dir()

    def check(self, path):
        checks, info = publish.validate_video(str(path))
        return {c["check"]: c for c in checks}, info

    def test_good_export_passes_every_blocking_check(self):
        checks, info = self.check(make_mp4(STATE_DIR / "good.mp4"))
        self.assertEqual(publish.blocking(list(checks.values())), [])
        self.assertEqual(info["duration"], 30)
        self.assertEqual((info["video"]["width"], info["video"]["height"]), (1080, 1920))
        self.assertTrue(info["faststart"])
        self.assertEqual(info["video"]["fps"], 30)
        self.assertEqual(checks["chroma, GOP, scan type"]["status"], "NOTE")

    def test_container_format_is_read_not_assumed(self):
        path = STATE_DIR / "bad.mp4"
        path.write_bytes(b"not an mp4 at all")
        checks, info = self.check(path)
        self.assertIsNone(info)
        self.assertEqual(checks["container format"]["status"], "FAIL")

    def test_duration_bounds(self):
        short, _ = self.check(make_mp4(STATE_DIR / "short.mp4", seconds=2))
        long_, _ = self.check(make_mp4(STATE_DIR / "long.mp4", seconds=901))
        edge, _ = self.check(make_mp4(STATE_DIR / "edge.mp4", seconds=3))
        self.assertEqual(short["duration"]["status"], "FAIL")
        self.assertEqual(long_["duration"]["status"], "FAIL")
        self.assertEqual(edge["duration"]["status"], "PASS")

    def test_aspect_ratio(self):
        square, _ = self.check(make_mp4(STATE_DIR / "square.mp4", 1080, 1080))
        self.assertEqual(square["aspect ratio"]["status"], "PASS")
        self.assertEqual(square["aspect ratio is 9:16"]["status"], "WARN")

    def test_width_over_1920_fails_even_when_the_ratio_is_allowed(self):
        checks, _ = self.check(make_mp4(STATE_DIR / "wide.mp4", 3840, 2160))
        self.assertEqual(checks["width"]["status"], "FAIL")
        self.assertEqual(checks["aspect ratio"]["status"], "PASS")

    def test_file_size_over_300mb(self):
        path = make_mp4(STATE_DIR / "big.mp4")
        with open(path, "r+b") as handle:
            handle.truncate(301 * 1024 * 1024)
        checks, info = self.check(path)
        self.assertEqual(checks["file size"]["status"], "FAIL")
        self.assertGreaterEqual(info["mb"], 300)

    def test_moov_at_the_end_is_rejected(self):
        checks, _ = self.check(make_mp4(STATE_DIR / "slowstart.mp4", faststart=False))
        self.assertEqual(checks["faststart (moov at the front)"]["status"], "FAIL")

    def test_unsupported_codec_is_rejected(self):
        checks, _ = self.check(make_mp4(STATE_DIR / "mp4v.mp4", vcodec=b"mp4v"))
        self.assertEqual(checks["video codec"]["status"], "FAIL")

    def test_edit_list_is_rejected(self):
        checks, _ = self.check(make_mp4(STATE_DIR / "edts.mp4", edts=True))
        self.assertEqual(checks["no edit list"]["status"], "FAIL")

    def test_bad_audio_and_missing_audio(self):
        loud, _ = self.check(make_mp4(STATE_DIR / "loud.mp4", rate=96000, channels=6))
        silent, _ = self.check(make_mp4(STATE_DIR / "silent.mp4", audio=False))
        self.assertEqual(loud["audio format"]["status"], "FAIL")
        self.assertEqual(silent["audio"]["status"], "WARN")
        self.assertEqual(publish.blocking(list(silent.values())), [])

    def test_rotated_phone_export_is_read_as_vertical(self):
        _, info = self.check(make_mp4(STATE_DIR / "rot.mp4", 1920, 1080, rotation=90))
        self.assertEqual((info["video"]["width"], info["video"]["height"]), (1080, 1920))
        self.assertEqual(info["video"]["rotation"], 90)


class TestAuth(unittest.TestCase):
    def setUp(self):
        fresh_state_dir()

    def test_missing_credentials_is_a_config_error(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("IG_APP_ID", None)
            os.environ.pop("IG_APP_SECRET", None)
            with self.assertRaises(publish.ConfigError):
                publish.app_credentials()

    def test_no_token_refuses_to_build_a_client(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("IG_ACCESS_TOKEN", None)
            cfg = base_cfg()
            cfg.pop("token_override")
            with self.assertRaises(publish.ConfigError) as ctx:
                publish.access_token(cfg)
        self.assertIn("--connect", str(ctx.exception))

    def test_expired_token_refuses_to_publish(self):
        publish.save_token({"access_token": "IGAA-old", "user_id": "1",
                            "expires_at": "2026-12-01T00:00:00+05:30"})
        cfg = base_cfg()
        cfg.pop("token_override")
        with self.assertRaises(publish.ConfigError) as ctx:
            publish.access_token(cfg)
        self.assertIn("expired", str(ctx.exception))

    def test_token_file_is_owner_read_write_only(self):
        publish.save_token({"access_token": "IGAA-secret", "user_id": "1",
                            "expires_at": "2027-02-01T00:00:00+05:30"})
        mode = stat.S_IMODE(publish.TOKEN_FILE.stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertEqual(stat.S_IMODE(publish.STATE_DIR.stat().st_mode), 0o700)

    def test_oauth_url_has_scopes_and_no_secret(self):
        url = igapi.authorize_url("123", "https://example.test/cb", "nonce123")
        self.assertIn("instagram_business_content_publish", url)
        self.assertIn("instagram_business_basic", url)
        self.assertIn("state=nonce123", url)
        self.assertNotIn("secret", url.lower())

    def test_failed_code_exchange_stores_nothing(self):
        def http(method, url, data=None, headers=None, timeout=None):
            return 400, {"error": {"message": "Invalid authorization code"}}

        before = publish.TOKEN_FILE.exists()
        with self.assertRaises(igapi.ApiError):
            igapi.exchange_code("id", "secret", "https://example.test/cb", "bad", http=http)
        self.assertEqual(publish.TOKEN_FILE.exists(), before)

    def test_state_mismatch_on_exchange_is_refused(self):
        publish.CONNECT_FILE.write_text(json.dumps({"state": "expected"}))
        with mock.patch.dict(os.environ, {"IG_APP_ID": "id", "IG_APP_SECRET": "secret"}):
            code = publish.main(["--exchange", "abc", "--state", "other"])
        self.assertEqual(code, 2)
        self.assertFalse(publish.TOKEN_FILE.exists())

    def test_redaction_removes_tokens_everywhere(self):
        text = ("GET https://graph.instagram.com/v27.0/1/media?access_token=IGAAabcdefghijkl"
                "&client_secret=shhh")
        clean = igapi.redact(text)
        self.assertNotIn("IGAAabcdefghijkl", clean)
        self.assertNotIn("shhh", clean)
        publish.log_event("test", "failed", text)
        self.assertNotIn("shhh", publish.LOG_FILE.read_text())


class TestPublish(unittest.TestCase):
    def setUp(self):
        fresh_state_dir()
        self.video = make_mp4(STATE_DIR / "videos" / "final.mp4")
        self.day = day_for("2026-12-07")

    def test_dry_run_makes_no_request_and_changes_nothing(self):
        state, item = schedule_one(self.video)
        cfg = base_cfg(http=mock.Mock(side_effect=AssertionError("network in a dry run")))
        outcome = publish.process_item(state, item, self.day, cfg)
        self.assertEqual(outcome, "dry-run")
        self.assertEqual(item["status"], "scheduled")
        self.assertIsNone(item["container_id"])

    def test_live_without_authorization_is_refused_before_any_call(self):
        schedule_one(self.video)
        fake = FakeGraph()
        with mock.patch.object(publish, "make_client", side_effect=AssertionError("called")):
            code = publish.main(["--run", "--live", "--now", "2026-12-07T19:31:00+05:30"])
        self.assertEqual(code, 3)
        self.assertEqual(fake.calls, [])

    def test_live_publish_happy_path(self):
        state, item = schedule_one(self.video)
        state["live_authorized_at"] = "2026-12-07T19:00:00+05:30"
        publish.save_state(state)
        fake = FakeGraph()
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "published")
        self.assertEqual(item["status"], "published")
        self.assertEqual(item["media_id"], "M1")
        self.assertEqual(fake.created, 1)
        self.assertEqual(fake.publishes, 1)
        self.assertEqual(item["caption_text"], GOOD_CAPTION.read_text().strip())

    def test_publishes_once_when_run_twice(self):
        state, item = schedule_one(self.video)
        cfg = base_cfg(http=FakeGraph(), live=True)
        publish.process_item(state, item, self.day, cfg)
        publish.process_item(state, item, self.day, cfg)
        self.assertEqual(cfg["http"].publishes, 1)
        self.assertEqual(cfg["http"].created, 1)

    def test_second_run_skips_a_published_item(self):
        state, item = schedule_one(self.video)
        item.update({"status": "published", "media_id": "M7"})
        publish.save_state(state)
        fake = FakeGraph()
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "published")
        self.assertEqual(fake.calls, [])

    def test_existing_container_is_reused_not_recreated(self):
        state, item = schedule_one(self.video)
        item["container_id"] = "C0"
        publish.save_state(state)
        fake = FakeGraph(statuses={"C0": ["FINISHED"]})
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "published")
        self.assertEqual(fake.created, 0)
        self.assertEqual(fake.publishes, 1)

    def test_container_still_processing_waits(self):
        state, item = schedule_one(self.video)
        fake = FakeGraph(statuses={"C1": ["IN_PROGRESS", "IN_PROGRESS", "IN_PROGRESS",
                                          "IN_PROGRESS", "IN_PROGRESS"]})
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "retry")
        self.assertEqual(item["status"], "scheduled")
        self.assertEqual(fake.publishes, 0)
        self.assertIsNotNone(item["next_attempt_at"])

    def test_transient_publish_error_is_retried(self):
        state, item = schedule_one(self.video)
        error = (400, {"error": {"message": "unknown upload error", "code": -1,
                                 "error_subcode": 2207053}})
        fake = FakeGraph(publish_errors=[error])
        cfg = base_cfg(http=fake, live=True)
        first = publish.process_item(state, item, self.day, cfg)
        self.assertEqual(first, "retry")
        self.assertEqual(item["status"], "scheduled")
        cfg["now"] = cfg["now"] + timedelta(minutes=5)
        second = publish.process_item(state, item, self.day, cfg)
        self.assertEqual(second, "published")
        self.assertEqual(fake.publishes, 1)

    def test_media_not_ready_polls_then_publishes_once(self):
        state, item = schedule_one(self.video)
        not_ready = (400, {"error": {"message": "Media not ready", "code": 9007,
                                     "error_subcode": 2207027}})
        fake = FakeGraph(publish_errors=[not_ready])
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "published")
        self.assertEqual(fake.publishes, 1)

    def test_permanent_error_fails_without_retrying(self):
        state, item = schedule_one(self.video)
        unsupported = (400, {"error": {"message": "Unsupported video format", "code": 352,
                                       "error_subcode": 2207026}})
        fake = FakeGraph(publish_errors=[unsupported])
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "failed")
        self.assertEqual(item["status"], "failed")
        self.assertEqual(fake.publish_calls, 1)

    def test_unknown_publish_outcome_is_reconciled_not_repeated(self):
        state, item = schedule_one(self.video)
        fake = FakeGraph(publish_errors=[igapi.NetworkError("timed out")],
                         extra_status={"C1": "FINISHED"})
        cfg = base_cfg(http=fake, live=True)
        outcome = publish.process_item(state, item, self.day, cfg)
        self.assertEqual(outcome, "failed")
        self.assertEqual(fake.publish_calls, 1)
        self.assertIn("outcome unknown", item["last_error"])
        # A later run must not publish it again by itself.
        publish.process_item(state, item, self.day, cfg)
        self.assertEqual(fake.publish_calls, 1)

    def test_interrupted_publish_that_went_through_is_marked_published(self):
        state, item = schedule_one(self.video)
        item.update({"status": "publishing", "container_id": "C1",
                     "publish_attempted_at": "2026-12-07T19:30:00+05:30"})
        publish.save_state(state)
        fake = FakeGraph(extra_status={"C1": "PUBLISHED"})
        outcome = publish.reconcile(state, item, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "published")
        self.assertEqual(item["status"], "published")
        self.assertEqual(fake.publishes, 0)
        self.assertIn("reconciled", publish.NOTE_FILE.read_text())

    def test_daily_limit_defers_instead_of_failing(self):
        state, item = schedule_one(self.video)
        limit = (400, {"error": {"message": "reached maximum number of posts", "code": 9,
                                 "error_subcode": 2207042}})
        fake = FakeGraph(create_errors=[limit])
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "deferred")
        self.assertEqual(item["status"], "scheduled")
        self.assertEqual(item["attempts"], 0)
        self.assertGreater(datetime.fromisoformat(item["next_attempt_at"]),
                           datetime.fromisoformat(item["scheduled_at"]))

    def test_auth_error_stops_and_says_reconnect(self):
        state, item = schedule_one(self.video)
        expired = (400, {"error": {"message": "Invalid OAuth access token", "code": 190}})
        fake = FakeGraph(create_errors=[expired])
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "failed")
        self.assertIn("Reconnect", item["last_error"])

    def test_three_transient_failures_end_as_failed(self):
        state, item = schedule_one(self.video)
        error = (500, {"error": {"message": "Instagram server error", "code": -1,
                                 "error_subcode": 2207001}})
        fake = FakeGraph(create_errors=[error, error, error, error])
        cfg = base_cfg(http=fake, live=True)
        for _ in range(3):
            publish.process_item(state, item, self.day, cfg)
            cfg["now"] = cfg["now"] + timedelta(minutes=10)
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["attempts"], 3)

    def test_unfinished_video_is_never_offered(self):
        state, item = schedule_one(self.video)
        bad = make_mp4(STATE_DIR / "videos" / "bad.mp4", seconds=900, vcodec=b"mp4v")
        item["video"] = str(bad)
        fake = FakeGraph()
        outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "failed")
        self.assertEqual(fake.calls, [])
        self.assertIn("not publishable", item["last_error"])

    def test_missing_video_waits_quietly(self):
        state = publish.load_state()
        state, _ = publish.build_schedule(PLAN, SCRIPTS, STATE_DIR / "videos", {}, state)
        fake = FakeGraph()
        outcome = publish.process_item(state, state["items"][0], self.day,
                                       base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "no-video")
        self.assertEqual(fake.calls, [])

    def test_live_without_a_public_url_refuses(self):
        state, item = schedule_one(self.video)
        with mock.patch.dict(os.environ, {"IG_VIDEO_BASE_URL": ""}, clear=False):
            fake = FakeGraph()
            outcome = publish.process_item(state, item, self.day, base_cfg(http=fake, live=True))
        self.assertEqual(outcome, "failed")
        self.assertIn("public video URL", item["last_error"])
        self.assertEqual(fake.publishes, 0)

    def test_notification_is_written_on_success(self):
        state, item = schedule_one(self.video)
        publish.process_item(state, item, self.day, base_cfg(http=FakeGraph(), live=True))
        notes = [json.loads(l) for l in publish.NOTE_FILE.read_text().splitlines() if l.strip()]
        published = [n for n in notes if n["event"] == "published"]
        self.assertEqual(len(published), 1)
        self.assertIn("M1", published[0]["body"])

    def test_webhook_is_not_called_in_a_dry_run(self):
        cfg = base_cfg(http=FakeGraph(), live=False)
        cfg["webhook"] = "https://example.invalid/hook"
        with mock.patch.object(publish.urllib.request, "urlopen",
                               side_effect=AssertionError("webhook in a dry run")):
            result = publish.notify("x", "y", cfg=cfg)
        self.assertIn("would POST", result)

    def test_log_records_scheduled_published_and_failed(self):
        state, item = schedule_one(self.video)
        publish.log_event(item["key"], "scheduled", "test")
        publish.process_item(state, item, self.day, base_cfg(http=FakeGraph(), live=True))
        events = {r["event"] for r in publish.read_log()}
        self.assertIn("scheduled", events)
        self.assertIn("published", events)
        state, other = schedule_one(self.video)
        other["video"] = None
        publish.fail(state, other, "no video")
        self.assertIn("failed", {r["event"] for r in publish.read_log()})

    def test_requeue_checks_the_container_before_rewinding(self):
        state, item = schedule_one(self.video)
        item.update({"status": "failed", "container_id": "C1",
                     "publish_attempted_at": "2026-12-07T19:30:00+05:30"})
        publish.save_state(state)
        fake = FakeGraph(extra_status={"C1": "PUBLISHED"})
        cfg = base_cfg(http=fake, live=True)
        outcome = publish.reconcile(state, item, cfg)
        self.assertEqual(outcome, "published")
        self.assertEqual(fake.publishes, 0)


class TestCli(unittest.TestCase):
    def setUp(self):
        fresh_state_dir()
        self.video = make_mp4(STATE_DIR / "videos" / "final.mp4")

    def capture(self, argv):
        import io
        from contextlib import redirect_stdout, redirect_stderr
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = publish.main(argv)
        return code, out.getvalue() + err.getvalue()

    def test_authorize_live_needs_the_exact_confirmation(self):
        code, text = self.capture(["--authorize-live", "--confirm", "yes"])
        self.assertEqual(code, 2)
        self.assertIsNone(publish.load_state()["live_authorized_at"])
        code, text = self.capture(["--authorize-live", "--confirm", "AUTHORIZE LIVE"])
        self.assertEqual(code, 0)
        self.assertIsNotNone(publish.load_state()["live_authorized_at"])

    def test_validate_command_exits_1_on_a_bad_file(self):
        bad = make_mp4(STATE_DIR / "videos" / "short.mp4", seconds=2)
        code, text = self.capture(["--validate", str(bad)])
        self.assertEqual(code, 1)
        self.assertIn("NOT PUBLISHABLE", text)
        code, _ = self.capture(["--validate", str(self.video)])
        self.assertEqual(code, 0)

    def test_schedule_and_list_from_the_cli(self):
        code, text = self.capture(["--schedule", "--plan", str(PLAN),
                                   "--attach", f"2026-12-07={self.video}"])
        self.assertEqual(code, 0)
        self.assertIn("13", text)
        code, text = self.capture(["--list", "--now", "2026-12-07T19:31:00+05:30"])
        self.assertEqual(code, 0)
        self.assertIn("2026-12-07#14", text)
        self.assertIn("due", text)

    def test_log_command(self):
        publish.log_event("2026-12-07#14", "scheduled", "test event")
        code, text = self.capture(["--log", "--tail", "5"])
        self.assertEqual(code, 0)
        self.assertIn("test event", text)


class TestHygiene(unittest.TestCase):
    def test_private_state_is_gitignored(self):
        root = AGENTS.parent
        ignored = (root / ".gitignore").read_text()
        self.assertIn(".agents/.state/", ignored)
        self.assertIn(".agents/videos/", ignored)

    def test_plan_parser_is_the_ig_script_one(self):
        self.assertIsNotNone(publish.script_mod)
        self.assertEqual(publish.script_mod.__file__, str((HERE.parent / "ig-script" / "script.py")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
