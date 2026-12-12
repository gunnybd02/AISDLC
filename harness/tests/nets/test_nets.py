"""h1.blocks-and-nets: each net finds its break in a fake tree and nothing in the real one."""
import unittest

import ast
import json

from harness import nets
from harness.nets import (bridges_net, english_net, entry_net, hints_net, imports_net, layout_net, owners_net,
                          size_net, verdict_net)
from harness.tests import CODE_DIR, HOME_DIR, tree

NETS = (layout_net, imports_net, bridges_net, size_net, verdict_net, entry_net, hints_net, owners_net, english_net)


def joined(net, test, files):
    return " ".join(net.check(tree(test, files)))


class RealTreeTest(unittest.TestCase):
    def test_the_real_tree_is_clean(self):
        for net in NETS:
            with self.subTest(net=net.__name__):
                self.assertEqual(net.check(CODE_DIR), [])


class LayoutNetTest(unittest.TestCase):
    def test_a_file_out_of_the_declared_places_is_reported(self):
        for rel in ("harness/gear/sub/x.py", "notes.txt", "harness/gear/rules/x.py"):
            with self.subTest(rel=rel):
                self.assertIn(rel, joined(layout_net, self, {rel: ""}))

    def test_a_second_entry_folder_cannot_come_back(self):
        for rel in ("entry/boot.py", "entry/install.py"):  # the forwarders of the old paths are gone: one entry folder
            with self.subTest(rel=rel):
                self.assertIn(rel, joined(layout_net, self, {rel: ""}))
        self.assertEqual(layout_net.check(tree(self, {"harness/entry/hook.py": ""})), [])
        self.assertFalse((HOME_DIR / "entry").exists())

    def test_declared_places_pass_and_double_star_crosses_folders(self):
        files = {"harness/gear/decide/arbiter.py": "", "harness/tests/gear/deep/test_x.py": "",
                 "harness/mcp/skill_docs/a/SKILL.md": ""}
        self.assertEqual(layout_net.check(tree(self, files)), [])

    def test_state_and_caches_are_not_read(self):
        files = {"state/harness.db": "", "harness/gear/__pycache__/x.pyc": "", "project/behaviors.json": ""}
        self.assertEqual(layout_net.check(tree(self, files)), [])

    def test_ac6_the_harnesss_export_folders_are_not_read_but_a_like_named_file_elsewhere_is(self):
        """p138.ticketfolder.ac6: AC6: a file under .harness-export/ is skipped, as __pycache__ is."""
        root = tree(self, {"harness/.harness-export/a.db.xz": "", "harness/gear/.harness-export/.gitignore": "",
                           "harness/.harness-export.py": ""})
        found = [rel for rel, _ in nets.files(root)]
        self.assertEqual(found, ["harness/.harness-export.py"])

    def test_s2_a_file_git_tracks_inside_a_harness_export_folder_is_read_an_untracked_copy_is_not(self):
        """s2.nets.tracked (plan 150): the nets read a file git tracks inside a .harness-export folder (force-added,
        it would otherwise escape every net); the git-ignored copies beside it are still skipped."""
        import subprocess
        root = tree(self, {".claude/settings.json": "{}", "harness/.harness-export/a.db.xz": "",
                           "harness/gear/.harness-export/forced.py": "x = 1\n", "harness/gear/ok.py": ""})  # a repo root
        run = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)  # noqa: E731
        run("init", "-q")
        run("add", "harness/gear/ok.py")
        run("add", "-f", "harness/gear/.harness-export/forced.py")
        found = [rel for rel, _ in nets.files(root)]
        self.assertEqual(found, ["harness/gear/.harness-export/forced.py", "harness/gear/ok.py"])

    def test_a_broken_layout_file_is_a_problem_not_a_crash(self):
        bad = tree(self, {"layout.json": "{"})
        self.assertIn("layout.json", " ".join(layout_net.check(tree(self, {}), bad / "layout.json")))

    def test_only_the_old_harness_record_is_skipped_under_project(self):
        self.assertIn("project/hidden.py", joined(layout_net, self, {"project/hidden.py": ""}))


