---
name: ig-prep
description: >-
  Build offline draft Reels from the ig-plan calendar: draft scenes, caption,
  hashtags and a rendered shoot document, validated by ig-script and ig-caption
  before they are saved. Use when the user says "draft the next reels", "make
  scripts from the plan", "fill the calendar", or wants all plan days drafted
  without touching Instagram or the publishing queue.
---

# ig-prep

The offline content desk. `/ig-plan` chose the dates and ideas. `/ig-script`
validates a finished script. This skill turns the plan brief into a draft that
passes those same checks, so there is something to film and improve before
anyone writes the final words by hand.

**Nothing here posts, schedules live, uploads, or connects to the network.**
Drafts go to `.agents/drafts/`, not `.agents/scripts/`. `ig-publish` only reads
`.agents/scripts/`, so a draft cannot be picked up by the scheduler by accident.
Promote a draft only after reading it and copying it into `.agents/scripts/`
yourself.

**Script validation is not fact-checking.** The checks cover format, timing,
CTA match, caption rules, banned claims and unsourced `%`/`Nx` figures. They do
not prove a fitness or nutrition claim is true. Complete
[FACT_CHECK.md](FACT_CHECK.md) before filming or publishing. Captions that
promise a DM for `PLAN` need the manual workflow in
[FULFILLMENT.md](FULFILLMENT.md); this repository has no automated DM sender.

## Run it

```bash
cd .agents/skills/ig-prep

# See every Reel day: finished/draft/none, and OVERDUE/TODAY/UPCOMING
python3 prep.py --plan ../../plans/2026-12-07-30-day.md --list

# Draft every Reel day that has no finished script yet
python3 prep.py --plan ../../plans/2026-12-07-30-day.md --all

# Draft or refresh one day
python3 prep.py --plan ../../plans/2026-12-07-30-day.md --date 2026-12-23
python3 prep.py --plan ../../plans/2026-12-07-30-day.md --date 2026-12-23 --force

# Check existing drafts offline
python3 prep.py --plan ../../plans/2026-12-07-30-day.md --all --check

# Offline date override for tests or checking an old plan
python3 prep.py --plan ../../plans/2026-12-07-30-day.md --list --today 2026-12-25
```

## Overdue dates

`prep.py` compares each Reel date with today in Asia/Kolkata (or `--today`).
Past Reel dates are marked **OVERDUE**, never upcoming. `--list`, generation
and `--check` print a warning and keep the overdue/future counts separate.
Old drafts remain available for review or repurpose. The tool never deletes
an overdue draft and never counts it as a future post.

## What it writes

For each drafted day, in `.agents/drafts/`:

| file | purpose |
| --- | --- |
| `YYYY-MM-DD-slug.json` | scene data, captions metadata, search terms, hashtags |
| `YYYY-MM-DD-slug.caption.txt` | caption with hashtags at the bottom |
| `YYYY-MM-DD-slug.hashtags.txt` | the hashtag list on its own |
| `YYYY-MM-DD-slug.md` | rendered shoot document with checks |

Every draft is validated before it is written:

- `ig-script/script.py` runs all 16 checks. A failed draft is not saved.
- `ig-caption/caption.py` runs again with the draft's search terms, so the
  caption must be READY and contain its search terms.
- The plan owns the date, idea id, formula, CTA and evidence. The blueprint owns
  the draft scenes, caption paragraphs and hashtags. If the draft hook differs
  from the calendar hook, the JSON records the score and reason.
- Each JSON marks `"draft": true` and `"fact_check": "pending"`. Passing the
  script checks does not change that status. Each JSON also carries a
  `fact_check_record` with the checked sources, claim decisions and open checks.
  The same record is appended to the shoot document. Only a human completes
  [FACT_CHECK.md](FACT_CHECK.md).
- A caption or spoken line that promises a DM for `PLAN` gets a note pointing to
  [FULFILLMENT.md](FULFILLMENT.md). The promise is manual; no bot or tool sends
  it.

## Safety rules

- A finished script in `.agents/scripts/` is never overwritten, even with
  `--force`.
- An existing draft is skipped unless `--force` is given.
- Draft output may not be the scripts folder or inside it.
- Drafts are not publishing input. Copying a draft into `.agents/scripts/` is a
  separate, manual decision.
- No network, no Instagram connection, no video upload, no publishing.
- No invented figures: the existing ig-script figure check still gates every
  draft. Avoid unsourced `%` or `Nx` claims in new blueprints.

## Blueprints

`.agents/skills/ig-prep/blueprints.json` holds draft content keyed by idea id.
`.agents/skills/ig-prep/fact-checks/` holds one fact-check record per idea id.
Add both before running a plan with a new idea. A missing blueprint or record
is a clear error and writes nothing. Keep the blueprint aligned with the plan's
idea and formula; the validator catches drift in idea, formula, CTA and figures.

## Tests

```bash
cd .agents/skills/ig-prep
python3 -m unittest test_prep -v
```
