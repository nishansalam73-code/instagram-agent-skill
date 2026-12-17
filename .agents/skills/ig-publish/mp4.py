#!/usr/bin/env python3
"""mp4.py - read what is actually inside an MP4 or MOV, without ffprobe.

Meta's publishing API takes a URL, so the only thing standing between a bad
export and a rejected Reel is a check before the upload. ffprobe is the usual
answer, but this pack has no dependencies and the check has to run on the same
machine that writes the script. An MP4 is a tree of boxes; the four numbers that
matter (duration, picture size, codec, frame rate) are all in `moov`.

What this reads:
  ftyp        the container brand, and whether it is an MP4 or a QuickTime MOV
  moov/mvhd   the movie timescale and duration
  moov/trak   one per track: video, audio
    tkhd      the track's display size and rotation matrix
    mdia/hdlr the track type: `vide` or `soun`
    mdia/mdhd the track timescale
    stbl/stsd the sample entry: the codec four and, for video, the coded size
    stbl/stts the sample timing, which gives the frame rate

What it does not read: the pixels. Chroma subsampling, GOP structure and
progressive scan live inside the SPS and would need a real decoder. This module
never guesses at them; `validate` in publish.py says so instead of pretending.
"""
import io
import os
import struct
import sys

TOP_BOX_READ = 8  # bytes of every box header


def _u16(buf, off):
    return struct.unpack(">H", buf[off:off + 2])[0]


def _u32(buf, off):
    return struct.unpack(">I", buf[off:off + 4])[0]


def _u64(buf, off):
    return struct.unpack(">Q", buf[off:off + 8])[0]


