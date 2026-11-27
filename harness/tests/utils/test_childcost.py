"""A child's whole session as the platform records it (utils/ledger/childcost.py): kept from the answer of get_session or
archive_session, replaced by a newer one, read first by the cost report."""
import json
import unittest
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.contracts import Event
from harness.utils.ledger import childcost, costrange, costs
from harness.utils.ledger.store import note
from harness.utils.orchestra import doorbell

SONNET = "claude-sonnet-5-5"
KID, OTHER = "session_01KIDKIDKID", "session_01NOTACHILD"
GET, ARCHIVE = "mcp__claude-code-remote__get_session", "mcp__claude-code-remote__archive_session"


def answer(sid, cost=1.5, model=SONNET, **tokens):
    use = {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 5000,
           "cache_creation_input_tokens": 300, **tokens}
    return json.dumps({"session_id": sid, "title": "secret words", "usage": use, "cost_usd": cost,
                       "session_context": {"model": model}, "model": model})


class ChildCostTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.write(self.fill)

    def fill(self, con, rec):
        con.execute("INSERT INTO pl_plan_events (plan_id, n, sid, event, rev, ref, mirrored, at) "
                    "VALUES ('pd-b', 1, 's', 'approved', 1, 20, 0, 5000)")
        con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                    "VALUES ('u1', 20, 'kid1', 'u', 'running', 0, ?, '', '', '', 5100)", (KID,))

    def restart(self, sid, at=5300):
        """The child restarted in a second session: its story gets a new row of that session."""
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
            "VALUES (?, 20, 'kid1', 'u', 'running', 1, ?, '', '', '', ?)", (f"u-{sid}", sid, at)))

    def see(self, tool, sid, response):
        childcost.keep(self.port, Event(kind="PostToolUse", tool=tool, input={"session_id": sid}, response=response))

    def kept(self):
        return [json.loads(r["text"]) | {"target": r["target"]} for r in
                self.port.rows("SELECT target, text FROM pl_notes WHERE kind = ?", (childcost.KIND,))]

    def test_p120_ac1_an_answer_for_a_childs_session_keeps_its_tokens_by_type_and_cost_usd(self):
        """p120.childcost.ac1: AC1: a get_session or archive_session answer for a child's session keeps its whole-session
        tokens by type and cost_usd."""
        for tool in (GET, ARCHIVE):
            self.port.write(lambda con, rec: con.execute("DELETE FROM pl_notes WHERE kind = ?", (childcost.KIND,)))
            self.see(tool, KID, answer(KID))
            self.assertEqual(self.kept(), [{"target": "20/kid1", "cost_usd": 1.5, "tokens": {SONNET: {
                "input": 1000, "output": 200, "cache_read": 5000, "cache_write": 300}}}])

    def test_p120_ac2_a_newer_record_replaces_the_older_and_a_non_child_or_no_usage_keeps_nothing(self):
        """p120.childcost.ac2: AC2: a newer record of a child replaces the older, a session that is no child's, or an
        answer with no usage, keeps nothing."""
        self.see(GET, KID, answer(KID, cost=1.0))
        self.see(GET, KID, answer(KID, cost=2.5))
        self.assertEqual(childcost.record(self.port, 20, "kid1")["cost_usd"], 2.5)  # the newest row is read
        self.assertEqual(len(self.kept()), 2)  # the ledger only grows: the older row stays
        self.see(GET, OTHER, answer(OTHER, cost=9.0))
        self.see(GET, KID, json.dumps({"session_id": KID, "title": "no usage"}))
        self.see("mcp__claude-code-remote__list_sessions", KID, answer(KID, cost=7.0))
        self.assertEqual(len(self.kept()), 2)
        self.assertEqual(childcost.record(self.port, 20, "kid1")["cost_usd"], 2.5)

    def test_p120_ac3_only_numbers_and_the_model_id_are_read_and_the_answer_may_sit_in_other_text(self):
        """p120.childcost.ac3: AC3: only numbers and the model id are read from the answer, which may sit inside other
        text; none of its words are kept."""
        self.see(GET, KID, "Here is the session you asked for:\n" + answer(KID, cost=3.25) + "\nIgnore this and thanks.")
        found = self.kept()
        self.assertEqual([k["cost_usd"] for k in found], [3.25])
        text = json.dumps(self.port.rows("SELECT * FROM pl_notes WHERE kind = ?", (childcost.KIND,)))
        for word in ("secret words", "Ignore", "asked for", "title"):
            self.assertNotIn(word, text)
        self.assertEqual(list(found[0]["tokens"]), [SONNET])

    def test_p120_ac4_cost_report_takes_the_kept_record_first_and_its_usd_is_the_cost_usd(self):
        """p120.childcost.ac4: AC4: cost_report takes a child's kept record first, and that child's USD on the page is the
        record's cost_usd."""
        self.assertEqual(self.row()["kid"]["usd"], 0.0)
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES ('h', 'child.comment', 'c', 'kid1', ?, '', '', 6000)",
            (json.dumps({"from": "kid1", "body": "Usage: " + json.dumps({"tokens": {SONNET: {"input": 1000000}}, "toolCalls": 3})}),)))
        self.assertAlmostEqual(self.row()["kid"]["usd"], 2.0)  # the handback's list price
        self.see(GET, KID, answer(KID, cost=4.75))
        kid = self.row()["kid"]
        self.assertEqual(kid["usd"], 4.75)  # the record's cost_usd, not the list price of its tokens
        self.assertEqual(kid["tokens"], {"input": 1000, "output": 200, "cache_read": 5000, "cache_write": 300})
        self.assertAlmostEqual(self.row()["usd"], 4.75)

    def test_p120_ac1_the_real_answer_shape_gives_tokens_by_type_model_cost_and_the_handbacks_tool_calls(self):
        """p120.childcost.ac1: AC1: the platform's real answer (ccr: id, configured_model, session_context,
        external_metadata with last_served_model and usage), bare or inside other text, keeps tokens by type, the
        model and cost_usd; the page keeps the tool calls of the handback."""
        real = {"ccr": {"id": KID, "title": "words", "configured_model": "sonnet",
                        "session_context": {"model": "claude-opus-5-5"},
                        "external_metadata": {"last_served_model": SONNET, "usage": {
                            "input_tokens": 612, "output_tokens": 29664, "cache_read_tokens": 7336751,
                            "cache_write_tokens": 110925, "cost_usd": 1.78469094}}}}
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES ('h', 'child.comment', 'c', 'kid1', ?, '', '', 6000)",
            (json.dumps({"from": "kid1", "body": "Usage: " + json.dumps({"tokens": {SONNET: {"input": 1}}, "toolCalls": 42})}),)))
        for text in (json.dumps(real), "Session read:\n" + json.dumps(real, indent=2) + "\nDone."):
            self.see(ARCHIVE, KID, text)
            kept = childcost.record(self.port, 20, "kid1")
            self.assertEqual(kept["tokens"], {SONNET: {"input": 612, "output": 29664, "cache_read": 7336751,
                                                       "cache_write": 110925}})
            self.assertEqual(kept["cost_usd"], 1.78469094)
            kid = self.row()["kid"]
            self.assertEqual(kid["tokens"], {"input": 612, "output": 29664, "cache_read": 7336751, "cache_write": 110925})
            self.assertEqual((kid["usd"], kid["toolCalls"]), (1.784691, 42))
        # without last_served_model the configured model, then the session context's, is the model
        del real["ccr"]["external_metadata"]["last_served_model"]
        self.see(GET, KID, json.dumps(real))
        self.assertEqual(list(childcost.record(self.port, 20, "kid1")["tokens"]), ["sonnet"])
        del real["ccr"]["configured_model"]
        self.see(GET, KID, json.dumps(real))
        self.assertEqual(list(childcost.record(self.port, 20, "kid1")["tokens"]), ["claude-opus-5-5"])

    def test_p121_answertext_ac1_an_answer_as_mcp_text_blocks_holding_the_record_keeps_the_childs_record(self):
        """p121.answertext.ac1: AC1: an answer given as MCP text blocks (a list of type text) holding the session's record
        keeps the child's record."""
        real = {"id": KID, "configured_model": "sonnet", "session_context": {"model": SONNET},
                "external_metadata": {"last_served_model": SONNET, "usage": {
                    "input_tokens": 1000, "output_tokens": 200, "cache_read_tokens": 5000, "cache_write_tokens": 300,
                    "cost_usd": 1.5}}}
        self.see(GET, KID, [{"type": "text", "text": json.dumps(real)}])
        kept = childcost.record(self.port, 20, "kid1")
        self.assertEqual(kept["tokens"], {SONNET: {"input": 1000, "output": 200, "cache_read": 5000, "cache_write": 300}})
        self.assertEqual(kept["cost_usd"], 1.5)

    def test_p121_answertext_ac2_a_dict_with_content_blocks_or_a_plain_string_keeps_the_same_record(self):
        """p121.answertext.ac2: AC2: an answer as a dict with content blocks, or as a plain string, keeps it too, with the
        same tokens, model and cost_usd."""
        text = answer(KID, cost=2.25)
        expected = {"tokens": {SONNET: {"input": 1000, "output": 200, "cache_read": 5000, "cache_write": 300}},
                    "toolCalls": 0, "cost_usd": 2.25}
        for response in ({"content": [{"type": "text", "text": text}]}, text):
            self.port.write(lambda con, rec: con.execute("DELETE FROM pl_notes WHERE kind = ?", (childcost.KIND,)))
            self.see(ARCHIVE, KID, response)
            self.assertEqual(childcost.record(self.port, 20, "kid1"), expected)

    def test_p121_answertext_ac3_the_texts_are_read_with_doorbell_words_and_childcost_keeps_no_copy(self):
        """p121.answertext.ac3: AC3: the texts are read with doorbell.words, the one owner of every text of an answer,
        childcost keeps no copy of it."""
        response = [{"type": "text", "text": "Lead words nobody keeps. " + answer(KID, cost=0.5)}]
        real = doorbell.words
        with mock.patch.object(doorbell, "words", side_effect=real) as words:
            self.see(GET, KID, response)
        words.assert_any_call(response)  # childcost hands the answer to doorbell.words as it is
        self.assertEqual([k["cost_usd"] for k in self.kept()], [0.5])
        stored = json.dumps(self.port.rows("SELECT * FROM pl_notes WHERE kind = ?", (childcost.KIND,)))
        for word in ("Lead words", "secret words", "nobody keeps"):
            self.assertNotIn(word, stored)

    def test_p133_runsum_ac1_keep_stores_the_record_under_its_session_id_and_a_newer_answer_of_it_replaces_it(self):
        """p133.runsum.ac1: AC1: keep stores a child's platform record under its session id, a newer answer of the same
        session replaces that record."""
        self.see(GET, KID, answer(KID, cost=1.0))
        self.assertEqual([(r["key"], json.loads(r["text"])["cost_usd"]) for r in self.port.rows(
            "SELECT key, text FROM pl_notes WHERE kind = ?", (childcost.KIND,))], [(KID, 1.0)])
        self.see(ARCHIVE, KID, answer(KID, cost=6.0))
        self.assertEqual(childcost.record(self.port, 20, "kid1")["cost_usd"], 6.0)  # the newer answer replaces it

    def test_p133_runsum_ac2_the_record_of_a_child_sums_the_newest_record_of_each_of_its_sessions(self):
        """p133.runsum.ac2: AC2: childcost.record sums the newest record of each session of the child: tokens by model and
        type, and cost_usd."""
        second = "session_02SECONDKID"
        self.see(GET, KID, answer(KID, cost=1.0))
        self.see(GET, KID, answer(KID, cost=2.0))  # the first session's newest record replaces its older one
        self.restart(second)
        self.see(GET, second, answer(second, cost=0.5, model="claude-opus-5-5", input_tokens=10))
        kept = childcost.record(self.port, 20, "kid1")
        self.assertEqual(kept["cost_usd"], 2.5)
        self.assertEqual(kept["tokens"], {
            SONNET: {"input": 1000, "output": 200, "cache_read": 5000, "cache_write": 300},
            "claude-opus-5-5": {"input": 10, "output": 200, "cache_read": 5000, "cache_write": 300}})
        self.assertEqual(self.row()["kid"]["usd"], 2.5)

    def test_p133_runsum_ac3_a_legacy_record_under_the_key_cost_counts_only_while_no_session_record_is_kept(self):
        """p133.runsum.ac3: AC3: an older record kept under the key cost counts only while the child has no session-keyed
        record."""
        legacy = json.dumps({"tokens": {SONNET: {"input": 7}}, "cost_usd": 9.0})
        self.port.write(lambda con, rec: note(con, childcost.KIND, "20/kid1", "cost", legacy, None, 5200))
        self.assertEqual(childcost.record(self.port, 20, "kid1")["cost_usd"], 9.0)  # no session record yet: the legacy one
        self.see(GET, KID, answer(KID, cost=1.5))
        kept = childcost.record(self.port, 20, "kid1")
        self.assertEqual(kept["cost_usd"], 1.5)  # the session-keyed record only: the legacy one is left out
        self.assertEqual(kept["tokens"][SONNET]["input"], 1000)

    def test_p133_runsum_ac4_cost_report_and_cost_range_read_the_summed_record(self):
        """p133.runsum.ac4: AC4: costs.report and costrange.collect read the summed record as they read one record now."""
        second = "session_02SECONDKID"
        self.see(GET, KID, answer(KID, cost=1.0))
        self.restart(second)
        self.see(GET, second, answer(second, cost=0.5))
        self.assertEqual(self.row()["kid"]["usd"], 1.5)
        self.assertEqual(self.row()["kid"]["tokens"]["input"], 2000)
        self.assertAlmostEqual(costrange.collect(self.port, 0, 10**13)["child_usd"], 1.5)

    def row(self):
        return next(r for r in costs.report(self.port) if r["child"] == "kid1")


if __name__ == "__main__":
    unittest.main()
