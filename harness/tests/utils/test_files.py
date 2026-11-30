"""h8.edit-gate: the files a plan allows: its patterns (** any run, * no /, ? one character, a trailing / a folder), its
add file grants and drop grants (the newest decides), and a folder above a planned file (its mkdir)."""
import unittest

from harness.gear.translate.planfiles import allowed
from harness.utils.plan.files import allows, holds, is_test, named, rel_key
from harness.tests import tree

PLAN = {"files": ["src/**/*.py", "docs/", "a?.md", "one.py"], "tests": ["tests/test_*.py"],
        "grants": [("add", "x/y.txt"), ("drop", "one.py")]}


class FilesTest(unittest.TestCase):
    def test_patterns_grants_and_folders(self):
        cases = {"src/a.py": True, "src/deep/b/c.py": True, "src/a.js": False, "docs/x/y.md": True, "ab.md": True,
                 "abc.md": False, "tests/test_a.py": True, "tests/sub/test_a.py": False, "x/y.txt": True,
                 "one.py": False, "README.md": False}
        for rel, allowed in cases.items():
            with self.subTest(rel=rel):
                self.assertEqual(allows(PLAN, rel), allowed)

    def test_the_newest_grant_decides(self):
        self.assertTrue(allows({**PLAN, "grants": [("drop", "one.py"), ("add", "one.py")]}, "one.py"))

    def test_a_folder_above_a_planned_file_is_held(self):
        self.assertTrue(holds({"files": ["src/new/a.py"]}, "src/new"))
        self.assertFalse(holds({"files": ["src/new/a.py"]}, "lib"))

    def test_the_gate_uses_them_on_real_paths(self):
        root = str(tree(self, {})).replace("\\", "/")
        plan = {**PLAN, "root": root}
        self.assertTrue(allowed(plan, f"{root}/src/k/z.py"))
        self.assertTrue(allowed(plan, f"{root}/src"))  # mkdir src: held? no file named under src
        self.assertFalse(allowed(plan, f"{root}/one.py"))
        self.assertFalse(allowed(plan, "/elsewhere/src/a.py"))

    def test_a_plan_without_tests_names_its_files(self):
        self.assertEqual(named({"files": ["docs/a.md"]}), {rel_key("docs/a.md")})

    def test_s2_files_bytecode_is_no_test_file(self):
        """s2.files.bytecode (plan 199): a .pyc or .pyo file, or any file under __pycache__, is no test file, even
        under tests; the test files beside it still are."""
        for rel in ("tests/ac/__pycache__/test_hug_ac.cpython-313.pyc", "tests/test_a.pyc", "test_a.PYO",
                    "tests/__pycache__/notes.txt", "__pycache__/hug.cpython-313.pyc"):
            with self.subTest(rel=rel):
                self.assertFalse(is_test(rel))
        for rel in ("tests/ac/test_hug_ac.py", "src/test_a.py", "a.spec.ts", "tests/data.json"):
            with self.subTest(rel=rel):
                self.assertTrue(is_test(rel))


if __name__ == "__main__":
    unittest.main()
