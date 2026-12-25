#!/usr/bin/env python3
"""Offline tests for the ig-prep draft pipeline. No network, no publishing."""
import contextlib
import io
import json
import pathlib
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
                "--scripts-dir", str(SCRIPTS), *extra]

    def test_generate_all_writes_ten_drafts_and_skips_finished(self):
        code, out, err = run_prep(self.args("--all"))
        self.assertEqual(code, 0, err)
        self.assertIn("10 written, 3 skipped, 0 error(s)", out)
        drafts = sorted((self.tmp / "drafts").glob("*.json"))
        self.assertEqual(len(drafts), 10)
        dates = {p.name[:10] for p in drafts}
        self.assertNotIn("2026-12-07", dates)
        self.assertNotIn("2026-12-18", dates)
        self.assertNotIn("2026-12-21", dates)
        self.assertIn("2026-12-23", dates)
        for path in drafts:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(path.name[:10], data["date"])
            self.assertTrue(data["scenes"])
            self.assertTrue(data["hashtags"])
            self.assertLessEqual(len(data["hashtags"]), 5)
            self.assertTrue(data["search_terms"])
            caption = pathlib.Path(str(path.with_suffix("")) + ".caption.txt")
            self.assertTrue(caption.exists())
            self.assertIn(data["hashtags"][0], caption.read_text(encoding="utf-8"))
            self.assertTrue(pathlib.Path(str(path.with_suffix("")) + ".md").exists())
            self.assertTrue(pathlib.Path(str(path.with_suffix("")) + ".hashtags.txt").exists())

    def test_second_run_skips_existing_drafts(self):
        self.assertEqual(run_prep(self.args("--date", "2026-12-23"))[0], 0)
        draft = self.tmp / "drafts" / "2026-12-23-15-minute-program.json"
        before = draft.read_text(encoding="utf-8")
        code, out, _ = run_prep(self.args("--date", "2026-12-23"))
        self.assertEqual(code, 0)
        self.assertIn("SKIP", out)
        self.assertIn("0 written, 1 skipped", out)
        self.assertEqual(draft.read_text(encoding="utf-8"), before)

    def test_force_refreshes_draft_but_never_finished_script(self):
        self.assertEqual(run_prep(self.args("--date", "2026-12-23"))[0], 0)
        draft = self.tmp / "drafts" / "2026-12-23-15-minute-program.json"
        draft.write_text("broken", encoding="utf-8")
        code, out, _ = run_prep(self.args("--date", "2026-12-23", "--force"))
        self.assertEqual(code, 0)
        self.assertIn("DRAFT", out)
        self.assertEqual(json.loads(draft.read_text(encoding="utf-8"))["date"], "2026-12-23")

        scripts = self.tmp / "scripts"
        scripts.mkdir()
        finished = scripts / "2026-12-23-existing.json"
        finished.write_text("{\"finished\": true}\n", encoding="utf-8")
        code, out, err = run_prep([
            "--plan", str(PLAN), "--out-dir", str(self.tmp / "force-drafts"),
            "--scripts-dir", str(scripts), "--date", "2026-12-23", "--force"])
        self.assertEqual(code, 0, err)
        self.assertIn("finished script exists", out)
        self.assertEqual(finished.read_text(encoding="utf-8"), "{\"finished\": true}\n")
        self.assertFalse(list((self.tmp / "force-drafts").glob("*")))

    def test_draft_output_cannot_be_scripts_folder(self):
        code, _, err = run_prep([
            "--plan", str(PLAN), "--out-dir", str(SCRIPTS),
            "--scripts-dir", str(SCRIPTS), "--date", "2026-12-23"])
        self.assertEqual(code, 2)
        self.assertIn("must not be the scripts folder", err)

    def test_check_passes_generated_and_fails_corrupted_draft(self):
        self.assertEqual(run_prep(self.args("--date", "2026-12-23"))[0], 0)
        code, out, _ = run_prep(self.args("--check", "--date", "2026-12-23"))
        self.assertEqual(code, 0)
        self.assertIn("PASS    2026-12-23", out)
        caption = self.tmp / "drafts" / "2026-12-23-15-minute-program.caption.txt"
        caption.write_text("Hello there.\n", encoding="utf-8")
        code, out, _ = run_prep(self.args("--check", "--date", "2026-12-23"))
        self.assertEqual(code, 1)
        self.assertIn("FAIL    2026-12-23", out)

    def test_bad_blueprint_fails_before_writing(self):
        data = json.loads(prep.DEFAULT_BLUEPRINTS.read_text(encoding="utf-8"))
        data["drafts"]["10"]["scenes"][1]["spoken"] += " 99% of people quit."
        bad = self.tmp / "bad-blueprints.json"
        bad.write_text(json.dumps(data), encoding="utf-8")
        code, _, err = run_prep(self.args("--date", "2026-12-23", "--blueprints", str(bad)))
        self.assertEqual(code, 1)
        self.assertIn("failed validation", err)
        self.assertFalse(list((self.tmp / "drafts").glob("*")))

    def test_missing_blueprint_and_bad_arguments_are_clean_errors(self):
        empty = self.tmp / "empty-blueprints.json"
        empty.write_text("{\"drafts\": {}}", encoding="utf-8")
        code, _, err = run_prep(self.args("--date", "2026-12-23", "--blueprints", str(empty)))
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

    def test_scheduling_reads_only_the_scripts_folder(self):
        self.assertEqual(run_prep(self.args("--date", "2026-12-23"))[0], 0)
        draft_dir = self.tmp / "drafts"
        draft_json = draft_dir / "2026-12-23-15-minute-program.json"
        scripts = self.tmp / "scripts"
        scripts.mkdir()
        videos = self.tmp / "videos"
        videos.mkdir()

        sys.path.insert(0, str(AGENTS / "skills" / "ig-publish"))
        import schedule as pub_schedule  # noqa: E402

        state, counts = pub_schedule.build_schedule(
            str(PLAN), str(scripts), str(videos), {}, {})
        self.assertEqual(counts["total"], 13)
        item = next(i for i in state["items"] if i["date"] == "2026-12-23")
        self.assertIsNone(item["script"])
        self.assertIsNone(item["caption"])

        stem = draft_json.with_suffix("")
        for suffix in (".json", ".md", ".caption.txt"):
            src = pathlib.Path(str(stem) + suffix)
            shutil.copy(src, scripts / src.name)
        state, _ = pub_schedule.build_schedule(
            str(PLAN), str(scripts), str(videos), {}, {})
        item = next(i for i in state["items"] if i["date"] == "2026-12-23")
        self.assertTrue(item["script"].endswith(".md"))
        self.assertTrue(item["caption"].endswith(".caption.txt"))


if __name__ == "__main__":
    unittest.main()
