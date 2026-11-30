"""The plan block as the user reads it (docs 04 sections 7.3, 8, 10): a bare ## Plan heading and one line per item in
a fixed order; a plan with code shows its overview and code first; a child's line holds its whole card; a revision
shows only its changed lines."""
import unittest

from harness.utils.orchestra import card
from harness.utils.plan import render

LIGHT = {"title": "Add a greeting", "services": ["agent-code"], "branch": "feat/hello", "what": ["say hello", "say bye"],
         "files": ["hello.py", "bye.py"], "tests": ["test_hello.py"], "commit": "Add a greeting",
         "root": "/somewhere/else", "overview": {"problem": ["p"], "need": ["n"], "how": ["h"], "accept": ["a"]}}
FULL = {**LIGHT, "checks": ["the suite passes"], "assumptions": ["python 3"], "notDoing": ["no cli"],
        "risks": ["none known", "slow"], "network": [{"host": "example.com", "port": 443, "why": "the api"}],
        "commands": ["twg issue view ABC-1"], "teamSkills": ["style", "review"],
        "code": [{"file": "hello.py", "code": "def hello(name):\n    return name", "reason": "the greeting"}],
        "steps": [{"commit": "Add hello", "files": ["hello.py"], "tests": ["test_hello.py"], "points": ["greet", "test"]}],
        "behaviors": [{"id": "s1.greets", "what": "greets by name", "how": "unit test", "why": "the user sees it"}]}
CARD = {"name": "echo", "unit": "sandbox", "goal": "Add echo(text, times)", "ac": ["echo('ab', 3) returns 'ababab'",
                                                                                 "times below one raises ValueError"],
        "change": ["play/echo.py"], "tests": ["play/test_echo.py"], "actions": ["push"]}


