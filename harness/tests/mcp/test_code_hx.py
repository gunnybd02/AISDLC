"""code_hx (mcp/tools/code_hx.py): the library a script of the code tool imports, built from the action table: one group per
block and effect, the actions a watcher of the harness depends on left out, and a search that shows how to call a function."""
import unittest

from harness.assemble.engine.build import items_of
from harness.assemble.engine.wire_mcp import action_table
from harness.mcp.actions.table import ActionTable
from harness.mcp.tools.code_hx import RUN_ONLY, describe, group_of, left_out, library, matches, search
from harness.tests import CODE_DIR
from harness.utils.contracts import WRITE, McpAction


class Quiet(McpAction):
    def run(self, ctx, args):
        return ""


class Look(Quiet):
    block, name, summary = "t", "look", "Read the look of a thing"
    args_schema = {"type": "object", "properties": {"what": {"type": "string"}, "deep": {"type": "boolean"}}, "required": ["what"]}


class Change(Quiet):
    block, name, summary, effect = "t", "change", "Change a thing", WRITE


class Lane(Quiet):
    block, name, summary = "orchestra", "lane", "Open a lane"


class Merge(Quiet):
    block, name, summary, effect = "plan", "merge", "Merge the pull request", WRITE


def small():
    table = ActionTable()
    for action in (Look, Change, Lane, Merge):
        table.add(action)
    return table


class CodeHxTest(unittest.TestCase):
    def test_s3_each_exposed_action_sits_in_the_group_of_its_block_and_effect(self):
        """s3.hx.groups: <block>_read and <block>_write; a run-only action is in no group and is named with its reason."""
        lib, out = library(small()), left_out(small())
        self.assertEqual(sorted(lib), ["t_read", "t_write"])
        self.assertEqual(list(lib["t_read"]), ["look"])
        self.assertEqual(list(lib["t_write"]), ["change"])
        self.assertEqual(group_of("t", WRITE), "t_write")
        self.assertEqual(sorted(out), ["orchestra.lane", "plan.merge"])
        self.assertTrue(all(out.values()))

    def test_s3_every_action_of_the_real_table_is_exposed_or_run_only_and_every_run_only_name_exists(self):
        """s3.hx.catalog: nothing falls between the library and the left-out list, and no left-out name is stale."""
        table = action_table(items_of(CODE_DIR))
        lib, out = library(table), left_out(table)
        exposed = {f"{fn.block}.{fn.name}" for group in lib.values() for fn in group.values()}
        every = {f"{b}.{a.name}" for b in table.blocks for a in table.actions(b)}
        self.assertEqual(exposed | set(out), every)
        self.assertFalse(exposed & set(out))
        for key in RUN_ONLY:
            block, name = key.split(".")
            self.assertIn(block, table.blocks, key)
            if name != "*":
                self.assertIn(key, every, key)

    def test_s3_search_finds_a_function_by_a_word_and_shows_signature_effect_and_example(self):
        """s3.hx.search: the model carries no list; a word finds the function and how to call it."""
        lib = library(small())
        found = search(lib, "thing")
        self.assertIn("t_read.look(what: string, deep?: boolean)  [read]", found)
        self.assertIn("t_write.change", found)
        self.assertIn("[write]", found)
        self.assertIn("example: from hx import t_read; print(t_read.look(what=...))", found)
        self.assertNotIn("orchestra", found)
        self.assertIn("nothing", search(lib, "zzzz").lower())
        self.assertEqual(matches(lib, "zzzz"), "")  # no match is empty here, so a caller can add its own parts

    def test_s2_a_block_is_described_by_group_with_signature_effect_and_its_run_only_functions(self):
        """s2.search.block: the functions of a block as a script calls them, the run-only ones named, and an unknown
        block names the known ones."""
        lib, out = library(small()), left_out(small())
        text = describe(lib, out, "t")
        self.assertIn("t_read.look(what: string, deep?: boolean)  [read] - Read the look of a thing", text)
        self.assertIn("t_write.change()  [write] - Change a thing", text)
        self.assertIn("orchestra.lane  [run only]", describe(lib, out, "orchestra"))
        self.assertEqual(describe(lib, out, "nope"), "No block nope; blocks: orchestra, plan, t")


if __name__ == "__main__":
    unittest.main()
