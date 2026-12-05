# Reel: Build muscle at home as a beginner (30s)

**Idea:** How to build muscle at home as a beginner without spending money.
**Format:** 1080x1920, 9:16, one location (a floor and a wall), no equipment.
**Length:** 29.5s · 81 spoken words · 165 wpm · 13 beats, one card per beat.
**Built with:** `ig-reel` (`hooks.json`, `hookscore.py`, `beats.py`) and `ig-human` (`detect.py`).

Numbers below are from the actual tool runs against this exact script, so re-running
`beats.py` on the script section reproduces the same timecodes.

---

## 1. Hooks (3 formulas, scored)

All three are spoken lines. The on-screen version is written separately because it
is read before it is heard.

| # | Formula | Spoken line | On-screen | Score |
|---|---------|-------------|-----------|-------|
| 1 | **#2 Negative Command** | "Stop doing 100 pushups a day." | STOP DOING 100 PUSHUPS | **80.2 STRONG** |
| 2 | #20 Permission | "You don't need a gym membership to build muscle at home." | NO GYM NEEDED | 48.6 WEAK |
| 3 | #7 Wrong Way Right Way | "You're training hard every week and still not growing." | HARD WORK, NO GROWTH | 48.6 WEAK |

Ranking came from `hookscore.py` (weakest property caps the score):

```
->  80.2 STRONG  Stop doing 100 pushups a day.          weakest: STAKES (70)
    48.6 WEAK    You don't need a gym membership ...    weakest: SPECIFICITY (15)
    48.6 WEAK    You're training hard every week ...    weakest: SPECIFICITY (15)
```

**Shot with #1.** It is 6 words / ~2.2s, carries a hard number, and the negation
("Stop") lands on word one. Hooks 2 and 3 are honest alternatives but both have
nothing checkable in them, which is exactly what the scorer punishes — if you use
one, put a number in it first and rescore.

Hook #1 detail: 6 words, 2.2s, LENGTH 100, SPECIFICITY 100, STAKES 70,
FRONTLOAD 100, ADDRESS 90 (imperative opener), no dealbreakers.

---

## 2. Spoken script

Say it at roughly 165 wpm. Contractions stay in. No greeting, no intro.

```
Stop doing 100 pushups a day.
That's not training.
You need 4 moves, a floor, and 20 minutes.
No gym.
Muscle grows from hard sets, not from endless easy reps.
So stop each set about 2 reps before you actually fail.
3 sets of each.
That's 12 hard sets a session, plenty at the start.
Protein at every meal.
Sleep 7 hours.
Then add one rep every week.
Same 4 moves. One more rep.
Not a hundred pushups. Just one more.
```

The four moves are deliberately unnamed — name your own four (e.g. push-up,
split squat, row with a bag, glute bridge) or replace line 3 with them. Keep the
"4 moves / floor / 20 minutes" rhythm either way.

---

## 3. Timed beat sheet

From `python3 beats.py script.txt --target 30` — 81 words, 29.45s at 165 wpm,
target 30s, **no flags** (no hook over 3s, no beat over 4s, no abstract run, loop present).

| # | In | Dur | Role | Line |
|---|-----|-----|------|------|
| 1 | 00:00.0 | 2.2s | HOOK | Stop doing 100 pushups a day. |
| 2 | 00:02.2 | 1.1s |  | That's not training. |
| 3 | 00:03.3 | 3.3s |  | You need 4 moves, a floor, and 20 minutes. |
| 4 | 00:06.5 | 0.7s |  | No gym. |
| 5 | 00:07.3 | 3.6s |  | Muscle grows from hard sets, not from endless easy reps. |
| 6 | 00:10.9 | 4.0s | MID | So stop each set about 2 reps before you actually fail. |
| 7 | 00:14.9 | 1.4s |  | 3 sets of each. |
| 8 | 00:16.4 | 3.6s |  | That's 12 hard sets a session, plenty at the start. |
| 9 | 00:20.0 | 1.4s |  | Protein at every meal. |
| 10 | 00:21.4 | 1.1s |  | Sleep 7 hours. |
| 11 | 00:22.6 | 2.2s |  | Then add one rep every week. |
| 12 | 00:24.7 | 2.2s |  | Same 4 moves. One more rep. |
| 13 | 00:26.9 | 2.5s | CTA | Not a hundred pushups. Just one more. |

Beat notes from the tool:

- Loops: the last beat repeats "pushups" from the hook — second watches are free reach.
- Length is on target (29.5s against 30s).
- Beat 6 sits exactly at the 4.0s ceiling. If you shoot it slower, cut the word
  "actually" or change the frame inside the line.

Estimated timecodes, not measured ones — retime after you record.

---

## 4. On-screen text with timings

13 cards, six words or fewer, hook card up at frame 1. Keep every card inside the
safe zone on 1080x1920: nothing above y=230, nothing below y=1440, right 230px clear.

| Card | In | Out | Text |
|------|-----|-----|------|
| 1 | 00:00.0 | 00:02.2 | **STOP DOING 100 PUSHUPS** |
| 2 | 00:02.2 | 00:03.3 | NOT TRAINING |
| 3 | 00:03.3 | 00:06.5 | 4 MOVES · FLOOR · 20 MIN |
| 4 | 00:06.5 | 00:07.3 | NO GYM |
| 5 | 00:07.3 | 00:10.9 | HARD SETS, NOT EASY REPS |
| 6 | 00:10.9 | 00:14.9 | 2 REPS BEFORE FAILURE |
| 7 | 00:14.9 | 00:16.4 | 3 SETS EACH |
| 8 | 00:16.4 | 00:20.0 | 12 HARD SETS A SESSION |
| 9 | 00:20.0 | 00:21.4 | PROTEIN EVERY MEAL |
| 10 | 00:21.4 | 00:22.6 | SLEEP 7 HOURS |
| 11 | 00:22.6 | 00:24.7 | ADD ONE REP WEEKLY |
| 12 | 00:24.7 | 00:26.9 | SAME 4 MOVES |
| 13 | 00:26.9 | 00:29.5 | ONE MORE REP |

