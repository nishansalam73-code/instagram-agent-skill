# Manual PLAN DM fulfilment

Several plan days and finished scripts use the CTA **"Comment PLAN - the
4-move starter routine by DM"**. That is a promise to send a routine by direct
message.

**No tool in this repository sends DMs.** `ig-publish` only publishes Reels.
There is no automated keyword reply, bot or scheduled DM. If a caption says
"I'll send you ... by DM", the account owner must fulfil it by hand through
the official Instagram app.

## Before posting a Reel with a PLAN DM promise

1. Confirm the account owner can check comments and message requests at least
   once a day for 7 days after the Reel goes up.
2. Use only the official Instagram app or website. Do not use bots, scripts,
   browser automation, bulk DM tools or third-party senders.
3. If the owner cannot check daily, do not publish that promise. Edit the
   script and caption to a CTA with no delivery promise, for example:
   `Comment PLAN if you want the 4-move starter routine.`
   Then re-run `ig-script/script.py` and `ig-caption/caption.py`.
4. Use this corrected beginner-safe routine text until the owner approves an
   update to `../voice.md`:
   push-up, split squat, table row, glute bridge. Start with 2 sets of each,
   stop 2 reps before you fail, and add 1 rep a week. Start with 2 days a week;
   build to 3 when ready. Stop if something hurts.
   The older `../voice.md` line says 3 sets of each and a row with a bag. Do not
   send the older wording: it conflicts with the beginner start in S12/S13 and
   the table-row setup in the corrected drafts.
   Keep the PLAN DM promise only in drafts that are dated today or upcoming and
   can be staffed. The overdue #4 draft now asks for a comment without promising
   a DM. Check this before each post.

## Daily manual workflow

1. Open the official Instagram app as the publishing account.
2. Check notifications, comments on the Reel and message requests for new
   comments from people who wrote `PLAN`.
3. For each person, send one manual DM from the official app. Suggested text:

   > Here is the 4-move starter routine: push-up, split squat, table row,
   > glute bridge. Start with 2 sets of each. Stop 2 reps before you fail. Add
   > 1 rep a week. Start with 2 days a week and build to 3 when ready. Stop if
   > something hurts.

4. After the DM is sent, you may reply to the comment once: `Sent to your DMs.`
   Do not reply that it was sent before it was actually sent.
5. Keep a private local record of who was sent the routine and when. Use
   `.agents/.state/plan-dm-log.md` (gitignored) or a private note outside git.
   Never commit handles or personal information.
6. If a DM fails or is late, send it when possible and keep the record honest.
   If the workflow stops, remove the DM promise from future scripts and
   captions. Do not keep promising a routine nobody is sending.

## Boundaries

- Message only people who asked by commenting `PLAN` or messaging the account
  first. No cold DMs, no purchased lists, no bulk sending.
- Do not collect emails, phone numbers or other personal data.
- Do not automate replies, follows, likes or DMs.
- Do not add a link. The routine goes in the DM text.
- Do not make medical claims in the DM. The routine above matches `voice.md`.

## How this connects to `prep.py`

`prep.py` prints a note when a draft caption or spoken line promises a DM. The
script checks do not verify that a human will send it. Treat that note as a
manual task. This workflow is the only fulfilment path in this repository.
