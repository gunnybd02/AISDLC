"""The layout of the harness tests, with one owner: a test sits in harness/tests/<block>/ and is named after a module of
that block, tests/<block>/test_<module>.py tests harness/<block>/**/<module>.py. tests/nets/ tests the nets, tests/e2e/
runs the entries. The layout net (tests/nets/test_tests_layout.py) checks the files on disk with problems(); plan_present
and plan_revise check a plan's card tests with it (mcp/actions/plan.py, layout_check)."""
from pathlib import Path
from typing import Iterable

TESTS = "harness/tests/"
BLOCKS = ("hooks", "gear", "mcp", "assemble", "utils")
OTHERS = ("nets", "e2e")
NAMED = {"mcp/test_action_registry.py",  # the registry pin, by the name docs/mcp.md gives it
         "assemble/test_fitness.py"}  # the cost of adding a gear or an action (spec 13 section 6)


def problems(root: str | Path, tests: Iterable[str], planned: Iterable[str] = ()) -> list[str]:
    """The layout problems of test paths: each a path from root (harness/tests/<block>/test_<module>.py), checked when
    it is a test_*.py under harness/tests/. Its module must exist under harness/<block>/ in root, or be one of the
    planned files (a plan's files: the modules it adds).

    Args:
        root: the folder the paths are from; its harness/<block>/ folders are searched for modules.
        tests: test paths from root; only those under harness/tests/ are read.
        planned: planned file paths from root (a plan's files), which count as modules of their block.

    Returns:
        One problem per bad test path; [] when all are good.
    """
    root = Path(root)
    planned = [p.replace("\\", "/") for p in planned]
    out = []
    for path in tests:
        path = path.replace("\\", "/")
        if not path.startswith(TESTS):
            continue
        rel = path[len(TESTS):]
        parts = rel.split("/")
        name = parts[-1]
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        if len(parts) != 2:
            out.append(f"{path}: a test sits right in tests/<block>/")
            continue
        folder, module = parts[0], name[len("test_"):-len(".py")]
        if folder in OTHERS or rel in NAMED:
            continue
        if folder not in BLOCKS:
            out.append(f"{path}: {folder} is no block ({', '.join(BLOCKS + OTHERS)})")
        elif not (_on_disk(root / "harness" / folder, f"{module}.py")
                  or any(p.startswith(f"harness/{folder}/") and p.rsplit("/", 1)[-1] == f"{module}.py" for p in planned)):
            out.append(f"{path}: harness/{folder}/ has no module {module}.py")
    return out


def _on_disk(folder: Path, name: str) -> bool:
    """Whether a file named name lies under folder (False when folder is missing)."""
    return folder.is_dir() and any(folder.rglob(name))
