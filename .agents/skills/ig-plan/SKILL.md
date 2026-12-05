---
name: ig-plan
description: >-
  Turn a validated ig-trends research file into a dated 30-day Instagram
  calendar - the day, the hook, the reel concept, the posting time and the CTA
  for each one - with themes, hook formulas and asks kept far enough apart that
  the month does not repeat itself. Use when the user says "plan my month",
  "30-day content calendar", "what do I post and when", "schedule my next 30
  days", or has a research file and does not know what to make first.
---

# ig-plan

The control room. `/ig-trends` decides what is worth making; this decides which
day each idea gets, in what order, and what to say at the end of it.

It plans 30 days at a time on purpose. A week is too short to notice a theme
repeating, and a month is short enough that the user can actually hold it in
their head.

## The rule that cannot bend

**No new ideas and no new numbers.** Every Reel in the calendar is an idea from
a research file, carrying that file's evidence line. This skill never invents a
topic, a statistic, a performance figure, or a filler idea to close a gap.

If the research gives 13 usable ideas and the month has 15 slots, the month is
13 Reels long, or the user runs `/ig-trends` again. `plan.py` stops with an
error rather than pad the calendar. A made-up idea costs a real shooting day;
a made-up number costs the account.

## What it reads

| file | what it supplies |
| --- | --- |
| `.agents/research/YYYY-MM-DD-*.json` | the scored ideas and their evidence. Newest file unless the user names one |
| `~/.claude/instagram/voice.md` | the CTA keyword, the off-limits topics, the register |
| `../ig-trends/score_ideas.py` | the voice guard and the band floors, so ranking matches the research |
| `../ig-reel/hooks.json` | every `#id` in the plan has to exist there |
| `~/.claude/instagram/plan.md` | the last plan, so last month's themes do not come straight back |

If there is no research file, stop. Run `/ig-trends` first. A calendar built
without one is a list of guesses with dates on it.

## Step 1 - pick the file, and look at its date

Take the newest `*.json` in `.agents/research/`. Read `meta.researched`. If it
is more than 90 days old, say so in the receipt and offer a fresh
`/ig-trends` run before planning a month on top of it. Trends move; a stale
file is not wrong, it is just old, and the user should hear that before day 30.

Read the voice profile here too, once. It is where the CTA keyword comes from
and where the calendar could be built around something the account must not
post.

## Step 2 - build the calendar

Start on a Monday. Three Reels a week is the default because it is the cadence
the voice profile already talks about (Monday, Wednesday, Friday) and because
it leaves room to actually shoot them.

```bash
cd .agents/skills/ig-plan
python3 plan.py ../../research/2026-12-05-home-muscle-trends.json \
  --start 2026-12-07 --days 30 --reels-per-week 3 --time 19:30 \
  --out ../../plans/2026-12-07-30-day.md
```

| flag | default | what it does |
| --- | --- | --- |
| `--start` | today | first day of the window, `YYYY-MM-DD` |
| `--days` | 30 | length of the window |
| `--reels-per-week` | 3 | 2 Mon/Thu, 3 Mon/Wed/Fri, 4 Mon/Tue/Thu/Sat, 5 Mon-Fri |
| `--days-of-week` | from the above | override it, `mon,wed,fri` or full names |
| `--time` | 19:30 | the posting time written into each Reel row |
| `--theme-gap` | 2 | Reels that must pass before a theme can return |
| `--out` | none | write the markdown plan here |
| `--json` | off | the plan and checks as JSON |

The script enforces three spacing rules, and each one is a real failure mode:

- **The same theme cannot return within `--theme-gap` Reels.** This is the
  repetition guard. Ten Reels about progression is a page people unfollow,
  even when every Reel is good.
- **The same hook formula cannot run back to back.** Two `#12 The Objection`
  Reels in a row read as a template, because they are one.
- **The same CTA cannot run twice in a row.** Rotate between the PLAN keyword,
  a save, a send and a follow. Never two asks in one caption.

