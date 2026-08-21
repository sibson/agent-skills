import importlib.util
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


if __name__ == "__main__":
    unittest.main()
