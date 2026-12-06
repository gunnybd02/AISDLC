"""fast: picking the test modules a change touches, and reading a path as the map keeps it."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from harness.tests import tree
from harness.tests.e2e import git_repo, run
from harness.utils.plan.verify import map_path
from harness.utils.plan.fast import RECORDER, guard, keep, may_read_tree, pick, relative, source_of, summary, top_state

RUNNER = Path(__file__).resolve().parents[1] / "parallel.py"
READER = ("import unittest\nfrom pathlib import Path\n\nclass A(unittest.TestCase):\n    def test_one(self):\n"
          "        Path(__file__).with_name('data.txt').read_text()\n")
PLAIN = "import unittest\n\nclass B(unittest.TestCase):\n    def test_one(self):\n        pass\n"

KNOWN = {"t.a": {"reads": ["pkg/a.py"], "process": False}, "t.b": {"reads": ["pkg/b.py"], "process": False},
         "t.c": {"reads": [], "process": True}}


class FastTest(unittest.TestCase):
    def test_pick_a_reader_a_process_module_and_a_new_module(self):
        self.assertEqual(pick(["t.a", "t.b", "t.c", "t.d"], KNOWN, {"pkg/a.py"}), ["t.a", "t.c", "t.d"])

    def test_pick_an_unused_file_picks_only_the_process_module(self):
        self.assertEqual(pick(["t.a", "t.b", "t.c"], KNOWN, {"x.py"}), ["t.c"])

    def test_source_of_a_cached_file(self):
        self.assertEqual(source_of("/r/pkg/__pycache__/a.cpython-312.pyc"), str(Path("/r/pkg/a.py")))
        self.assertEqual(source_of("/r/pkg/a.py"), "/r/pkg/a.py")

    def test_relative_a_path_under_top(self):
        top = Path(__file__).resolve().parents[3]
        self.assertEqual(relative(str(top / "x" / "y.py"), top), "x/y.py")

    def test_a_process_may_read_the_tree_only_when_it_can(self):
        root = Path(__file__).resolve().parents[3]
        popen = "subprocess.Popen"
        self.assertTrue(may_read_tree(popen, ("python3", ["python3", "x.py"], None, None), root))
        self.assertTrue(may_read_tree(popen, ("ls", ["ls"], str(root), None), root))
        self.assertTrue(may_read_tree(popen, ("cat", ["cat", str(root / "a.py")], None, None), root))
        self.assertFalse(may_read_tree(popen, ("git", ["git", "init", "-q", "/nowhere/x"], None, None), root))
        self.assertTrue(may_read_tree("os.system", ("ls",), root))

    def test_summary_names_the_failures(self):
        row = {"run": 2, "failures": 1, "errors": 0, "skipped": 0, "ok": False}
        text, ok = summary([row], 0.1, 1)
        self.assertFalse(ok)
        self.assertEqual(text.splitlines()[-1], "FAILED (failures=1)")

    def fake(self, files):
        return tree(self, {"fakepkg/__init__.py": "", "fakepkg/tests/__init__.py": "",
                           **{f"fakepkg/tests/{k}": v for k, v in files.items()}})

    def parallel(self, top, map_path):
        return run(RUNNER, "", ["--top", str(top), "--start", str(top / "fakepkg" / "tests"), "--map", str(map_path),
                                "-j", "2"])

    def test_ac1_a_parallel_run_writes_reads_and_process_flag(self):
        """p271.parallelmap.ac1: each module's reads and process flag are in the map under modules."""
        top = self.fake({"test_a.py": READER, "data.txt": "x", "test_b.py": PLAIN})
        map_path = top / "map.json"
        code, out, err = self.parallel(top, map_path)
        self.assertEqual(code, 0, out + err)
        modules = json.loads(map_path.read_text())["modules"]
        self.assertEqual(sorted(modules), ["fakepkg.tests.test_a", "fakepkg.tests.test_b"])
        self.assertIn("fakepkg/tests/data.txt", modules["fakepkg.tests.test_a"]["reads"])
        self.assertNotIn("fakepkg/tests/data.txt", modules["fakepkg.tests.test_b"]["reads"])
        self.assertIs(modules["fakepkg.tests.test_a"]["process"], False)

    def test_ac1_a_plain_run_keeps_the_map_in_the_clone_folder_not_the_work_tree(self):
        """p271.parallelmap.ac1: with no --map the map is at verify.map_path(top); the work tree gets no file."""
        top = git_repo(self, {"fakepkg/__init__.py": "", "fakepkg/tests/__init__.py": "",
                              "fakepkg/tests/test_b.py": PLAIN})
        before = sorted(p.name for p in top.iterdir())
        code, out, err = run(RUNNER, "", ["--top", str(top), "--start", str(top / "fakepkg" / "tests"), "-j", "1"])
        self.assertEqual(code, 0, out + err)
        kept = Path(map_path(top))
        self.assertNotEqual(kept.parent, top)
        self.assertIn("fakepkg.tests.test_b", json.loads(kept.read_text())["modules"])
        self.assertEqual(sorted(p.name for p in top.iterdir()), before)
        plain = self.fake({"test_b.py": PLAIN})  # in no repository: no map at all
        code, out, err = run(RUNNER, "", ["--top", str(plain), "--start", str(plain / "fakepkg" / "tests")])
        self.assertEqual(code, 0, out + err)
        self.assertEqual([p.name for p in plain.iterdir()], ["fakepkg"])

    def test_ac2_old_entries_stay_and_run_modules_get_new_reads(self):
        """p271.parallelmap.ac2: a module not run keeps its entry; a module run again gets its new reads."""
        top = tree(self, {"m.json": json.dumps({"modules": {"t.old": {"reads": ["a.py"], "process": True},
                                                             "t.new": {"reads": ["x.py"], "process": False}}})})
        keep(top / "m.json", ["t.old", "t.new", "t.gone"], [{"name": "t.new", "reads": ["y.py"], "process": True}])
        modules = json.loads((top / "m.json").read_text())["modules"]
        self.assertEqual(modules["t.old"], {"reads": ["a.py"], "process": True})
        self.assertEqual(modules["t.new"], {"reads": ["y.py"], "process": True})
        top = self.fake({"test_a.py": PLAIN})
        map_path = top / "map.json"
        map_path.write_text(json.dumps({"modules": {"fakepkg.tests.test_a": {"reads": ["old"], "process": True}}}))
        code, out, err = self.parallel(top, map_path)
        self.assertEqual(code, 0, out + err)
        entry = json.loads(map_path.read_text())["modules"]["fakepkg.tests.test_a"]
        self.assertNotIn("old", entry["reads"])
        self.assertIs(entry["process"], False)

    def test_ac3_one_hook_per_process_reset_for_each_module(self):
        """p271.parallelmap.ac3: later resets add no hook, and each starts with empty reads."""
        RECORDER.reset("/")
        added, original = [], sys.addaudithook
        sys.addaudithook = added.append
        try:
            RECORDER.reset("/")
            RECORDER.reset("/")
        finally:
            sys.addaudithook = original
        self.assertEqual(added, [])
        RECORDER.reads.add("stale")
        RECORDER.process.append("os.system")
        RECORDER.reset("/")
        self.assertEqual((RECORDER.reads, RECORDER.process), (set(), []))


