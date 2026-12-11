"""code_scan (mcp/tools/code_scan.py): a script is read, never run, before it goes to the sandbox: the groups it imports and
the functions it calls must be declared, exist, and be the right group for what they do."""
import unittest

from harness.mcp.tools.code_hx import Fn
from harness.mcp.tools.code_scan import calls_of, check

LIB = {"t_read": {"look": Fn("t_read", "t", "look", "read", "look()", "Look", ())},
       "t_write": {"change": Fn("t_write", "t", "change", "write", "change()", "Change", ())}}


class CodeScanTest(unittest.TestCase):
    def test_s5_the_calls_and_imports_of_a_script_are_found_by_reading_it(self):
        """s5.code.scan: from-imports, aliases and hx.<group>.<function> are all found, with their lines."""
        code = ("from hx import t_read as r, t_write\nimport hx\nx = r.look()\ny = hx.t_write.change()\nz = other.look()\n")
        seen = calls_of(code)
        self.assertEqual([(c.group, c.name, c.line) for c in seen.calls], [("t_read", "look", 3), ("t_write", "change", 4)])
        self.assertEqual(seen.groups, {"t_read", "t_write"})
        self.assertEqual(calls_of("print(1").calls, [])  # a syntax error is the sandbox's to report

    def test_s5_a_call_to_a_group_the_script_did_not_declare_is_refused_before_it_runs(self):
        """s5.code.groups: no group, an unknown group, an undeclared group, an unknown function and a write through the
        read group are each a problem with its cause; a script that matches its declaration has none."""
        ok = "from hx import t_read\nprint(t_read.look())\n"
        self.assertIsNone(check(ok, LIB, ["t_read"]))
        self.assertEqual(check(ok, LIB, []).cause, "no-groups")
        self.assertEqual((check(ok, LIB, ["nope"]).cause, check(ok, LIB, ["nope"]).fields), ("unknown-group", {"group": "nope"}))
        undeclared = check("from hx import t_write\nt_write.change()\n", LIB, ["t_read"])
        self.assertEqual((undeclared.cause, undeclared.fields["group"]), ("undeclared-group", "t_write"))
        imported_only = check("from hx import t_write\n", LIB, ["t_read"])
        self.assertEqual(imported_only.cause, "undeclared-group")
        missing = check("from hx import t_read\nt_read.nothing()\n", LIB, ["t_read"])
        self.assertEqual((missing.cause, missing.fields["call"]), ("unknown-function", "t_read.nothing"))
        wrong = check("from hx import t_read\nt_read.change()\n", LIB, ["t_read"])
        self.assertEqual((wrong.cause, wrong.fields["call"]), ("wrong-group", "t_read.change"))


if __name__ == "__main__":
    unittest.main()
