import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import duplicate_check

BODY = """
def {name}(items, scale):
    total = 0
    for item in items:
        if item.enabled and item.weight > 0:
            total += item.weight * scale
        else:
            total -= item.penalty
    result = [total, len(items), scale]
    return result
"""


def setUpModule():
    env = mock.patch.dict(os.environ)
    env.start()
    unittest.addModuleCleanup(env.stop)
    os.environ.pop("CLAUDE_PROJECT_DIR", None)


def side(name, start, end):
    return {"name": name, "start": start, "end": end}


def dup(first, second, new=True):
    return {"firstFile": first, "secondFile": second, "isNew": new, "kind": "exact", "lines": 8}


class ClonesForTest(unittest.TestCase):
    def test_edited_file_is_put_first(self):
        report = {"duplicates": [dup(side("old.py", 1, 8), side("new.py", 3, 10))]}
        [(here, there, _)] = duplicate_check.clones_for(report, "new.py")
        self.assertEqual((here["name"], there["name"]), ("new.py", "old.py"))

    def test_clones_of_other_changed_files_are_dropped(self):
        report = {"duplicates": [dup(side("a.py", 1, 8), side("b.py", 1, 8))]}
        self.assertEqual(duplicate_check.clones_for(report, "new.py"), [])

    def test_baseline_clones_are_dropped(self):
        report = {"duplicates": [dup(side("old.py", 1, 8), side("new.py", 1, 8), new=False)]}
        self.assertEqual(duplicate_check.clones_for(report, "new.py"), [])

    def test_clone_within_the_edited_file_is_kept(self):
        report = {"duplicates": [dup(side("new.py", 1, 8), side("new.py", 20, 27))]}
        self.assertEqual(len(duplicate_check.clones_for(report, "new.py")), 1)


class MessageTest(unittest.TestCase):
    def test_lists_location_and_caps_count(self):
        clones = [(side("new.py", n, n + 7), side("old.py", 1, 8), {"kind": "exact", "lines": 8}) for n in range(7)]
        text = duplicate_check.message(clones)
        self.assertIn("new.py:0-7 matches old.py:1-8 (exact, 8 lines)", text)
        self.assertIn("and 2 more", text)


class MainTest(unittest.TestCase):
    def run_main(self, event):
        out = io.StringIO()
        stdin = io.StringIO(event if isinstance(event, str) else json.dumps(event))
        self.assertEqual(duplicate_check.main(stdin, out), 0)
        return out.getvalue()

    def assertFailure(self, output, reason):
        result = json.loads(output)
        self.assertIn("did not run", result["systemMessage"])
        self.assertIn(reason, result["systemMessage"])
        self.assertIn(reason, result["hookSpecificOutput"]["additionalContext"])

    def test_unreadable_event_is_reported(self):
        self.assertFailure(self.run_main("not json"), "JSONDecodeError")

    def test_event_without_file_path_is_reported(self):
        self.assertFailure(self.run_main({"cwd": "/", "tool_input": {}}), "KeyError")

    def test_project_outside_a_repo_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFailure(self.run_main({"cwd": tmp, "tool_input": {"file_path": "x.py"}}), "git rev-parse exited")

    def test_another_repository_is_never_scanned(self):
        with tempfile.TemporaryDirectory() as project, tempfile.TemporaryDirectory() as other, \
                mock.patch.object(duplicate_check, "run_jscpd") as scan:
            for repo in (project, other):
                subprocess.run(["git", "init", "-q", repo], check=True)
            event = {"cwd": project, "tool_input": {"file_path": str(Path(other, "x.py"))}}
            self.assertEqual(self.run_main(event), "")
            scan.assert_not_called()

    def run_with_jscpd(self, **run):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": tmp}):
            root = Path(tmp).resolve()
            with mock.patch.object(duplicate_check, "repo_root", return_value=root), \
                    mock.patch("subprocess.run", **run):
                return self.run_main({"cwd": tmp, "tool_input": {"file_path": "x.py"}})

    def test_missing_npx_is_reported(self):
        self.assertFailure(self.run_with_jscpd(side_effect=FileNotFoundError), "npx is not installed")

    def test_jscpd_timeout_is_reported(self):
        timeout = subprocess.TimeoutExpired("npx", 50)
        self.assertFailure(self.run_with_jscpd(side_effect=timeout), "jscpd ran past 50s")

    def test_jscpd_error_is_reported_with_its_output(self):
        done = subprocess.CompletedProcess([], 1, stdout="", stderr="npm ERR! 404 jscpd\n")
        self.assertFailure(self.run_with_jscpd(return_value=done), "jscpd exited 1: npm ERR! 404 jscpd")

    def test_missing_report_is_reported(self):
        done = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        self.assertFailure(self.run_with_jscpd(return_value=done), "jscpd wrote no report")


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.cache = tempfile.TemporaryDirectory()
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": self.cache.name})
        env.start()
        self.addCleanup(env.stop)

        def git(*args):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

        git("init", "-q")
        (self.root / "old.py").write_text(BODY.format(name="weigh"))
        git("add", ".")
        git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "base")

    def tearDown(self):
        self.tmp.cleanup()
        self.cache.cleanup()

    def edit(self, name, text):
        (self.root / name).write_text(text)
        out = io.StringIO()
        event = {"cwd": str(self.root), "tool_name": "Write", "tool_input": {"file_path": name}}
        duplicate_check.main(io.StringIO(json.dumps(event)), out)
        return out.getvalue()

    def test_copied_function_is_reported(self):
        context = json.loads(self.edit("new.py", BODY.format(name="tally")))
        text = context["hookSpecificOutput"]["additionalContext"]
        self.assertIn("new.py:", text)
        self.assertIn("matches old.py:", text)

    def test_original_code_is_silent(self):
        self.assertEqual(self.edit("new.py", "def greet(name):\n    return f'hello {name}'\n"), "")

    def test_repo_jscpd_config_is_ignored(self):
        (self.root / ".jscpd.json").write_text(json.dumps({"minTokens": 5000}))
        self.assertIn("matches old.py:", self.edit("new.py", BODY.format(name="tally")))


if __name__ == "__main__":
    unittest.main()
