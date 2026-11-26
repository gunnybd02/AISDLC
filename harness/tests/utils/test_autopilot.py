"""The doorguard (plan 119, issue #255): through the MCP door the doorbell reads and names the shell call that runs the
autopilot, and runs no check; from the shell door (shell: true) it checks and accepts, or sends back, as before. The
fixtures are the doorbell tests' (a parent with one child, api, whose draft is #5 of o/r)."""
import unittest
from unittest import mock

from harness.mcp.actions.orchestra_parent import Doorbell
from harness.utils.contracts import ActionContext
from harness.utils.orchestra import autopilot
from harness.tests.utils.test_doorbell import GREEN, GREEN_CHECK, HANDBACK, HEAD, PARENT, RED_CHECK, Drafts, FakeGitHub, said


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
        self.assertIn("run `python3 <core>/anchor.py cli tool run orchestra doorbell '{\"shell\": true}'`", text)
        self.assertEqual(autopilot.SHELL_CALL, "python3 <core>/anchor.py cli tool run orchestra doorbell '{\"shell\": true}'")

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


if __name__ == "__main__":
    unittest.main()
