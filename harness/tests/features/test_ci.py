"""The harness's CI (.github/workflows/harness.yml): GitHub runs the whole suite and the doctor on every pull request
and every push to main, so a change made outside the harness is tested too."""
import unittest

from harness.tests import CODE_DIR

WORKFLOW = CODE_DIR / ".github" / "workflows" / "harness.yml"


class CiTest(unittest.TestCase):
    def test_s1_ci_workflow_runs_the_suite_and_the_doctor_on_every_change(self):
        """s1.ci.workflow: the workflow runs on every pull request and on pushes to main, sets up Python 3.13 and a git
        identity for the tests that commit, and runs the parallel suite, then the doctor."""
        text = WORKFLOW.read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]
        self.assertIn("pull_request:", lines)
        self.assertIn("branches: [main]", lines)
        self.assertIn('python-version: "3.13"', lines)
        self.assertTrue(any(line.startswith("git config --global user.email") for line in lines))
        suite, doctor = lines.index("run: python3 harness/tests/parallel.py"), lines.index(
            "run: python3 harness/entry/doctor.py")
        self.assertLess(suite, doctor)
        self.assertNotIn("continue-on-error", text)  # a red suite fails the check


if __name__ == "__main__":
    unittest.main()
