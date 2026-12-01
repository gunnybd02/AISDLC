"""Tests of the harness. CODE_DIR is the real folder holding harness/ (the repository root), HOME_DIR its .claude home;
tree() writes a fake one for a test."""
import os
import re
import shutil
import tempfile
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[2]
HOME_DIR = CODE_DIR / ".claude" if (CODE_DIR / ".claude").is_dir() else CODE_DIR
USER_STORE = os.environ.pop("HARNESS_DRIVE_FOLDER", None) or ""  # the tests never see the user's store: one that
# needs a folder sets its own; USER_STORE is read only by the guard that no file holds it (test_store, plan 215)
for _name in ("HARNESS_HOME", "HARNESS_CODE", "HARNESS_SESSION", "CLAUDE_PROJECT_DIR"):
    os.environ.pop(_name, None)  # run in a governed shell, the tests never reach the live home, its release or session
for _name in ("HARNESS_STORE_EVERY", "HARNESS_STORE_UPLOAD_URL", "HARNESS_STORE_UPLOAD_KEY"):
    os.environ.pop(_name, None)  # nor the user's backup settings (plan 219): a test that needs one sets its own
os.environ["HARNESS_FORGE"] = "off"  # no test asks the real GitHub; one that needs a forge gives a fake
WINDOWS = os.name == "nt"


def native(text):
    """A test's Windows path (C:/x, C:\\x) as this system writes the same place: as is on Windows, /x elsewhere."""
    return text if WINDOWS else re.sub(r"[Cc]:(?=[\\/])", "", text)


def tree(test, files):
    """Write {relative path: text} under a new temp folder, removed when the test ends; return the folder."""
    root = Path(tempfile.mkdtemp(prefix="harness-test-"))
    test.addCleanup(shutil.rmtree, root, True)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def entry_of(code, name):
    """An entry script of a code folder (the one holding harness/): harness/entry/<name>.py."""
    return Path(code) / "harness" / "entry" / f"{name}.py"


def anchor_of(home):
    """The anchor of a .claude folder: anchor.py beside it."""
    return Path(home).parent / "anchor.py"


_JUDGE = []  # the judge of the real rules, loaded once


def plan_paths(event, facts):
    """The findings of the real when rows for the plan-files check: PlanPaths, then the matcher."""
    from harness.gear.decide.arbiter import Decide
    from harness.gear.translate.planfiles import PlanPaths
    if not _JUDGE:
        _JUDGE.append(Decide.load(CODE_DIR))
    return _JUDGE[0].matched(PlanPaths().translate(event, facts).get("rule_actions", []))


def edit_gate(event, facts):
    """The findings of the edit gate in the order the floor runs them: Forms, Tracked, then the plan-files rows."""
    from harness.gear.detect.forms import Forms
    from harness.gear.detect.tracked import Tracked
    return [f for d in (Forms(), Tracked()) for f in d.detect(event, facts)] + plan_paths(event, facts)