class ImportsNetTest(unittest.TestCase):
    def test_a_block_importing_another_block_is_reported(self):
        for text in ("import harness.mcp.hooks", "import harness.mcp.hooks as h", "from harness import mcp",
                     "from harness.mcp import hooks", "from ..mcp import hooks", "from ..assemble.runner import R"):
            with self.subTest(text=text):
                self.assertIn("harness/gear/a.py", joined(imports_net, self, {"harness/gear/a.py": text + "\n"}))

    def test_a_block_may_import_itself_and_the_utils_library(self):
        text = "import os\nfrom harness.gear import decide\nfrom . import decide\nfrom harness.utils.contracts import ALLOW\n"
        self.assertEqual(joined(imports_net, self, {"harness/gear/a.py": text}), "")

    def test_mcp_and_assemble_are_held_too(self):
        self.assertIn("harness/mcp/a.py", joined(imports_net, self, {"harness/mcp/a.py": "import harness.gear.decide\n"}))
        self.assertIn("harness/assemble/a.py",
                      joined(imports_net, self, {"harness/assemble/a.py": "from harness.mcp import hooks\n"}))
        ok = "from harness.assemble import loader\nfrom harness.utils import contracts\n\n\ndef f():\n    import harness.nets.size_net\n"
        self.assertEqual(joined(imports_net, self, {"harness/assemble/a.py": ok}), "")

    def test_assemble_imports_the_nets_only_inside_a_function(self):
        for text in ("from harness.nets import size_net\n",
                     "try:\n    import harness.nets.size_net\nexcept ImportError:\n    pass\n"):
            with self.subTest(text=text):
                self.assertIn("harness/assemble/a.py", joined(imports_net, self, {"harness/assemble/a.py": text}))

    def test_a_file_that_does_not_decode_breaks_no_net_and_is_reported_once(self):
        root = tree(self, {})
        (root / "harness" / "gear" / "detect").mkdir(parents=True)
        (root / "harness" / "gear" / "detect" / "a.py").write_bytes(b"x = '\xe9'\n")
        found = [p for net in NETS for p in net.check(root)]
        self.assertEqual(len(found), 1)
        self.assertIn("does not decode", found[0])

    def test_a_file_that_does_not_parse_is_reported_once_and_breaks_no_net(self):
        files = {"harness/gear/a.py": "def (:\n"}
        self.assertIn("does not parse", joined(imports_net, self, files))
        for net in (bridges_net, verdict_net, entry_net):
            with self.subTest(net=net.__name__):
                self.assertEqual(net.check(tree(self, files)), [])

    def test_utils_imports_no_block(self):
        self.assertIn("harness/utils/a.py", joined(imports_net, self, {"harness/utils/a.py": "import harness.gear.decide\n"}))

    def test_entry_imports_only_assemble(self):
        self.assertIn("harness/entry/hook.py",
                      joined(imports_net, self, {"harness/entry/hook.py": "from harness.gear import decide\n"}))
        ok = "def main():\n    from harness.assemble.engine.build import run_hook\n"
        self.assertEqual(joined(imports_net, self, {"harness/entry/hook.py": ok}), "")

    def test_a_dynamic_import_outside_the_loader_is_reported(self):
        for text in ("import importlib", "from importlib import import_module", "__import__('harness.mcp')"):
            with self.subTest(text=text):
                self.assertIn("dynamic", joined(imports_net, self, {"harness/assemble/runner.py": text + "\n"}))
        self.assertEqual(joined(imports_net, self, {"harness/assemble/engine/loader.py": "import importlib\n"}), "")


    def test_a_third_party_package_text_as_code_and_sys_path_are_reported(self):
        files = {"harness/utils/a.py": "import requests\nfrom yaml import safe_load\nimport json\n",
                 "harness/gear/b.py": "def f(text):\n    return eval(text)\n",
                 "harness/mcp/c.py": "import sys\n\nsys.path.insert(0, '/x')\n",
                 "harness/entry/hook.py": "import sys\n\nsys.path.insert(0, '/x')\n",  # an entry finds its code
                 "harness/assemble/engine/loader.py": "def f(t):\n    return compile(t, 'x', 'exec')\n"}
        self.assertEqual(imports_net.check(tree(self, files)), [
            "imports: harness/gear/b.py:2 runs a text as code (eval)",
            "imports: harness/mcp/c.py:3 sys.path is edited or read: modules are found by their package only",
            "imports: harness/utils/a.py:1 imports requests, which is neither the standard library nor harness",
            "imports: harness/utils/a.py:2 imports yaml.safe_load, which is neither the standard library nor harness"])

    def test_only_the_sandbox_worker_of_mcp_may_run_a_text_as_code(self):
        """sandbox.text-as-code: the worker that runs a model's script is let run text; a sibling file is not."""
        run = "def f(text):\n    exec(compile(text, 'x', 'exec'))\n"
        self.assertEqual(joined(imports_net, self, {"harness/mcp/tools/code_worker.py": run}), "")
        found = joined(imports_net, self, {"harness/mcp/tools/code_other.py": run})
        self.assertIn("harness/mcp/tools/code_other.py:2 runs a text as code (exec)", found)
        self.assertIn("(compile)", found)

    def test_an_entry_imports_only_the_named_wiring_modules(self):
        files = {"harness/entry/cli.py": ("def main():\n    from harness.assemble.engine.cli_wire import run_cli\n"
                                          "    from harness.assemble.engine.runner import Runner\n")}
        found = imports_net.check(tree(self, files))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("imports: harness/entry/cli.py:3 imports harness.assemble.engine.runner.Runner;"
                                            " entry may import only harness.assemble.engine.build"), found[0])


