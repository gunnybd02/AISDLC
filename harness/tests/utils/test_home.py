"""Home (utils/plan/home.py): the harness home's clone, where harness files are committed, is found for the repository
it was cloned from, and only for it."""
import contextlib
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from harness.mcp.actions import plan
from harness.utils.contracts import ActionError
from harness.utils.forge import ready
from harness.utils.orchestra import card
from harness.utils.plan import home
from harness.tests import tree
from harness.tests.e2e import git_repo

HARNESS = "https://github.com/Owner/Harness.git"


class HomeTest(unittest.TestCase):
    def setUp(self):
        self.clone = git_repo(self, {".claude/harness/a.py": "X = 1\n"})
        subprocess.run(["git", "-C", str(self.clone), "remote", "add", "origin", HARNESS], check=True)

    def found(self, urls, where=None):
        """home_clone with HARNESS_HOME set to where (the clone's .claude folder by default)."""
        with mock.patch.dict("os.environ", {home.HOME_ENV: str(self.clone / ".claude") if where is None else where}):
            return home.home_clone(urls)

    def test_the_home_clone_is_found_for_its_own_repository_only(self):
        """s1.home.clone: any form of its URL finds the clone; another repository, no home, or a home in no clone
        finds none."""
        for url in ("https://github.com/owner/harness", "git@github.com:Owner/Harness.git", HARNESS + "/"):
            with self.subTest(url=url):
                self.assertEqual(Path(self.found([url])).resolve(), self.clone.resolve())
        self.assertEqual(Path(self.found(["https://github.com/owner/shop", HARNESS])).resolve(), self.clone.resolve())
        self.assertIsNone(self.found(["https://github.com/owner/shop"]))
        self.assertIsNone(self.found([]))
        self.assertIsNone(self.found([HARNESS], where=""))
        self.assertIsNone(self.found([HARNESS], where=str(tree(self, {}))))

    def test_only_the_homes_own_files_need_the_home(self):
        """s1.work.own-checkout: a card of .claude/ files needs the home's clone; harness code and others do not."""
        self.assertTrue(home.needs_home(["harness/a.py", ".claude/docs/x.md"]))
        self.assertTrue(home.needs_home(["./.claude/project/behaviors.json"]))
        self.assertTrue(home.needs_home([".claude\\settings.json"]))
        self.assertFalse(home.needs_home(["harness/utils/plan/fast.py", "harness/tests/e2e/test_fast_ac.py"]))
        self.assertFalse(home.needs_home(["src/.claude.py", "docs/a.md"]))
        self.assertFalse(home.needs_home([]))

    def test_origin_of_reads_the_clone_remote(self):
        """The origin of a folder in a clone, and "" outside any clone."""
        self.assertEqual(home.origin_of(str(self.clone / ".claude")), HARNESS)
        self.assertEqual(home.origin_of(str(tree(self, {}))), "")


SHOP = "https://github.com/owner/shop.git"


