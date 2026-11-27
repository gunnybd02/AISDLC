"""The doorguard (plan 119, issue #255): through the MCP door the doorbell reads and names the shell call that runs the
autopilot, and runs no check; from the shell door (shell: true) it checks and accepts, or sends back, as before. The
fixtures are the doorbell tests' (a parent with one child, api, whose draft is #5 of o/r)."""
import unittest
from pathlib import Path
from unittest import mock

from harness.mcp.actions.orchestra_parent import Doorbell
from harness.utils.contracts import ActionContext
from harness.utils.orchestra import autopilot, doorbell
from harness.tests.utils.test_doorbell import GREEN, GREEN_CHECK, HANDBACK, HEAD, PARENT, RED, RED_CHECK, Drafts, FakeGitHub, said


class DoorguardTest(Drafts):
    """The doorbell with the ports of a parent, as the MCP door and the shell door give them."""

    def doorbell(self, github, args):
        ctx = ActionContext({"plans": self.port, "session": lambda: "s1", "github": github, "units": dict,
                             "verify_command": lambda: ["{python}", "{test}"],
                             "limits": lambda: {"children": 3, "rounds": 3}})
        return Doorbell().run(ctx, args)

    def test_ac1_through_mcp_the_doorbell_runs_no_check_and_names_the_shell_call(self):
        """p119.doorguard.ac1: AC1: through the MCP door (no shell argument) the doorbell runs no check, no accept and no
        send-back, even for a handback whose CI is green; it reads and records, and its answer names the shell command
        that runs the autopilot."""
        receipt = FakeGitHub(GREEN, comments=[said(HANDBACK)])
        with mock.patch(PARENT + "review.check") as check, mock.patch(PARENT + "land.accept") as accept, \
                mock.patch(PARENT + "review.reject") as reject:
            text = self.doorbell(receipt, {})
        check.assert_not_called()
        accept.assert_not_called()
        reject.assert_not_called()
        self.assertIn(f"api (draft #5): it handed back and CI is green on {HEAD[:12]}: "
                      "run('orchestra', 'check', {name: 'api'}), then accept.", text)
        self.assertNotIn("Autopilot:", text)
        self.assertIn(f"run `{autopilot.SHELL_CALL}`", text)
        self.assertIn("cli tool run orchestra doorbell '{\"shell\": true}'", autopilot.SHELL_CALL)

    def test_ac2_from_the_shell_door_the_doorbell_checks_and_accepts_as_before(self):
        """p119.doorguard.ac2: AC2: from the shell door (shell: true) a green handback is checked then accepted, and a
        red one is sent back with the check's reason, as before."""
        receipt = FakeGitHub(GREEN, comments=[said(HANDBACK)])
        with mock.patch(PARENT + "review.check", return_value=GREEN_CHECK) as check, \
                mock.patch(PARENT + "land.accept", return_value="api accepted and merged.") as accept:
            text = self.doorbell(receipt, {"shell": True})
        check.assert_called_once()
        accept.assert_called_once()
        self.assertIn("Autopilot: Check of api: Green", text)
        self.assertIn("api accepted and merged.", text)
        with mock.patch(PARENT + "review.check", return_value=RED_CHECK), \
                mock.patch(PARENT + "review.reject", return_value="api sent back (round 1 of 3).") as reject, \
                mock.patch(PARENT + "with_order", side_effect=lambda done, *a: done):
            self.doorbell(receipt, {"shell": True})
        self.assertIn("uncommitted at handback: __pycache__/", reject.call_args[0][3])


