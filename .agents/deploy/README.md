# ig-publish deployment configuration

This folder holds configuration only. It does not change the publishing code in
`../skills/ig-publish/`. The scheduler starts in dry-run mode and stays there
until you run `--authorize-live --confirm "AUTHORIZE LIVE"` yourself.

No secret value belongs in this folder. Templates are named `*.example`.

## What Freebuff can and cannot do

Checked on 25 December 2026 against <https://docs.freebuff.page/>:

| need | Freebuff support | use instead |
| --- | --- | --- |
| Persistent background scheduler | **No.** Agent terminal commands in Cloud are time-limited (max 180 s). The shared preview stops after 30 minutes idle. Cloud chats archive after 7 days idle. A Freebuff Site cannot run a Python daemon, container, cron job or long-running server. | systemd or cron on an always-on machine you control (VPS, home server, Raspberry Pi). |
| Public HTTPS hosting for MP4 files | **Not directly.** Sites serves static files and Workers. One static asset must be under 9,512,842 bytes, which is too small for most Reels. Sites R2 storage is a private Worker binding, not a public bucket URL. | A public Cloudflare R2 bucket on your own Cloudflare account. |
| Cloudflare R2 integration | R2 is **not** a Freebuff resource you can expose directly. `ig-publish` only needs `IG_VIDEO_BASE_URL`, so any public HTTPS bucket works. | R2 public bucket + `r2.env` and `upload_to_r2.sh` in this folder. |

What Freebuff can still do: edit the repo, run tests, validate files, build the
schedule, and run dry runs. It cannot keep a scheduler alive after the command
ends.

## Files here

| file | purpose |
| --- | --- |
| `ig.env.example` | template for `.agents/.secrets/ig.env` (Meta app values) |
| `r2.env.example` | template for `.agents/.secrets/r2.env` (Cloudflare R2 upload values) |
| `ig-publish.service` | systemd user service that runs `--watch --interval 60` in **dry run** |
| `ig-publish-refresh.service` | systemd oneshot that runs `--refresh` |
| `ig-publish-refresh.timer` | monthly timer for the refresh, day 1 at 09:00 |
| `upload_to_r2.sh` | validates one MP4, uploads it to R2 with the AWS CLI, prints its URL |
| `cron.example` | cron lines as an alternative to systemd |

## 1. Secrets (local only, mode 600)

Run this from the repo root:

```bash
mkdir -p .agents/.secrets .agents/.state .agents/videos
chmod 700 .agents/.secrets .agents/.state .agents/videos
cp .agents/deploy/ig.env.example .agents/.secrets/ig.env
cp .agents/deploy/r2.env.example .agents/.secrets/r2.env
chmod 600 .agents/.secrets/ig.env .agents/.secrets/r2.env
```

Fill `.secrets/ig.env` with the Meta app values from `SETUP.md`. Fill
`.secrets/r2.env` with your Cloudflare values. Do this on your own machine.
Never paste these values into chat, git or a screenshot.

`.gitignore` already excludes `.agents/.secrets/`, `.agents/.state/`,
`.agents/videos/` and `.env`. The token is written by `--connect` / `--exchange`
to `.agents/.state/ig-token.json` with mode 600. Do not create that file by
hand.

## 2. Cloudflare R2 video hosting

1. In the Cloudflare dashboard, open **R2 Object Storage** and create a bucket,
   for example `riseup-reels`.
2. Open the bucket, then **Settings → Public Development URL → Enable**, type
   `allow` to confirm. The bucket is then reachable at
   `https://pub-<id>.r2.dev/`. Cloudflare rate-limits `r2.dev`; for a stable
   URL, add a custom domain to the bucket instead (for example
   `videos.yourdomain.com`).
3. Under **R2 → Overview → Manage API Tokens**, create an API token with
   **Object Read & Write** limited to that one bucket. Copy the Access Key ID
   and Secret Access Key into `.secrets/r2.env`. These are not your Cloudflare
   login and not the Instagram token.
4. Set `IG_VIDEO_BASE_URL` in `.agents/.secrets/ig.env` to the public base URL
   plus a folder, for example `https://pub-<id>.r2.dev/reels` or
   `https://videos.yourdomain.com/reels`. Keep it only in `ig.env`. Both
   `ig-publish` and `upload_to_r2.sh` read that file.
5. Upload one file. The script checks for the AWS CLI (`aws`), then runs
   `--validate` and stops on a blocking check:

   ```bash
   .agents/deploy/upload_to_r2.sh .agents/videos/<reel-file>.mp4
   ```

6. Open the printed URL in a browser that is not signed in to Cloudflare. If the
   video plays or downloads, Meta can fetch it. A private bucket returns an
   access error. A `file://` path or a localhost URL will not work.

Object keys are the bare file name, because `ig-publish` builds the URL as
`IG_VIDEO_BASE_URL + "/" + file name`. Do not add date folders unless you also
change the code, which this configuration does not do.

## 3. Scheduler with systemd (Linux, dry run)

```bash
mkdir -p ~/.config/systemd/user
# If the repo is not at ~/instagram-agent, edit WorkingDirectory and
# ReadWritePaths in each unit file first.
cp .agents/deploy/ig-publish.service ~/.config/systemd/user/
cp .agents/deploy/ig-publish-refresh.service ~/.config/systemd/user/
cp .agents/deploy/ig-publish-refresh.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ig-publish.service
systemctl --user enable --now ig-publish-refresh.timer
loginctl enable-linger "$USER"   # keep user services running after logout
```

Check it:

```bash
systemctl --user status ig-publish.service
journalctl --user -u ig-publish.service -f
python3 .agents/skills/ig-publish/publish.py --list
```

The unit runs `publish.py --watch --interval 60` with no `--live` flag, so it
makes no API write calls. `--run --live` still refuses until the live gate is
authorized, and that gate lives in the local state folder, not in the unit file.
The unit is hardened: read-only system and home, write access only to
`.agents/.state/`, no new privileges, private `/tmp`.

### cron alternative (Linux, macOS)

See `cron.example`. Cron also runs without `--live`.

## 4. Before the first live post (manual, one step at a time)

Run these from the skill folder:

```bash
cd .agents/skills/ig-publish
```

1. `python3 publish.py --token-status` - token valid.
2. `python3 publish.py --schedule --plan ../../plans/2026-12-07-30-day.md` -
   schedule built; attach the MP4 to its day.
3. `python3 publish.py --validate <mp4>` - no blocking check.
4. Upload the MP4 to R2 and open its public URL while signed out.
5. `python3 publish.py --run` - dry run; read the planned calls.
6. Only when you are ready, and not before:
   `python3 publish.py --authorize-live --confirm "AUTHORIZE LIVE"`.
7. First live post: `python3 publish.py --run --live --only <YYYY-MM-DD>`.
   Use a future Reel date from the plan that has a finished MP4. Check the
   account by hand, then `--log`.
8. To return to dry run: `python3 publish.py --authorize-live --revoke`.

## What is still missing

- Meta app ID and secret in `.agents/.secrets/ig.env`.
- One account connection: `--connect`, then `--exchange`, then
  `--verify-account`. This needs your browser and your Instagram login.
- A Cloudflare account, R2 bucket, public access and API token.
- Finished MP4 files in `.agents/videos/` (or attached by path).
- An always-on Linux machine for systemd, or any machine where cron runs.
- The systemd files use `%h/instagram-agent` as the repo path; edit them if your
  checkout lives elsewhere.