class BridgesNetTest(unittest.TestCase):
    def test_a_file_that_only_re_exports_is_reported(self):
        for text in ("from harness.gear.decide.arbiter import Decide\n",
                     "from harness.gear.decide.arbiter import Decide\nD2 = Decide\n__all__ = ['D2']\n"):
            with self.subTest(text=text):
                self.assertIn("harness/gear/b.py", joined(bridges_net, self, {"harness/gear/b.py": text}))

    def test_a_file_with_code_or_only_a_docstring_passes(self):
        files = {"harness/gear/b.py": "import os\n\ndef f():\n    return os.sep\n", "harness/gear/__init__.py": '"""x"""\n'}
        self.assertEqual(bridges_net.check(tree(self, files)), [])


class SizeNetTest(unittest.TestCase):
    def test_a_long_python_or_markdown_file_is_reported(self):
        files = {"harness/gear/a.py": "x = 1\n" * 401, "docs/a.md": "x\n" * 301}
        found = joined(size_net, self, files)
        self.assertIn("harness/gear/a.py", found)
        self.assertIn("docs/a.md", found)

    def test_files_at_the_limit_pass(self):
        files = {"harness/gear/a.py": "x = 1\n" * 400, "docs/a.md": "x\n" * 300}
        self.assertEqual(size_net.check(tree(self, files)), [])

    def test_s1_nets_size_code_docstrings_are_not_counted_but_the_whole_file_is_capped(self):
        """s1.nets.size-code: docstrings no longer count toward the 400 lines of code; a file over 700 lines in all
        is still reported; .md stays at 300."""
        doc = 'def f() -> int:\n    """One.\n' + "    more words\n" * 200 + '    """\n    return 1\n'
        ok = '"""Module."""\n' + doc + "x = 1\n" * 300  # 300 lines of code + a long docstring: 506 lines in all
        self.assertEqual(size_net.check(tree(self, {"harness/gear/a.py": ok})), [])
        self.assertLessEqual(size_net.code_lines(ok), 400)
        found = joined(size_net, self, {"harness/gear/b.py": "x = 1\n" * 401,
                                        "harness/gear/c.py": doc + doc + doc + doc})
        self.assertIn("harness/gear/b.py has 401 lines of code", found)
        self.assertIn("harness/gear/c.py has 816 lines in all, at most 700", found)
        self.assertEqual(size_net.code_lines("def (:\n" * 3), 3)  # not Python: every line counts


