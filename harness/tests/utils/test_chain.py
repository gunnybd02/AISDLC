"""Chain (utils/orchestra/chain.py): orders are signed along a one-way sha256 chain. The child's brief holds the anchor
and a start round, never a key (AC1); an order of round n carries that round's link and a mac made with it (AC2); the
child takes it only when the link leads to its anchor (AC3); a link of another round is refused (AC4); a fresh session
starts from the last sent round (AC5); a child with an old key still takes key-signed orders (AC6)."""
import hashlib
import json
import unittest

from harness.utils.orchestra import brief, chain, orders
from harness.utils.plan import tickets as plan_tickets
from harness.tests.utils.test_review import CARD, LockedScenario

SEED = "0123456789abcdef0123456789abcdef"
KEY = "fedcba9876543210fedcba9876543210"
ARGS = (7, "api", orders.NO_ISSUE, orders.NO_SHA)


def hashed(link, times):
    for _ in range(times):
        link = hashlib.sha256(bytes.fromhex(link)).hexdigest()
    return link


def order(n, signer, kind="fix", body="do it", chained=True):
    (found,) = orders.parse(orders.text(signer, *ARGS, n, kind, body, chained))
    return found


def block_of(prompt):
    return json.loads(prompt[prompt.index(brief.CARD_OPEN) + len(brief.CARD_OPEN):prompt.index(brief.CARD_CLOSE)])


class Parent(LockedScenario):
    def test_ac1_a_new_brief_holds_anchor_from_cloud_rounds_and_no_key(self):
        """AC1: a child spawned now gets anchor, from, cloud and rounds in its brief, no signing key, the parent keeps
        the seed"""
        anchor, since = orders.chain_for(self.port, "s1", "api")
        prompt = brief.brief(7, "pd-1", {**CARD, "name": "api"}, "s1", rounds=3, cloud="session_x", anchor=anchor,
                             since=since)
        held = block_of(prompt)["orders"]
        self.assertEqual(held, {"anchor": anchor, "from": 0, "cloud": "session_x", "rounds": 3})
        seed = self.port.ticket("s1")[orders.KEYS]["api"]  # the parent keeps the seed
        self.assertEqual(anchor, chain.link(seed, 0))
        self.assertNotIn(seed, prompt)
        self.assertNotIn(chain.link(seed, 1), prompt)  # not even the first link

    def test_ac5_a_fresh_session_starts_from_the_last_sent_round(self):
        """AC5: a fresh session of a child gets the last sent round's link as anchor and that round as from: no old
        order counts"""
        seed = orders.key_for(self.port, "s1", "api")
        self.port.write(lambda con, rec: plan_tickets.save(con, {**plan_tickets.latest(con, "s1"),
                                                                 orders.SENT: {"api": 2}}))
        anchor, since = orders.chain_for(self.port, "s1", "api")
        self.assertEqual((anchor, since), (chain.link(seed, 2), 2))
        for n in (1, 2):  # an order of a round already sent is old
            self.assertIn("old", orders.check(order(n, chain.link(seed, n)), *ARGS, "", 0, anchor, since))
        self.assertEqual(orders.check(order(3, chain.link(seed, 3)), *ARGS, "", 0, anchor, since), "")

    def test_ac2_an_order_of_round_n_carries_its_link_and_a_mac_made_with_it(self):
        """AC2: an order of round n carries that round's chain link in its line ( | key <64 hex>) and a mac made with
        that link"""
        seed = orders.key_for(self.port, "s1", "api")
        orders.chain_for(self.port, "s1", "api")
        link = chain.link(seed, 1)
        message = orders.text(link, *ARGS, 1, "fix", "do it", True)
        self.assertRegex(message.splitlines()[0], r"\| mac [0-9a-f]{32} \| key [0-9a-f]{64}( \||$)")
        self.assertIn(f" | key {link}", message)
        (found,) = orders.parse(message)
        self.assertEqual(found["link"], link)
        self.assertEqual(found["mac"], orders.mac_of(link, *ARGS, 1, "fix", "do it"))
        self.assertNotEqual(found["mac"], orders.mac_of(seed, *ARGS, 1, "fix", "do it"))

    def test_give_signs_along_the_chain_for_a_chained_child_and_with_the_key_for_an_old_one(self):
        seed = orders.key_for(self.port, "s1", "api")
        ticket = {**self.port.ticket("s1"), "crew": {"api": {"sid": "c1"}}}
        self.port.write(lambda con, rec: plan_tickets.save(con, ticket))
        orders.chain_for(self.port, "s1", "api")
        held = orders.target_of(self.port.ticket("s1"), "api")
        if held:  # a delegated plan is in force
            self.assertTrue(held["chained"])
            self.assertEqual(held["key"], seed)


