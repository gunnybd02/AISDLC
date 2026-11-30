"""h2.one-verdict-path: the hook JSON of Claude Code becomes an Event; a verdict becomes its permissionDecision."""
import json
import unittest

import harness.hooks as hooks_block
from harness.hooks.io import HookError, HookIO
from harness.utils.contracts import ALLOW, ASK, REFUSE, Event, Verdict

PAYLOAD = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
           "session_id": "s1", "cwd": "C:/x"}


class HookIOTest(unittest.TestCase):
    def test_a_payload_becomes_an_event(self):
        self.assertEqual(HookIO.read(json.dumps(PAYLOAD)), Event("PreToolUse", "Bash", {"command": "ls"}, "s1", "C:/x"))

    def test_the_permission_mode_and_the_call_id_are_read(self):
        event = HookIO.read(json.dumps({**PAYLOAD, "permission_mode": "auto", "tool_use_id": "toolu_1"}))
        self.assertEqual((event.mode, event.call), ("auto", "toolu_1"))
        self.assertEqual((HookIO.read(json.dumps(PAYLOAD)).mode, HookIO.read(json.dumps(PAYLOAD)).call), ("", ""))

    def test_s1_hook_agent_read_the_subagent_of_a_call_is_read(self):
        """s1.hook.agent-read (plan 194): Claude Code names the subagent that made a call (agent_id); the main agent's
        call names none, so its agent is empty."""
        event = HookIO.read(json.dumps({**PAYLOAD, "agent_id": "a1b2c3", "agent_type": "Explore"}))
        self.assertEqual(event.agent, "a1b2c3")
        self.assertEqual(event, Event("PreToolUse", "Bash", {"command": "ls"}, "s1", "C:/x", agent="a1b2c3"))
        self.assertEqual(HookIO.read(json.dumps(PAYLOAD)).agent, "")
        self.assertEqual(HookIO.read(json.dumps({**PAYLOAD, "agent_id": None})).agent, "")

    def test_s1_hook_transcript_each_event_keeps_the_transcript_path(self):
        """s1.hook.transcript (plan 195): the transcript_path of any hook is kept, so a lane's own transcript is found
        beside it; a payload with none keeps an empty one."""
        path = "/root/.claude/projects/-home-user/s1.jsonl"
        self.assertEqual(HookIO.read(json.dumps({**PAYLOAD, "transcript_path": path})).transcript, path)
        self.assertEqual(HookIO.read(json.dumps(PAYLOAD)).transcript, "")
        stop = HookIO.read(json.dumps({"hook_event_name": "Stop", "session_id": "s1", "transcript_path": path}))
        self.assertEqual((stop.transcript, stop.input["transcript_path"]), (path, path))  # Stop keeps it in input too

    def test_a_payload_that_is_not_a_hook_event_is_refused(self):
        for text in ("not json", "[]", json.dumps({"tool_name": "Bash"}), json.dumps({**PAYLOAD, "tool_input": "x"})):
            with self.subTest(text=text), self.assertRaises(HookError):
                HookIO.read(text)

    def test_allow_says_nothing(self):
        self.assertEqual(HookIO.write(Event("PreToolUse"), Verdict(ALLOW)), "")

    def test_ask_and_refuse_become_the_decisions_claude_code_reads(self):
        for verdict, word in ((ASK, "ask"), (REFUSE, "deny")):
            with self.subTest(verdict=verdict):
                out = json.loads(HookIO.write(Event("PreToolUse"), Verdict(verdict, "why")))["hookSpecificOutput"]
                self.assertEqual((out["permissionDecision"], out["permissionDecisionReason"]), (word, "why"))

    def test_an_event_other_than_pre_tool_use_gets_no_decision(self):
        self.assertEqual(HookIO.write(Event("UserPromptSubmit"), Verdict(REFUSE, "why")), "")
        self.assertEqual(HookIO.write(Event("PostToolUse"), Verdict(ASK, "why")), "")

    def test_a_refused_post_tool_use_shows_its_reason_beside_the_result(self):
        """s5.after.outside: the call ran; Claude Code shows the reason to the agent, and the notes still reach it."""
        self.assertEqual(json.loads(HookIO.write(Event("PostToolUse"), Verdict(REFUSE, "why"))),
                         {"decision": "block", "reason": "why"})
        out = json.loads(HookIO.write(Event("PostToolUse"), Verdict(REFUSE, "why"), ["approved"]))
        self.assertEqual((out["decision"], out["hookSpecificOutput"]["additionalContext"]), ("block", "approved"))

    def test_the_response_of_a_post_tool_use_is_read(self):
        payload = {**PAYLOAD, "hook_event_name": "PostToolUse", "tool_response": {"answers": {"q": "a"}}}
        self.assertEqual(HookIO.read(json.dumps(payload)).response, {"answers": {"q": "a"}})

    def test_notes_reach_claude_as_context_when_there_is_no_decision(self):
        out = json.loads(HookIO.write(Event("PostToolUse"), Verdict(ALLOW), ["approved"]))["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["additionalContext"]), ("PostToolUse", "approved"))
        decided = json.loads(HookIO.write(Event("PreToolUse"), Verdict(REFUSE, "why"), ["note"]))["hookSpecificOutput"]
        self.assertEqual(decided["permissionDecision"], "deny")

    def test_hooks_declares_hook_io_as_its_hook(self):
        self.assertIn({"kind": "hook", "name": "hook_io", "ref": "harness.hooks.io:HookIO"}, hooks_block.ITEMS)


if __name__ == "__main__":
    unittest.main()
