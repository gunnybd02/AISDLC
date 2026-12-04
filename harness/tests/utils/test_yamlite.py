"""Simple YAML (harness/utils/context/yamlite.py): the subset reads into Python values and writes back the same;
anything outside it is refused with its line."""
import unittest

from harness.utils.context.yamlite import YamlError, dump, load

SAMPLE = """\
# a map of one repository
repo: https://github.com/acme/shop   # its URL
verify: [python3, "tests/run.py", 3]
modules:
  plan:
    path: src/plan/
    does: "the one way work is approved: proven"
    owner: ~
    features:
      step_done:
        code:
        - src/plan/steps.py
        tests:
          - tests/test_steps.py
        call: run("plan", "step_done", {"message": "..."})
        size: 1.5
        live: true
  notes: {}
items:
  - name: a
    tags: []
  - plain text
  -
    - nested
"""

EXPECTED = {
    "repo": "https://github.com/acme/shop",
    "verify": ["python3", "tests/run.py", 3],
    "modules": {
        "plan": {"path": "src/plan/", "does": "the one way work is approved: proven", "owner": None,
                 "features": {"step_done": {"code": ["src/plan/steps.py"], "tests": ["tests/test_steps.py"],
                                            "call": 'run("plan", "step_done", {"message": "..."})', "size": 1.5,
                                            "live": True}}},
        "notes": {}},
    "items": [{"name": "a", "tags": []}, "plain text", ["nested"]],
}

TRICKY = {"a: b": ["-x", "#c", "C#", "true", "12", "1.5", "", " pad ", "line\nbreak", 'say "hi"', "it's", "null",
                   "x #y", "ends:", "[x]", "https://a.b/c?d=1"],
          "n": [0, -3, 2.25, 1e-05, None, False],
          "deep": [{"k": {"m": [1, [2, 3]]}, "e": {}}, [], {}],
          "12": "number key"}


class YamliteTest(unittest.TestCase):
    def test_s1_context_yaml_the_subset_reads_and_writes_back_the_same(self):
        """s1.context.yaml: maps, block and inline lists, a map as a list item, quoted and plain text (a plain value
        may hold ': '), numbers, true, false, null and comments read into Python; dump writes what load reads back
        the same, tricky text quoted."""
        self.assertEqual(load(SAMPLE), EXPECTED)
        self.assertEqual(load(dump(EXPECTED)), EXPECTED)
        self.assertEqual(load(dump(TRICKY)), TRICKY)
        self.assertEqual(load("---\nkey:\n- a\n- b\n"), {"key": ["a", "b"]})  # a list at its key's indent
        self.assertIsNone(load("# nothing\n\n"))
        self.assertEqual(load(dump("plain")), "plain")

    def test_s1_context_yaml_anything_outside_the_subset_is_refused_with_its_line(self):
        """s1.context.yaml: tabs, anchors, aliases, tags, multi-line text, inline maps, a second document, a key
        written twice, a broken indentation and an open quote are refused, each naming its line."""
        bad = {"a:\n\tb: 1\n": "line 2: a tab",
               "a: &x 1\n": "line 1: anchors",
               "a: 1\nb: *x\n": "line 2: aliases",
               "a: !tag 1\n": "line 1: tags",
               "a: |\n  text\n": "line 1: multi-line text",
               "a: {b: 1}\n": "line 1: an inline map",
               "a: 1\n---\nb: 2\n": "line 2: a second document",
               "a: 1\na: 2\n": "line 2: the key a is written twice",
               "a: 1\n  b: 2\n": "line 2: deeper than the key above it",
               'a: "open\n': "line 1: a quote is not closed",
               "a: [1, [2]]\n": "line 1: an empty item, or a list or map inside"}
        for text, message in bad.items():
            with self.assertRaises(YamlError, msg=text) as caught:
                load(text)
            self.assertIn(message, str(caught.exception), text)


if __name__ == "__main__":
    unittest.main()