Style: one heavy sans, white with a 2px dark stroke or sitting on a solid bar, so it
holds up over a bright room. Card 1 is the only card at hook size (about 1/10 of
frame height); the rest stay smaller and centred. Burn in captions for the body —
most people watch muted first.

---

## 5. Shot list

One location, natural light, phone at chest height. Frame changes on **every** beat,
because a static frame is where people leave.

| Beat | Shot | Camera / framing | Edit |
|------|------|------------------|------|
| 1 | Hook: mid-shot, already moving down into a push-up as you speak | Static tripod, low angle (floor level), you entering frame | Hard cut in on the first word; no fade, no black |
| 2 | Your hand flat on the floor, fingers spread | Top-down macro, 15cm away | Cut on "training"; card 2 lands with the cut |
| 3 | Wide of the empty floor + a timer on the ground | Wide static, whole body, lots of negative space | Speed-ramp as you lay the timer down; show "20:00" |
| 4 | Pan across the empty room — no rack, no bench | Handheld, slow 90° pan | One whip-pan out on "gym" |
| 5 | Close-up: last hard rep, face tense, slow grind | 45° close on arms/chest, shallow depth of field | Contrast cut: slow grind, then a fast rep montage on "endless easy reps" |
| 6 | Overhead of you racking out 2 reps before failure | Top-down on the floor, hands visible | Freeze-frame at the last rep + small arrow "stop here" |
| 7 | Three quick cuts: set 1, set 2, set 3 | Same 45° close, three different angles (front, side, low) | Three snappy cuts on the count, one per set |
| 8 | Wide: calendar/tally marks or notes app showing 12 | Over-the-shoulder, screen legible | Screen-recording insert or paper tally, cut on "12" |
| 9 | Plate of simple food, eggs or beans and rice | Top-down food shot, warm light | Cut on "protein"; keep it under 1.5s |
| 10 | Phone alarm reading 7:00, or dark room, curtains shut | Close-up on the screen, then the dark room | Cut on "hours"; kill the music for half a beat |
| 11 | Same push-up, one extra rep, small notebook with "5 → 6" | Low angle matching beat 1 exactly | Match cut to beat 1's framing — this is the payoff |
| 12 | Split-screen or quick A/B: "same 4 moves" / "+1 rep" | Static, centred | Text-only frame is fine here, it resets the eye |
| 13 | Final rep, then you drop and look at camera | Same low angle as beat 1 | Hold 0.5s on the look, hard cut to frame 1 for the loop |

**Editing ideas**

- No music intro. Track starts on frame 1 at full level.
- Cuts land on the word, not between words: the card and the picture change together.
- Keep the last frame visually identical to the first so the loop reads as one take.
- One ask, not three: "save this" or "follow for week 2". Nothing else.
- Sound: your voice, room tone, and one low percussive bed. No whooshes on every cut.

---

## 6. Receipt

```
REEL READY
hook:       #2 Negative Command, scored 80.2 STRONG
length:     29.5s across 13 beats at 165 wpm
on-screen:  13 cards
humanizer:  0 artefacts stripped, human score 77.1 PASS
caption:    run /ig-caption next
```

Humanizer detail (`detect.py`): BURSTINESS 62.8, SPECIFICITY 100, SLOP DENSITY 100,
FINGERPRINT 100, VOICE 70.7 — overall 77.1 PASS. Burstiness is the only soft spot
(0.52 variation against a 0.55 target), so if you rewrite a line, vary the sentence
lengths rather than adding new material.

---

## 7. Caption

**Job A** — the reel carries the hook, so the caption does the ask, the context and
the search terms. Line one is the ask; it is not a second hook.

```
Save this: 4 moves, 20 minutes, no gym.

You can build muscle at home as a beginner with a floor and 4 moves. No equipment, nothing to buy.

The bit beginners get wrong is effort, not gear. Stop each set 2 reps before you fail. 3 sets of each move. That's 12 hard sets a session, and that's plenty for your first months.

Protein at every meal. Sleep 7 hours. Then add 1 rep every week. Same 4 moves, 1 more rep.

If you don't know where to start: push-up, split squat, row with a bag, glute bridge. That's a full home workout with no equipment, and it's free.

#homeworkout #buildmuscle #beginnerworkout
```

- **Ask:** one — save it. It is the first line, inside the 125-character window.
- **Search terms:** "build muscle at home" (line 3), "home workout" (line 6),
  "no equipment" (lines 3 and 6) — written as phrases a person would type, not tags.
- **Hashtags:** 3, all topic labels, below the fold. Instagram caps tags at five
  per post since 18 December 2025, and `#fyp` / `#viral` do nothing.

```
CAPTION READY
job:        A - the reel carries the hook
visible:    first line 39 chars, whole; the feed cuts after "No equipment"
ask:        one, save this
hashtags:   3
search:     "build muscle at home" line 3, "home workout" line 6, "no equipment" lines 3 and 6
linter:     READY (604 of 2200 chars, 0 FAIL, 0 WARN)
humanizer:  77.8 PASS
```

Nothing is posted. Paste it into the caption field when you upload the reel.
