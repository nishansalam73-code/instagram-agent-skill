---
name: ig-trends
description: >-
  Research what is working in fitness content right now and turn it into Reel
  ideas scored for this account - topics, recurring questions, content gaps,
  public Reel examples, hooks and 15 ranked ideas. Use when the user says
  "what's trending", "find me ideas", "what should I make next", "research my
  niche", or wants a trend report saved to .agents/research/.
---

# ig-trends

The research desk. It answers one question: **what should this account make
next, and why now?** It does not write scripts — that is `/ig-reel`. It hands
`/ig-reel` and `/ig-plan` a ranked, sourced list.

Everything in this skill is a claim with a date on it. A trend report with no
source is a horoscope.

## The one rule that cannot bend

**Never invent a number.** No view counts, no engagement rates, no "posts like
this get 300% more reach" unless the exact figure came from a page you can link,
and the link and its date are in the report. Nothing from memory, nothing
rounded up, nothing averaged across sources to make a neat sentence.

If a source gives a number, quote it and link it. If it does not, say what the
source says it observed, without a figure. If nothing is available, write "no
public figure found" and move on. A missing statistic costs one line. A made-up
one costs the account its credibility, and it is the one error nobody can
un-publish.

This applies to Reels too: **no view counts for individual Instagram posts**
unless the count is visible on a page you actually loaded. Instagram puts most
of that behind a login, so the honest answer is usually "not available".

## Read the voice profile first

Read `~/.claude/instagram/voice.md` before scoring anything. Research can find
a trend the account must not touch:

- **Off limits** — before/after photos and body shaming are out. A trend built
  on physique reveals (research says they perform, see below) is not available
  to this account, so do not rank it.
- **Claims** — no medical claims. Drop any idea that promises to fix pain, cure
  anything or replace a doctor.
- **No invented history** — Marcus has no clients, students or results written
  down. Ideas that need a personal transformation story get `{{your story}}` and
  are marked `profile_ok: false` until he supplies one.
- **Format** — to camera, face visible, one location, no equipment. A "no face,
  hands only" format may be what the data likes; if the profile says face on
  camera, recommend it only as a deliberate exception and say so out loud.
- **Ask** — the keyword is PLAN, said on camera and in the caption.

If the file is missing, say so in the receipt and score on the niche alone.

## Step 1 - Research, from pages you can actually open

Use public, accessible sources. In order of usefulness:

| source type | what it gives | how to treat it |
| --- | --- | --- |
| Platform/industry reports | format and length shifts, category growth | strongest, quote the figure and the sample size |
| Creator-tool blogs with stated samples | hook types, breakouts, sample dates | usable if it says how many videos and over what window |
| Search-trend reports (e.g. annual gym surveys) | rising and falling search interest | quote the percentage and the report date |
| Public forums (Reddit, Quora) | the questions people actually type | use for question mining, never as evidence of size |
| Public Reel pages | hooks, captions, formats | analysis only, see step 3 |

