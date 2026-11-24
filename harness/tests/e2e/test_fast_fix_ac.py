"""Acceptance tests of the fastfix child (locked): fast.py gives the plain suite's results (the tests' own processes
inherit no path setting of the runner, and no bytecode is left), and a module counts as one that always runs only when
a process it starts may read the tree: one that runs Python, or works inside the tree; git in a temp folder does not.
Each fake test writes its name to a log outside the tree, so the tests see exactly which modules ran."""
import os
import subprocess
import sys
import unittest

from harness.tests import CODE_DIR, tree

FAST = CODE_DIR / "harness" / "utils" / "plan" / "fast.py"
LOG = ("import os\n\n\ndef ran(name):\n    with open(os.environ['FASTFIX_LOG'], 'a', encoding='utf-8') as f:\n"
       "        f.write(name + '\\n')\n")
FILES = {
    "pkg/__init__.py": "",
    "pkg/a.py": "X = 1\n",
    "pkg/b.py": "Y = 2\n",
    "pkg/scripts/run.py": "from helper import VALUE\n\nprint(VALUE)\n",
    "pkg/scripts/helper.py": "VALUE = 7\n",
    "pkg/tests/__init__.py": "",
    "pkg/tests/log.py": LOG,
    "pkg/tests/test_a.py": "import unittest\n\nfrom pkg import a\nfrom pkg.tests.log import ran\n\n\n"
                           "class A(unittest.TestCase):\n    def test_x(self):\n        ran('a')\n"
                           "        self.assertEqual(a.X, 1)\n",
    "pkg/tests/test_s.py": "import subprocess\nimport sys\nimport unittest\nfrom pathlib import Path\n\n"
                           "from pkg.tests.log import ran\n\n\n"
                           "class S(unittest.TestCase):\n    def test_script_imports_its_folder(self):\n        ran('s')\n"
                           "        script = Path(__file__).resolve().parents[1] / 'scripts' / 'run.py'\n"
                           "        p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)\n"
                           "        self.assertEqual((p.returncode, p.stdout.strip()), (0, '7'), p.stderr)\n",
    "pkg/tests/test_g.py": "import shutil\nimport subprocess\nimport tempfile\nimport unittest\n\n"
                           "from pkg.tests.log import ran\n\n\n"
                           "class G(unittest.TestCase):\n    def test_git_in_a_temp_folder(self):\n        ran('g')\n"
                           "        folder = tempfile.mkdtemp()\n        self.addCleanup(shutil.rmtree, folder, True)\n"
                           "        subprocess.run(['git', 'init', '-q', folder], check=True)\n",
    "pkg/tests/test_t.py": "import subprocess\nimport unittest\nfrom pathlib import Path\n\n"
                           "from pkg.tests.log import ran\n\n\n"
                           "class T(unittest.TestCase):\n    def test_a_process_in_the_tree(self):\n        ran('t')\n"
                           "        here = Path(__file__).resolve().parents[2]\n"
                           "        subprocess.run(['ls'], cwd=here, check=True, capture_output=True)\n",
}


class FastFixAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, FILES)
        self.map = self.root / "map.json"
        self.log = tree(self, {"log.txt": ""}) / "log.txt"

    def fast(self, *more):
        """Run fast.py in the root on two workers, the log emptied first; (exit code, all its output, the last line
        of its stdout, the sorted names of the modules that ran)."""
        self.log.write_text("", encoding="utf-8")
        p = subprocess.run([sys.executable, str(FAST), "--top", str(self.root), "--start",
                            str(self.root / "pkg" / "tests"), "--map", str(self.map), "-j", "2", *more],
                           cwd=self.root, capture_output=True, text=True, timeout=180,
                           env={**os.environ, "FASTFIX_LOG": str(self.log)})
        ran = sorted(self.log.read_text(encoding="utf-8").split())
        return p.returncode, p.stdout + p.stderr, (p.stdout.strip().splitlines() or [""])[-1], ran

    def test_ac1_a_script_that_imports_its_own_folder_passes(self):
        code, out, last, ran = self.fast("--full")
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 4 tests", out)
        self.assertEqual(last, "OK", out)
        self.assertEqual(ran, ["a", "g", "s", "t"])

    def test_ac2_no_bytecode_is_left(self):
        code, out, _, _ = self.fast("--full")
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(str(p.relative_to(self.root)) for p in self.root.rglob("__pycache__")), [])

    def test_ac3_an_unused_file_picks_only_the_modules_whose_processes_may_read_the_tree(self):
        code, out, _, _ = self.fast("--full")
        self.assertEqual(code, 0, out)
        code, out, _, ran = self.fast("--changed", "pkg/b.py")
        self.assertEqual(code, 0, out)
        self.assertIn("Picked 2 of 4 modules", out)
        self.assertEqual(ran, ["s", "t"])

    def test_ac4_a_changed_module_adds_its_user_and_never_the_git_module(self):
        code, out, _, _ = self.fast("--full")
        self.assertEqual(code, 0, out)
        code, out, _, ran = self.fast("--changed", "pkg/a.py")
        self.assertEqual(code, 0, out)
        self.assertIn("Picked 3 of 4 modules", out)
        self.assertEqual(ran, ["a", "s", "t"])


if __name__ == "__main__":
    unittest.main()
