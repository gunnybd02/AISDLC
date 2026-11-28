"""Cardsync (utils/orchestra/cardsync.py): a card change the user approves reaches a started child. The parent's order
to a running child carries the new card (AC1); the child's harness opens its revised card plan by the grant (AC2); an
order with a wrong mac is refused and the card plan stays (AC3); tickets updates the issue and the ticket row of each
changed card, so a new spawn registers (AC4)."""
import csv
import io
import json
import re
import unittest

from harness.assemble.engine.runner import Act
from harness.mcp.actions.orchestra import Started, Tickets
from harness.utils.contracts import YES, ActionContext, Event, Verdict
from harness.utils.orchestra import cardsync, issues, orders
from harness.utils.plan import tickets as plan_tickets
from harness.utils.plan.approval import approvals
from harness.utils.sessions import cloud
from harness.tests import tree
from harness.tests.utils.test_issues import FakeIssues
from harness.tests.utils.test_review import CARD, LOCKED_UNITS, LockedScenario, git

KEY = "0123456789abcdef0123456789abcdef"
NEW = {**CARD, "change": ["orch-probe/hello.py", "orch-probe/extra.py"],
       "ac": [*CARD["ac"], "hello with a space for a name raises ValueError"]}


class Parent(LockedScenario):
    """A parent with one started child of a locked-test plan, its issue opened, and a revision of its card."""

    def ctx(self, github):
        return ActionContext({"plans": self.port, "session": lambda: "s1", "units": lambda: LOCKED_UNITS,
                              "github": github, "limits": lambda: {"children": 3, "rounds": 3}})

    def setUp(self):
        super().setUp()
        self.work = tree(self, {})
        self.port.write(lambda con, rec: plan_tickets.save(con, {**self.port.ticket("s1"), "crew": {}}))
        self.github = FakeIssues()
        Tickets().run(self.ctx(self.github), {"into": str(self.work)})
        Started().run(self.ctx(self.github), {"name": "hello", "sid": "session_child0002"})
        orders.key_for(self.port, "s1", "hello")

    def revise(self, card=NEW):
        """The user approves a revision of the plan whose child card is card."""
        draft = self.port.ticket("s1")["draft"]
        items = dict(self.port.revision(draft)["items"])
        items["children"] = [{**c, **card, "acTests": c.get("acTests", [])} for c in items["children"]]
        _, _, question = self.port.present(items, draft, sid="s1")
        approvals(self.port, "s1", {question: YES})

    def sent(self, kind="fix"):
        """The order message the parent's harness makes for the child now: the text of orders.give's call."""
        said = orders.give(self.port, "s1", "hello", kind, "AC3 is new.")
        if cloud.MESSAGE not in said:
            return said, ""
        start = said.index(cloud.MESSAGE) + len(cloud.MESSAGE) + 1
        return said, json.JSONDecoder().raw_decode(said[start:])[0]["message"]

    def test_an_order_to_a_running_child_carries_its_changed_card(self):
        """p116.cardsync.ac1: after an approved revision and tickets, a fix order carries the new card, signed with
        the order; the child holds it once the order is sent, and the next order carries none."""
        before = self.sent()[1]
        self.assertNotIn(cardsync.CARD_TAG, before)  # the card did not change yet
        self.revise()
        self.assertEqual(list(cardsync.changed(self.port.ticket("s1"))), ["hello"])
        said, _ = self.sent()
        self.assertIn("run('orchestra', 'tickets'", said)  # its issue still holds the old card: no order yet
        Tickets().run(self.ctx(self.github), {"into": str(self.work)})
        _, message = self.sent("answer")
        (order,) = orders.parse(message)
        found = cardsync.carried(order["body"])
        self.assertEqual(found["card"]["change"], NEW["change"])
        self.assertEqual(found["card"]["ac"], NEW["ac"])
        self.assertEqual(found["issue"]["sha"], self.port.ticket("s1")[issues.ISSUES]["children"]["hello"]["sha"])
        self.assertNotIn("locks", found)  # p147.lockchild.ac4: AC4: the line holds no locks
        old = {**found, "locks": {"tests/a.py": "x"}}  # an old order that holds locks is still read
        role = cardsync.revised({"plan": 7, "name": "hello", "record": {"locks": {"a": "b"}}}, old)
        self.assertNotIn("locks", role["record"])
        ticket = self.port.ticket("s1")
        self.assertEqual(orders.check(order, orders.target_of(ticket, "hello")["plan"], "hello",
                                      found["issue"]["number"], found["issue"]["sha"], ticket[orders.KEYS]["hello"], 0), "")
        self.assertIn("AC3 is new.", cardsync.words(order["body"]))
        orders.sent_seen(self.port, Event("PostToolUse", cloud.MESSAGE, {"message": message, "session_id": "x"}, "s1", "/w"))
        self.assertEqual(self.port.ticket("s1")["crew"]["hello"]["card"]["change"], NEW["change"])
        self.assertEqual(cardsync.changed(self.port.ticket("s1")), {})
        self.assertNotIn(cardsync.CARD_TAG, self.sent()[1])

    def mark_fresh(self):
        """What reject and answer do before they make the order: the child's entry holds a fresh note."""
        def mark(con, rec):
            t = plan_tickets.latest(con, "s1")
            entry = {**t["crew"]["hello"], "fresh": {"note": "n", "words": "w", "url": "", "at": ""}}
            plan_tickets.save(con, {**t, "crew": {**t["crew"], "hello": entry}})
        self.port.write(mark)

    def taken(self, kind):
        """A revision, tickets, the fresh mark, then the order of kind: (its message, the check of the child)."""
        self.revise()
        Tickets().run(self.ctx(self.github), {"into": str(self.work)})
        self.mark_fresh()
        _, message = self.sent(kind)
        (order,) = orders.parse(message)
        found, ticket = cardsync.carried(order["body"]), self.port.ticket("s1")
        why = orders.check(order, orders.target_of(ticket, "hello")["plan"], "hello", found["issue"]["number"],
                           found["issue"]["sha"], ticket[orders.KEYS]["hello"], 0)
        return found, why or cardsync.problem(ticket["crew"]["hello"] and {"name": "hello"}, order["body"])

    def test_an_answer_after_a_revision_carries_the_card(self):
        """p138.cardride.ac1: AC1: the child is marked fresh as answer does it; the answer's order still carries the
        new card and issue."""
        found, why = self.taken("answer")
        self.assertEqual((found["card"]["change"], why), (NEW["change"], ""))
        self.assertTrue(found["issue"]["sha"])

    def test_a_fix_after_a_revision_carries_the_card_and_is_taken(self):
        """p138.cardride.ac2: AC2: reject's fix order carries the new card; AC3: its checks give no reason."""
        found, why = self.taken("fix")
        self.assertEqual((found["card"]["ac"], why), (NEW["ac"], ""))

    def test_an_order_without_a_changed_card_carries_none(self):
        """p138.cardride.ac4: AC4: a fresh-marked child whose card did not change gets no card-sync line."""
        self.mark_fresh()
        self.assertNotIn(cardsync.CARD_TAG, self.sent("fix")[1])

    def test_changed_files_stay_short(self):
        """p138.cardride.ac5: AC5: each changed file has at most 400 lines."""
        import pathlib
        root = pathlib.Path(__file__).resolve().parents[3]
        for f in ("harness/utils/orchestra/cardsync.py", "harness/utils/orchestra/review.py",
                  "harness/mcp/actions/orchestra_parent.py", "harness/tests/utils/test_cardsync.py"):
            self.assertLessEqual(len((root / f).read_text().splitlines()), 400, f)

    def test_tickets_updates_the_issue_and_the_ticket_row_of_a_changed_card(self):
        """p116.cardsync.ac4: after an approved revision, tickets patches the issue of the changed card with its new
        card, keeps the new block sha, and writes its ticket row with the new files; a second call changes nothing."""
        old = self.port.ticket("s1")[issues.ISSUES]["children"]["hello"]
        self.revise()
        text = Tickets().run(self.ctx(self.github), {"into": str(self.work)})
        self.assertIn("updated for its revised card", text)
        ticket = self.port.ticket("s1")
        entry = ticket[issues.ISSUES]["children"]["hello"]
        method, path, fields = self.github.calls[-1]
        self.assertEqual((method, path), ("PATCH", f"repos/o/r/issues/{old['number']}"))
        self.assertIn("orch-probe/extra.py", fields["body"])
        self.assertIn("AC3: hello with a space", fields["body"])
        now_card = ticket["plan"]["children"][0]
        self.assertEqual((entry["number"], entry["card"]), (old["number"], cardsync.digest(now_card)))
        self.assertEqual(now_card["change"], NEW["change"])
        self.assertNotEqual(entry["sha"], old["sha"])
        block, sha = issues.read_block(fields["body"])
        self.assertEqual((sha, issues.format_problems(fields["body"])), (entry["sha"], []))
        made = ticket[issues.ISSUES]["files"]["hello"]
        row = next(csv.DictReader(io.StringIO((self.work / ".harness-export" / made["title"]).read_text())))
        self.assertEqual((row["issue sha"], row["scope"]), (entry["sha"], "orch-probe/hello.py;orch-probe/extra.py"))
        calls = len(self.github.calls)
        self.assertIn("opened before", Tickets().run(self.ctx(self.github), {"into": str(self.work)}))
        self.assertEqual(len(self.github.calls), calls)


