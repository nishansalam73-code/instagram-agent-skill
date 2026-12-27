# PR #4 owner sign-off

**Prepared:** 2026-12-27  
**Branch:** `feat/offline-reel-prep`  
**Code reviewed:** `82ec3e8`  
**PR:** https://github.com/nishansalam73-code/instagram-agent-skill/pull/4

This sign-off covers the 10 draft Reels in `.agents/drafts/`. The three finished scripts in `.agents/scripts/` (#14, #7 and #1) are archive-only and unchanged.

No draft is approved yet. All 10 drafts and all 10 fact-check records still have status `pending`. No live publishing is enabled or was run. PR #4 is not merged.

## Current state

- All 10 drafts pass script validation: **16/16 checks, caption READY, 0 failures**.
- Plan hooks, on-screen cards, CTAs, story teases and evidence match the revised drafts. The plan now runs from 2026-12-07 to 2027-01-19 (extended). The header records the 2026-12-27 reschedule and the archive-only Reels.
- The starter routine is the same in the four routine drafts, `voice.md` and `FULFILLMENT.md`: push-up, split squat, table row, glute bridge. Start with 2 sets each and 2 days a week. Build to 3 sets and 3 days when ready. The routine stays in public content where the caption gives it, such as #9.
- The manual PLAN DM promise is removed from #5 and #9. Their captions, spoken lines, plan CTAs and fact-check records now ask for a comment without promising a DM or personal follow-up. No daily DM staffing is needed for these two Reels. Their on-screen text remains `COMMENT PLAN`. Their story teasers use only a poll and had no DM promise.
- The `voice.md` wording conflict is resolved. Both copies say no gym or bought equipment, and that the table row needs a sturdy table. Both copies also no longer say the starter routine goes out by DM. They say the routine is free in public posts and stays in public content where the caption gives it. The two copies are byte-identical. The three finished scripts are unchanged.
- No active draft Reel is overdue as of 2026-12-27. All 10 draft Reels are **upcoming**:
  - **Rescheduled from overdue dates:** #2 (2027-01-06), #15 (2027-01-08), #3 (2027-01-11), #4 (2027-01-13), #10 (2027-01-15), #5 (2027-01-18).
  - **Kept on existing dates:** #6 (2026-12-28), #8 (2026-12-30), #13 (2027-01-01), #9 (2027-01-04).
- Finished scripts #14, #7 and #1 are marked **archive-only** in this sign-off and in the plan. Their files were not changed. Do not film or post them as current content.

## Decisions recorded before filming or publishing

### 1. Resolved: six overdue Reels rescheduled

**Resolved 2026-12-27.** All six overdue Reels moved to new dates. The four upcoming Reels keep their existing dates. The plan now runs from 2026-12-07 to 2027-01-19. Story teasers moved with their Reels. The moved drafts were regenerated under the new dates. Captions pass checks and needed no date text changes.

| Reel | Old date | New date | Weekday |
| --- | --- | --- | --- |
| #2 | 2026-12-09 | 2027-01-06 | Wed |
| #15 | 2026-12-11 | 2027-01-08 | Fri |
| #3 | 2026-12-14 | 2027-01-11 | Mon |
| #4 | 2026-12-16 | 2027-01-13 | Wed |
| #10 | 2026-12-23 | 2027-01-15 | Fri |
| #5 | 2026-12-25 | 2027-01-18 | Mon |

**Kept on existing dates:** #6 (2026-12-28), #8 (2026-12-30), #13 (2027-01-01), #9 (2027-01-04).

**Evidence:** `prep.py --list --today 2026-12-27` shows 13 Reels: 3 archive-only finished scripts and 10 drafts. All 10 drafts are upcoming, with 0 overdue and 0 today. The moved story teasers are #2 on 2027-01-05, #15 on 2027-01-07, #3 on 2027-01-09 and 2027-01-10, #4 on 2027-01-12, #10 on 2027-01-14, and #5 on 2027-01-17. The collect-questions story moved to 2027-01-19.

**Recommendation:** Keep these dates. Do not post late. Nothing was scheduled or published through Instagram.

Decision: `[x]` Reschedule. New dates recorded above.

### 2. Resolved: manual PLAN DM promise removed from #5 and #9

**Resolved 2026-12-27.** #5 and #9 no longer promise a DM or personal follow-up. Their captions and spoken lines now ask for a comment, like #4. The plan CTAs, fact-check records and draft files match. The 4-move starter routine stays in public content where the caption gives it, such as #9. No daily manual DM staffing is needed for #5 or #9.

**Evidence:** #5 and #9 captions and spoken lines now say `Comment PLAN for the 4-move starter routine.` and `Comment PLAN for the four-move starter.` The on-screen text is `COMMENT PLAN`, with no DM promise. The story teasers are poll-only. `prep.py` no longer prints the manual DM note for any draft. `FULFILLMENT.md` still covers the old finished script #14, which was not changed.

**Recommendation:** Do not add a DM promise to #5 or #9. If you later staff the manual workflow, use `FULFILLMENT.md`. Do not use the old finished scripts as current DM copy; see decision 4.

### 3. Resolved: voice wording for bought equipment and the sturdy table

**Resolved 2026-12-27.** Both `.agents/voice.md` and `~/.claude/instagram/voice.md` now say "no gym or bought equipment" and that the table row needs a sturdy table. Both copies also no longer say the starter routine goes out by DM. They now say the routine is free in public posts and stays in public content where the caption gives it. The two copies are byte-identical. The earlier conflict with the table row and the DM wording is closed.

**Evidence:** The old profile text said "no gym and no equipment" and "A floor, four moves and 20 minutes is enough." The current profile has none of those lines, and a byte comparison of the two copies passes. The starter routine includes a table row, and `FULFILLMENT.md` says to use a sturdy, heavy table. The voice sample `.agents/reels/home-muscle-beginner-30s.md` still shows the older bag row, 3 sets and 3 days. It is archive-only; see decision 4.

### 4. Resolved: finished scripts #14, #7 and #1 are archive-only

**Resolved 2026-12-27.** Finished scripts #14, #7 and #1 are archive-only. Their contents were not changed. The old voice sample `.agents/reels/home-muscle-beginner-30s.md` is also archive-only.

**Evidence:** The plan marks #14, #7 and #1 with **Archive-only.** `git diff -- .agents/scripts` is empty, so all three finished scripts are unchanged. The scripts still show the older bag row, 3-set routine and PLAN DM CTA.

**Recommendation:** Do not film or post #14, #7 or #1 as current content. Do not use the old sample for current routine instructions. Use the 10 draft Reels only after owner approval and fact-check sign-off.

Decision: `[x]` Mark old sample and finished scripts #14, #7 and #1 as archive-only

## Draft-by-draft approval list

Each item below is still `fact_check: pending`. The recommendation is a suggested decision, not an approval.

| Draft | Issue needing owner approval | Evidence | Recommendation |
| --- | --- | --- | --- |
| **#2** 2027-01-06 | 3-second lowering, 1-second pause and close-grip push-up are coaching cues. They need a form check. | `TEMPO-2021`: controlled tempo is supported, but no single tempo is best. `S12`: later weeks use 3-4 seconds; beginner tempo is 2-1-2-0. Record note: check wrist and shoulder comfort. | Approve as optional cues, not rules. Keep "try" and check close-grip push-up and split-squat form on camera. |
| **#15** 2027-01-08 | Table row setup and form. "Push-ups and squats are common at home" is a broad statement. | `S13`: use a solid, heavy table that will not tip; test it before the first set. `S12`: rows train the upper back and biceps. `S11` is one forum post, not population data; the record calls the "common at home" line opinion. | Check the table, grip and row form on camera. Approve "common at home" as a casual opinion, or change it to "easy to do at home" before filming. Do not revive posture or bag-row lines. |
| **#3** 2027-01-11 | Table row safety. "Monday and Thursday" is a schedule suggestion. | `S13`: sturdy table and table rows for the back and biceps. `ACSM-2026` and `NHS-STRENGTH`: at least 2 days a week. Record marks the weekday choice as opinion. | Approve the weekday suggestion. Show a stable table setup. Keep "No gym. No weights." Do not claim "no equipment." |
| **#4** 2027-01-13 | "If rep 8 feels easy, do two more" is only partly supported and can sound like a fixed rule. Push-up and split-squat form need a check. DM promise is removed. | `ACSM-2026` and `S13`: stop about 2-3 reps before failure; failure is not required. Record calls rep 8 a teaching example, not a rule. Record says DM promise removed. | Approve only as an example. Keep "stop with two reps left" and clean form. Do not reinstate a DM promise unless you can staff it. |
| **#10** 2027-01-15 | The 15-minute label needs a real timing check with 4 moves, 2 sets each and rest. "Not a warm-up" is only partly supported. | `S4`: 45.1% of new workouts are under 15 minutes; this is usage data, not proof that 15 minutes is enough. `S12`: a 15-minute circuit is a short-session option when time is short. Record open check: time two sets of each move on camera. | Time the full session with rest on camera. If it runs over 15 minutes, change the label or format before posting. Keep the "short session" wording. Check the table setup. |
| **#5** 2027-01-18 | Rear-foot-elevated split squat on a chair; knee, foot and balance check; 1-second bottom pause; "easy squats may mean your legs adapted". | `S13`: rear-foot-elevated split squat is a harder variation; sturdy table and chair safety. `S12`: keep the kneecap in line with the second and third toes; 1-second pause is a beginner tempo cue. Record says "easy" can also come from short range or low effort. Record says the DM promise is removed. | Approve after checking the chair does not slide and the knee and foot stay aligned. Keep "may." Confirm the pause is comfortable. Rescheduled to 2027-01-18. No DM staffing is needed. |
| **#6** 2026-12-28 | "Home training is not the easy option" is an opinion. Table row safety. "No machine counts here" describes the demo. | `S5`: rising gym anxiety drives at-home demand; bodyweight and bands can deliver results; it does not compare home and gym difficulty. Record calls the "not easy" line opinion. | Approve only as opinion in delivery. Do not claim home training is harder than gym training. Check the table setup. |
| **#8** 2026-12-30 | No gram target or body-weight dose is given. S12's protein number conflicts with the primary source. | `ISSN-2017`: 1.4-2.0 g/kg/day for most exercising people; spread protein across the day about every 3-4 hours; food and supplements can both supply protein. `S12` says 1.6-2.2 g/kg/day, which does not match the ISSN range. The draft gives no numbers. | Approve the general food-first wording with no gram target and no medical advice. If you want to add a number later, check the primary ISSN source and keep it general. |
| **#13** 2027-01-01 | "If it isn't written, you can't check it" is a practical tip, not a proven rule. Notebook and phone notes need a privacy check. | `S13`: write down every set; the source states the stronger "cannot progress" line, but no primary guideline was found for that exact claim. Record keeps the softer wording. | Approve the softer tracking tip. Show notebook and phone notes clearly, with no personal data, handles or private details on screen. |
| **#9** 2027-01-04 | Table row safety. The DM promise is removed. | `NHS-STRENGTH` and `MERCK-WALKING`: walking is aerobic, not strength training; even vigorous walking has little strengthening effect unless the person is very deconditioned. `S13`: sturdy table, 2 sets and 2 days, build to 3 sets and 3 days. Record says the DM promise is removed and the starter routine stays in the public caption. | Approve the walking and routine wording. Check the table setup. No DM staffing is needed. |

## Source key

- **ACSM-2026** - American College of Sports Medicine, *Resistance Training Prescription for Muscle Function, Hypertrophy, and Physical Performance in Healthy Adults: An Overview of Reviews*, Apr 2026. https://journals.lww.com/acsm-msse/fulltext/2026/04000/american_college_of_sports_medicine_position.21.aspx
- **NHS-STRENGTH** - NHS, *How to improve your strength and flexibility*, last reviewed 21 Jul 2026. https://www.nhs.uk/live-well/exercise/how-to-improve-strength-flexibility
- **MERCK-WALKING** - Merck Manual Consumer Version, *Choosing the Right Exercise*, 2 Apr 2026. https://www.merckmanuals.com/home/fundamentals/exercise-and-fitness/choosing-the-right-exercise
- **ISSN-2017** - Jager et al., *International Society of Sports Nutrition Position Stand: protein and exercise*, 20 Jun 2017. https://jissn.biomedcentral.com/articles/10.1186/s12970-017-0177-8
- **TEMPO-2021** - *The Influence of Movement Tempo During Resistance Training on Muscular Strength and Hypertrophy Responses: A Review*, 27 May 2021. https://link.springer.com/article/10.1007/s40279-021-01465-2
- **S12** - The Workout Mag, *How to Build a Workout Without Equipment: A Beginner's Complete Guide*, 11 Sep 2026. https://theworkoutmag.com/training/beginner-workout-without-equipment-home-guide
- **S13** - Trainera, *How to Build Muscle at Home, Even Without Weights*, 20 Nov 2026. https://trainera.fit/blogs/how-to-build-muscle-at-home-even-without-weights
- **S11** - Reddit r/CalisthenicsBeginners post, 21 Aug 2026. One post only, not population data. https://www.reddit.com/r/CalisthenicsBeginners/comments/1vu9jy6/beginner_confused_after_watching_too_many/
- **S4** - Hyperhuman, *2026 State of Fitness & Wellness Content*, 2 Sep 2026. Usage data, not proof of what is enough. https://blog.hyperhuman.cc/2026-state-fitness-wellness-content-report/
- **S5** - Tidbits of Experience, *Trending Workout Roundup*, 13 Oct 2026. Does not compare home and gym difficulty. https://www.tidbitsofexperience.com/trending-workout-hyrox-pilates-boom/

Primary pages ACSM, NHS, Merck and ISSN and the secondary guides S12 and S13 were opened again during this review. Other records were read from the saved fact-check files.

## Non-blocking documentation notes

- Draft file names still use old slugs such as `walking-wont-build-legs` and `one-shake-isnt-protein`. These names are internal and are not published. Rename only if you want a clean archive.
- The three finished scripts (#14, #7 and #1) are archive-only and unchanged. They still use the old bag row, 3-set routine and PLAN DM CTA. Do not use them as current content.
- The new date order changes theme spacing and hook formula order. #1 and #6 both use #3, and #14 and #1 share the consistency theme with one Reel between them. Review this before filming.
- S3 is over one year old and is not used as strength evidence. Do not add a walking-trend claim without current data.

## Owner decision

Overall: `[ ]` Approve all listed items for filming   `[ ]` Approve with edits below   `[ ]` Hold

Per draft: use `A` (approve to film), `E` (needs edits), `H` (hold).

| Draft | Decision | Required edits or new date |
| --- | --- | --- |
| #2 |  | Rescheduled to 2027-01-06 |
| #15 |  | Rescheduled to 2027-01-08 |
| #3 |  | Rescheduled to 2027-01-11 |
| #4 |  | Rescheduled to 2027-01-13 |
| #10 |  | Rescheduled to 2027-01-15 |
| #5 |  | Rescheduled to 2027-01-18 |
| #6 |  |  |
| #8 |  |  |
| #13 |  |  |
| #9 |  |  |

Owner name: ______________________________  Date: ____________  
Signature or approval note: ________________________________________________

After the owner approves, update each record's status and the draft `fact_check` value from `pending` to the approved result. Keep publishing in dry-run until a separate live-publish instruction is given.

## Checks run

- `python3 .agents/skills/ig-prep/prep.py --all --check --today 2026-12-27`: **10/10 drafts pass, 16/16 checks each, caption READY, 0 failures** (0 overdue, 0 today, 10 upcoming), with no manual DM note.
- `python3 .agents/skills/ig-prep/prep.py --list --today 2026-12-27`: **13 Reels, 3 archive-only finished scripts, 10 drafted, 0 with no draft**.
- `cd .agents/skills/ig-prep && python3 -m unittest test_prep`: **18 tests OK**.
- `cd .agents/skills/ig-publish && python3 -m unittest test_publish`: **58 tests OK**.
- `.agents/scripts`: **no changes**; #14, #7 and #1 are archive-only.
- All 10 draft `fact_check` values and fact-check record statuses are **pending**.
- `.agents/voice.md` and `~/.claude/instagram/voice.md`: **byte-identical**, with no PLAN DM promise in the voice profile.
- `git diff --check`: **clean**.
- Nothing was scheduled or published through Instagram. No live publishing was enabled or run. PR #4 was not merged.