class VerdictNetTest(unittest.TestCase):
    def test_a_verdict_word_outside_decide_and_contracts_is_reported(self):
        for word in ("allow", "ask", "refuse", "deny"):
            with self.subTest(word=word):
                self.assertIn("harness/mcp/a.py", joined(verdict_net, self, {"harness/mcp/a.py": f"X = '{word}'\n"}))

    def test_a_verdict_made_outside_decide_is_reported(self):
        for text in ("from harness.utils.contracts import REFUSE\n",
                     "from harness.utils import contracts\nV = contracts.Verdict(contracts.REFUSE)\n",
                     "from harness.utils.contracts import Verdict\nV = Verdict('x')\n",
                     "from harness.utils.contracts import Verdict\ndef f(v: Verdict = Verdict('x')) -> int:\n    return 1\n",
                     "import harness.utils.contracts as c\nX = c.ASK\n"):
            with self.subTest(text=text):
                self.assertIn("harness/gear/a.py", joined(verdict_net, self, {"harness/gear/a.py": text}))

    def test_a_type_hint_may_name_verdict(self):
        text = ("from harness.utils.contracts import Verdict\nfrom harness.utils import contracts\n\n"
                "def f(v: Verdict, w: 'contracts.Verdict' = None) -> list[contracts.Verdict]:\n    x: Verdict = v\n"
                "    return [x]\n")
        self.assertEqual(verdict_net.check(tree(self, {"harness/gear/a.py": text})), [])

    def test_decide_contracts_and_longer_text_pass(self):
        files = {"harness/gear/decide/arbiter.py": "X = 'ask'\n", "harness/utils/contracts.py": "Y = 'deny'\n",
                 "harness/mcp/a.py": '"""We ask nothing."""\nX = "ask the user"\n'}
        self.assertEqual(verdict_net.check(tree(self, files)), [])



class HintsNetTest(unittest.TestCase):
    """h25.hints: every function of the harness says what it takes and gives."""

    def test_a_function_without_hints_or_docstring_is_reported(self):
        text = ('"""m"""\n\n\ndef f(a, b: int):\n    return a\n\n\nclass C:\n    def m(self, x: int) -> int:\n'
                '        return x\n\n    @staticmethod\n    def s(y) -> None:\n        """s"""\n')
        found = hints_net.check(tree(self, {"harness/gear/a.py": text}))
        self.assertEqual(found, ["hints: harness/gear/a.py:4 f has no hint for a, return",
                                 "hints: harness/gear/a.py:4 f has no docstring",
                                 "hints: harness/gear/a.py:9 m has no docstring",
                                 "hints: harness/gear/a.py:13 s has no hint for y"])

    def test_full_hints_a_docstring_and_a_bare_closure_pass(self):
        text = ('"""m"""\n\n\ndef f(a: int, *rest: str, **more: int) -> int:\n    """f"""\n'
                '    def inner(x: int) -> int:\n        return x\n    return inner(a)\n\n\n'
                'class C:\n    """c"""\n\n    def m(self, x: int) -> None:\n        """m"""\n')
        files = {"harness/gear/a.py": text, "harness/tests/gear/test_a.py": "def test_x(self):\n    pass\n"}
        self.assertEqual(hints_net.check(tree(self, files)), [])  # a test file is not read

    def test_the_harness_says_what_every_function_takes_and_gives(self):
        self.assertEqual(hints_net.check(CODE_DIR), [])

class EntryNetTest(unittest.TestCase):
    def test_a_harness_import_at_the_top_of_an_entry_script_is_reported(self):
        for text in ("from harness.assemble.engine.build import run_hook\n", "import json\nimport harness.assemble.engine.build\n",
                     "try:\n    import harness.assemble.engine.build\nexcept ImportError:\n    pass\n",
                     "if True:\n    from harness.assemble import build\n"):
            with self.subTest(text=text):
                self.assertIn("imports harness", joined(entry_net, self, {"harness/entry/hook.py": MAIN + text}))

    def test_an_entry_whose_main_does_not_catch_everything_is_reported(self):
        nested = "def main():\n    def inner():\n        try:\n            pass\n        except BaseException:\n" \
                 "            return 2\n"
        for text in ("import sys\n", "def main():\n    try:\n        pass\n    except Exception:\n        return 2\n",
                     nested):
            with self.subTest(text=text):
                self.assertIn("BaseException", joined(entry_net, self, {"harness/entry/hook.py": text}))

    def test_stdlib_at_the_top_and_the_harness_inside_main_pass(self):
        text = "import sys\nfrom pathlib import Path\n\n" + MAIN
        self.assertEqual(joined(entry_net, self, {"harness/entry/hook.py": text}), "")

    def test_an_entry_inside_the_harness_is_held_to_the_same_rule(self):
        bad = MAIN + "from harness.assemble.engine.build import run_hook\n"
        self.assertIn("harness/entry/hook.py", joined(entry_net, self, {"harness/entry/hook.py": bad}))
        self.assertIn("BaseException", joined(entry_net, self, {"harness/entry/cli.py": "import sys\n"}))
        self.assertEqual(joined(entry_net, self, {"harness/gear/x.py": bad}), "")  # not an entry