MOVER = ("import subprocess, unittest\nfrom pathlib import Path\n\nclass M(unittest.TestCase):\n    def test_one(self):\n"
         "        top = Path(__file__).resolve().parents[2]\n"
         "        subprocess.run(['git', '-C', str(top), 'switch', '-q', '-c', 'moved'], check=True)\n")

MADE = ("import subprocess, unittest\nfrom pathlib import Path\n\nclass M(unittest.TestCase):\n    def test_one(self):\n"
        "        top = Path(__file__).resolve().parents[2]\n"
        "        subprocess.run(['git', '-C', str(top), 'branch', 'made'], check=True)\n")


def git(top, *words):
    return subprocess.run(["git", "-C", str(top), *words], capture_output=True, text=True, check=True).stdout.strip()


class GuardTest(unittest.TestCase):
    def repo(self, files=None):
        return git_repo(self, {"fakepkg/__init__.py": "", "fakepkg/tests/__init__.py": "",
                               **(files or {"fakepkg/tests/test_b.py": PLAIN})})

    def test_ac1_a_moved_branch_or_head_fails_naming_the_move(self):
        """p271.fastguard.ac1: a module after which branch or HEAD differs fails, naming before -> after."""
        top = self.repo()
        before = top_state(top)
        self.assertEqual(before[0], "work")
        git(top, "commit", "-q", "--allow-empty", "-m", "more")
        note = guard(top, before)
        self.assertIn(f"work @ {before[1][:12]} -> work @ {top_state(top)[1][:12]}", note)
        top = self.repo({"fakepkg/tests/test_m.py": MOVER})
        code, out, err = run(RUNNER, "", ["--top", str(top), "--start", str(top / "fakepkg" / "tests"), "-j", "1"])
        self.assertEqual(code, 1, out + err)
        self.assertIn("moved the repository: work @", out)
        self.assertIn("-> moved @", out)

    def test_ac2_a_switched_branch_is_put_back_by_a_plain_switch(self):
        """p271.fastguard.ac2: the branch is put back with git switch (the work stays); a failed switch is named."""
        top = self.repo()
        before = top_state(top)
        git(top, "switch", "-q", "-c", "other")
        (top / "keep.txt").write_text("x")
        git(top, "add", "keep.txt")
        self.assertIn("put back with git switch", guard(top, before))
        self.assertEqual(git(top, "symbolic-ref", "--short", "HEAD"), "work")
        self.assertEqual(top_state(top), before)
        self.assertEqual((top / "keep.txt").read_text(), "x")  # no reset: the staged file survives
        git(top, "switch", "-q", "-c", "third")
        note = guard(top, ("gone-branch", before[1]))
        self.assertIn("git switch back failed", note)
        self.assertEqual(git(top, "symbolic-ref", "--short", "HEAD"), "third")

    def test_ac3_both_runners_check_and_a_quiet_run_reports_as_before(self):
        """p271.fastguard.ac3: parallel.py and fast.py check after each module; nothing moved, nothing reported."""
        from harness.utils.plan import fast as fast_module
        script = Path(fast_module.__file__)
        top = self.repo({"fakepkg/tests/test_m.py": MOVER})
        code, out, err = run(script, "", ["--top", str(top), "--start", str(top / "fakepkg" / "tests"),
                                          "--map", str(top / "m.json"), "-j", "1"])
        self.assertEqual(code, 1, out + err)
        self.assertIn("moved the repository", out)
        self.assertEqual(top_state(top)[0], "work")  # put back
        quiet = self.repo()
        self.assertEqual(guard(quiet, top_state(quiet)), "")
        for runner, args in ((script, ["--map", str(quiet / "m.json")]), (RUNNER, [])):
            code, out, err = run(runner, "", ["--top", str(quiet), "--start", str(quiet / "fakepkg" / "tests"),
                                              "-j", "1", *args])
            self.assertEqual(code, 0, out + err)
            self.assertNotIn("moved the repository", out)

    def test_p278_guardbranch_ac1_a_new_branch_fails_naming_it(self):
        """p278.guardbranch.ac1: a module after which a new local branch exists fails, naming the branch."""
        top = self.repo({"fakepkg/tests/test_m.py": MADE})
        code, out, err = run(RUNNER, "", ["--top", str(top), "--start", str(top / "fakepkg" / "tests"), "-j", "1"])
        self.assertEqual(code, 1, out + err)
        self.assertIn("a new branch made", out)

    def test_p278_guardbranch_ac2_a_branch_an_older_one_holds_is_deleted(self):
        """p278.guardbranch.ac2: a new branch whose tip an older branch holds is deleted, and the failure says so."""
        top = self.repo()
        before = top_state(top)
        git(top, "branch", "dup")
        note = guard(top, before)
        self.assertIn("a new branch dup (tip held by work) was deleted", note)
        self.assertNotIn("dup", git(top, "branch", "--format=%(refname:short)").split())

    def test_p278_guardbranch_ac3_a_branch_with_a_new_commit_is_kept_and_named(self):
        """p278.guardbranch.ac3: a new branch with a commit no older branch holds is kept, named, and fails."""
        top = self.repo()
        before = top_state(top)
        git(top, "switch", "-q", "-c", "fresh")
        git(top, "commit", "-q", "--allow-empty", "-m", "new")
        note = guard(top, before)
        self.assertIn("a new branch fresh holds a commit no older branch holds: kept", note)
        self.assertIn("fresh", git(top, "branch", "--format=%(refname:short)").split())
        self.assertEqual(git(top, "symbolic-ref", "--short", "HEAD"), "work")


if __name__ == "__main__":
    unittest.main()
