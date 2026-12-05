---
name: ig-script
description: >-
  Turn one day of the ig-plan 30-day calendar into a shoot-ready Reel script -
  spoken dialogue, scene-by-scene camera and action, on-screen text, computed
  timings, edit instructions and one CTA, with the caption written and linted.
  Use when the user says "write the script for Tuesday", "script this reel",
  "what do I actually say", "make it shootable", or opens a day in
  .agents/plans/ and wants the words.
---

# ig-script

The shooting day. `/ig-plan` decided which idea gets which date; `/ig-reel`
owns the shape and the hook formulas; `/ig-caption` owns the caption. This takes
one calendar row and turns it into something that can be filmed without a
second decision.

## The rule that cannot bend

**Nothing that Marcus has not said, done or sourced.** Three separate things
count as inventing, and all three are checked:

- **No invented experience or results.** No clients, students, transformations,
  personal experiments, "when I started out". Read the proof section of the
  voice profile; it is empty, so every example stays second person: you, your
  week, your living room.
- **No invented research.** A figure in the dialogue has to be in the calendar's
  evidence line for that day, or it does not go in. `script.py` fails the script
  if a percentage or an "Nx" claim is not in the evidence.
- **No new idea.** The script is the scheduled idea, with the scheduled hook
  formula. If the hook needs rewriting, it gets rewritten inside the same idea
  and formula, and the change is written down in the receipt.

If a scene needs a story, a number or a result that is not in the calendar or
the voice profile, leave `{{your story}}` or `{{your number}}` and ask. A Reel
with a hole in it is fixable; a made-up credential is not.

## What it reads

| file | what it supplies |
| --- | --- |
| `.agents/plans/YYYY-MM-DD-30-day.md` | the day: idea, hook, on-screen line, concept, CTA, evidence |
| `~/.claude/instagram/voice.md` | the pace (170 wpm), the register, what is off limits |
| `../ig-reel/hooks.json` and `hookscore.py` | the formula and the hook score |
| `../ig-trends/score_ideas.py` | the voice guard, so a forbidden claim is caught here too |
| `../ig-caption/caption.py` | the caption linter, run on the caption this skill writes |

If there is no plan, run `/ig-plan` first. There is no such thing as a script
for an idea nobody scheduled.

## Step 1 - pick the day

```bash
cd .agents/skills/ig-script
python3 script.py --plan ../../plans/2026-12-07-30-day.md --list
python3 script.py --plan ../../plans/2026-12-07-30-day.md --day 2026-12-07
```

`--list` prints every Reel day in order. `--day` prints that day's brief as
JSON: the idea id, the formula, the calendar hook, the on-screen line, the
concept, the CTA and the evidence line.

Write the date down. Everything after this is checked against that row.

## Step 2 - score the hook before writing a scene

Run the calendar's spoken hook through the scorer:

```bash
python3 ../ig-reel/hookscore.py --hook "Your program is supposed to be boring."
```

- **50 or over**: use the calendar hook as written.
- **Under 50**: you do not have a hook yet, and the calendar only had a line.
  Write two or three alternatives on the same idea and the same formula, score
  them, and use the best one. Record what changed and both scores in
  `hook_note`. Keep the calendar's on-screen card if it still fits.

Under 50 is not a style note. It means the first two seconds will not hold, and
the rest of the script cannot fix that.

## Step 3 - write the scenes

One scene is one beat: a camera direction, what happens, the spoken line, the
on-screen card, and the edit note. Aim for 8 to 10 scenes and 85 to 90 words for
a 30-second Reel at 170 wpm - the script computes the real length from the words,
so write it and let the tool tell you.

- **Camera**: framing, height, movement, where the phone is. "MCU to camera,
  phone on a shelf at chest height" is a direction. "Nice shot" is not.
- **Action**: what the body does on the line: the tap, the shrug, the rep.
- **Spoken**: short sentences, contractions, numbers said out loud, one idea per
  line. No greeting, no "in this video", no "stop scrolling".
- **On screen**: six words or fewer, read at arm's length. The hook card is up
  at frame one.
- **Edit**: what happens at the cut - hard cut, jump cut, hold on the bottom of
  the rep.

