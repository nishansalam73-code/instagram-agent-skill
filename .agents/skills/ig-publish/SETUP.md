# ig-publish account setup

Everything here is Meta's, not a workaround. It is the part of `/ig-publish`
that no code can do for the user, written out once so it is not guessed at
mid-launch.

Checked against Meta's documentation on 5 December 2026:

- [Content Publishing](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing)
- [Business Login for Instagram](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/business-login)
- [IG User Media](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) (the Reels specification)
- [IG User Media Publish](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media_publish)
- [Instagram Platform error codes](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/error-codes)

Meta moves these pages. If a number here disagrees with the page, the page wins
and this file needs a date bump.

## 1. The account

| requirement | why |
| --- | --- |
| Instagram **professional** account: Business or Creator | the publishing API cannot post to a personal account. This is the first thing `--verify-account` checks |
| The connected account is the intended Instagram professional account | the token is per account; verify the handle before any live publish |
| Two-factor authentication on, if the connected Page requires it | publishing fails until the Facebook user has also done 2FA |
| Page Publishing Authorization complete, if the Page requires it | same: the API refuses until it is done, and it cannot tell you in advance. Do it preemptively if there is a Page in the loop |

No Page is needed for the Instagram Login path. If the account is managed
through a Page in Business Manager, the Page is in the loop and the two rows
above apply.

## 2. The Meta app

1. <https://developers.facebook.com/apps> → **Create app** → use case
   **Instagram** → type **Business**.
2. In the app dashboard, add the **Instagram** product.
3. **Instagram → API setup with Instagram login → 3. Set up Instagram business
   login**. Copy:
   - **Instagram App ID** → `IG_APP_ID`
   - **Instagram App Secret** → `IG_APP_SECRET`
4. In **Business login settings**, add the OAuth redirect URI. It must match
   `IG_REDIRECT_URI` exactly, character for character, including the trailing
   slash. Default used by this skill: `https://localhost:8788/ig-callback`.
   `http://` is only accepted for localhost; a real domain needs HTTPS.
5. Under **App roles**, add the Instagram account as a tester if the app is in
   development mode. An app in development can only act on accounts with a role
   on it.
6. Permissions requested by this skill, and nothing else:

| scope | what it allows |
| --- | --- |
| `instagram_business_basic` | read the account's own profile (`me`: id, username, account type) |
| `instagram_business_content_publish` | create containers and publish them |

The old `business_basic` / `business_content_publish` names were deprecated in
January 2025. If a doc or a tutorial shows those, it is out of date.

**App Review / Advanced Access.** With a role on the app, Standard Access is
enough for your own account. Publishing to accounts that do not have a role
requires Advanced Access for both permissions, which means App Review and any
business verification Meta requires. Confirm the current access requirements
in the app dashboard before connecting an account.

## 3. Secrets

Two values, and none of them in git:

```
IG_APP_ID=...
IG_APP_SECRET=...
IG_REDIRECT_URI=https://localhost:8788/ig-callback
```

Either export them in the shell, or put them in `.agents/.secrets/ig.env`
(gitignored, mode 600). The skill reads that file if it exists and never prints
a value.

The access token is **not** one of these. It is obtained by `--connect` /
`--exchange` and stored by the skill at `.agents/.state/ig-token.json`, mode
600, gitignored. Do not paste a token into the chat, a commit, a `.env` that is
tracked, or a screenshot.

`.gitignore` in this repo already covers `.agents/.state/`, `.agents/.secrets/`,
`.agents/videos/` and `.env`. If a token is ever committed, rotate it in the app
dashboard: deleting the commit does not un-leak it.

## 4. Token lifecycle

| step | endpoint | lifetime |
| --- | --- | --- |
| authorize | `https://www.instagram.com/oauth/authorize` | — |
| code → short-lived | `POST https://api.instagram.com/oauth/access_token` | 1 hour |
| short → long-lived | `GET https://graph.instagram.com/access_token?grant_type=ig_exchange_token` | 60 days |
| refresh | `GET https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token` | another 60 days, allowed once the token is 24 h old |

