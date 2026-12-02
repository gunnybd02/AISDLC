"""The watcher table (harness/assemble/engine/watchers.py): every watcher declared once, with its call shape, in the
order the runner runs it; the runner calls none of them by hand."""
import ast
import inspect
import unittest
from types import SimpleNamespace

from harness.assemble.engine import watchers
from harness.tests import CODE_DIR
from harness.utils.ledger import storeplans
from harness.utils.sessions import follow, index

ARITY = {watchers.ANSWERS: 2, watchers.SESSION_ANSWERS: 3, watchers.EVENT: 2, watchers.DELIVERY: 4}


class WatchersTest(unittest.TestCase):
    def test_s2_engine_watchers_one_ordered_table_the_runner_loops(self):
        """s2.engine.watchers: each entry's function takes its shape's arguments; storeplans.seen comes before
        index.seen and follow.seen; run calls the table in order with each shape's arguments; the runner calls no
        table function by hand."""
        for table in (watchers.PROMPT, watchers.AFTER):
            for fn, shape in table:
                params = [p for p in inspect.signature(fn).parameters.values()
                          if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
                needed = [p for p in params if p.default is p.empty]
                self.assertLessEqual(len(needed), ARITY[shape], fn.__qualname__)
                self.assertGreaterEqual(len(params), ARITY[shape], fn.__qualname__)
        after = [fn for fn, _ in watchers.AFTER]
        self.assertLess(after.index(storeplans.seen), after.index(index.seen))
        self.assertLess(after.index(index.seen), after.index(follow.seen))
        self.assertEqual(len(after), 28)

        seen = []
        table = ((lambda port, answers: seen.append(("a", answers)) or ["1"], watchers.ANSWERS),
                 (lambda port, sid, answers: seen.append(("s", sid)) or ["2"], watchers.SESSION_ANSWERS),
                 (lambda port, event: seen.append(("e", event.kind)) or ["3"], watchers.EVENT),
                 (lambda port, sid, commit, plan: seen.append(("d", commit, plan)) or ["4"], watchers.DELIVERY))
        event = SimpleNamespace(kind="PostToolUse", session="s1")
        notes = watchers.run(table, object(), event, {"answers": {"q": "Allow"}, "git_commit": "c", "plan": None})
        self.assertEqual(notes, ["1", "2", "3", "4"])
        self.assertEqual(seen, [("a", {"q": "Allow"}), ("s", "s1"), ("e", "PostToolUse"), ("d", "c", None)])

        named = {(fn.__module__.rsplit(".", 1)[-1], fn.__name__) for fn, _ in watchers.PROMPT + watchers.AFTER}
        names = {fn.__name__ for fn, _ in watchers.PROMPT + watchers.AFTER}
        tree = ast.parse((CODE_DIR / "harness/assemble/engine/runner.py").read_text(encoding="utf-8"))
        by_hand = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and (f.value.id, f.attr) in named:
                by_hand.append(f"{f.value.id}.{f.attr}")
            elif isinstance(f, ast.Name) and f.id in names:
                by_hand.append(f.id)
        self.assertEqual(by_hand, [])


if __name__ == "__main__":
    unittest.main()
