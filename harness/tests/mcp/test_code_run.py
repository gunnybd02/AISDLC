"""code_run (mcp/tools/code_run.py, code_worker.py): a script runs in a child process that can import only hx and a few pure
modules, is stopped at its time and output limits, and reaches the server's functions only through the calls the parent
answers, one by one, in order."""
import unittest

from harness.mcp.tools.code_run import Denied, execute

LIB = {"data_read": ["sql"], "data_write": ["sql"]}


def echo(group, name, args):
    """A fake server: answers the call as text."""
    return f"{group}.{name}:{args.get('query')}"


class CodeRunTest(unittest.TestCase):
    def test_s4_only_hx_and_pure_modules_import_and_no_way_out_is_left(self):
        """s4.sandbox.imports: os, subprocess and socket fail; open, eval and dunder names are absent; hx and json import."""
        for script in ("import os", "import subprocess", "import socket", "from os import path", "import sys"):
            out = execute(script, LIB, echo)
            self.assertEqual(out.status, "error", script)
            self.assertIn("not allowed", out.error, script)
        for script in ("open('x')", "eval('1')", "exec('1')", "__import__('os')", "().__class__", "print(__builtins__)"):
            out = execute(script, LIB, echo)
            self.assertEqual(out.status, "error", script)
        ok = execute("import json, re\nfrom hx import data_read\nprint(json.dumps(re.findall('a', 'aa')))", LIB, echo)
        self.assertEqual((ok.status, ok.output), ("done", '["a", "a"]\n'))
        self.assertEqual(execute("print(1", LIB, echo).status, "error")  # a syntax error is an error, not a crash

    def test_s4_a_script_past_the_time_or_output_limit_is_stopped_with_a_clear_status(self):
        """s4.sandbox.limits: a loop is killed at its time limit; a flood is cut at the output limit and stops."""
        slow = execute("while True:\n    pass", LIB, echo, seconds=1)
        self.assertEqual(slow.status, "timeout")
        flood = execute("while True:\n    print('x' * 100)", LIB, echo, limit=1000)
        self.assertEqual(flood.status, "done")
        self.assertTrue(flood.cut)
        self.assertLessEqual(len(flood.output), 2000)

    def test_s4_calls_reach_the_parent_in_order_and_a_refusal_stops_the_script(self):
        """s4.sandbox.calls: each call goes to the parent and its answer comes back in order; a refusal is raised in the
        script, no later call is made even when the script swallows it, and the script ends refused."""
        seen = []

        def call(group, name, args):
            seen.append((group, name, args))
            return echo(group, name, args)
        out = execute("from hx import data_read\na = data_read.sql(query='q1')\nb = data_read.sql(query='q2')\nprint(a, b)",
                      LIB, call)
        self.assertEqual(out.output, "data_read.sql:q1 data_read.sql:q2\n")
        self.assertEqual([s[2]["query"] for s in seen], ["q1", "q2"])
        self.assertEqual(out.calls, {"data_read": 2})

        def deny(group, name, args):
            seen.append((group, name, args))
            if group == "data_write":
                raise Denied("no rule allows this write")
            return "fine"
        seen.clear()
        script = ("from hx import data_read, data_write\n"
                  "try:\n    data_write.sql(query='w')\nexcept BaseException:\n    pass\n"
                  "print('after')\ndata_read.sql(query='r')\nprint('later')")
        out = execute(script, LIB, deny)
        self.assertEqual(out.status, "refused")
        self.assertEqual(out.refused, [("data_write", "sql", "no rule allows this write")])
        self.assertEqual([s[0] for s in seen], ["data_write"])
        self.assertNotIn("later", out.output)

        def broken(group, name, args):
            raise ValueError("boom")
        failed = execute("from hx import data_read\ntry:\n    data_read.sql(query='x')\nexcept Exception as e:\n    print('caught', e)", LIB, broken)
        self.assertEqual((failed.status, failed.output), ("done", "caught ValueError: boom\n"))


if __name__ == "__main__":
    unittest.main()