class BlockTest(unittest.TestCase):
    def test_the_block_starts_with_plan_and_holds_one_line_per_item_in_order(self):
        self.assertEqual(render.block(LIGHT).splitlines(), [
            "## Plan", "Services: agent-code", "Branch: feat/hello", "What: say hello; say bye",
            "Files: hello.py, bye.py", "Tests: test_hello.py", "Commit: Add a greeting"])
        self.assertNotIn("/somewhere/else", render.block(LIGHT))  # no Root line: the server sets the root
        labels = [text.split(":")[0] for text in render.block(FULL).splitlines()[1:] if not text[0] in "-1"]
        self.assertEqual(labels, ["Problem", "Need", "How", "Accept", "Code", "Services", "Branch", "What", "Files",
                                  "Tests", "Checks", "Commit", "Behaviors", "Network", "Commands", "Team skills",
                                  "Assumptions", "Not doing", "Risks"])
        lines = render.block(FULL).splitlines()
        self.assertIn("1. Add hello | hello.py | test_hello.py | greet; test", lines)
        self.assertIn("- s1.greets: greets by name | how: unit test | why: the user sees it", lines)
        self.assertIn("Network: example.com:443 (the api)", lines)
        self.assertIn("Risks: none known; slow", lines)
        self.assertIn("Team skills: style, review", lines)

    def test_a_plan_with_code_shows_overview_and_code_first_and_its_what_is_the_title(self):
        lines = render.block(FULL).splitlines()
        self.assertEqual(lines[1:7], ["Problem: p", "Need: n", "How: h", "Accept: a", "Code:",
                                      "- hello.py: def hello(name): return name | why: the greeting"])
        self.assertIn("What: Add a greeting", lines)
        self.assertNotIn("Problem: p", render.block(LIGHT))  # no code: the answer prints the overview above the block
        self.assertEqual(render.overview_lines(LIGHT), ["Problem: p", "Need: n", "How: h", "Accept: a"])
        empty = {**FULL, "code": [{"file": "hello.py", "code": "", "reason": "named by the parent"}]}
        self.assertIn("- hello.py | why: named by the parent", render.block(empty).splitlines())

    def test_a_childs_line_holds_its_whole_card(self):
        plan = {**LIGHT, "children": [CARD]}
        self.assertEqual(render.block(plan).splitlines()[-2:], [
            "Children:", "- echo (sandbox): Add echo(text, times) | model: sonnet | AC: echo('ab', 3) returns "
                         "'ababab'; times below one raises ValueError | change: play/echo.py | tests: play/test_echo.py | "
                         "actions: push"])
        other = {**LIGHT, "children": [{**CARD, "ac": [CARD["ac"][0], "times below one returns ''"]}]}
        self.assertNotEqual(render.sha(render.block(plan)), render.sha(render.block(other)))  # a criterion is approved

    def test_s3_mode_form_the_block_shows_the_orchestra_mode_and_the_lanes_at_once(self):
        """s3.mode.form (plan 195): the line after the children says how they run; a plan that names no orchestra
        shows none, so the blocks of older plans are unchanged."""
        lanes = {**LIGHT, "children": [CARD], "orchestra": {"mode": "own", "atOnce": 2}}
        self.assertEqual(render.block(lanes).splitlines()[-1], "Orchestra: own, 2 lanes at once (subagent lanes in this "
                                                                "session)")
        one = {**lanes, "orchestra": {"mode": "own", "atOnce": 1}}
        self.assertEqual(render.block(one).splitlines()[-1], "Orchestra: own, 1 lane at once (subagent lanes in this "
                                                             "session)")
        sessions = {**lanes, "orchestra": {"mode": "session"}}
        self.assertEqual(render.block(sessions).splitlines()[-1], "Orchestra: session (child sessions)")
        self.assertNotIn("Orchestra", render.block({**LIGHT, "children": [CARD]}))
        self.assertNotEqual(render.sha(render.block(lanes)), render.sha(render.block(one)))  # the lanes are approved

    def test_a_childs_line_shows_its_model_type_and_a_wrong_type_is_refused(self):
        """s1.card.model: the form shows the model type each child runs on (sonnet when the card names none), so the
        user's Approve is the consent for it; a type that is not a model type is refused with the list; the grant
        keeps each child's type."""
        haiku = card.clean_card({**CARD, "model": " Haiku "})
        self.assertEqual(haiku["model"], "haiku")
        self.assertIn("| model: haiku |", render.card_line(haiku))
        self.assertIn("| model: sonnet |", render.card_line(CARD))
        self.assertEqual(card.card_problems([haiku], ["sandbox"]), [])
        self.assertEqual(card.card_problems([{**CARD, "model": "gpt"}], ["sandbox"]),
                         ["echo: model is one of sonnet, haiku, opus, fable (sonnet when not named)"])
        self.assertEqual(card.grant({"children": [haiku, {**CARD, "name": "two"}]})["models"],
                         {"echo": "haiku", "two": "sonnet"})
        plan = {**LIGHT, "children": [CARD]}
        self.assertNotEqual(render.sha(render.block(plan)), render.sha(render.block({**LIGHT, "children": [haiku]})))

    def test_ac2_a_gate_cards_line_says_it_touches_a_gate(self):
        """p133.gatecard.ac2: AC2: the plan form's line of a gate card says it touches a gate."""
        self.assertIn("touches a gate", render.card_line({**CARD, "gate": True}))
        self.assertNotIn("touches a gate", render.card_line(CARD))
        self.assertNotIn("touches a gate", render.card_line({**CARD, "gate": False}))

    def test_a_childs_line_shows_no_acceptance_tests_line(self):
        """p141.lockparent.ac6: AC6: form 1 shows no acceptance-tests line for a card, even an old one with acTests."""
        line = render.card_line({**CARD, "acTests": ["play/test_echo_ac.py"]})
        self.assertTrue(line.endswith("| tests: play/test_echo.py | actions: push"), line)
        self.assertNotIn("acceptance tests", line)

    def test_the_head_line_counts_the_files_of_the_childrens_cards(self):
        plan = {**LIGHT, "files": ["notes.md"], "tests": [], "children": [CARD]}
        self.assertIn(": 3 files, 0 steps", render.head(plan, "pd-x-000000", 1))  # notes.md and the card's two

    def test_the_head_line_and_the_changed_lines_of_a_revision(self):
        head = render.head(FULL, "pd-x-000000", 2, ["files", "risks"])
        self.assertTrue(head.startswith('"Add a greeting": plan pd-x-000000 rev 2 is waiting for the user\'s approval '
                                        f"(sha {render.sha(render.block(FULL))[:8]}): 3 files, 1 steps, 1 behaviours."))
        self.assertTrue(head.endswith("A chat word approves nothing. Changed: files, risks."))
        new = {**FULL, "risks": ["none known"], "network": [], "steps": [{**FULL["steps"][0], "commit": "Add hello now"}]}
        self.assertEqual(render.changed(FULL, new).splitlines(), [
            "Commit:", "1. Add hello now | hello.py | test_hello.py | greet; test", "Risks: none known",
            "Removed: Network"])
        self.assertEqual(render.changed(FULL, FULL), "")
        self.assertEqual(render.fenced("## Plan"), "```text\n## Plan\n```")

    def test_the_block_shows_each_repo_and_the_limits(self):
        items = {**LIGHT, "repos": {"shop": {"url": "https://github.com/acme/shop", "base": "develop", "path": "api",
                                             "verify": ["npm", "test"]},
                                    "web": {"url": "https://github.com/acme/web"}},
                 "limits": {"children": 2}}
        lines = render.block(items).splitlines()
        self.assertEqual(lines[1:5], ["Repos:", "- shop: https://github.com/acme/shop | base develop | folder api | "
                                      "verify: npm test", "- web: https://github.com/acme/web | base main",
                                      "Limits: children 2"])


if __name__ == "__main__":
    unittest.main()