class CloneOfTest(unittest.TestCase):
    """clone_of finds a repository's clone by URL; root_of, the ready report and DOCS build on it."""

    def setUp(self):
        self.parent = tree(self, {})  # the server's folder: no clone itself
        self.shop = self.clone_in(self.parent, "shop", SHOP)
        self.harness = self.clone_in(self.parent, "harness", HARNESS)

    def clone_in(self, parent, name, url):
        repo = git_repo(self, {"a.txt": "x\n"})
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", url], check=True)
        dest = Path(parent) / name
        shutil.move(str(repo), str(dest))
        return dest

    def where(self, cwd, home_dir=""):
        """Patch the server's folder and the harness home."""
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch("os.getcwd", return_value=str(cwd)))
        stack.enter_context(mock.patch.dict("os.environ", {home.HOME_ENV: home_dir}))

    def test_ac1_clone_of_looks_in_the_home_then_here_then_subfolders(self):
        """AC1: clone_of(url) finds the clone with the same owner and name: the home's, the server's folder, then
        its subfolders; another URL form of the same repository matches; none otherwise."""
        self.where(self.parent)
        self.assertEqual(Path(home.clone_of("git@github.com:Owner/Shop")).resolve(), self.shop.resolve())
        self.assertEqual(Path(home.clone_of(HARNESS)).resolve(), self.harness.resolve())
        self.assertIsNone(home.clone_of("https://github.com/owner/other"))
        self.assertIsNone(home.clone_of(""))
        self.where(self.shop)  # the server's folder is itself the clone
        self.assertEqual(Path(home.clone_of(SHOP)).resolve(), self.shop.resolve())
        self.where(tree(self, {}), home_dir=str(self.shop))  # the home's clone is found from anywhere
        self.assertEqual(Path(home.clone_of(SHOP)).resolve(), self.shop.resolve())
        self.assertIsNone(home.clone_of(HARNESS))

    def test_ac1_the_current_folders_clone_comes_before_the_homes(self):
        """AC1: the shell door in a second clone of the same repository keeps that clone, not the home's."""
        second = self.clone_in(tree(self, {}), "shop2", SHOP)
        self.where(second, home_dir=str(self.shop))
        self.assertEqual(Path(home.clone_of(SHOP)).resolve(), second.resolve())
        self.assertEqual(Path(plan.root_of({"repos": {"s": {"url": SHOP}}, "files": ["a.py"]})).resolve(),
                         second.resolve())
        self.assertEqual(Path(home.home_clone([SHOP])).resolve(), self.shop.resolve())  # home_only unchanged

    def test_ac2_a_two_repo_plan_works_in_the_clone_it_is_presented_from(self):
        """AC2: a plan naming two repositories, presented from the second one's clone, works there."""
        self.where(self.harness)
        items = {"repos": {"shop": {"url": SHOP}, "h": {"url": HARNESS}}, "files": ["a.py"]}
        self.assertEqual(Path(plan.root_of(items)).resolve(), self.harness.resolve())
        self.where(self.parent)  # the MCP door: the server's folder is no clone; the first one found is taken
        self.assertEqual(Path(plan.root_of(items)).resolve(), self.shop.resolve())

    def test_ac2_root_of_is_the_clone_found_by_url(self):
        """AC2: a plan with repos works in its repository's clone; a plan of .claude/ files in the home's clone; a plan
        with no repos in the server's folder."""
        self.where(self.parent, home_dir=str(self.harness))
        items = {"repos": {"shop": {"url": SHOP}}, "files": ["src/a.py"]}
        self.assertEqual(Path(plan.root_of(items)).resolve(), self.shop.resolve())
        items = {"repos": {"h": {"url": HARNESS}}, "files": [".claude/docs/x.md"]}
        self.assertEqual(Path(plan.root_of(items)).resolve(), self.harness.resolve())
        self.assertEqual(plan.root_of({"files": ["a.py"]}), str(self.parent).replace("\\", "/"))

    def test_ac3_no_clone_refuses_and_names_the_way(self):
        """AC3: no clone of the plan's repos here: the refusal names add_repo, the clone command, present again."""
        self.where(self.parent)
        with self.assertRaises(ActionError) as caught:
            plan.root_of({"repos": {"x": {"url": "https://github.com/owner/missing"}}, "files": ["a.py"]})
        text = str(caught.exception)
        for word in ("add_repo", "clone", "present the plan again", "owner/missing"):
            self.assertIn(word, text)

    def test_ac4_home_clone_is_one_case_of_clone_of(self):
        """AC4: home_clone looks in the home's clone only: not the server's folder or its subfolders."""
        self.where(self.parent, home_dir=str(self.harness))
        self.assertEqual(Path(home.home_clone([SHOP, HARNESS])).resolve(), self.harness.resolve())
        self.assertIsNone(home.home_clone([SHOP]))
        self.where(self.parent)
        self.assertIsNone(home.home_clone([SHOP, HARNESS]))

    def test_ac5_the_ready_line_names_the_clone_or_none_and_never_gates(self):
        """AC5: each ready line ends with the clone found, or none; without a finder the line is as before."""
        repos = {"shop": {"url": SHOP}, "gone": {"url": "https://github.com/owner/gone"}}
        lines = ready.report(repos, None, lambda u: "/work/shop" if "shop" in u else None)
        self.assertTrue(lines[0].endswith("| clone /work/shop"))
        self.assertTrue(lines[1].endswith("| clone none"))
        self.assertEqual(ready.report(repos, None), [ready.ready_line(n, s, None) for n, s in repos.items()])

    def test_ac6_docs_lives_in_home_and_the_files_stay_short(self):
        """AC6: DOCS sits in home.py beside HOME_FILES, card.py imports it; each changed file has at most 400 lines."""
        self.assertEqual(home.DOCS, ".claude/docs/")
        self.assertTrue(home.DOCS.startswith(home.HOME_FILES))
        self.assertIs(card.DOCS, home.DOCS)
        base = Path(home.__file__).resolve().parents[2]
        for rel in ("utils/plan/home.py", "mcp/actions/plan.py", "utils/forge/ready.py", "utils/orchestra/card.py"):
            with self.subTest(file=rel):
                self.assertLessEqual(len((base / rel).read_text(encoding="utf-8").splitlines()), 400)


if __name__ == "__main__":
    unittest.main()
