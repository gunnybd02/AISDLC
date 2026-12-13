"""listing: how a tool listing changed between two releases: same, added, or breaking, and the note that tells it."""
import unittest

from harness.utils.gateway.listing import ADDED, BREAKING, SAME, classify, note


def tool(name, description="does it", props=None, required=()):
    schema = {"type": "object", "properties": props if props is not None else {"code": {"type": "string"}},
              "required": list(required)}
    return {"name": name, "description": description, "inputSchema": schema}


OLD = [tool("code", props={"code": {"type": "string"}, "groups": {"type": "array"}}), tool("find")]


class ListingTest(unittest.TestCase):
    def test_listing_the_same_tools_are_same(self):
        """s1.classify: the same entries, in any order, are the same."""
        self.assertEqual(classify(OLD, list(reversed(OLD))), SAME)
        self.assertEqual(note(OLD, OLD), "")

    def test_listing_new_words_a_new_tool_or_an_optional_argument_are_added(self):
        """s1.classify: nothing a client could call is gone, so the change is added."""
        words = [tool("code", "other words", props=OLD[0]["inputSchema"]["properties"]), OLD[1]]
        extra = [*OLD, tool("guide")]
        optional = [tool("code", props={"code": {"type": "string"}, "groups": {"type": "array"},
                                         "caller": {"type": "object"}}), OLD[1]]
        for new in (words, extra, optional):
            with self.subTest(new=[t["name"] for t in new]):
                self.assertEqual(classify(OLD, new), ADDED)

    def test_listing_a_tool_or_an_argument_gone_or_stricter_is_breaking(self):
        """s1.classify: a removed tool, a removed argument, a newly required one, a changed type."""
        gone_tool = [OLD[0]]
        gone_arg = [tool("code", props={"code": {"type": "string"}}), OLD[1]]
        required = [tool("code", props=OLD[0]["inputSchema"]["properties"], required=["groups"]), OLD[1]]
        retyped = [tool("code", props={"code": {"type": "integer"}, "groups": {"type": "array"}}), OLD[1]]
        for name, new in (("tool", gone_tool), ("argument", gone_arg), ("required", required), ("type", retyped)):
            with self.subTest(change=name):
                self.assertEqual(classify(OLD, new), BREAKING)

    def test_listing_breaking_wins_over_added(self):
        """s1.classify: one breaking change makes the whole listing breaking."""
        new = [tool("code", props={"code": {"type": "string"}}), OLD[1], tool("guide")]
        self.assertEqual(classify(OLD, new), BREAKING)

    def test_listing_the_note_names_each_new_or_changed_tool_and_is_short(self):
        """s1.note: a new tool and a changed one are named with their words and arguments; an unchanged one is not."""
        new = [tool("code", "A script, as text", props=OLD[0]["inputSchema"]["properties"]), OLD[1],
               tool("guide", "x" * 1000, props={"topic": {"type": "string"}})]
        text = note(OLD, new)
        self.assertIn("- code changed: A script, as text (arguments: code, groups)", text)
        self.assertIn("- guide is new:", text)
        self.assertIn("(arguments: topic)", text)
        self.assertNotIn("- find", text)
        self.assertLess(len(text), 1000)


if __name__ == "__main__":
    unittest.main()
