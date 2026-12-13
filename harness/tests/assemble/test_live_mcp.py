"""h21.release: boot runs the release in force, never the work tree a session edits; the MCP server follows a newly
published release without a restart, after its doctor; a release whose doctor fails is never swapped in; publishing
needs the user's Allow of exactly that sha."""
import json
import re
import subprocess
import sys
import unittest

from harness.assemble.engine.cli_live import publish_door, status
from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.utils.contracts import Event, Verdict
from harness.utils.gateway.release import build, current, publish
from harness.tests import anchor_of, entry_of
from harness.tests.e2e import copy_tree, run

ITEMS_SUMMARY = "Every problem of the tree: the indexes, the build, the skills, the nets"


TIER = "seam"


def call(n, block_name):
    return json.dumps({"jsonrpc": "2.0", "id": n, "method": "tools/call",
                       "params": {"name": "guide", "arguments": {"name": block_name, "mode": "mcp"}}}) + "\n"


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.home = copy_tree(self)
        sha = build(self.home)
        publish(self.home, sha)
        self.first = sha

    def edit_health_summary(self, text):
        path = self.home / "harness" / "mcp" / "actions" / "health.py"
        path.write_text(path.read_text().replace(ITEMS_SUMMARY, text))

    def test_boot_runs_the_release_not_the_work_tree(self):
        (self.home / "harness" / "assemble" / "engine" / "build.py").write_text("raise RuntimeError('half made')\n")
        code, out, err = run(anchor_of(self.home), json.dumps(
            {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}, "session_id": "s", "cwd": "/tmp"}),
            args=("hook",))
        self.assertEqual((code, out), (0, ""), err)  # the half-made work tree never runs
        self.assertEqual(run(entry_of(self.home, "hook"), "{}")[0], 2)  # run directly, the work tree is broken

    def test_the_mcp_server_follows_a_published_release_without_a_restart(self):
        server = subprocess.Popen([sys.executable, str(anchor_of(self.home)), "mcp_server"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(server.kill)

        def ask(n):
            server.stdin.write(call(n, "health"))
            server.stdin.flush()
            return json.loads(server.stdout.readline())["result"]["content"][0]["text"]

        self.assertIn(ITEMS_SUMMARY, ask(1))
        self.edit_health_summary("Every problem of the tree, as the doctor sees it")
        self.assertIn(ITEMS_SUMMARY, ask(2))  # the work tree alone changes nothing
        publish(self.home, build(self.home))
        self.assertIn("as the doctor sees it", ask(3))  # the new release, no restart
        bad = self.home / "harness" / "mcp" / "actions" / "broken.py"
        bad.write_text("ACTIONS = [(\"health.x\", \"Missing\")]\n")
        broken = build(self.home)
        publish(self.home, broken)
        self.assertIn("as the doctor sees it", ask(4))  # its doctor fails: never swapped in
        self.assertEqual(current(self.home), broken)

    def test_s1_a_release_that_changes_the_tool_listing_is_announced_before_the_answer(self):
        """s1.listchanged.sent: a swap to a release whose tools differ writes the list_changed notice, then the answer; a
        swap to one with the same tools writes the answer alone; the notice comes once."""
        server = subprocess.Popen([sys.executable, str(anchor_of(self.home)), "mcp_server"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(server.kill)

        def ask(n):
            """What the server writes for one request: a notice when it has one (no id), then the answer."""
            server.stdin.write(call(n, "health"))
            server.stdin.flush()
            lines = [json.loads(server.stdout.readline())]
            while "id" not in lines[-1]:
                lines.append(json.loads(server.stdout.readline()))
            return lines

        self.assertEqual(len(ask(1)), 1)
        self.edit_health_summary("Every problem of the tree, seen by the doctor")  # an action's words, no tool changes
        publish(self.home, build(self.home))
        self.assertEqual(len(ask(2)), 1)
        path = self.home / "harness" / "mcp" / "tools" / "code.py"
        path.write_text(path.read_text().replace("Write a short Python script", "Write a short Python program"))
        publish(self.home, build(self.home))
        lines = ask(3)
        self.assertEqual([m.get("method") for m in lines], ["notifications/tools/list_changed", None])
        self.assertIn("seen by the doctor", lines[1]["result"]["content"][0]["text"])
        self.assertEqual(len(ask(4)), 1)

    def test_s3_an_owed_change_is_not_announced_at_the_swap_but_when_the_marker_is_written(self):
        """s3.announce: with an owed file (a warm cache must not be rewritten) a swap to a changed tool list writes no
        notice; the announce marker, written at a cold turn, makes the next request send one notice, once."""
        from harness.utils.gateway.release import write_live
        server = subprocess.Popen([sys.executable, str(anchor_of(self.home)), "mcp_server"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(server.kill)

        def ask(n):
            server.stdin.write(call(n, "health"))
            server.stdin.flush()
            lines = [json.loads(server.stdout.readline())]
            while "id" not in lines[-1]:
                lines.append(json.loads(server.stdout.readline()))
            return lines

        self.assertEqual(len(ask(1)), 1)
        write_live(self.home, "owed", current(self.home))
        path = self.home / "harness" / "mcp" / "tools" / "code.py"
        path.write_text(path.read_text().replace("Write a short Python script", "Write a short Python program"))
        publish(self.home, build(self.home))
        self.assertEqual(len(ask(2)), 1)  # swapped, not announced
        write_live(self.home, "announce", "1")
        self.assertEqual([m.get("method") for m in ask(3)], ["notifications/tools/list_changed", None])
        self.assertEqual(len(ask(4)), 1)

    def test_a_skill_is_part_of_a_release(self):
        def guide(name):
            line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "guide", "arguments": {"name": name, "mode": "skills"}}}) + "\n"
            code, out, err = run(anchor_of(self.home), line, args=("mcp_server",))
            self.assertEqual(code, 0, err)
            return json.loads(out)["result"]["content"][0]["text"]

        text = "---\nname: fresh\ndescription: A skill written after the release.\n---\n# Fresh\nThe new words.\n"
        for folder in ("harness/mcp/skill_docs/fresh", "project/skills/old-place"):
            (self.home / folder).mkdir(parents=True)
            (self.home / folder / "SKILL.md").write_text(text.replace("fresh", folder.split("/")[-1]), encoding="utf-8")
        self.assertIn("# Work", guide("work"))  # read from harness/mcp/skill_docs of the release
        self.assertIn("No skill fresh", guide("fresh"))  # the work tree alone serves nothing
        sha = build(self.home)
        self.assertNotEqual(sha, self.first)  # a skill text changes the release
        publish(self.home, sha)
        self.assertIn("The new words.", guide("fresh"))
        self.assertIn("No skill old-place", guide("old-place"))  # project/skills is no longer read

    def test_publish_needs_the_doctor_and_the_users_word(self):
        port = LedgerPort(self.home)
        self.edit_health_summary("The health of the harness, read by the doctor")
        code, text = publish_door(port, self.home)
        self.assertEqual(code, 0)
        q = re.search(r"exactly: (.+?\?) Options", text).group(1)
        self.assertEqual(current(self.home), self.first)  # asked, not published
        self.assertIn("not published", status(self.home))
        event = Event("PostToolUse", "AskUserQuestion", {"questions": [{"question": q}]}, "s1", "/tmp")
        self.assertIn("allows publishing", " ".join(Act(port).run(event, {"answers": {q: "Allow"}},
                                                                    Verdict("allow"))))
        self.assertIn("is in force", publish_door(port, self.home)[1])
        self.assertNotEqual(current(self.home), self.first)
        self.assertIn("(published)", status(self.home))
        (self.home / "harness" / "mcp" / "actions" / "broken.py").write_text("ACTIONS = [(\"health.x\", \"Missing\")]\n")
        self.assertEqual(publish_door(port, self.home)[0], 1)  # its doctor finds a problem


if __name__ == "__main__":
    unittest.main()
