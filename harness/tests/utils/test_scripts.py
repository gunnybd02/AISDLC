"""scripts (utils/scripts.py): a script of the code tool is read without being run: the groups it imports from hx, and the calls
it makes through them, each with its line and the keyword values that are plain literals."""
import unittest

from harness.utils.scripts import calls_of


class ScriptsTest(unittest.TestCase):
    def test_s1_imports_aliases_and_hx_group_calls_are_found_with_lines_and_literal_values(self):
        """s1.scripts.calls: from-imports, aliases and hx.<group>.<function> are found in the order of the script; a value
        that is a literal is given, one that is computed is named, and a positional or ** argument is marked "*"."""
        code = ("from hx import t_read as r, t_write\nimport hx\n"
                "x = r.look(what='a', deep=True)\n"
                "y = hx.t_write.change(items=[1, 2])\n"
                "name = 'n'\n"
                "z = r.look(what=name)\n"
                "w = r.look('p', **extra)\n"
                "v = other.look()\n")
        seen = calls_of(code)
        self.assertEqual(seen.groups, {"t_read", "t_write"})
        self.assertEqual([(c.group, c.name, c.line, c.args, c.computed) for c in seen.calls], [
            ("t_read", "look", 3, {"what": "a", "deep": True}, ()),
            ("t_write", "change", 4, {"items": [1, 2]}, ()),
            ("t_read", "look", 6, {}, ("what",)),
            ("t_read", "look", 7, {}, ("*",))])

    def test_s1_a_script_that_does_not_parse_or_imports_nothing_shows_nothing(self):
        """s1.scripts.calls: a syntax error is the sandbox's to report; a script with no hx import has no calls."""
        self.assertEqual((calls_of("print(1").groups, calls_of("print(1").calls), (set(), []))
        self.assertEqual(calls_of("x = other.look()\nprint(x)").calls, [])


if __name__ == "__main__":
    unittest.main()
