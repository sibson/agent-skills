import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# spec_from_file_location returns None for a file with no .py extension:
# it picks the loader by suffix. Name the loader instead.
spec = importlib.util.spec_from_loader(
    "sync", SourceFileLoader("sync", str(REPO / "bin" / "sync"))
)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class VendorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_vendor_copies_skill_and_stamps_it(self):
        dest = sync.vendor(self.project, "writing-code-comments", "abc123")

        self.assertTrue((dest / "SKILL.md").is_file())
        stamp = json.loads((dest / sync.STAMP).read_text())
        self.assertEqual(stamp["skill"], "writing-code-comments")
        self.assertEqual(stamp["version"], "abc123")
        self.assertEqual(stamp["source"], "agent-skills")

    def test_vendor_lands_at_the_only_discoverable_path(self):
        sync.vendor(self.project, "writing-code-comments", "abc123")

        expected = self.project / ".claude" / "skills" / "writing-code-comments" / "SKILL.md"
        self.assertTrue(expected.is_file())

    def test_vendor_replaces_an_older_copy(self):
        first = sync.vendor(self.project, "writing-code-comments", "abc123")
        (first / "stale-extra.md").write_text("left over from an older version")

        second = sync.vendor(self.project, "writing-code-comments", "def456")

        self.assertFalse((second / "stale-extra.md").exists())
        self.assertEqual(json.loads((second / sync.STAMP).read_text())["version"], "def456")

    def test_vendored_skills_reports_name_and_version(self):
        sync.vendor(self.project, "writing-code-comments", "abc123")

        self.assertEqual(sync.vendored_skills(self.project), {"writing-code-comments": "abc123"})

    def test_vendored_skills_ignores_skills_from_elsewhere(self):
        local = self.project / ".claude" / "skills" / "issue-triage"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text("---\nname: issue-triage\n---\n")

        self.assertEqual(sync.vendored_skills(self.project), {})

    def test_vendored_skills_on_a_project_with_no_skills_dir(self):
        self.assertEqual(sync.vendored_skills(self.project), {})

    def test_vendored_skills_warns_on_a_corrupt_stamp_and_omits_it(self):
        broken = self.project / ".claude" / "skills" / "writing-code-comments"
        broken.mkdir(parents=True)
        (broken / sync.STAMP).write_text("{not json")

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            found = sync.vendored_skills(self.project)

        self.assertEqual(found, {})
        self.assertIn(str(broken / sync.STAMP), stderr.getvalue())
        self.assertIn("writing-code-comments", stderr.getvalue())

    def test_vendor_over_a_destination_that_is_a_plain_file_exits_cleanly(self):
        dest = sync.skill_dir(self.project) / "writing-code-comments"
        dest.parent.mkdir(parents=True)
        dest.write_text("not a directory")

        with self.assertRaises(SystemExit) as cm:
            sync.vendor(self.project, "writing-code-comments", "abc123")

        self.assertIn(str(dest), str(cm.exception))


class StaleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_no_stale_when_versions_match(self):
        sync.vendor(self.project, "writing-code-comments", "abc123")

        current = {"writing-code-comments": "abc123"}
        self.assertEqual(sync.stale_skills(self.project, current), [])

    def test_stale_when_canonical_moved_on(self):
        sync.vendor(self.project, "writing-code-comments", "abc123")

        current = {"writing-code-comments": "def456"}
        self.assertEqual(sync.stale_skills(self.project, current), ["writing-code-comments"])

    def test_skill_deleted_upstream_is_orphaned_not_stale(self):
        dest = sync.skill_dir(self.project) / "ghost-skill"
        dest.mkdir(parents=True)
        sync.write_stamp(dest, "ghost-skill", "abc123")

        self.assertEqual(sync.orphaned_skills(self.project), ["ghost-skill"])

        vendored = sync.vendored_skills(self.project)
        current = sync.current_shas(skill for skill in vendored if skill in sync.canonical_skills())
        self.assertEqual(sync.stale_skills(self.project, current), [])


class SkillShaTests(unittest.TestCase):
    def test_never_committed_skill_fails_loudly(self):
        with self.assertRaises(SystemExit) as cm:
            sync.skill_sha("this-skill-has-no-git-history")

        self.assertIn("this-skill-has-no-git-history", str(cm.exception))


class TargetsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_reads_paths_skipping_comments_and_blanks(self):
        listing = self.dir / ".targets"
        listing.write_text("# projects that vendor from here\n\n~/src/vncdotool\n")

        self.assertEqual(sync.read_targets(listing), [Path("~/src/vncdotool").expanduser()])

    def test_missing_targets_file_is_empty(self):
        self.assertEqual(sync.read_targets(self.dir / ".absent"), [])


if __name__ == "__main__":
    unittest.main()