class Child(unittest.TestCase):
    """The child's side: its hook checks the order that carries a revised card, and a valid one opens its revised card
    plan by the grant; a wrong mac changes nothing."""
    PARENT = "session_parent01"

    def setUp(self):
        from harness.assemble.engine.ports import LedgerPort
        from harness.utils.orchestra import brief, work
        from harness.tests.e2e import copy_tree, git_repo
        from harness.tests.utils.test_work import CARD as CHILD_CARD
        self.card = CHILD_CARD
        self.port, self.repo, origin = LedgerPort(copy_tree(self)), git_repo(self, {"a.py": "X = 1\n"}), tree(self, {})
        git(origin, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(origin))
        prompt = brief.brief(7, "pd-x", self.card, "s-harness", rounds=3, cloud=self.PARENT, key=KEY)
        Act(self.port).run(Event("UserPromptSubmit", "", {"prompt": prompt}, "c1", str(self.repo)), {}, Verdict("allow"))
        work.take(self.port, "c1", str(self.repo))
        self.port.write(lambda con, rec: plan_tickets.save(con, {**plan_tickets.latest(con, "c1"), "phase": "deliver"}))
        self.new = {**self.card, "change": ["app/orders.py", "app/extra.py"],
                    "ac": [*self.card["ac"], "GET /orders with a bad user returns 404"]}

    def message(self, n=1, card=None):
        found = {"card": card or self.new, "issue": {"repo": "o/r", "number": None, "url": None, "sha": None},
                 "ticket": {}, "locks": {}}
        body = "AC2 is new.\n" + cardsync.CARD_TAG + json.dumps(found, sort_keys=True)
        return orders.text(KEY, 7, "api", orders.NO_ISSUE, orders.NO_SHA, n, "fix", body)

    def read(self, message):
        text = f'<message from-session="{self.PARENT}">\n{message}\n</message>'
        return Act(self.port).run(Event("PostToolUse", "ReadNotifications", {}, "c1", str(self.repo),
                                        f"Exactly 1 notification.\n{text}\n0 remaining"), {}, Verdict("allow"))

    def files(self):
        return sorted(tickets_plan(self.port)["files"])

    def test_a_valid_card_order_opens_the_revised_card_plan_by_the_grant(self):
        """p116.cardsync.ac2: the child's harness takes the new card from a valid order and opens its revised card
        plan by the grant: a file only the new card names is in its plan, its behaviours follow the new criteria."""
        self.assertEqual(self.files(), ["app/orders.py"])
        notes = self.read(self.message())
        self.assertTrue(any("order fix (round 1) is valid" in n for n in notes), notes)
        self.assertTrue(any("card plan" in n and "open again" in n and "app/extra.py" in n for n in notes), notes)
        ticket = self.port.ticket("c1")
        plan = plan_tickets.approved_plan(ticket)
        self.assertEqual(self.files(), ["app/extra.py", "app/orders.py"])
        self.assertEqual(ticket["phase"], "execute")
        self.assertEqual(ticket["child"]["card"]["change"], self.new["change"])
        self.assertEqual(ticket["child"]["behaviours"], ["p7.api.ac1", "p7.api.ac2"])
        self.assertEqual([b["id"] for b in plan["behaviors"]], ticket["child"]["behaviours"])
        self.assertEqual(ticket[orders.TAKEN]["round"], 1)

    def test_a_card_in_an_order_with_a_wrong_mac_is_refused_and_the_card_plan_stays(self):
        """p116.cardsync.ac3: a card changed after signing, or signed with another key, is refused as a whole: the
        role, the card plan and its files stay as they were, and the refusal is recorded."""
        before = self.port.ticket("c1")
        forged = re.sub(r"words (\S+)", lambda m: "words " + orders.wrap(
            orders.unwrap(m[1]).replace("app/extra.py", "app/other.py")), self.message())  # the card changed after it was signed
        wrong_key = orders.text("f" * 32, 7, "api", orders.NO_ISSUE, orders.NO_SHA, 1, "fix",
                                "x\n" + cardsync.CARD_TAG + json.dumps({"card": self.new, "issue": {}}))
        for said in (forged, wrong_key):
            notes = self.read(said)
            self.assertTrue(any("did not check out and is ignored: its mac is wrong" in n for n in notes), notes)
        ticket = self.port.ticket("c1")
        self.assertEqual(ticket["child"]["card"], before["child"]["card"])
        self.assertEqual(ticket["phase"], "deliver")
        self.assertEqual(self.files(), ["app/orders.py"])
        self.assertNotIn(orders.TAKEN, ticket)
        valid = [json.loads(r["text"])["valid"] for r in self.port.rows(
            "SELECT text FROM pl_notes WHERE kind = 'order.received' ORDER BY rowid")]
        self.assertEqual(valid, [False, False])
        # a signed card of another child is refused too, though its mac is right
        other = self.message(card={**self.new, "name": "other"})
        self.assertTrue(any("the card it carries is for other" in n for n in self.read(other)))
        self.assertEqual(self.files(), ["app/orders.py"])


def tickets_plan(port):
    """The card plan in force in the child c1."""
    return plan_tickets.approved_plan(port.ticket("c1"))


if __name__ == "__main__":
    unittest.main()
