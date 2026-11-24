"""p100.cirace: the project CI keeps the gitleaks scan whole and cancels only superseded runs.

The workflow is read as text, so the test needs no YAML library on the CI runner.
"""
import unittest

from harness.tests import CODE_DIR

WORKFLOW = CODE_DIR / ".github" / "workflows" / "ci.yml"


def read_workflow():
    return WORKFLOW.read_text(encoding="utf-8")


def job_block(text, name):
    """The text of one job: from its `  name:` line to the next job line (or the end)."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line == f"  {name}:")
    end = len(lines)
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if line.startswith("  ") and not line.startswith("   ") and line.strip().endswith(":"):
            end = i
            break
    return "\n".join(lines[start:end])


class CiWorkflowTest(unittest.TestCase):
    def test_ac1_a_newer_push_cancels_only_the_older_run_of_the_same_pull_request(self):
        """AC1: ci.yml has a concurrency group keyed on the pull request number, with cancel-in-progress true."""
        text = read_workflow()
        self.assertIn("\nconcurrency:\n", text)
        block = text.split("\nconcurrency:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("github.event.pull_request.number", block)
        self.assertIn("group:", block)
        self.assertIn("cancel-in-progress: true", block)
        # the concurrency block is top level, before the jobs
        self.assertLess(text.index("\nconcurrency:\n"), text.index("\njobs:\n"))

    def test_ac2_gitleaks_fetches_full_history_and_runs_on_every_pull_request_into_main(self):
        """AC2: the gitleaks job still checks out with fetch-depth 0 and runs gitleaks-action on every pull request into main."""
        text = read_workflow()
        self.assertIn("pull_request:\n    branches: [main]", text)
        job = job_block(text, "gitleaks")
        self.assertIn("uses: actions/checkout@v4", job)
        self.assertIn("fetch-depth: 0", job)
        self.assertIn("uses: gitleaks/gitleaks-action@v2", job)

    def test_ac3_the_nets_job_runs_the_doctor_and_the_whole_suite_unchanged(self):
        """AC3: the nets job still runs the doctor and the whole suite, unchanged."""
        job = job_block(read_workflow(), "nets")
        self.assertIn("run: python3 harness/entry/doctor.py", job)
        self.assertIn("run: python3 -m unittest discover -s harness/tests -t .", job)
        self.assertNotIn("continue-on-error", job)
        self.assertNotIn("if:", job)


if __name__ == "__main__":
    unittest.main()