def boxes(handle, start, end):
    """Yield (kind, payload_start, box_end) for each box in a byte range.

    Handles 32-bit sizes, 64-bit `largesize` and size 0 (to end of parent). A
    malformed size ends the walk rather than looping, because a truncated
    download is a real thing that happens to a 200MB export.
    """
    pos = start
    while pos + TOP_BOX_READ <= end:
        handle.seek(pos)
        head = handle.read(TOP_BOX_READ)
        if len(head) < TOP_BOX_READ:
            return
        size, kind = struct.unpack(">I4s", head)
        kind = kind.decode("latin-1")
        header = TOP_BOX_READ
        if size == 1:
            more = handle.read(8)
            if len(more) < 8:
                return
            size = struct.unpack(">Q", more)[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            return
        yield kind, pos + header, pos + size
        pos += size


def _child(buf, start, end, kind):
    """The payload range of the first child box of `kind`, or None."""
    for k, ps, pe in boxes(io.BytesIO(buf), start, end):
        if k == kind:
            return ps, pe
    return None


def _children(buf, start, end, kind):
    return [(ps, pe) for k, ps, pe in boxes(io.BytesIO(buf), start, end) if k == kind]


def _handler(buf, mdia_start, mdia_end):
    found = _child(buf, mdia_start, mdia_end, "hdlr")
    if not found:
        return None
    ps, _ = found
    return buf[ps + 8:ps + 12].decode("latin-1")


def _track_timescale(buf, mdia_start, mdia_end):
    found = _child(buf, mdia_start, mdia_end, "mdhd")
    if not found:
        return None
    ps, pe = found
    if pe - ps < 20:
        return None
    version = buf[ps]
    return _u32(buf, ps + 20) if version == 1 else _u32(buf, ps + 12)


def _stbl(buf, mdia_start, mdia_end):
    for kind in ("minf", "stbl"):
        found = _child(buf, mdia_start, mdia_end, kind)
        if not found:
            return None
        mdia_start, mdia_end = found
    return mdia_start, mdia_end


def _sample_entries(buf, start, end):
    """(fourcc, entry_payload_start, entry_end) for each stsd entry."""
    found = _child(buf, start, end, "stsd")
    if not found:
        return []
    ps, pe = found
    if pe - ps < 8:
        return []
    count = _u32(buf, ps + 4)
    out, pos = [], ps + 8
    for _ in range(count):
        if pos + 8 > pe:
            break
        size = _u32(buf, pos)
        if size < 8 or pos + size > pe:
            break
        out.append((buf[pos + 4:pos + 8].decode("latin-1"), pos + 8, pos + size))
        pos += size
    return out


def _video_size(buf, entry_start, entry_end):
    """width, height from a VisualSampleEntry. 16-bit, actual pixels."""
    if entry_end - entry_start < 36:
        return None, None
    return _u16(buf, entry_start + 24), _u16(buf, entry_start + 26)


def _audio_format(buf, entry_start, entry_end):
    """channels, sample_rate_hz from an AudioSampleEntry."""
    if entry_end - entry_start < 28:
        return None, None
    channels = _u16(buf, entry_start + 16)
    rate = _u32(buf, entry_start + 24) >> 16
    return channels, rate


def _frame_rate(buf, start, end, timescale):
    """Samples per second, from stts. None when the table is missing."""
    found = _child(buf, start, end, "stts")
    if not found or not timescale:
        return None
    ps, pe = found
    if pe - ps < 8:
        return None
    entries = _u32(buf, ps + 4)
    samples, ticks = 0, 0
    pos = ps + 8
    for _ in range(entries):
        if pos + 8 > pe:
            break
        count, delta = _u32(buf, pos), _u32(buf, pos + 4)
        samples += count
        ticks += count * delta
        pos += 8
    if not samples or not ticks:
        return None
    return round(samples / (ticks / timescale), 2)


def _rotation(buf, tkhd_start, tkhd_end):
    """0, 90, 180 or 270, read from the tkhd matrix. Vertical phone exports
    usually store a landscape frame plus a 90 degree matrix."""
    version = buf[tkhd_start]
    base = tkhd_start + (52 if version == 1 else 40)
    if tkhd_end - base < 16:
        return 0
    a = struct.unpack(">i", buf[base:base + 4])[0] / 65536.0
    b = struct.unpack(">i", buf[base + 4:base + 8])[0] / 65536.0
    c = struct.unpack(">i", buf[base + 12:base + 16])[0] / 65536.0
    d = struct.unpack(">i", buf[base + 16:base + 20])[0] / 65536.0
    if abs(b) > 0.5 and abs(c) > 0.5:
        return 270 if b > 0 else 90
    if a < 0 and d < 0:
        return 180
    return 0


def _display_size(buf, tkhd_start, tkhd_end):
    version = buf[tkhd_start]
    base = tkhd_start + (88 if version == 1 else 76)
    if tkhd_end - base < 8:
        return None, None
    return _u32(buf, base) >> 16, _u32(buf, base + 4) >> 16


def inspect(path):
    """Everything the container will tell us, as a plain dict."""
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        top = list(boxes(handle, 0, size))
    kinds = [k for k, _, _ in top]
    if "ftyp" not in kinds:
        raise ValueError("no ftyp box: this is not an MP4 or a MOV")
    moov = next(((ps, pe) for k, ps, pe in top if k == "moov"), None)
    if not moov:
        raise ValueError("no moov box: the file is truncated or not an MP4")
    if "mdat" not in kinds:
        raise ValueError("no mdat box: there is no video data in this file")

    faststart = kinds.index("moov") < kinds.index("mdat")
    with open(path, "rb") as handle:
        handle.seek(moov[0])
        buf = handle.read(moov[1] - moov[0])

    brands = ""
    with open(path, "rb") as handle:
        for k, ps, pe in top:
            if k == "ftyp":
                handle.seek(ps)
                brands = handle.read(pe - ps)[:24].decode("latin-1", "replace").strip("\x00")
                break

    mvhd = _child(buf, 0, len(buf), "mvhd")
    timescale, duration = None, 0.0
    if mvhd:
        ps, pe = mvhd
        version = buf[ps]
        if version == 1 and pe - ps >= 32:
            timescale, raw = _u32(buf, ps + 20), _u64(buf, ps + 24)
        elif pe - ps >= 20:
            timescale, raw = _u32(buf, ps + 12), _u32(buf, ps + 16)
        else:
            timescale, raw = None, 0
        if timescale:
            duration = round(raw / timescale, 3)

    video, audio, edit_list = None, None, False
    for trak in _children(buf, 0, len(buf), "trak"):
        ts, te = trak
        tkhd = _child(buf, ts, te, "tkhd")
        mdia = _child(buf, ts, te, "mdia")
        if not mdia:
            continue
        handler = _handler(buf, mdia[0], mdia[1])
        track_scale = _track_timescale(buf, mdia[0], mdia[1])
        stbl = _stbl(buf, mdia[0], mdia[1])
        entries = _sample_entries(buf, stbl[0], stbl[1]) if stbl else []
        fourcc = entries[0][0] if entries else None

        if handler == "vide" and video is None:
            coded_w = coded_h = None
            if entries:
                coded_w, coded_h = _video_size(buf, entries[0][1], entries[0][2])
            disp_w = disp_h = None
            rotation = 0
            if tkhd:
                rotation = _rotation(buf, tkhd[0], tkhd[1])
                disp_w, disp_h = _display_size(buf, tkhd[0], tkhd[1])
            w = coded_w or disp_w
            h = coded_h or disp_h
            if rotation in (90, 270) and w and h:
                w, h = h, w
            video = {
                "codec": fourcc,
                "width": w,
                "height": h,
                "stored_width": coded_w or disp_w,
                "stored_height": coded_h or disp_h,
                "rotation": rotation,
                "fps": _frame_rate(buf, stbl[0], stbl[1], track_scale) if stbl else None,
            }
            edit_list = bool(_child(buf, ts, te, "edts")) or bool(_child(buf, mdia[0], mdia[1], "edts"))

        if handler == "soun" and audio is None:
            channels = rate = None
            if entries:
                channels, rate = _audio_format(buf, entries[0][1], entries[0][2])
            audio = {"codec": fourcc, "channels": channels, "sample_rate": rate}

    if not video:
        raise ValueError("no video track: Reels need one")

    bitrate = round(size * 8 / duration / 1_000_000, 2) if duration else None
    return {
        "file": str(path),
        "bytes": size,
        "mb": round(size / 1_048_576, 2),
        "brands": brands,
        "faststart": faststart,
        "box_order": kinds,
        "duration": duration,
        "video": video,
        "audio": audio,
        "bitrate_mbps": bitrate,
        "edit_list": edit_list,
    }


def main():
    import json
    if len(sys.argv) < 2:
        sys.exit("usage: python3 mp4.py FILE.mp4")
    try:
        print(json.dumps(inspect(sys.argv[1]), indent=2))
    except (OSError, ValueError) as exc:
        sys.exit(f"cannot read {sys.argv[1]}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
