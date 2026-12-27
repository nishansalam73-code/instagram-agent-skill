# Editorial fact-check checklist

**Script validation is not fact-checking.** `prep.py`, `ig-script/script.py`,
`ig-caption/caption.py`, the hook scorer and the voice guard check structure,
timing, CTA match, on-screen word count, caption format, banned claims and
whether a `%` or `Nx` figure appears in the plan's evidence line. They cannot
tell whether a claim is true, current, safe or suitable for a beginner.

Complete this checklist for every Reel before filming, and again before any
live publish. The owner makes the final call on every claim.

## 1. List every claim

Read the spoken lines, on-screen cards and caption. Write down every line that
states or implies a fact, number, cause, effect, outcome, body claim, technique
cue, safety claim, recovery claim or nutrition claim.

- Separate opinion, encouragement and first-person experience from factual
  claims. If a line could be challenged as a fact, treat it as a claim.
- Check numbers, durations, sets, reps, percentages, food amounts and body
  measurements. A bare number is still a claim even if the validator ignores it.
- Check on-screen cards and captions too, not only the spoken words.

## 2. Check the source

- The plan's **Evidence** line must name a source for each factual claim: a
  numbered source, publication or report, and a date.
- Open the original source. Confirm the claim matches what the source actually
  says. Check the population, context, units, date and whether the source is
  a primary guideline or research paper, not a random clip or summary.
- Do not treat "the figure is in the evidence line" as proof. The evidence line
  itself needs checking.
- For **fitness** claims, check: beginner form and range of motion, set/rep
  guidance, progression, rest, recovery, soreness, injury or pain language,
  and whether the movement needs equipment or a spotter.
- For **nutrition** claims, check: serving size, amount per day or per kilogram
  of body weight, food vs supplement wording, meal timing, and whether the
  claim drifts into medical advice.
- Check for updated guidance if the source is more than a year old.

## 3. Remove or soften unsupported claims

- No diagnosis, cure, treatment, "fix pain" or "heal injury" claims.
- No guaranteed results, body shaming, before/after framing, or invented
  personal results, clients, students or history.
- No "studies show" or "science says" unless the exact source is named.
- General safety cues are fine when accurate. Do not present them as medical
  advice.
- If the source does not support the line: remove it, soften it to general
  advice, or leave a placeholder and ask the owner. Do not guess.
- If a claim changes after filming, fix the caption, on-screen text and spoken
  line together. Do not publish mismatched versions.

## 4. Record the review

Each generated draft JSON and shoot document carries a `fact_check_record` with
this table's information: sources with title, publisher, date and URL; each
claim with a verdict and action; and any open checks. Keep the record with the
draft or in a private working note. Do not commit personal or private
information.

| draft file | line / claim | source checked | supports claim? | action | reviewer | date |
| --- | --- | --- | --- | --- | --- | --- |
|  |  |  | yes / no / partly | keep / soften / remove |  |  |

Final decision for this Reel:

- [ ] Fact-check complete. Ready to film.
- [ ] Needs edits before filming.
- [ ] Do not publish.

Keep `"fact_check": "pending"` until the owner completes this decision. If the
evidence is insufficient, leave it pending even after edits.

Script validation can still pass after this review. It cannot replace it.
