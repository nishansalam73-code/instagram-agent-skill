---
name: ig-publish
description: >-
  Take a finished Reel from the ig-plan calendar - its ig-script script, its
  ig-caption caption and the final edited MP4 - validate the file against Meta's
  Reels specification, queue it on the Asia/Kolkata schedule and publish it with
  the official Instagram publishing API, with a dry run first, a publishing log,
  safe retries and no duplicate posts. Use when the user says "post the reel",
  "schedule this video", "publish it for me", "put it up on Friday", or has a
  finished MP4 and a calendar day waiting for it.
---

# ig-publish

The last mile. `/ig-trends` found the idea, `/ig-plan` gave it a date,
`/ig-script` wrote the words, `/ig-caption` wrote the caption. This takes the
file the user shot and gets it onto Instagram at the time the calendar says,
through Meta's official API, once.

It is the only skill in this pack that can act on the account. Everything below
exists because of that: a dry run by default, a live gate that a timer cannot
open, a container checked before it is published, and a rule that an interrupted
publish is reconciled instead of retried.

## The rules that cannot bend

- **Official API only.** `graph.instagram.com`, `api.instagram.com`,
  `www.instagram.com/oauth/authorize`. No private endpoints, no scraped tokens,
  no automation of the app, no "just post it with a request I found".
- **No invented URL and no invented credential.** The video URL is read from
  `IG_VIDEO_BASE_URL` plus the file name. If it is not set, a live run stops and
  says so. Nothing here makes up an account id, a token, a media id or a link.
- **No unfinished video.** A file that fails a blocking check is not queued, not
  uploaded and not published. A day with no MP4 waits; it is never filled with
  yesterday's file.
- **Dry run until the user says otherwise, in those words.** `--run` sends
  nothing. `--run --live` refuses until `--authorize-live --confirm "AUTHORIZE
  LIVE"` has been run, and that store is visible in `.agents/.state/`.
- **One Reel per calendar day, ever.** The idempotency key is `date#idea_id`.
  A published item is skipped, an in-flight container is reused, and a publish
  whose result is unknown is reconciled against the container, never re-sent.

## What it reads

| file | what it supplies |
| --- | --- |
| `.agents/plans/YYYY-MM-DD-30-day.md` | the Reel days, their times, idea ids and titles |
| `../ig-script/script.py` | `parse_plan`, so the calendar is read exactly as `/ig-script` reads it |
| `.agents/scripts/<date>-<slug>.{md,json,caption.txt}` | the finished script and caption for the day |
| `../ig-caption/caption.py` | a caption linter run before anything is queued |
| `~/.claude/instagram/voice.md` | read once, for the format: 1080x1920, to camera, 30s |
| the MP4 | the only thing this skill cannot write for the user |

If there is no plan, run `/ig-plan`. If there is no script or caption for the
day, run `/ig-script`. A Reel with no script is not finished, whatever the file
looks like.

## Account and permissions, in one paragraph

The account must be an Instagram **professional** account (Business or Creator)
and the app must be a Meta app with the **Instagram** product added, using
**Business Login for Instagram**. Required scopes:
`instagram_business_basic` and `instagram_business_content_publish`. Host:
`graph.instagram.com`. The token is an Instagram user access token: one hour
short-lived, 60 days long-lived, refreshable after 24 hours. Full steps, the
redirect URI, the token lifecycle and what App Review changes are in
[`SETUP.md`](SETUP.md). Do not paste a token or an app secret into this chat,
into a commit or into a file the repo tracks.

## Step 1 - connect the account, once

```bash
cd .agents/skills/ig-publish
export IG_APP_ID=... IG_APP_SECRET=...        # or .agents/.secrets/ig.env, chmod 600
python3 publish.py --connect                  # prints the login URL and a state nonce
# open the URL, approve, copy `code` from the redirect
python3 publish.py --exchange CODE --state NONCE
python3 publish.py --verify-account
```

`--connect` writes the nonce; `--exchange` refuses a code that carries a
different one. `--verify-account` reads `me` and `content_publishing_limit` and
saves the handle and account type. If it says PERSONAL, stop: the API cannot
publish to that account, and no amount of code will change it.

The token goes to `.agents/.state/ig-token.json`, mode 600, in a gitignored
folder. `--token-status` shows it; `--refresh` extends it by 60 days (allowed
once it is 24 hours old). An expired token fails closed: the run stops and says
reconnect, it does not guess.

