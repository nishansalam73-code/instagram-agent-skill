#!/usr/bin/env python3
"""Offline tests for the ig-prep draft pipeline. No network, no publishing."""
import contextlib
import io
import json
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
AGENTS = HERE.parent.parent
PLAN = AGENTS / "plans" / "2026-12-07-30-day.md"
SCRIPTS = AGENTS / "scripts"
sys.path.insert(0, str(HERE))
import prep  # noqa: E402


def run_prep(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = prep.main(argv)
    return code, out.getvalue(), err.getvalue()


class PrepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="ig-prep-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def args(self, *extra):
        return ["--plan", str(PLAN), "--out-dir", str(self.tmp / "drafts"),
                "--scripts-dir", str(SCRIPTS), "--today", "2027-01-13", *extra]

    def test_generate_all_writes_ten_drafts_and_skips_finished(self):
        code, out, err = run_prep(self.args("--all"))
        self.assertEqual(code, 0, err)
        self.assertIn("10 written (7 overdue, 1 today, 2 upcoming), 3 skipped, 0 error(s)", out)
        self.assertIn("OVERDUE", out)
        self.assertIn("FACT_CHECK.md", out)
        drafts = sorted((self.tmp / "drafts").glob("*.json"))
        self.assertEqual(len(drafts), 10)
        dates = {p.name[:10] for p in drafts}
        self.assertNotIn("2026-12-07", dates)
        self.assertNotIn("2026-12-18", dates)
        self.assertNotIn("2026-12-21", dates)
        self.assertIn("2027-01-15", dates)
        self.assertNotIn("2026-12-23", dates)
        for path in drafts:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(path.name[:10], data["date"])
            self.assertTrue(data["scenes"])
            self.assertTrue(data["hashtags"])
            self.assertLessEqual(len(data["hashtags"]), 5)
            self.assertTrue(data["search_terms"])
            self.assertEqual(data["fact_check"], "pending")
            record = data["fact_check_record"]
            self.assertEqual(record["status"], "pending")
            self.assertTrue(record["sources"])
            self.assertTrue(record["claims"])
            for source in record["sources"]:
                self.assertTrue(source.get("title"))
                self.assertTrue(source.get("url"))
                self.assertTrue(source.get("date"))
            caption = pathlib.Path(str(path.with_suffix("")) + ".caption.txt")
            self.assertTrue(caption.exists())
            self.assertIn(data["hashtags"][0], caption.read_text(encoding="utf-8"))
            md = pathlib.Path(str(path.with_suffix("")) + ".md")
            self.assertTrue(md.exists())
            md_text = md.read_text(encoding="utf-8")
            self.assertIn("## Fact-check record", md_text)
            self.assertIn("### Sources checked", md_text)
            self.assertTrue(pathlib.Path(str(path.with_suffix("")) + ".hashtags.txt").exists())

    def test_corrected_claims_have_no_old_absolute_copy(self):
        self.assertEqual(run_prep(self.args("--all"))[0], 0)
        banned = [
            "won't build your legs",
            "walking won't build legs",
            "isn't a leg workout",
            "one shake isn't enough",
            "1 protein shake a day is not enough",
            "a meal is better",
            "make a bigger difference than one drink",
            "15 is the program",
            "15 min is the program",
            "the whole program",
            "you need less sitting",
            "home workouts skip your back",
            "your back holds you upright all day",
            "that gap shows",
            "if rep 8 looks like rep 1, stop",
            "your last rep is the one that counts",
            "a hard set slows down at the end",
            "every set should have a last rep that shows",
            "if it isn't written, it didn't happen",
            "three hard sets",
            "no equipment, no gym",
            "no equipment workout",
            "just your floor",
        ]
        for path in sorted((self.tmp / "drafts").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            base = path.with_suffix("")
            caption = pathlib.Path(str(base) + ".caption.txt").read_text(encoding="utf-8")
            spoken = " ".join(s.get("spoken", "") for s in data["scenes"])
            cards = " ".join(s.get("on_screen", "") for s in data["scenes"])
            full = " ".join([caption, spoken, cards]).lower()
            for phrase in banned:
                self.assertNotIn(phrase, full, f"{path.name}: {phrase}")

    def test_fact_check_records_cover_key_sources_and_dm_limit(self):
        self.assertEqual(run_prep(self.args("--all"))[0], 0)
        drafts = {}
        for path in sorted((self.tmp / "drafts").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            drafts[data["idea_id"]] = data
            self.assertEqual(data["fact_check"], "pending")
            self.assertEqual(data["fact_check_record"]["status"], "pending")
        self.assertIn("ACSM-2026", {s["id"] for s in drafts[4]["fact_check_record"]["sources"]})
        self.assertIn("ISSN-2017", {s["id"] for s in drafts[8]["fact_check_record"]["sources"]})
        self.assertIn("NHS-STRENGTH", {s["id"] for s in drafts[9]["fact_check_record"]["sources"]})
        self.assertIn("MERCK-WALKING", {s["id"] for s in drafts[9]["fact_check_record"]["sources"]})
        self.assertIn("removed", {c["action"] for c in drafts[4]["fact_check_record"]["claims"]})
        self.assertIn("removed", {c["action"] for c in drafts[8]["fact_check_record"]["claims"]})
        self.assertIn("removed", {c["action"] for c in drafts[9]["fact_check_record"]["claims"]})
        self.assertIn("cta_fulfillment", drafts[4]["fact_check_record"])
        self.assertIn("cta_fulfillment", drafts[5]["fact_check_record"])
        self.assertIn("cta_fulfillment", drafts[9]["fact_check_record"])

        def with_files(idea_id):
            data = drafts[idea_id]
            stem = next((self.tmp / "drafts").glob(f"{data['date']}-*.json"))
            base = stem.with_suffix("")
            return data, pathlib.Path(str(base) + ".caption.txt").read_text(encoding="utf-8")

        data4, cap4 = with_files(4)
        self.assertFalse(prep.dm_promise_in(data4, cap4))
        self.assertIn("Comment PLAN", cap4)
        self.assertNotIn("I'll send", cap4)
        data5, cap5 = with_files(5)
        self.assertFalse(prep.dm_promise_in(data5, cap5))
        self.assertIn("Comment PLAN", cap5)
        self.assertNotIn("I'll send", cap5)
        data9, cap9 = with_files(9)
        self.assertFalse(prep.dm_promise_in(data9, cap9))
        self.assertIn("Comment PLAN", cap9)
        self.assertNotIn("I'll send", cap9)
        for idea_id in (4, 5, 9):
            data, caption = with_files(idea_id)
            self.assertIn("DM promise removed", data["fact_check_record"]["cta_fulfillment"])
            spoken = " ".join(s["spoken"] for s in data["scenes"])
            self.assertNotIn("DM", caption + spoken)
            self.assertNotIn("I'll send", caption + spoken)

        for idea_id in (3, 6, 9, 10):
            data, caption = with_files(idea_id)
            full = " ".join(
                [caption] + [s["spoken"] + " " + s["on_screen"] for s in data["scenes"]]
            ).lower()
            for phrase in ("table row", "glute bridge", "2 sets", "2 days"):
                self.assertIn(phrase, full, f"#{idea_id}: {phrase}")
            self.assertIn("3 sets and 3 days", caption.lower(), f"#{idea_id}: progression")

    def test_voice_and_fulfillment_share_starter_routine(self):
        voice = (AGENTS / "voice.md").read_text(encoding="utf-8")
        fulfillment = (HERE / "FULFILLMENT.md").read_text(encoding="utf-8")
        for text in (voice, fulfillment):
            flat = " ".join(text.split()).lower()
            self.assertIn("push-up, split squat, table row, glute bridge", flat)
            self.assertIn("2 sets", flat)
            self.assertIn("2 days", flat)
            self.assertIn("3 sets and 3 days", flat)
        self.assertNotIn("row with a bag", voice.lower())

    def test_plan_evidence_aligns_with_fact_check_records(self):
        plan = PLAN.read_text(encoding="utf-8")
        blocks = {}
        for match in re.finditer(r"^### .*? - REEL #(\d+)\n(.*?)(?=^### |\Z)", plan, re.M | re.S):
            evidence = re.search(r"^- \*\*Evidence:\*\* (.+)$", match.group(2), re.M)
            self.assertIsNotNone(evidence, f"missing evidence for #{match.group(1)}")
            blocks[match.group(1)] = evidence.group(1)
        for idea_id in ("2", "15", "3", "4", "10", "5", "6", "8", "13", "9"):
            record = json.loads(
                (HERE / "fact-checks" / f"{idea_id}.json").read_text(encoding="utf-8")
            )
            source_ids = {s["id"] for s in record["sources"]}
            evidence = blocks[idea_id]
            found = {
                sid for sid in source_ids
                if re.search(rf"(?<![A-Za-z0-9-]){re.escape(sid)}(?![A-Za-z0-9-])", evidence)
            }
            self.assertGreaterEqual(len(found), 2, f"#{idea_id} cites too few recorded sources")
            cited_numbers = set(re.findall(r"\bS\d+\b", evidence))
            self.assertTrue(cited_numbers, f"#{idea_id} evidence has no research source id")
            self.assertTrue(cited_numbers <= source_ids,
                            f"#{idea_id} cites unrecorded sources: {cited_numbers - source_ids}")
            for stale in ("bag", "slower and messier", "cannot progress what you do not track"):
                self.assertNotIn(stale, evidence.lower(), f"#{idea_id} evidence keeps stale wording: {stale}")

    def test_plan_hooks_cards_ctas_and_teases_match_drafts(self):
        plan = PLAN.read_text(encoding="utf-8")
        reels = {}
        for match in re.finditer(
            r"^### .*? - REEL #(\d+)\n\*\*(.*?)\*\*  ·  theme:.*?\n(.*?)(?=^### |\Z)",
            plan, re.M | re.S,
        ):
            reels[match.group(1)] = (match.group(2), match.group(3))
        stories = {}
        for match in re.finditer(r"^- \*\*tease #(\d+) (.*?)\*\*: Poll: (.+)$", plan, re.M):
            stories.setdefault(match.group(1), []).append((match.group(2), match.group(3)))
        for path in sorted((AGENTS / "drafts").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            idea_id = str(data["idea_id"])
            self.assertIn(idea_id, reels)
            title, block = reels[idea_id]
            hook = data["scenes"][0]["spoken"]
            card = data["scenes"][0]["on_screen"]
            self.assertIn(f'- **Hook (spoken):** "{hook}"', block, f"#{idea_id} hook")
            self.assertIn(f'- **On screen:** {card}', block, f"#{idea_id} card")
            cta = next(line for line in block.splitlines() if line.startswith("- **CTA:** "))
            if idea_id in ("4", "5", "9"):
                self.assertIn("Comment PLAN", cta)
                self.assertNotIn("DM", cta)
                self.assertNotIn("I'll send", cta)
            self.assertNotIn("no equipment", cta.lower(), f"#{idea_id} CTA")
            self.assertTrue(stories.get(idea_id), f"#{idea_id} has no story tease")
            expected_poll = card if card.endswith("?") else card + "?"
            for story_title, poll in stories[idea_id]:
                self.assertEqual(story_title, title, f"#{idea_id} story title")
                self.assertEqual(poll, expected_poll, f"#{idea_id} story poll")

    def test_second_run_skips_existing_drafts(self):
        self.assertEqual(run_prep(self.args("--date", "2027-01-15"))[0], 0)
        draft = self.tmp / "drafts" / "2027-01-15-15-minute-program.json"
        before = draft.read_text(encoding="utf-8")
        code, out, _ = run_prep(self.args("--date", "2027-01-15"))
        self.assertEqual(code, 0)
        self.assertIn("SKIP", out)
        self.assertIn("0 written (0 overdue, 0 today, 0 upcoming), 1 skipped", out)
        self.assertEqual(draft.read_text(encoding="utf-8"), before)

    def test_force_refreshes_draft_but_never_finished_script(self):
        self.assertEqual(run_prep(self.args("--date", "2027-01-15"))[0], 0)
        draft = self.tmp / "drafts" / "2027-01-15-15-minute-program.json"
        draft.write_text("broken", encoding="utf-8")
        code, out, _ = run_prep(self.args("--date", "2027-01-15", "--force"))
        self.assertEqual(code, 0)
        self.assertIn("DRAFT", out)
        self.assertEqual(json.loads(draft.read_text(encoding="utf-8"))["date"], "2027-01-15")

        scripts = self.tmp / "scripts"
        scripts.mkdir()
        finished = scripts / "2027-01-15-existing.json"
        finished.write_text("{\"finished\": true}\n", encoding="utf-8")
        code, out, err = run_prep([
            "--plan", str(PLAN), "--out-dir", str(self.tmp / "force-drafts"),
            "--scripts-dir", str(scripts), "--date", "2027-01-15", "--force"])
        self.assertEqual(code, 0, err)
        self.assertIn("finished script exists", out)
        self.assertEqual(finished.read_text(encoding="utf-8"), "{\"finished\": true}\n")
        self.assertFalse(list((self.tmp / "force-drafts").glob("*")))

    def test_draft_output_cannot_be_scripts_folder(self):
        code, _, err = run_prep([
            "--plan", str(PLAN), "--out-dir", str(SCRIPTS),
            "--scripts-dir", str(SCRIPTS), "--date", "2027-01-15"])
        self.assertEqual(code, 2)
        self.assertIn("must not be the scripts folder", err)

    def test_check_passes_generated_and_fails_corrupted_draft(self):
        self.assertEqual(run_prep(self.args("--date", "2027-01-15"))[0], 0)
        code, out, _ = run_prep(self.args("--check", "--date", "2027-01-15"))
        self.assertEqual(code, 0)
        self.assertIn("PASS    [UPCOMING] 2027-01-15", out)
        self.assertIn("FACT_CHECK.md", out)
        caption = self.tmp / "drafts" / "2027-01-15-15-minute-program.caption.txt"
        caption.write_text("Hello there.\n", encoding="utf-8")
        code, out, _ = run_prep(self.args("--check", "--date", "2027-01-15"))
        self.assertEqual(code, 1)
        self.assertIn("FAIL    [UPCOMING] 2027-01-15", out)

    def test_bad_blueprint_fails_before_writing(self):
        data = json.loads(prep.DEFAULT_BLUEPRINTS.read_text(encoding="utf-8"))
        data["drafts"]["10"]["scenes"][1]["spoken"] += " 99% of people quit."
        bad = self.tmp / "bad-blueprints.json"
        bad.write_text(json.dumps(data), encoding="utf-8")
        code, _, err = run_prep(self.args("--date", "2027-01-15", "--blueprints", str(bad)))
        self.assertEqual(code, 1)
        self.assertIn("failed validation", err)
        self.assertFalse(list((self.tmp / "drafts").glob("*")))

    def test_missing_blueprint_and_bad_arguments_are_clean_errors(self):
        empty = self.tmp / "empty-blueprints.json"
        empty.write_text("{\"drafts\": {}}", encoding="utf-8")
        code, _, err = run_prep(self.args("--date", "2027-01-15", "--blueprints", str(empty)))
        self.assertEqual(code, 1)
        self.assertIn("no blueprint", err)
        self.assertFalse(list((self.tmp / "drafts").glob("*")))

        code, _, err = run_prep(self.args("--date", "2026-12-26"))
        self.assertEqual(code, 2)
        self.assertIn("not a Reel day", err)

        code, _, _ = run_prep(["--plan", str(self.tmp / "missing.md"), "--list"])
        self.assertEqual(code, 2)

        code, _, err = run_prep(self.args())
        self.assertEqual(code, 2)
        self.assertIn("pass --all or at least one --date", err)

    def test_list_marks_overdue_today_and_upcoming_drafts(self):
        self.assertEqual(run_prep(self.args("--all"))[0], 0)
        code, out, _ = run_prep(self.args("--list"))
        self.assertEqual(code, 0)
        self.assertIn("WARNING: 7 Reel day(s) are overdue and not finished", out)
        self.assertIn("not upcoming", out)
        self.assertIn("drafts: 7 overdue, 1 today, 2 upcoming", out)
        lines = {line.split()[0]: line for line in out.splitlines() if line[:4] in ("2026", "2027")}
        self.assertIn("OVERDUE", lines["2027-01-11"])
        self.assertIn("draft", lines["2027-01-11"])
        self.assertIn("TODAY", lines["2027-01-13"])
        self.assertIn("UPCOMING", lines["2027-01-15"])
        self.assertIn("draft", lines["2027-01-15"])

        code, future_out, _ = run_prep([
            "--plan", str(PLAN), "--out-dir", str(self.tmp / "drafts"),
            "--scripts-dir", str(SCRIPTS), "--today", "2026-12-01", "--list"])
        self.assertEqual(code, 0)
        self.assertNotIn("WARNING:", future_out)
        self.assertIn("0 overdue, 0 today, 10 upcoming", future_out)

    def test_generate_warns_for_overdue_date_and_keeps_draft(self):
        code, out, err = run_prep(self.args("--date", "2027-01-06"))
        self.assertEqual(code, 0, err)
        self.assertIn("WARNING 2027-01-06 #2", out)
        self.assertIn("date is overdue", out)
        self.assertIn("DRAFT   [OVERDUE]", out)
        draft = self.tmp / "drafts" / "2027-01-06-progression-without-weight.json"
        self.assertTrue(draft.exists())
        data = json.loads(draft.read_text(encoding="utf-8"))
        self.assertTrue(data["draft"])
        self.assertEqual(data["fact_check"], "pending")
        before = draft.read_text(encoding="utf-8")
        code, out, _ = run_prep(self.args("--date", "2027-01-06"))
        self.assertEqual(code, 0)
        self.assertIn("WARNING 2027-01-06 #2", out)
        self.assertIn("SKIP    [OVERDUE]", out)
        self.assertEqual(draft.read_text(encoding="utf-8"), before)

    def test_check_reports_overdue_counts_and_keeps_drafts(self):
        self.assertEqual(run_prep(self.args("--all"))[0], 0)
        code, out, _ = run_prep(self.args("--all", "--check"))
        self.assertEqual(code, 0)
        self.assertIn("checked 10 draft(s): 7 overdue, 1 today, 2 upcoming, 0 failure(s)", out)
        self.assertIn("WARNING: 7 checked draft(s) are overdue", out)
        self.assertEqual(len(list((self.tmp / "drafts").glob("*.json"))), 10)

    def test_dm_promise_note_and_manual_fulfilment_checklist(self):
        synthetic = {"scenes": [{"spoken": "Comment PLAN and I'll send the four-move starter."}]}
        self.assertTrue(prep.dm_promise_in(synthetic, ""))
        self.assertTrue(prep.dm_promise_in({}, "Comment PLAN and I'll send it by DM."))
        self.assertEqual(run_prep(self.args("--date", "2027-01-18"))[0], 0)
        code, out, _ = run_prep(self.args("--check", "--date", "2027-01-18"))
        self.assertEqual(code, 0)
        self.assertNotIn("promise a manual DM", out)
        self.assertIn("FACT_CHECK.md", out)
        self.assertIn("not factual truth", out)
        fulfillment = (HERE / "FULFILLMENT.md").read_text(encoding="utf-8")
        fact_check = (HERE / "FACT_CHECK.md").read_text(encoding="utf-8")
        self.assertIn("No tool in this repository sends DMs", fulfillment)
        self.assertIn("official Instagram app", fulfillment)
        self.assertIn("never commit", fulfillment.lower())
        self.assertIn("Script validation is not fact-checking", fact_check)
        self.assertIn("fitness", fact_check.lower())
        self.assertIn("nutrition", fact_check.lower())

    def test_invalid_today_is_rejected(self):
        code, _, err = run_prep(self.args("--list", "--today", "2026-99-99"))
        self.assertEqual(code, 2)
        self.assertIn("--today must be YYYY-MM-DD", err)

    def test_scheduling_reads_only_the_scripts_folder(self):
        self.assertEqual(run_prep(self.args("--date", "2027-01-15"))[0], 0)
        draft_dir = self.tmp / "drafts"
        draft_json = draft_dir / "2027-01-15-15-minute-program.json"
        scripts = self.tmp / "scripts"
        scripts.mkdir()
        videos = self.tmp / "videos"
        videos.mkdir()

        sys.path.insert(0, str(AGENTS / "skills" / "ig-publish"))
        import schedule as pub_schedule  # noqa: E402

        state, counts = pub_schedule.build_schedule(
            str(PLAN), str(scripts), str(videos), {}, {})
        self.assertEqual(counts["total"], 13)
        item = next(i for i in state["items"] if i["date"] == "2027-01-15")
        self.assertIsNone(item["script"])
        self.assertIsNone(item["caption"])

        stem = draft_json.with_suffix("")
        for suffix in (".json", ".md", ".caption.txt"):
            src = pathlib.Path(str(stem) + suffix)
            shutil.copy(src, scripts / src.name)
        state, _ = pub_schedule.build_schedule(
            str(PLAN), str(scripts), str(videos), {}, {})
        item = next(i for i in state["items"] if i["date"] == "2027-01-15")
        self.assertTrue(item["script"].endswith(".md"))
        self.assertTrue(item["caption"].endswith(".caption.txt"))


if __name__ == "__main__":
    unittest.main()
