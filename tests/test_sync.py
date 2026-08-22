import contextlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
import unittest.mock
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

    def test_vendor_over_a_destination_that_is_a_plain_file_refuses_that_target(self):
        dest = sync.skill_dir(self.project) / "writing-code-comments"
        dest.parent.mkdir(parents=True)
        dest.write_text("not a directory")

        with self.assertRaises(sync.TargetError) as cm:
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


class BranchNameTests(unittest.TestCase):
    def test_names_the_branch_after_the_skills_it_carries(self):
        self.assertEqual(
            sync.branch_name(["writing-code-comments"]),
            "agent-skills/writing-code-comments",
        )

    def test_several_skills_share_one_branch(self):
        self.assertEqual(
            sync.branch_name(["writing-code-comments", "arming-task-watchdogs"]),
            "agent-skills/arming-task-watchdogs-writing-code-comments",
        )


class SurveyTests(unittest.TestCase):
    # survey() takes no arguments and calls read_targets() with no path,
    # always pointed at REPO/.targets. To exercise it without mutating that
    # real file, write a temporary one and patch read_targets to read it
    # (the same function, just handed an explicit path) rather than editing
    # survey()'s signature to accept one.
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_buckets_stale_and_orphaned_skills_separately(self):
        sync.vendor(self.project, "writing-code-comments", "not-the-current-sha")
        ghost = sync.skill_dir(self.project) / "ghost-skill"
        ghost.mkdir(parents=True)
        sync.write_stamp(ghost, "ghost-skill", "abc123")

        targets_file = self.project / ".targets"
        targets_file.write_text(str(self.project) + "\n")
        real_read_targets = sync.read_targets

        with unittest.mock.patch.object(
            sync, "read_targets", lambda: real_read_targets(targets_file)
        ):
            report = sync.survey()

        self.assertEqual(
            report,
            [(self.project, ["writing-code-comments"], ["ghost-skill"])],
        )


class PropagateGuardTests(unittest.TestCase):
    """Real throwaway repos: the guards read git state, so a mock proves nothing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def git(self, cwd, *args):
        return subprocess.run(
            ["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t",
             "-c", "commit.gpgsign=false", *args],
            capture_output=True, text=True, check=True,
        ).stdout

    def make_repo(self, name):
        repo = self.dir / name
        repo.mkdir()
        self.git(repo, "init", "-b", "main", "-q")
        (repo / "work.txt").write_text("committed\n")
        self.git(repo, "add", "work.txt")
        self.git(repo, "commit", "-qm", "initial")
        return repo

    def make_clone(self, name):
        origin = self.make_repo(name + "-origin")
        clone = self.dir / name
        self.git(self.dir, "clone", "-q", str(origin), str(clone))
        return clone

    def test_dirty_target_is_skipped_untouched(self):
        # The dirtied file must already be committed, identically, on both
        # HEAD and origin/main: checkout -B only carries a dirty file across
        # when it matches on both refs, and only then does vendor()'s rmtree
        # reach it. work.txt (vendor() never touches it) would not catch a
        # guard that stopped guarding.
        origin = self.make_repo("project-origin")
        skill = origin / ".claude" / "skills" / "writing-code-comments" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("vendored content\n")
        self.git(origin, "add", ".claude")
        self.git(origin, "commit", "-qm", "vendor skill")
        project = self.dir / "project"
        self.git(self.dir, "clone", "-q", str(origin), str(project))

        dest = project / ".claude" / "skills" / "writing-code-comments" / "SKILL.md"
        dest.write_text("edited, never staged\n")

        with self.assertRaises(sync.TargetError) as cm:
            sync.propagate(project, ["writing-code-comments"])

        self.assertIn(str(project), str(cm.exception))
        self.assertIn("nothing was changed", str(cm.exception))
        self.assertEqual(dest.read_text(), "edited, never staged\n")
        self.assertEqual(self.git(project, "branch", "--show-current").strip(), "main")

    def test_branch_holding_unmerged_commits_is_skipped(self):
        project = self.make_clone("project")
        branch = sync.branch_name(["writing-code-comments"])
        self.git(project, "checkout", "-q", "-b", branch)
        (project / "unmerged.txt").write_text("work only on the propagate branch\n")
        self.git(project, "add", "unmerged.txt")
        self.git(project, "commit", "-qm", "unmerged")
        head = self.git(project, "rev-parse", branch).strip()
        self.git(project, "checkout", "-q", "main")

        with self.assertRaises(sync.TargetError) as cm:
            sync.propagate(project, ["writing-code-comments"])

        self.assertIn(branch, str(cm.exception))
        self.assertIn("nothing was changed", str(cm.exception))
        self.assertEqual(self.git(project, "rev-parse", branch).strip(), head)
        self.assertEqual(self.git(project, "branch", "--show-current").strip(), "main")

    def test_target_with_an_unreadable_origin_head_is_skipped(self):
        project = self.make_clone("project")
        self.git(project, "symbolic-ref", "-d", "refs/remotes/origin/HEAD")

        with self.assertRaises(sync.TargetError) as cm:
            sync.propagate(project, ["writing-code-comments"])

        self.assertIn(str(project), str(cm.exception))
        self.assertIn("git remote set-head origin -a", str(cm.exception))
        self.assertFalse((project / ".claude").exists())


if __name__ == "__main__":
    unittest.main()