Run several queries, not one. Cover: the niche ("home workout", "beginner
fitness", "bodyweight", "no equipment"), the format ("Reel hooks", "fitness
Reels"), and the audience ("beginner questions", "starting at home").

For every source record: **URL, publisher, publication or update date, and what
exactly it supports**. If a page has no date, say "undated" rather than guessing
one. Do not cite a page you did not read.

## Step 2 - Turn research into four lists

- **Topics rising.** What the audience and the platforms are moving toward.
- **Topics falling.** What is cooling off, so the account does not chase last
  year's format.
- **Recurring questions.** The same question in different words across forums
  and comments. These are the safest ideas in the file, because the demand is
  already typed out.
- **Content gaps.** What the trend data rewards that nobody in this niche is
  serving for a beginner with no equipment. A gap is only real if you can name
  both sides: the demand, and the absence.

## Step 3 - Public Reel examples, only when available

Analyse examples when you can load the page without an account:

- Record the URL, the account, the date you looked, and the hook verbatim.
- Note the **structure** (POV, demo, list, myth, story), the on-screen text, the
  length if shown, and why the opening works.
- If views or likes are visible, quote them with the date. If they are not, write
  "engagement not visible" — do not estimate, do not infer from follower count,
  and never present an aggregator's number as the post's own.

Instagram blocks most logged-out post views. When that happens, say so plainly
in the report ("Reel examples: not available, login wall on 5 December 2026"),
and fall back to hook analysis from public writing about the niche. Do not
fabricate "example reels" to fill the section.

## Step 4 - Fifteen ideas, each with a hook

Each idea gets, in one row or block:

- the **idea** as an angle, not a topic ("the rep where your form breaks is the
  rep that counts" is an angle; "push-ups" is a topic)
- a **spoken hook** and an **on-screen line**, six words or fewer on screen
- the **hook formula id** from `../ig-reel/hooks.json`, so `/ig-reel` can score it
- the **evidence** — the trend, question or gap it answers, with the source number

Fifteen is the target. If the research only supports eleven honest ideas, deliver
eleven and say why; padding to a round number with unsourced guesses is how a
research file becomes fiction.

## Step 5 - Score every idea

Three axes, 1 to 10 each, with the reason written down. The score is only worth
anything if the reason is checkable.

| axis | the question | 9-10 looks like |
| --- | --- | --- |
| **Relevance** | does this audience already care? | it answers a question they type, in their words |
| **Originality** | is anyone in this niche saying it this way? | the angle is not in the first page of search results |
| **Potential** | can it hold 30 seconds and earn a save or send? | a concrete mechanism, a demonstration, a checkable claim |

Total = relevance × 0.4 + originality × 0.3 + potential × 0.3.
Bands: **STRONG** 8.0+, **GOOD** 7.0+, **MAYBE** 6.0+, **WEAK** below 6.

Run the scorer rather than doing the arithmetic by hand:

```bash
python3 score_ideas.py ideas.json
python3 score_ideas.py ideas.json --top 5 --json
```

`score_ideas.py` also runs a **profile guard** over the idea's own words —
title, spoken hook and on-screen line, never the evidence — and flags
before/after framing, body shaming, medical claims, invented history ("my
client", "I lost", "when I started out") and fabricated engagement figures.
The patterns match the forbidden use, not the bare word, so "body fat", "rest
days heal you" and "treat your sets like appointments" pass. An idea that trips
the guard is marked `profile_clean: false` (or `profile_ok: false` if you set it
by hand) and is excluded from the voice picks even if it scores well. Fix the
idea or drop it; do not lower the score to hide it.

## Step 6 - Five that fit this voice

Pick five from the ranked list that Marcus can actually say, in his register:
short sentences, one idea per line, numbers said out loud, one dry joke at most,
to camera, no equipment, no body talk, no medical claim. For each, say why it
fits — the position it carries (no gym needed / effort over gear / consistency
beats optimisation) and the hook formula to shoot it with.

Voice fit is a separate judgement from the score, and it can override it. A
STRONG idea that needs a transformation photo is not available. Say that in the
report instead of quietly dropping it.

## Output

Save to `.agents/research/` as `YYYY-MM-DD-<slug>.md`, with the ideas JSON
beside it as `YYYY-MM-DD-<slug>.json` so the scores can be re-run. Sections:

1. **Scope and method** — niche, queries run, date, what was and was not
   accessible.
2. **Sources** — numbered list, each with URL, publisher, date, and the exact
   claim it supports.
3. **Trends rising / falling.**
4. **Recurring questions**, with a link per question.
5. **Content gaps**, each naming the demand and the absence.
6. **Public Reel examples**, or an explicit note that none were accessible.
7. **Strong hooks and why they work**, tied to the source data, not to taste.
8. **The 15 ideas, scored** — the scorer's table, copied as run.
9. **Top 5 for this voice.**
10. **Receipt.**

```
TRENDS READY
niche:      home workouts, beginner muscle, no equipment
sources:    9 opened, all dated, 0 unlinked claims
reels:      examples not accessible (login wall), hook analysis from public writing
ideas:      15 scored, 15 profile-clean, 4 flagged by the guard
top:        8.7  #7  "The rep where your form breaks"
voice 5:    #7, #2, #11, #4, #13
saved:      .agents/research/2026-12-05-home-muscle-trends.md
next:       /ig-reel on the top pick
```

## What this skill does not do

- It does not write the script, the caption or the DM. Hand the winner to
  `/ig-reel` and `/ig-caption`.
- It does not claim a trend is real because two blogs agree. Two blogs citing
  each other is one source.
- It does not post, schedule or scrape anything behind a login.
- It does not touch `skills/`. All output goes under `.agents/`.
