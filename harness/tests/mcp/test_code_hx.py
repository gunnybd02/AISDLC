"""code_hx (mcp/tools/code_hx.py): the library a script of the code tool imports, built from the action table: one group per
block and effect, every action a function, and a search that shows how to call one."""
import unittest

from harness.assemble.engine.build import items_of
from harness.assemble.engine.wire_mcp import action_table
from harness.mcp.actions.table import ActionTable
from harness.mcp.tools.code_hx import describe, group_of, library, matches, search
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


def small():
    table = ActionTable()
    for action in (Look, Change, Lane):
        table.add(action)
    return table


class CodeHxTest(unittest.TestCase):
    def test_s3_each_action_sits_in_the_group_of_its_block_and_effect(self):
        """s3.hx.groups: <block>_read and <block>_write, every action of the table in one of them."""
        lib = library(small())
        self.assertEqual(sorted(lib), ["orchestra_read", "t_read", "t_write"])
        self.assertEqual(list(lib["t_read"]), ["look"])
        self.assertEqual(list(lib["t_write"]), ["change"])
        self.assertEqual(list(lib["orchestra_read"]), ["lane"])
        self.assertEqual(group_of("t", WRITE), "t_write")

    def test_s3_every_action_of_the_real_table_is_a_function_of_its_group(self):
        """s3.hx.all: nothing falls out of the library, and a block lists all its actions."""
        table = action_table(items_of(CODE_DIR))
        lib = library(table)
        exposed = {f"{fn.block}.{fn.name}" for group in lib.values() for fn in group.values()}
        every = {f"{b}.{a.name}" for b in table.blocks for a in table.actions(b)}
        self.assertEqual(exposed, every)
        for block in table.blocks:
            listed = describe(lib, block)
            self.assertFalse(listed.startswith("No block"), block)
            for action in table.actions(block):
                self.assertIn(f".{action.name}(", listed, f"{block}.{action.name}")

    def test_s3_search_finds_a_function_by_a_word_and_shows_signature_effect_and_example(self):
        """s3.hx.search: the model carries no list; a word finds the function and how to call it."""
        lib = library(small())
        found = search(lib, "thing")
        self.assertIn("t_read.look(what: string, deep?: boolean)  [read]", found)
        self.assertIn("t_write.change", found)
        self.assertIn("[write]", found)
        self.assertIn("example: from hx import t_read; print(t_read.look(what=...))", found)
        self.assertNotIn("orchestra", found)
        self.assertIn("lane", search(lib, "lane"))  # every block is searchable
        self.assertIn("nothing", search(lib, "zzzz").lower())
        self.assertEqual(matches(lib, "zzzz"), "")  # no match is empty here, so a caller can add its own parts

    def test_s2_a_block_is_described_by_group_with_signature_and_effect(self):
        """s2.search.block: the functions of a block as a script calls them; an unknown block names the known ones."""
        lib = library(small())
        text = describe(lib, "t")
        self.assertIn("t_read.look(what: string, deep?: boolean)  [read] - Read the look of a thing", text)
        self.assertIn("t_write.change()  [write] - Change a thing", text)
        self.assertIn("orchestra_read.lane()  [read] - Open a lane", describe(lib, "orchestra"))
        self.assertEqual(describe(lib, "nope"), "No block nope; blocks: orchestra, t")


if __name__ == "__main__":
    unittest.main()