class GateCardTest(Drafts):
    """The autopilot with a card that touches a gate (plan 133, issue #291)."""

    doorbell = DoorguardTest.doorbell

    def shell(self, card, check, github):
        plan = {"children": [{"name": "api", **card}]} if card is not None else {}
        with mock.patch(PARENT + "in_force", return_value=plan), mock.patch(PARENT + "review.check",
                                                                           return_value=check) as chk, \
                mock.patch(PARENT + "land.accept", return_value="api accepted and merged.") as accept, \
                mock.patch(PARENT + "review.reject", return_value="api sent back (round 1 of 3).") as reject, \
                mock.patch(PARENT + "with_order", side_effect=lambda done, *a: done):
            text = self.doorbell(github, {"shell": True})
        return text, chk, accept, reject

    def test_ac3_ac4_a_green_gate_card_is_checked_never_accepted(self):
        """p133.gatecard.ac3: AC3: from the shell the doorbell's autopilot checks a gate card's handback but never
        accepts it, even when green. p133.gatecard.ac4: AC4: its answer then says the child touches a gate: read its
        code, then run('orchestra', 'accept', {name})."""
        text, check, accept, reject = self.shell({"gate": True}, GREEN_CHECK, FakeGitHub(GREEN, comments=[said(HANDBACK)]))
        check.assert_called_once()
        accept.assert_not_called()
        reject.assert_not_called()
        self.assertIn("api touches a gate: read its code, then run('orchestra', 'accept', {name: 'api'})", text)

    def test_ac5_a_red_gate_card_is_sent_back_as_any_card(self):
        """p133.gatecard.ac5: AC5: a gate card whose check is red is sent back by the autopilot as any card is."""
        text, check, accept, reject = self.shell({"gate": True}, RED_CHECK, FakeGitHub(GREEN, comments=[said(HANDBACK)]))
        accept.assert_not_called()
        reject.assert_called_once()
        self.assertIn("uncommitted at handback: __pycache__/", reject.call_args[0][3])
        text, check, accept, reject = self.shell({"gate": True}, GREEN_CHECK, FakeGitHub(RED, comments=[said(HANDBACK)]))
        check.assert_not_called()
        reject.assert_called_once()

    def test_ac6_a_card_with_no_gate_is_checked_and_accepted_as_before(self):
        """p133.gatecard.ac6: AC6: a card with no gate is checked and accepted by the autopilot as before."""
        for card in ({}, {"gate": False}, None):
            with self.subTest(card=card):
                text, check, accept, reject = self.shell(card, GREEN_CHECK,
                                                         FakeGitHub(GREEN, comments=[said(HANDBACK)]))
                check.assert_called_once()
                accept.assert_called_once()
                self.assertNotIn("touches a gate", text)


REPO = Path(__file__).resolve().parents[3]  # the repository root: harness/tests/utils/<this file>
CODE = REPO / "harness"


class ShellCallTest(unittest.TestCase):
    """The doorbell's shell command: one owner (autopilot.SHELL_CALL), built with the real anchor.py path."""

    def test_ac1_the_shell_command_names_the_real_anchor_path(self):
        """p120.bellcall.ac1: AC1: the line after a GitHub event or a notification names the doorbell's shell command
        with the real anchor.py path (the anchor beside the .claude folder of this repository)."""
        real = (REPO / "anchor.py").as_posix()
        self.assertEqual(autopilot.anchor_path(), real)
        self.assertTrue(autopilot.SHELL_CALL.startswith(f'python3 "{real}" cli tool run orchestra doorbell'))
        # the doorbell's line that names it is checked where its fixtures live: test_doorbell (the rung tests)

    def test_ac2_the_first_and_the_short_check_in_name_the_same_command(self):
        """p120.bellcall.ac2: AC2: the first check-in (crew.CHECKIN) and the short check-in (doorbell.later) name the
        same command in their message."""
        from harness.utils.orchestra import crew
        self.assertIn(autopilot.SHELL_CALL, crew.CHECKIN)
        self.assertIn(autopilot.SHELL_CALL, doorbell.later())

    def test_ac3_the_started_answer_names_the_same_command(self):
        """p120.bellcall.ac3: AC3: the answer of started names the same command: its action builds the line from
        autopilot.SHELL_CALL (test_crew checks the answer's text)."""
        source = (CODE / "mcp" / "actions" / "orchestra.py").read_text(encoding="utf-8")
        self.assertIn("autopilot.SHELL_CALL", source)

    def test_ac4_one_owner_no_other_file_holds_the_command_text(self):
        """p120.bellcall.ac4: AC4: one owner: each of these is built from autopilot's command, and no other file of the
        harness holds the command's text."""
        holders = []
        for path in CODE.rglob("*.py"):
            if "tests" in path.parts or path.name.startswith("test_"):
                continue
            if "cli tool run orchestra doorbell" in path.read_text(encoding="utf-8"):
                holders.append(path.relative_to(REPO).as_posix())
        self.assertEqual(holders, ["harness/utils/orchestra/autopilot.py"])


if __name__ == "__main__":
    unittest.main()
