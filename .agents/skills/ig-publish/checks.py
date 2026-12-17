#!/usr/bin/env python3
"""checks.py - the gates a Reel must pass before it can be queued.

Two kinds of check: the MP4 against Meta's Reels specification, and the day's
script and caption against the calendar. Blocking checks stop a publish; WARN
and NOTE checks are printed but do not block.
"""
import glob
import os
import pathlib
import subprocess
import sys

import mp4

SKILLS = pathlib.Path(__file__).resolve().parent.parent

# Meta's documented Reels specification (IG User Media reference, read 5 Dec 2026)
MIN_SECONDS, MAX_SECONDS = 3, 900          # 3 seconds to 15 minutes
MAX_BYTES = 300 * 1024 * 1024              # 300 MB
ASPECT_MIN, ASPECT_MAX = 0.01, 10.0        # accepted range
ASPECT_RECOMMENDED = 9 / 16                # 9:16, to avoid cropping
MAX_WIDTH = 1920                           # maximum columns
FPS_MIN, FPS_MAX = 23, 60
MAX_BITRATE_MBPS = 25
VIDEO_CODECS = {"avc1", "avc3", "hvc1", "hev1"}
AUDIO_CODECS = {"mp4a"}


def validate_video(path):
    """Meta's Reels rules, applied to the file before it is offered to the API."""
    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    if not path or not pathlib.Path(path).exists():
        add("file exists", "FAIL", f"no file at {path}")
        return checks, None
    try:
        info = mp4.inspect(path)
    except (OSError, ValueError) as exc:
        add("container format", "FAIL", f"cannot read the container: {exc}")
        return checks, None

    suffix = pathlib.Path(path).suffix.lower()
    layout = f"MP4/MOV, ftyp '{info['brands'][:12]}', " + (
        "moov before mdat" if info["faststart"] else "moov after mdat")
    if suffix in (".mp4", ".mov"):
        add("container format", "PASS", layout)
    else:
        add("container format", "FAIL",
            f"{suffix or 'no extension'}: Meta accepts MOV or MP4 ({layout})")
    add("faststart (moov at the front)", "PASS" if info["faststart"] else "FAIL",
        "moov atom is before mdat" if info["faststart"]
        else "moov atom is at the end; re-mux with -movflags +faststart, no re-encode")
    add("no edit list", "PASS" if not info["edit_list"] else "FAIL",
        "no edts/elst box" if not info["edit_list"]
        else "the file carries an edit list; Meta's spec says none")

    duration = info["duration"]
    add("duration", "PASS" if MIN_SECONDS <= duration <= MAX_SECONDS else "FAIL",
        f"{duration:.1f}s, Meta allows {MIN_SECONDS}s to {MAX_SECONDS // 60} minutes")

    width, height = info["video"]["width"], info["video"]["height"]
    ratio = (width / height) if width and height else 0
    ok_aspect = ASPECT_MIN <= ratio <= ASPECT_MAX
    add("aspect ratio", "PASS" if ok_aspect else "FAIL",
        f"{width}x{height} = {ratio:.3f}:1, Meta allows {ASPECT_MIN} to {ASPECT_MAX}:1")
    if ok_aspect:
        vertical = abs(ratio - ASPECT_RECOMMENDED) <= 0.01
        add("aspect ratio is 9:16", "PASS" if vertical else "WARN",
            "9:16, nothing gets cropped" if vertical
            else f"{ratio:.2f}:1 is accepted but will be cropped or letterboxed in the Reels tab")

    size = os.path.getsize(path)
    add("file size", "PASS" if size <= MAX_BYTES else "FAIL",
        f"{info['mb']} MB, Meta's maximum is {MAX_BYTES // 1024 // 1024} MB")
    add("width", "PASS" if (width or 0) <= MAX_WIDTH else "FAIL",
        f"{width}px wide, Meta's maximum is {MAX_WIDTH}px")

    codec = (info["video"]["codec"] or "").lower()
    add("video codec", "PASS" if codec in VIDEO_CODECS else "FAIL",
        f"{codec or 'unknown'}: " + ("H.264 or HEVC" if codec in VIDEO_CODECS
                                     else "Meta accepts H.264 (avc1) or HEVC (hvc1)"))
    fps = info["video"]["fps"]
    if not fps:
        add("frame rate", "WARN", "no sample timing table; not checked")
    else:
        add("frame rate", "PASS" if FPS_MIN <= fps <= FPS_MAX else "FAIL",
            f"{fps} fps, Meta accepts {FPS_MIN}-{FPS_MAX}")

    audio = info["audio"]
    if audio is None:
        add("audio", "WARN", "no audio track: Reels publish fine, but silent video is rare here")
    else:
        acodec = (audio["codec"] or "").lower()
        add("audio codec", "PASS" if acodec in AUDIO_CODECS else "FAIL",
            f"{acodec or 'unknown'}, Meta accepts AAC (mp4a)")
        rate, channels = audio["sample_rate"], audio["channels"]
        add("audio format", "PASS" if (rate or 0) <= 48000 and (channels or 0) <= 2 else "FAIL",
            f"{rate} Hz, {channels} channel(s); Meta allows 48 kHz maximum, mono or stereo")

    bitrate = info["bitrate_mbps"]
    if bitrate is None:
        add("bitrate", "WARN", "could not compute the bitrate")
    else:
        add("bitrate", "PASS" if bitrate <= MAX_BITRATE_MBPS else "WARN",
            f"{bitrate} Mbps, Meta's maximum is {MAX_BITRATE_MBPS} Mbps (VBR)")

    add("chroma, GOP, scan type", "NOTE",
        "not inspected: 4:2:0, closed GOP and progressive scan live in the SPS and need a decoder. "
        "Export H.264 progressive, closed GOP 2-5s, 4:2:0.")
    return checks, info


def find_script(date, scripts_dir):
    files = sorted(glob.glob(str(pathlib.Path(scripts_dir) / f"{date}-*.json")))
    if not files:
        return None, None
    base = pathlib.Path(files[0]).with_suffix("")
    return base, pathlib.Path(str(base) + ".caption.txt")


def input_checks(item, day, script_dir):
    """The script and caption have to be finished before the video can go up."""
    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    base, caption_path = find_script(item["date"], script_dir)
    script_md = pathlib.Path(str(base) + ".md") if base else None
    add("script from ig-script", "PASS" if script_md and script_md.exists() else "FAIL",
        str(script_md) if script_md and script_md.exists() else "no script file for this day")
    add("caption from ig-caption", "PASS" if caption_path and caption_path.exists() else "FAIL",
        str(caption_path) if caption_path and caption_path.exists() else "no caption file for this day")

    if day:
        add("matches the calendar", "PASS" if int(item["idea_id"]) == int(day["idea_id"]) else "FAIL",
            f"REEL #{day['idea_id']} {day['title']} on {day['date']}")
    else:
        add("matches the calendar", "FAIL", f"{item['date']} is not a Reel day in the plan")

    if caption_path and caption_path.exists():
        caption_py = SKILLS / "ig-caption" / "caption.py"
        try:
            run = subprocess.run([sys.executable, str(caption_py), str(caption_path)],
                                 capture_output=True, text=True)
        except OSError as exc:
            add("caption lints READY", "WARN", f"could not run caption.py: {exc}")
        else:
            verdict = next((l.strip() for l in reversed(run.stdout.splitlines()) if l.strip()), "")
            add("caption lints READY", "PASS" if run.returncode == 0 else "FAIL",
                verdict[:160] or "caption.py returned no verdict")
    return checks


def blocking(checks):
    return [c for c in checks if c["status"] == "FAIL"]