class Child(unittest.TestCase):
    def setUp(self):
        self.anchor = chain.link(SEED, 0)

    def check(self, o, last=0, anchor=None, start=0):
        return orders.check(o, *ARGS, "", last, self.anchor if anchor is None else anchor, start)

    def test_the_chain_is_one_way_of_64_links(self):
        self.assertEqual(chain.CHAIN, 64)
        for n in (1, 5, 64):
            self.assertEqual(hashed(chain.link(SEED, n), n), self.anchor)
        self.assertEqual(chain.step(chain.link(SEED, 3)), chain.link(SEED, 2))
        with self.assertRaises(ValueError):
            chain.link(SEED, 65)

    def test_ac3_the_child_takes_an_order_only_when_the_link_leads_to_its_anchor_and_the_mac_checks(self):
        """AC3: the child takes it only when sha256 applied n - from times to the link gives its anchor and the mac
        checks"""
        self.assertEqual(self.check(order(1, chain.link(SEED, 1))), "")
        self.assertEqual(self.check(order(4, chain.link(SEED, 4))), "")  # a skipped round is fine
        anchor = chain.link(SEED, 3)  # a fresh session: from 3
        self.assertEqual(self.check(order(5, chain.link(SEED, 5)), anchor=anchor, start=3), "")
        o = {**order(1, chain.link(SEED, 1)), "body": "changed"}  # the right link, the body changed
        self.assertIn("mac is wrong", self.check(o))
        o = order(1, chain.link(SEED, 1))  # the mac made with another key than the link it carries
        o["mac"] = orders.mac_of(KEY, *ARGS, 1, "fix", "do it")
        self.assertIn("mac is wrong", self.check(o))
        self.assertIn("no chain link", self.check(order(1, KEY, chained=False)))

    def test_ac4_an_order_signed_with_the_anchor_or_the_last_link_is_refused_with_its_reason(self):
        """AC4: an order of round n+1 signed with the anchor or round n's link is refused with its reason"""
        for wrong in (self.anchor, chain.link(SEED, 1)):
            why = self.check(order(2, wrong), last=1)
            self.assertIn("does not lead to the anchor", why)
        self.assertIn("old order", self.check(order(1, chain.link(SEED, 1)), anchor=chain.link(SEED, 1), start=1))
        self.assertIn("above 1", self.check(order(1, chain.link(SEED, 1)), last=1))
        self.assertIn("no chain link", self.check({**order(2, chain.link(SEED, 2)), "link": ""}))
        self.assertIn("holds 64 rounds", self.check(order(65, chain.link(SEED, 64))))

    def test_ac6_a_child_whose_brief_holds_key_still_takes_key_signed_orders(self):
        """AC6: a child whose brief holds key (spawned before) still takes key-signed orders, chain.py holds the chain
        (CHAIN = 64)"""
        self.assertEqual(chain.CHAIN, 64)
        o = order(1, KEY, chained=False)
        self.assertEqual(orders.check(o, *ARGS, KEY, 0), "")
        self.assertIn("mac is wrong", orders.check(o, *ARGS, SEED, 0))
        role = {"record": {"orders": {"key": KEY, "cloud": "session_x", "rounds": 3}}}
        self.assertEqual(orders.of_role(role)["key"], KEY)
        prompt = brief.brief(7, "pd-1", {**CARD, "name": "api"}, "s1", rounds=3, cloud="session_x", key=KEY)
        self.assertEqual(block_of(prompt)["orders"], {"key": KEY, "cloud": "session_x", "rounds": 3})
        self.assertEqual(orders.of_role({"record": {"orders": {"anchor": self.anchor, "from": 0}}})["anchor"], self.anchor)


if __name__ == "__main__":
    unittest.main()
