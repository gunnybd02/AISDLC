"""h3.three-tools (AC4): entry/mcp_server.py run as Claude Code runs it answers initialize, tools/list, find, guide
and run over stdio."""
import json
import subprocess
import sys
import unittest

import harness.mcp as mcp_block
from harness.tests import CODE_DIR, entry_of
from harness.tests.e2e import copy_tree, run

SCRIPT = entry_of(CODE_DIR, "mcp_server")  # only for a call that records nothing; a recorded call runs a copy


TIER = "flow"


def request(id, method, params=None):
    return json.dumps({"jsonrpc": "2.0", "id": id, "method": method, "params": params or {}})


def call(id, tool, arguments):
    return request(id, "tools/call", {"name": tool, "arguments": arguments})


class McpServerEntryTest(unittest.TestCase):
    def test_the_server_answers_the_three_tools(self):
        lines = [request(1, "initialize", {"protocolVersion": "2025-06-18"}),
                 json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                 request(2, "tools/list"),
                 call(3, "find", {"query": "start here in every session"}),
                 call(4, "guide", {"name": "work", "mode": "skills"}),
                 call(5, "guide", {"name": "health", "mode": "mcp"}),
                 call(6, "run", {"block": "health", "action": "items"}),
                 call(7, "code", {"code": "from hx import health_read\nprint(health_read.items())", "groups": ["health_read"]}),
                 call(8, "code", {"skill": "work"}),
                 call(9, "code", {"block": "health"}),
                 call(10, "code", {"search": "start here in every session"})]
        home = copy_tree(self)  # the server of a copy: its calls are recorded in the copy's ledger, never the real one
        code, out, err = run(entry_of(home, "mcp_server"), "\n".join(lines) + "\n")
        self.assertEqual(code, 0, err)
        answers = {a["id"]: a for a in map(json.loads, out.splitlines())}
        self.assertEqual(sorted(answers), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        self.assertEqual(answers[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in answers[2]["result"]["tools"]], ["code"])  # one door; the old three answer, unlisted
        text = {i: answers[i]["result"]["content"][0]["text"] for i in (3, 4, 5, 6, 7, 8, 9, 10)}
        self.assertIn("name: work", text[8])  # a skill read through code
        self.assertIn("health_read.items()", text[9])  # a block listed through code
        self.assertIn("work", text[10])  # one search finds the skill
        self.assertIn("status: ok", text[7])  # a real script in the real sandbox, through the real table
        self.assertIn("gear rule decide", text[7])
        self.assertIn("calls: health_read 1", text[7])
        self.assertIn("[skills] work", text[3])
        self.assertIn("name: work", text[4])
        self.assertIn("items()", text[5])
        self.assertIn("gear rule decide", text[6])

    def test_bytes_that_are_not_utf8_do_not_stop_the_server(self):
        stdin = b'{"jsonrpc":"2.0","id":1,"method":"ping","x":"\xff\xfe"}\n' + request(2, "ping").encode() + b"\n"
        p = subprocess.run([sys.executable, str(SCRIPT)], input=stdin, capture_output=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([json.loads(line)["id"] for line in p.stdout.decode().splitlines()], [1, 2])

    def test_a_harness_that_exits_quietly_exits_2(self):
        root = copy_tree(self, {"harness/assemble/engine/build.py": "raise SystemExit(0)\n"})
        self.assertEqual(run(entry_of(root, "mcp_server"), request(1, "ping"))[0], 2)

    def test_the_server_tools_are_declared_by_mcp(self):
        names = {i["name"] for i in mcp_block.ITEMS}
        self.assertLessEqual({"stdio", "find", "guide", "run", "code", "skills", "action_table"}, names)


if __name__ == "__main__":
    unittest.main()