MAIN = ("def main():\n    try:\n        from harness.assemble.engine.build import run_hook\n"
        "    except BaseException:\n        return 2\n\n\n")



BODY = ('    """Join the words."""\n    out = []\n    for word in words:\n        if word:\n'
        '            out.append(word.strip())\n    return " ".join(out)\n')


class OwnersNetTest(unittest.TestCase):
    def test_a_copied_function_body_is_reported_with_both_places(self):
        files = {"harness/utils/a.py": "def join(words):\n" + BODY,
                 "harness/gear/b.py": "def glue(words):\n" + BODY.replace("Join the words", "Glue them"),
                 "harness/tests/utils/test_a.py": "def join(words):\n" + BODY}  # tests are free
        self.assertEqual(owners_net.check(tree(self, files)),
                         ["owners: harness/utils/a.py:1 join is a copy of harness/gear/b.py:1 glue; import the one owner "
                          "instead"])
        self.assertEqual(owners_net.check(tree(self, {"harness/utils/a.py": "def x():\n    return 1\n",
                                                      "harness/gear/b.py": "def y():\n    return 1\n"})), [])

    def test_a_looked_up_port_in_an_action_is_reported(self):
        text = ('ACTIONS = [("plan.show", "Show")]\n\n\nclass Show:\n    def run(self, ctx, args):\n'
                '        return ctx.ports.get("units", dict)()\n')
        found = owners_net.check(tree(self, {"harness/mcp/actions/plan.py": text,
                                             "harness/mcp/tools/run.py": "def f(self):\n    return self.ports.get('x')\n"}))
        self.assertEqual(found, ["owners: harness/mcp/actions/plan.py:6 looks a port up (ports.get); declare it in needs "
                                 "and read ctx.ports[name]"])

    def test_a_next_step_that_names_no_action_is_reported(self):
        files = {"harness/mcp/actions/plan.py": 'ACTIONS = [("plan.plan_show", "Show")]\n',
                 "harness/utils/x.py": 'HINT = "then run(\'plan\', \'plan_show\') or run(\'orchestra\', \'nope\', {name})"\n'}
        found = owners_net.check(tree(self, files))
        self.assertIn("owners: harness/utils/x.py:1 tells the model run('orchestra', 'nope'), which is no action", found)

    def test_s9_old_text_a_call_in_the_older_form_is_reported_even_for_an_action_that_exists(self):
        """s9.old-text: a text that writes run('plan', 'plan_show') is reported as the older form, naming the call to write
        instead; a text in the code form is not."""
        files = {"harness/mcp/actions/plan.py": 'ACTIONS = [("plan.plan_show", "Show")]\n',
                 "harness/utils/x.py": 'OLD = "then run(\'plan\', \'plan_show\')"\nNEW = "then plan_read.plan_show()"\n'}
        self.assertEqual(owners_net.check(tree(self, files)), [
            "owners: harness/utils/x.py:1 tells the model run('plan', 'plan_show') in the older form; "
            "write plan_write.plan_show(...) or plan_read.plan_show(...)"])

    def test_s1_hint_check_a_next_step_in_the_code_form_that_names_no_action_is_reported(self):
        """s1.hint-check: a text that names group.function( for a function that is not there is reported, and one that is
        there is not."""
        files = {"harness/mcp/actions/plan.py": 'ACTIONS = [("plan.plan_show", "Show")]\n',
                 "harness/utils/x.py": 'HINT = "then plan_read.plan_show() or orchestra_write.nope(name=...)"\n'}
        self.assertEqual(owners_net.check(tree(self, files)),
                         ["owners: harness/utils/x.py:1 tells the model orchestra_write.nope(...), which is no action"])



class EnglishNetTest(unittest.TestCase):
    def test_a_foreign_letter_is_reported_a_symbol_or_an_escape_is_not(self):
        files = {"docs/a.md": "# Notes\n\nApprove \u2192 go \u2714\n\"Duy\u1ec7t\"\n",
                 "harness/utils/a.py": 'WORD = "caf\\u00e9"  # an escape is free\nNAME = "caf\u00e9"\n',
                 "harness/tests/utils/test_a.py": 'TEXT = "Duy\u1ec7t"\n',  # the tests are free
                 "harness/utils/b.txt": "\u00fc\n"}
        self.assertEqual(english_net.check(tree(self, files)), [
            "english: docs/a.md: line 4 holds a letter outside ASCII (U+1EC7); write English, or an escape",
            "english: harness/utils/a.py: line 2 holds a letter outside ASCII (U+00E9); write English, or an escape",
            "english: harness/utils/b.txt: line 1 holds a letter outside ASCII (U+00FC); write English, or an escape"])


