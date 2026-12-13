"""h21.release: a release is the code as it stands, named by the sha of its content, copied once into state/live/<sha>;
current names the one in force and only a whole release can be."""
import unittest

from harness.utils.gateway.release import build, current, entry_of, home_of, publish, release_dir, stamp, work_code
from harness.tests import tree

CODE = {"harness/__init__.py": "", "harness/a.py": "A = 1\n", "entry/boot.py": "x\n", "harness/entry/hook.py": "h\n", "harness/nets/n.py": "n\n", "harness/tests/test_a.py": "t\n",
        "project.json": "{}", "docs/a.md": "d\n", "harness/__pycache__/a.pyc": "junk"}


class ReleaseTest(unittest.TestCase):
    def test_the_sha_reads_the_code_only(self):
        home = tree(self, CODE)
        sha = stamp(home)
        (home / "project.json").write_text('{"name": "x"}')
        (home / "harness" / "__pycache__" / "a.pyc").write_text("other junk")
        self.assertEqual(stamp(home), sha)
        (home / "docs" / "a.md").write_text("another word\n")
        self.assertEqual(stamp(home), sha)  # a doc is no code
        (home / "harness" / "tests" / "test_a.py").write_text("t2\n")
        after_test = stamp(home)
        self.assertNotEqual(after_test, sha)  # the nets and the tests are inside the harness: part of the release
        (home / "harness" / "a.py").write_text("A = 2\n")
        self.assertNotEqual(stamp(home), after_test)

    def test_the_code_is_found_with_harness_inside_the_home_or_beside_it(self):
        """s1.code.work: the old layout (.claude/harness/) and the one with harness/ at the repository root give the
        same code, the same sha and the same release; a home's code folder and a code folder's home go both ways."""
        code = {k: v for k, v in CODE.items() if k.startswith("harness/")}
        old = tree(self, {f".claude/{k}": v for k, v in code.items()})
        new = tree(self, {**code, ".claude/project.json": "{}"})
        self.assertEqual((work_code(old / ".claude"), work_code(new / ".claude")), (old / ".claude", new))
        self.assertEqual((home_of(old / ".claude"), home_of(new)), (old / ".claude", new / ".claude"))
        self.assertEqual(stamp(new / ".claude"), stamp(old / ".claude"))
        sha = build(new / ".claude")
        copy = release_dir(new / ".claude", sha)
        self.assertEqual((copy / "harness" / "a.py").read_text(), "A = 1\n")
        self.assertEqual([p.name for p in copy.iterdir()], ["harness"])  # the same shape in both layouts
        self.assertEqual(work_code(copy), copy)

    def test_a_release_can_be_built_from_a_source_folder_and_not_from_the_work_tree(self):
        """s3.release.source: build(home, source) copies the source's code and names it by the source's sha; the home's
        own work tree is left out."""
        code = {k: v for k, v in CODE.items() if k.startswith("harness/")}
        home = tree(self, {**code, ".claude/project.json": "{}"})
        other = tree(self, {**code, "harness/a.py": "A = 9\n"})
        sha = build(home / ".claude", other)
        self.assertEqual(sha, stamp(other))
        self.assertNotEqual(sha, stamp(home / ".claude"))
        self.assertEqual((release_dir(home / ".claude", sha) / "harness" / "a.py").read_text(), "A = 9\n")

    def test_next_names_a_built_release_that_waits_and_is_not_the_one_in_force(self):
        """s2.next: waiting gives the sha named next when its release is built and not in force; a gone or current one
        is none; read_live and drop_live read and delete a file of state/live."""
        from harness.utils.gateway.release import drop_live, read_live, wait_for, waiting
        code = {k: v for k, v in CODE.items() if k.startswith("harness/")}
        home = tree(self, {**code, ".claude/project.json": "{}"}) / ".claude"
        sha = build(home)
        self.assertIsNone(waiting(home))
        wait_for(home, sha)
        self.assertEqual(waiting(home), sha)
        publish(home, sha)
        self.assertIsNone(waiting(home))  # in force now
        wait_for(home, "0" * 12)
        self.assertIsNone(waiting(home))  # not built
        self.assertEqual(read_live(home, "next"), "0" * 12)
        drop_live(home, "next")
        self.assertEqual(read_live(home, "next"), "")

    def test_leftover_bytecode_of_the_old_place_never_decides_the_layout(self):
        """s2.layout.init: a pull of the move leaves ignored __pycache__ folders in .claude/harness/; the code is still
        the root's harness/, and a release built from it holds that code."""
        code = {k: v for k, v in CODE.items() if k.startswith("harness/")}
        moved = tree(self, {**code, ".claude/project.json": "{}", ".claude/harness/gear/__pycache__/a.pyc": "junk"})
        self.assertEqual(work_code(moved / ".claude"), moved)
        copy = release_dir(moved / ".claude", build(moved / ".claude"))
        self.assertEqual((copy / "harness" / "a.py").read_text(), "A = 1\n")

    def test_build_copies_the_code_and_publish_puts_it_in_force(self):
        home = tree(self, CODE)
        self.assertIsNone(current(home))
        sha = build(home)
        copy = release_dir(home, sha)
        self.assertEqual((copy / "harness" / "a.py").read_text(), "A = 1\n")
        self.assertFalse((copy / "harness" / "__pycache__").exists())
        self.assertFalse((copy / "project.json").exists())
        self.assertTrue((copy / "harness" / "tests" / "test_a.py").is_file())
        self.assertEqual([p.name for p in copy.iterdir()], ["harness"])  # a release is the harness folder only
        self.assertEqual(entry_of(copy, "hook"), copy / "harness" / "entry" / "hook.py")  # its one entry folder
        self.assertEqual(build(home), sha)  # once per sha
        publish(home, sha)
        self.assertEqual(current(home), sha)
        publish(home, "0" * 12)
        self.assertIsNone(current(home))  # a release that is not there is none


if __name__ == "__main__":
    unittest.main()