`--token-status` reports days left. `--refresh` extends it. A token inside its
last 7 days is reported as `expiring`; an expired one fails closed and the run
stops with "reconnect", rather than retrying a dead credential.

Refresh is worth a monthly cron entry, because a token that expires on a Friday
silently stops the calendar:

```
0 9 1 * * cd $HOME/instagram-agent/.agents/skills/ig-publish && python3 publish.py --refresh
```

## 5. The video has to be on a public URL

This is the limitation to plan around. Instagram does not accept an upload from
this machine on the Instagram Login path: `POST /{ig-id}/media` takes a
`video_url` and **Meta's servers fetch it**. A `file://` path, a localhost URL
or a private bucket will fail with `9004 / 2207052`.

So a live publish needs the finished MP4 at an HTTPS URL that a stranger could
open:

```
IG_VIDEO_BASE_URL=https://cdn.example.com/reels
```

The skill appends the file name, so
`https://cdn.example.com/reels/2026-12-07-boring-is-the-program.mp4` must
return the MP4 with a normal content type and no auth prompt. Options that work:
any static host or CDN, an S3/R2 bucket with a public object, a signed URL that
lives long enough for the run. Options that do not: Google Drive share links
(they serve an HTML page), Dropbox preview links, anything behind a login.

Meta also supports a **resumable upload** (`rupload.facebook.com`) for local
files, but the documentation restricts it to apps using **Facebook Login for
Business**. This skill is built on Instagram Login, so it uses `video_url`. If
local upload becomes a hard requirement, that is a different login path and a
different app configuration — a decision, not a tweak.

## 6. The limits worth knowing before the first post

| limit | value | what happens at the edge |
| --- | --- | --- |
| published posts per rolling 24 h | 100 API-published posts on the account | `9 / 2207042`; the skill defers 3 h instead of retrying into the wall |
| container lifetime | 24 h unpublished → `EXPIRED` | a container is rebuilt on the next attempt |
| container creation rate | 400 per rolling 24 h | a container is reused per item for this reason |
| Reels duration | 3 s to 15 min | `--validate` blocks outside it |
| Reels file size | 300 MB | `--validate` blocks above it |
| Reels frame rate | 23-60 fps | `--validate` blocks outside it |
| Reels width | 1920 px maximum | `--validate` blocks above it; 4K landscape exports are refused here, correctly |
| caption | 2,200 characters, 20 @mentions | `caption.py` already lints this |
| hashtags | 30 by the API docs, 5 by Instagram's current guidance | `caption.py` warns above 5 |

The 100-vs-50 discrepancy: the content publishing guide says 100 for
`media_publish`, while the endpoint reference still shows 50 for some app types.
Read `content_publishing_limit` on the real account rather than trusting either
number; that is what `--verify-account` prints.

## 7. Going live, in order

1. `--verify-account` → BUSINESS or CREATOR, handle is right, quota readable.
2. `--validate final.mp4` → no blocking check.
3. Upload the MP4 to the public URL and open it in a browser that is not signed
   in. If it downloads, it will work.
4. `IG_VIDEO_BASE_URL=... python3 publish.py --run` → dry run, read the calls.
5. `--authorize-live --confirm "AUTHORIZE LIVE"`.
6. `--run --live --only 2026-12-07` → one Reel, and only the 7 December one.
7. Check the account by hand. Then `--log` for the media id.
8. Only then `--watch --interval 60 --live`, or cron.

## What cannot be tested without a real account

The skill's tests drive the whole pipeline against a fake transport: container
creation, polling, publishing, transient and permanent failures, duplicate
prevention, reconciliation, timezone maths, token storage and the live gate.
What they cannot prove is Meta's side of the contract: that the app is approved,
that the account is eligible, that the token was issued, that the public URL is
reachable from Meta's network, and that the first publish is accepted. Those
five are what step 7 above is for.