It also refuses to schedule an idea whose evidence names no source, or one that
trips the `/ig-trends` voice guard. Those are listed under `left out:` with the
reason, and never quietly dropped.

## Step 3 - read the checks before showing the plan

Ten checks run on the finished calendar. All ten have to pass.

| check | if it fails |
| --- | --- |
| one row per day / weekday labels | a bug in the date window, not the content. Re-run with a clean `--start` |
| reel days on cadence | `--days-of-week` disagreed with itself |
| every reel has a full brief | an idea is missing a hook or a concept. Fix the research file |
| hooks come from ig-reel | a `formula` string has no valid `#id`. Correct it to a real formula |
| sources named | an idea has no `S#` in its evidence. Drop it or run `/ig-trends` |
| no idea twice | the pool was smaller than the window. Lower `--reels-per-week` or add ideas |
| themes N posts apart | too few themes for the month. This is the one to respect: run `/ig-trends` rather than lower `--theme-gap` |
| no repeated formula / CTA back to back | only if there are fewer than two formulas or CTAs available |

Exit code is 1 when a check fails or the calendar is empty, so a wrapper
script can gate on it.

## Step 4 - hand each day to the right skill

The calendar is a brief, not a script. Each Reel row already has:

- **the hook**, spoken and on screen, from the research file
- **the concept** - one line on how to shoot it, so the day is not spent
  deciding in front of the camera
- **the formula** - pass it to `/ig-reel` so the hook gets scored
- **the CTA** - exactly one ask

So the handoff is short:

```
/ig-reel <idea title> - hook "<spoken hook>", formula <#id>, concept <concept line>
/ig-caption - job A, keyword PLAN
```

Timing stays in `/ig-reel`: the beat sheet runs at the pace in the voice
profile (170 wpm), not a default.

A stories day is not filler. It teases the next Reel with a poll, so the people
who already follow get a second look at it, and the final day collects
questions for the next `/ig-trends` run.

## Step 5 - the rhythm around the calendar

- **Reels on the calendar days.** Three a week, shot in batches if that is
  easier, posted on the day.
- **Stories on the other days.** Three to five frames, a poll or a question box.
- **20 minutes of commenting before posting, not after.** Five accounts with an
  audience worth reaching, three peers the same size, two people who could
  actually need the routine. Comment for weeks before any DM, and never pitch
  in a comment. Hand the list to `/ig-comment`.
- **The hour matters far less than the first two seconds.** Instagram will keep
  showing a Reel for days if it performs and bury a well-timed one that does
  not. If the user is tuning posting times before their hooks work, say that
  out loud instead of moving the slot again.

## Output

`--out` writes `.agents/plans/YYYY-MM-DD-30-day.md`:

1. **Header** - window, the research file it came from and its date, the rhythm.
2. **The calendar** - one block per day: date, slot, idea, hook, on-screen
   text, concept, CTA, and for Reels the evidence line it stands on.
3. **Held in reserve** - validated ideas the month did not need, so a slipped
   day has a replacement that is already scored.
4. **Checks** - the ten results, as run.

Then print the receipt:

```
PLAN READY
window:     2026-12-07 to 2027-01-05 (30 days)
slots:      13 reels, 17 story days
ideas used: 13 of 15 validated, 2 in reserve
themes:     9 across 13 reels, 2 posts apart minimum
checks:     10/10 passed
saved:      .agents/plans/2026-12-07-30-day.md
next:       /ig-reel on 2026-12-07 - #14 Boring is the program
```

## What this skill does not do

- It does not write scripts, captions, comments or DMs. It schedules the ideas
  and hands each day to `/ig-reel` and `/ig-caption`.
- It does not invent an idea, a trend or a number to fill a slot. A short
  calendar is the honest one.
- It does not post, schedule or scrape anything. The user runs the calendar.
- It does not touch `skills/`. Everything it writes goes under `.agents/`.