## Step 2 - schedule from the calendar

```bash
python3 publish.py --schedule --plan ../../plans/2026-12-07-30-day.md
python3 publish.py --list
```

This reads every Reel day through `ig-script`'s own parser, converts `19:30` to
`2026-12-07T19:30:00+05:30` in `Asia/Kolkata` (not the server's clock, not UTC),
and finds the script and caption for each day. Re-running it is safe: it merges
by `date#idea_id`, and a published item keeps its status and media id.

Thirteen Reels come back `scheduled`, most of them with no video yet. That is
correct. A day with no MP4 is not due for publication, it is due for filming.

## Step 3 - attach the final edit

The file is the one thing only the user can supply. Either drop it where the
skill looks:

```
.agents/videos/2026-12-07-boring-is-the-program.mp4
```

or name it explicitly:

```bash
python3 publish.py --schedule --plan ../../plans/2026-12-07-30-day.md \
  --attach 2026-12-07=/Users/marcus/Desktop/final-cut.mp4
```

Then check the file itself, before any queue is involved:

```bash
python3 publish.py --validate /path/to/final-cut.mp4
```

| check | blocking | what it enforces |
| --- | --- | --- |
| file exists, container format | yes | MOV or MP4 with `ftyp`; a `.mov`/`.mp4` name is not enough |
| faststart (moov at the front) | yes | Meta's spec; fix with `-movflags +faststart`, no re-encode |
| no edit list | yes | Meta's spec says no `edts`/`elst` |
| duration | yes | 3 seconds to 15 minutes |
| aspect ratio | yes | 0.01:1 to 10:1 accepted; anything not 9:16 is a WARN because it will be cropped |
| file size | yes | 300 MB maximum |
| width | yes | 1920 px maximum |
| video codec | yes | H.264 (`avc1`/`avc3`) or HEVC (`hvc1`/`hev1`) |
| frame rate | yes | 23-60 fps |
| audio codec and format | yes | AAC (`mp4a`), up to 48 kHz, mono or stereo |
| bitrate | warn | 25 Mbps maximum |
| chroma, GOP, scan type | note | **not inspected.** These live in the SPS and need a decoder. Export 4:2:0, progressive, closed GOP 2-5 s |

The parser reads the container directly, so it needs no `ffprobe`. It reports
what it cannot see rather than assuming it. Exit code is 1 when anything blocks,
so it can gate a pipeline.

## Step 4 - the dry run

```bash
python3 publish.py --run
```

No request leaves the machine. For every due Reel it runs the full preflight -
video checks, script present, caption present, caption lints READY with
`/ig-caption` - and logs the call it would make:

```
POST /v27.0/{ig-id}/media media_type=REELS video_url=... caption=428 chars
share_to_feed=true -> container; poll status_code; then media_publish
```

If `IG_VIDEO_BASE_URL` is unset the dry run still works and says `NOT SET`. A
live run will refuse, because Instagram downloads the file itself and there is
no way to hand it a local path with Instagram Login.

## Step 5 - the first live test, when the user authorizes it

Only after the user has said, in their own words, that the first live post is
authorized:

```bash
python3 publish.py --verify-account
python3 publish.py --authorize-live --confirm "AUTHORIZE LIVE"
python3 publish.py --run --live --only 2026-12-07
```

`--only` keeps the first live test to one Reel. Then check the account, and
`--log` for the media id. `--authorize-live --revoke` puts it back to dry run.

What the live path does, in order:

1. **Preflight again.** Same checks as the dry run. A file that changed since
   the dry run is checked again.
2. **Read the publishing limit.** 100 API-published posts per rolling 24 hours
   on the account; the skill also refuses to pile up.
3. **Create the container.** `POST /{ig-id}/media` with `media_type=REELS`,
   `video_url`, `caption`, `share_to_feed=true`. One container per item; reused
   if it already exists and is not ERROR/EXPIRED.
4. **Wait for processing.** `GET /{container-id}?fields=status_code` once a
   minute, five tries, as Meta recommends. `IN_PROGRESS` is not a failure.
5. **Publish.** `POST /{ig-id}/media_publish?creation_id=...`, only on
   `FINISHED`. `9007 / 2207027` ("media not ready") polls and retries the same
   container once.
6. **Notify.** Written to `.agents/.state/notifications.log` always, and POSTed
   to `IG_NOTIFY_WEBHOOK` when that is set (Slack, Discord, ntfy, or anything
   that takes `{"text": ...}`).

## Step 6 - leave it running

```bash
python3 publish.py --watch --interval 60          # dry run
python3 publish.py --watch --interval 60 --live   # after authorization
```

`--watch` is a persistent scheduler, not a sleep loop in a chat: state lives in
`.agents/.state/publish-state.json` and survives restarts, a pid lock stops two
copies fighting over the same day, and SIGTERM finishes the cycle before
stopping. A reboot-safe unit:

```ini
# ~/.config/systemd/user/ig-publish.service
[Unit]
Description=ig-publish scheduler (Asia/Kolkata)
[Service]
Type=simple
WorkingDirectory=%h/instagram-agent/.agents/skills/ig-publish
EnvironmentFile=%h/instagram-agent/.agents/.secrets/ig.env
ExecStart=/usr/bin/python3 publish.py --watch --interval 60 --live
Restart=on-failure
[Install]
WantedBy=default.target
```

`systemctl --user enable --now ig-publish` then `journalctl --user -u ig-publish -f`.
Cron works too (`*/5 * * * * cd ... && python3 publish.py --run --live`), and the
lock makes a missed or doubled tick harmless. Use `--watch` when the machine is
awake; cron when it is not.

## When something fails

Statuses are `scheduled`, `publishing`, `published`, `failed`. `failed` is
terminal until a human acts, on purpose.

| failure | what happens | why |
| --- | --- | --- |
| container still `IN_PROGRESS` after 5 min | back to `scheduled`, retry in 1 min | processing is slow, not broken |
| transient API error (server, download timeout, container expired) | `scheduled`, exponential backoff 1/2/4 min, 3 attempts, then `failed` | documented as temporary |
| `2207042` daily publishing limit | `scheduled`, next attempt in 3 h, attempts reset | no retry budget beats a rolling 24 h window |
| `190` bad or expired token | `failed` immediately, message says reconnect | retrying an auth error makes noise, not a post |
| `352` unsupported format, `36003` aspect, `36004` caption | `failed`, no retry | deterministic; fix the file |
| publish call returns nothing (timeout, crash) | container is queried. `PUBLISHED` → mark published. Otherwise `failed`, "outcome unknown", no retry | publishing twice cannot be undone |
| two scheduler copies | the second finds the lock and does nothing | one writer per day |

To recover an "outcome unknown" item, look at the account first, then:

```bash
python3 publish.py --requeue 2026-12-07        # or date#idea_id
```

`--requeue` checks the container before rewinding. If Instagram already has the
Reel it marks it published instead of scheduling it again.

## Receipt

```
SCHEDULE BUILT
plan:       .agents/plans/2026-12-07-30-day.md
reels:      13 (13 new, 0 already known)
videos:     1 attached, 12 still waiting
timezone:   Asia/Kolkata (UTC+05:30), first slot 2026-12-07 19:30 IST
saved:      .agents/.state/publish-state.json
waiting:    2026-12-09, 2026-12-11, ... - attach with --attach DATE=PATH
```

```
DRY RUN - nothing was sent
when:       2026-12-07 19:31 IST
processed:  1  dry-run:1
```

```
LIVE
2026-12-07 2026-12-07#14  published        media id 179...
```

## Files it writes

- `.agents/.state/publish-state.json` - the queue, the statuses, the ids. 600.
- `.agents/.state/publish-log.jsonl` - append-only: scheduled, validated, dry
  run, container created, deferred, retried, published, failed, requeued.
- `.agents/.state/notifications.log` - one line per notification sent.
- `.agents/.state/ig-token.json` - the token. 600, gitignored, never printed.
- `.agents/.state/publish.lock` - the pid that holds the scheduler.

All of it is gitignored. None of it is committed, ever.

## What this skill does not do

- It does not host the video. Instagram curls a public HTTPS URL; until the MP4
  is somewhere public, a live publish cannot work. See `SETUP.md`.
- It does not shoot, cut or re-encode. `--validate` tells the user what to fix.
- It does not publish a Reel it has not validated, or one with no script or a
  caption that did not lint READY.
- It does not use the resumable upload endpoint: that one needs Facebook Login
  for Business, and this skill is built on Instagram Login.
- It does not post stories, carousels, comments or DMs. Those are different
  endpoints and different skills.
- It does not touch `skills/`. Everything it writes is under `.agents/`.