class NoConfigTest(unittest.TestCase):
    """config.gone: project.json is read by nothing: no harness file names it, and its reader and its net are gone."""

    def test_no_file_of_the_harness_names_project_json(self):
        """No code string (docstrings aside), rule or skill text of the harness names project.json."""
        harness, named = CODE_DIR / "harness", []
        for path in sorted(harness.rglob("*")):
            rel = path.relative_to(harness)
            if not path.is_file() or "tests" in rel.parts or "__pycache__" in rel.parts:
                continue
            text = path.read_text(encoding="utf-8") if path.suffix in (".py", ".json", ".md") else ""
            if path.suffix == ".py":
                tree_ = ast.parse(text)
                docs = {id(n.body[0].value) for n in ast.walk(tree_) if isinstance(
                    n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
                text = " ".join(n.value for n in ast.walk(tree_) if isinstance(n, ast.Constant)
                                and isinstance(n.value, str) and id(n) not in docs)
            if "project.json" in text:
                named.append(str(rel))
        self.assertEqual(named, [])
        for gone in ("assemble/engine/config.py", "nets/config_net.py"):
            self.assertFalse((harness / gone).exists(), gone)

    def test_the_tests_run_with_no_project_json(self):
        from harness.tests.e2e import copy_tree
        self.assertFalse((copy_tree(self) / "project.json").exists())  # every test tree runs with none

    def test_the_home_holds_no_project_json_and_the_layout_allows_none(self):
        """s9.config.file: the file is deleted, and the layout net would name one put back."""
        self.assertFalse((HOME_DIR / "project.json").exists())
        layout = json.loads((CODE_DIR / "harness" / "nets" / "layout.json").read_text(encoding="utf-8"))
        self.assertNotIn("project.json", layout["allow"])


class ParseOnceTest(unittest.TestCase):
    def test_the_same_text_is_parsed_once_and_a_changed_text_is_parsed_again(self):
        """speed.parse-cache: the key is the text, so an edited file is never served from a stale entry."""
        nets.parse.cache_clear()
        first = nets.parse("x = 1\n")
        self.assertIs(nets.parse("x = 1\n"), first)
        changed = nets.parse("x = 2\n")  # the same size, other text
        self.assertIsNot(changed, first)
        self.assertEqual(changed.body[0].value.value, 2)

    def test_the_nodes_are_those_of_ast_walk_in_its_order_and_listed_once(self):
        """speed.nodes-once: one list per tree, shared by every net that walks it."""
        tree = nets.parse("def f(a):\n    return [a, 1]\n")
        listed = nets.nodes(tree)
        self.assertEqual([type(n) for n in listed], [type(n) for n in ast.walk(tree)])
        self.assertIs(nets.nodes(tree), listed)

    def test_a_file_rewritten_with_other_text_of_the_same_size_is_read_new(self):
        """speed.no-stale-read: python() reads a file again each time and parses it by its text."""
        root = tree(self, {"harness/a.py": "x = 1\n"})
        before = [t for _, t in nets.python(root, ("harness",))][0]
        (root / "harness" / "a.py").write_text("y = 2\n", encoding="utf-8")
        after = [t for _, t in nets.python(root, ("harness",))][0]
        self.assertEqual(before.body[0].targets[0].id, "x")
        self.assertEqual(after.body[0].targets[0].id, "y")

    def test_every_net_together_parses_each_file_of_the_real_tree_once(self):
        """speed.once-per-run: the doctor's nets share one parse of each file instead of one each."""
        from harness.nets import doctext_net, layers_net, sql_net
        nets.parse.cache_clear()
        for net in NETS + (doctext_net, layers_net, sql_net):
            net.check(CODE_DIR)
        files = len(list(nets.files(CODE_DIR, (".py",))))  # every .py of the tree, its tests too: doctext reads them
        self.assertLessEqual(nets.parse.cache_info().misses, files + 3)  # the anchor is read beside them


if __name__ == "__main__":
    unittest.main()