Keep the format the voice profile describes: face visible, to camera, one room,
no equipment beyond what the routine uses. A demo shot is fine mid-Reel; a whole
Reel of hands is not this account's format.

The scene file is JSON:

```json
{
  "date": "2026-12-07",
  "idea_id": 14,
  "formula": "#22 Contrarian Flip",
  "target_seconds": 30,
  "pace_wpm": 170,
  "hook_note": "",
  "scenes": [
    {"camera": "...", "action": "...", "spoken": "...",
     "on_screen": "...", "edit": "...", "hold": 0.2}
  ]
}
```

`hold` is extra seconds on a silent beat, such as the frame after the hook. Leave
it out unless the scene needs air.

## Step 4 - run it, and fix what fails

```bash
python3 script.py --plan ../../plans/2026-12-07-30-day.md \
  --scenes ../../scripts/2026-12-07-boring-is-the-program.json \
  --caption ../../scripts/2026-12-07-boring-is-the-program.caption.txt \
  --out ../../scripts/2026-12-07-boring-is-the-program.md
```

Sixteen checks. Exit code 1 if any fails, so it can gate a pipeline.

| check | what it means when it fails |
| --- | --- |
| day is in the calendar | the date is not a Reel day. Check `--list` |
| same idea and formula as the calendar | the script drifted onto another idea. Put it back or re-plan |
| CTA matches the calendar | the closing line is not the scheduled ask |
| one ask only | two calls to action. Cut one; two asks is none |
| hook scores 50+ | the hook still is not a hook. Rewrite it |
| hook lands inside 3s | too many words before the first cut point |
| no scene over 4s | one idea is being held too long. Split the scene or cut words |
| length in range / near target | 15-45s, and within 3s of the target |
| voice guard clean | a forbidden claim: body shaming, medical, invented history, fake engagement |
| no figure without a source | a % or "Nx" that is not in the calendar evidence |
| on-screen cards 6 words or fewer | a card that cannot be read at arm's length |
| every scene has camera / spoken | an unfilmable scene, or a silent gap nobody planned |
| caption lints READY | `caption.py` returned REVIEW. Read its warnings, fix the caption |

Do not lower a check to make a script pass. The checks are the reason the script
is shootable.

## Step 5 - the caption

Write it with `/ig-caption` in its Job A mode: the Reel already carries the hook,
so line one is the ask, plainly, and the body carries the search terms. One ask,
keyword from the voice profile, no link, up to five specific hashtags.

Then lint it in the same run with `--caption`, which calls `caption.py` and fails
the script if the caption comes back REVIEW. A caption warning is a real warning:
"nothing checkable before the tap" means the first 125 characters are flat.

## Step 6 - hand it over

The rendered `.md` is the shooting document: header, scene by scene with
timecodes, the edit list, the caption, and the checks. Print the receipt:

```
SCRIPT READY
day:        2026-12-07 19:30  ·  REEL #14 Boring is the program
formula:    #22 Contrarian Flip  ·  hook 77.8 STRONG
hook note:  calendar line scored 28.2 WEAK, rewritten - same idea, same formula
length:     30.9s across 10 scenes at 170 wpm (voice.md)
on-screen:  10 cards, longest 6 words
asks:       1
caption:    exit 0 - VERDICT  READY
checks:     16/16 passed
saved:      .agents/scripts/2026-12-07-boring-is-the-program.md
```

Then stop. Nothing is posted, scheduled or uploaded. The user films it.

## Files it writes

- `.agents/scripts/YYYY-MM-DD-<slug>.json` - the scenes, so a retake or a trim
  starts from data, not from the markdown.
- `.agents/scripts/YYYY-MM-DD-<slug>.caption.txt` - the caption, so `caption.py`
  can lint it on its own later.
- `.agents/scripts/YYYY-MM-DD-<slug>.md` - the shoot document.

It does not touch `skills/`, and it does not touch the plan.

## What this skill does not do

- It does not choose the idea or the date. That is `/ig-plan`, from `/ig-trends`.
- It does not invent a line, a number, a client or a result to fill a scene.
- It does not post, schedule, upload or send anything.
- It does not shoot it. Camera directions are instructions for the user.
