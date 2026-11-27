"""Tokens and cost are recorded from a session's transcript (docs/12-ledger.md): one usage row per message and token
type, once; the offset moves; the session's model and effort; an llm span per message; the retro views give tokens
and cost from list prices."""
import lzma
import json
import os
import sqlite3
import unittest
from unittest import mock

from harness.assemble.engine.build import build_runner
from harness.assemble.engine.ports import LedgerPort
from harness.hooks.io import HookIO
from harness.utils.contracts import Event
from harness.utils.ledger import copies, store, usage
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo
from harness.tests.mcp import caller


def reply(mid, model="claude-opus-5-5", at="2026-11-16T10:00:00.000Z", effort="high", **used):
    """One transcript line of a reply of the model, as Claude Code writes it."""
    return json.dumps({"type": "assistant", "timestamp": at, "effort": effort, "sessionId": "s1",
                       "message": {"id": mid, "model": model, "role": "assistant", "content": [], "usage": used}})


LINES = [
    json.dumps({"type": "user", "timestamp": "2026-11-16T09:59:00.000Z", "message": {"role": "user", "content": "hi"}}),
    reply("msg_1", input_tokens=10, output_tokens=5, cache_creation_input_tokens=100, cache_read_input_tokens=0),
    reply("msg_1", input_tokens=10, output_tokens=20, cache_creation_input_tokens=100, cache_read_input_tokens=0),  # same reply, a later block
    "not json at all",
    reply("msg_2", model="claude-haiku-5-5", at="2026-11-16T10:05:00.000Z", effort="low", input_tokens=1000000, output_tokens=0),
]



class UsageDocTest(unittest.TestCase):
    def test_the_ledger_doc_says_tokens_are_read_at_an_export_and_a_handback(self):
        """s1.docs.usage (plan 113): the ledger doc says pl_usage is also read at a ledger export and at a handback,
        and that a handback ends with a Usage line."""
        from harness.tests import CODE_DIR
        doc = " ".join((CODE_DIR / ".claude" / "docs" / "12-ledger.md").read_text(encoding="utf-8").split())
        for part in ("also at a ledger export and at a handback", "a copy made mid-turn holds the tokens",
                     "ends with a line `Usage: {json}`", "`usage.handback_line`", "not per token type"):
            self.assertIn(part, doc)

class UsageTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n"})
        self.port = LedgerPort(self.claude_dir)
        self.folder = tree(self, {})
        self.path = self.folder / "projects" / "p" / "s1.jsonl"
        self.path.parent.mkdir(parents=True)
        self.path.write_text("\n".join(LINES) + "\n", encoding="utf-8")

    def rows(self, sql):
        return [tuple(r[k] for k in r.keys()) for r in self.port.rows(sql)]

    def read(self):
        return self.port.write(lambda con, rec: usage.read_new(con, "s1", self.path))

    def test_new_lines_give_one_row_per_message_and_token_type_once(self):
        self.port.touch_session("s1")
        self.assertEqual(self.read(), 2)
        rows = self.rows("SELECT message_id, token_type, tokens, model, file FROM pl_usage ORDER BY message_id, token_type")
        self.assertEqual(rows, [("msg_1", "cache_write", 100, "claude-opus-5-5", "s1.jsonl"),
                                ("msg_1", "input", 10, "claude-opus-5-5", "s1.jsonl"),
                                ("msg_1", "output", 20, "claude-opus-5-5", "s1.jsonl"),  # the usage of its last line
                                ("msg_2", "input", 1000000, "claude-haiku-5-5:long", "s1.jsonl")])  # a count of 0 keeps no row
        self.assertEqual(self.read(), 0)  # read again: nothing new, nothing twice
        self.assertEqual(self.rows("SELECT COUNT(*) FROM pl_usage"), [(4,)])
        self.assertEqual(self.rows("SELECT offset FROM pl_usage_offsets WHERE sid = 's1'"), [(os.path.getsize(self.path),)])
        self.assertEqual(self.rows("SELECT model, effort FROM pl_session_meta"), [("claude-haiku-5-5", "low")])  # the last
        self.assertEqual(self.rows("SELECT kind, status, name FROM pl_spans ORDER BY at"),
                         [("llm", "ok", "claude-opus-5-5"), ("llm", "ok", "claude-haiku-5-5")])
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(reply("msg_3", at="2026-11-16T10:06:00.000Z", input_tokens=7, output_tokens=3) + "\n")
            f.write(reply("msg_4", input_tokens=1)[:40])  # a half-written last line waits
        self.assertEqual(self.read(), 1)
        self.assertEqual(self.rows("SELECT COUNT(DISTINCT message_id) FROM pl_usage"), [(3,)])

    def test_a_message_falls_in_the_turn_it_was_said_in_and_a_shorter_file_is_read_from_its_start(self):
        at = usage.at_of("2026-11-16T10:03:00.000Z")
        self.port.write(lambda con, rec: con.executemany(
            "INSERT INTO pl_turns (sid, n, plan_id, ticket, phase, prompt_len, started_at, ended_at) VALUES ('s1', ?, 0, '', '', 1, ?, 0)",
            [(1, at - 600000), (2, at)]))
        self.read()
        self.assertEqual(self.rows("SELECT message_id, turn FROM pl_usage WHERE token_type = 'input' ORDER BY message_id"),
                         [("msg_1", 1), ("msg_2", 2)])
        self.path.write_text(reply("msg_9", input_tokens=2) + "\n", encoding="utf-8")  # written again, shorter
        self.assertEqual(self.read(), 1)
        self.assertGreater(usage.at_of("no stamp"), at)  # a stamp that cannot be read: now

    def test_the_end_of_a_turn_reads_the_transcript_the_hook_names(self):
        event = HookIO.read(json.dumps({"hook_event_name": "Stop", "session_id": "s1", "cwd": str(self.repo),
                                        "transcript_path": str(self.path)}))
        self.assertEqual(event.input, {"stop_hook_active": False, "transcript_path": str(self.path)})
        build_runner(self.claude_dir).run(event)
        self.assertEqual(self.rows("SELECT COUNT(DISTINCT message_id) FROM pl_usage WHERE sid = 's1'"), [(2,)])
        build_runner(self.claude_dir).run(Event("Stop", "", {"stop_hook_active": False, "transcript_path": "/no/such/file"}, "s1", "/w"))
        self.assertEqual(self.rows("SELECT COUNT(DISTINCT message_id) FROM pl_usage WHERE sid = 's1'"), [(2,)])  # never blocks

    def test_backfill_reports_then_records_and_seeds_list_prices_and_the_views_give_cost(self):
        run = caller(self.claude_dir)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            self.assertEqual(usage.transcripts(), [("s1", self.path)])
            said = run("ledger", "usage_backfill").text
            self.assertIn("2 message(s) of 1 transcript(s) are not in the ledger yet", said)
            self.assertIn("s1: 2 message(s), 1000130 tokens", said)
            self.assertEqual(self.rows("SELECT COUNT(*) FROM pl_usage"), [(0,)])  # a report writes nothing
            done = run("ledger", "usage_backfill", write=True).text
            self.assertIn("2 message(s) of 1 transcript(s) recorded", done)
            self.assertIn(f"{5 * len(usage.LIST_PRICES)} list price(s) seeded", done)
            again = run("ledger", "usage_backfill", write=True).text
        self.assertIn("0 message(s) of 1 transcript(s) recorded", again)
        self.assertNotIn("seeded", again)  # a table with prices is left as it is
        self.assertEqual(self.rows("SELECT rate FROM pl_prices WHERE model_pattern = 'claude-opus-5-5' ORDER BY token_type"),
                         [(0.2,), (5.0,), (8.0,), (4.0,), (20.0,)])  # cache_read, cache_write (1.25 x), cache_write_1h (2 x), input, output
        tokens, cost = self.rows("SELECT tokens, cost FROM pl_retro_session WHERE sid = 's1'")[0]
        self.assertEqual(tokens, 1000130)
        expected = (10 * 4.0 + 20 * 20.0 + 100 * 5.0 + 1000000 * 0.50) / 1000000  # tokens x list price, not a bill
        self.assertAlmostEqual(cost, expected, places=9)

    def test_p113_ac1_a_copy_made_mid_turn_holds_the_tokens_up_to_the_export(self):
        """p113.childusage.ac1: AC1: a copy made mid-turn by ledger export holds the session's tokens up to the export."""
        self.port.touch_session("s1")
        into = self.folder / "work"
        into.mkdir()
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder), store.ENV: "folder-id-123"}):
            copies.make(self.port, "s1", "turn-end", into)  # mid-turn: no Stop hook has read the transcript yet
        copy, = (into / ".harness-export").glob("*.db.xz")
        plain = self.folder / "copy.db"
        plain.write_bytes(lzma.decompress(copy.read_bytes()))
        con = sqlite3.connect(plain)
        try:
            self.assertEqual(con.execute("SELECT COUNT(DISTINCT message_id), SUM(tokens) FROM pl_usage WHERE sid = 's1'")
                             .fetchone(), (2, 1000130))
        finally:
            con.close()

    def test_p113_ac3_tokens_read_at_an_export_are_not_counted_again_at_the_turn_end(self):
        """p113.childusage.ac3: AC3: tokens read at an export or a handback are not counted again at the turn's end."""
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            use = self.port.write(lambda con, rec: usage.session_use(con, "s1"))  # the export's read, mid-turn
            self.assertEqual(use["tokens"], {"claude-haiku-5-5:long": {"input": 1000000},
                                             "claude-opus-5-5": {"cache_write": 100, "input": 10, "output": 20}})
            self.assertEqual(self.port.write(lambda con, rec: usage.read_session(con, "s1")), 0)  # read again: nothing new
        event = HookIO.read(json.dumps({"hook_event_name": "Stop", "session_id": "s1", "cwd": str(self.repo),
                                        "transcript_path": str(self.path)}))
        build_runner(self.claude_dir).run(event)  # the turn's end reads the same transcript
        self.assertEqual(self.rows("SELECT COUNT(*), SUM(tokens) FROM pl_usage WHERE sid = 's1'"), [(4, 1000130)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM pl_spans WHERE sid = 's1' AND kind = 'llm'"), [(2,)])

    def test_a_reply_written_in_parts_counts_once_at_its_final_tokens(self):
        """A reply whose later lines are written after a read: its rows take the final counts, once."""
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            self.port.write(lambda con, rec: usage.session_use(con, "s1"))
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(reply("msg_5", at="2026-11-16T10:07:00.000Z", input_tokens=7, output_tokens=3) + "\n")
            self.assertEqual(self.port.write(lambda con, rec: usage.read_session(con, "s1")), 1)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(reply("msg_5", at="2026-11-16T10:07:00.000Z", input_tokens=7, output_tokens=9) + "\n")
            self.assertEqual(self.port.write(lambda con, rec: usage.read_session(con, "s1")), 0)  # not a second message
        self.assertEqual(self.rows("SELECT token_type, tokens FROM pl_usage WHERE message_id = 'msg_5' ORDER BY token_type"),
                         [("input", 7), ("output", 9)])

    def test_p113_ac2_the_handback_ends_with_the_usage_line(self):
        """p113.childusage.ac2: AC2: a handback comment ends with a line Usage: {json} of tokens per model and the count
        of tool calls."""
        from harness.tests.utils.test_work import ALLOW, CARD, PR, REPORT, Talk, git
        from harness.utils.orchestra import brief, work
        from harness.tests.utils.watching import bound
        port, github = self.port, Talk()
        origin = tree(self, {})
        git(origin, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(origin))
        bound(port, Event("UserPromptSubmit", "", {"prompt": brief.brief(7, "pd-x", CARD, "session_p1", rounds=3,
                                                                         pr=PR)}, "c1", str(self.repo)), {}, ALLOW)
        work.take(port, "c1", str(self.repo))
        self.path.rename(self.path.with_name("c1.jsonl"))  # the child's transcript, read at its handback
        self.path = self.path.with_name("c1.jsonl")
        port.write(lambda con, rec: [con.execute(
            "INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) VALUES ('c1', '', 'Bash', '', 1, 0, ?)",
            (uid,)) for uid in ("u1", "u2")])
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            work.handback(port, "c1", REPORT, lambda *a: ALLOW, lambda *a: ALLOW, github)
        words = github.posts[0]["body"].split("\n\n")
        self.assertTrue(words[-2].startswith("Usage: "), words[-2])  # the words end with it; the marker follows
        self.assertEqual(json.loads(words[-2][len("Usage: "):]), {
            "tokens": {"claude-haiku-5-5:long": {"input": 1000000},
                       "claude-opus-5-5": {"cache_write": 100, "input": 10, "output": 20}}, "toolCalls": 2})

    def test_p116_ac5_the_usage_line_gives_tokens_per_model_and_per_token_type(self):
        """p116.costreport.ac5: AC5: a handback's Usage line gives tokens per model and per token type (input, output,
        cache read, cache write), and parse_line reads it back from a comment's words."""
        self.read()
        use = self.port.write(lambda con, rec: usage.summary_of(con, "s1"))
        self.assertEqual(use["tokens"]["claude-opus-5-5"], {"cache_write": 100, "input": 10, "output": 20})
        self.assertEqual(use["tokens"]["claude-haiku-5-5:long"], {"input": 1000000})
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
            "VALUES ('s1', 'msg_9', 'cache_read', 7, 'claude-opus-5-5', 'f', 0, 1)"))
        use = self.port.write(lambda con, rec: usage.summary_of(con, "s1"))
        self.assertEqual(sorted(use["tokens"]["claude-opus-5-5"]), ["cache_read", "cache_write", "input", "output"])
        line = "Usage: " + json.dumps(use)
        self.assertEqual(usage.parse_line("report words\n\n" + line + "\n\n<!-- marker -->"), use)
        self.assertIsNone(usage.parse_line("no usage here\nUsage: not json"))

    def test_with_write_the_backfill_reports_what_it_wrote(self):
        run = caller(self.claude_dir)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}), \
                mock.patch.object(usage, "pending", return_value=(1, 15)):  # counted before the transcript grew
            done = run("ledger", "usage_backfill", write=True).text
        self.assertIn("2 message(s) of 1 transcript(s) recorded", done)
        self.assertIn("s1: 2 message(s), 1000130 tokens", done)  # what is in the ledger now
        self.assertEqual(self.rows("SELECT SUM(tokens) FROM pl_usage"), [(1000130,)])

    def test_p120_ac1_cache_writes_are_kept_by_lifetime(self):
        def one(mid, **used):
            return list(usage.messages([json.loads(reply(mid, **used))]))[0]["tokens"]
        split = one("a", input_tokens=1, cache_creation_input_tokens=100,
                    cache_creation={"ephemeral_5m_input_tokens": 30, "ephemeral_1h_input_tokens": 70})
        self.assertEqual(split, {"input": 1, "cache_write": 30, "cache_write_1h": 70})
        self.assertEqual(one("b", cache_creation_input_tokens=100), {"cache_write": 100})  # no split: all cache_write
        all_hour = one("c", cache_creation_input_tokens=50, cache_creation={"ephemeral_5m_input_tokens": 0,
                                                                           "ephemeral_1h_input_tokens": 50})
        self.assertEqual(all_hour, {"cache_write_1h": 50})

    def test_p120_ac2_seeded_rows_price_writes(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE pl_prices (model_pattern, token_type, rate, per_tokens, from_date, at)")
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder / "none")}):
            usage.seed_prices(con)
        rate = lambda t: con.execute("SELECT rate FROM pl_prices WHERE model_pattern = 'claude-opus-5-5' AND "
                                     "token_type = ?", (t,)).fetchone()[0]
        self.assertEqual((rate("cache_write"), rate("cache_write_1h")), (5.0, 8.0))

    def test_p120_ac2_an_old_ledger_gets_the_missing_price_rows_and_keeps_its_rates(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE pl_prices (model_pattern, token_type, rate, per_tokens, from_date, at)")
        con.execute("INSERT INTO pl_prices VALUES ('claude-opus-5-5', 'input', 99.0, 1000000, ?, 1)", (usage.PRICED_FROM,))
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder / "none")}):
            made = usage.seed_prices(con)
            again = usage.seed_prices(con)
        rate = lambda m, t: con.execute("SELECT rate FROM pl_prices WHERE model_pattern = ? AND token_type = ?",
                                        (m, t)).fetchone()[0]
        self.assertEqual((made, again), (5 * len(usage.LIST_PRICES) - 1, 0))
        self.assertEqual(rate("claude-opus-5-5", "input"), 99.0)  # an old row keeps its rate
        self.assertEqual(rate("claude-opus-5-5", "cache_write_1h"), 8.0)
        self.assertEqual((rate("claude-haiku-5-5:long", "input"), rate("claude-haiku-5-5:long", "output")), (0.5, 2.5))

    def test_p120_ac3_haiku_long_prompt_is_priced_on_its_long_card(self):
        short = list(usage.messages([json.loads(reply("s", model="claude-haiku-5-5", input_tokens=100000))]))[0]
        long_ = list(usage.messages([json.loads(reply("l", model="claude-haiku-5-5", input_tokens=60000,
                                                       cache_read_input_tokens=40001, output_tokens=9))]))[0]
        self.assertEqual(short["card"], "claude-haiku-5-5")  # 100K is not over 100K
        self.assertEqual((long_["model"], long_["card"]), ("claude-haiku-5-5", "claude-haiku-5-5:long"))
        self.assertEqual(usage.LIST_PRICES["claude-haiku-5-5:long"][:2], (0.50, 2.50))

    def test_p120_ac4_the_table_holds_the_published_prices(self):
        self.assertEqual(usage.LIST_PRICES["claude-opus-5-5"], (4.0, 20.0, 0.20))
        self.assertEqual(usage.LIST_PRICES["claude-sonnet-5-5"], (2.0, 10.0, 0.10))
        self.assertEqual(usage.LIST_PRICES["claude-haiku-5-5"], (0.10, 0.50, 0.01))

    def test_p120_ac5_backfill_with_write_gives_a_kept_message_its_1h_part(self):
        self.path.write_text("\n".join([reply("m1", cache_creation_input_tokens=100, cache_creation={
            "ephemeral_5m_input_tokens": 40, "ephemeral_1h_input_tokens": 60})]) + "\n", encoding="utf-8")
        self.port.touch_session("s1")
        old = [json.dumps({"type": "assistant", "timestamp": "2026-11-16T10:00:00.000Z", "message": {
            "id": "m1", "model": "claude-opus-5-5", "usage": {"cache_creation_input_tokens": 100}}})]
        sub = self.folder / "old.jsonl"
        sub.write_text("\n".join(old) + "\n", encoding="utf-8")
        self.port.write(lambda con, rec: usage.read_new(con, "s1", sub))  # kept before the split, no 1-hour part
        self.assertEqual(self.rows("SELECT token_type, tokens FROM pl_usage ORDER BY token_type"), [("cache_write", 100)])
        run = caller(self.claude_dir)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            run("ledger", "usage_backfill", write=True)
            run("ledger", "usage_backfill", write=True)  # twice changes nothing more
        self.assertEqual(self.rows("SELECT token_type, tokens FROM pl_usage ORDER BY token_type"),
                         [("cache_write", 40), ("cache_write_1h", 60)])

    def keep(self, line):
        self.path.write_text(line + "\n", encoding="utf-8")
        self.port.touch_session("s1")
        self.read()

    def usage_rows(self):
        return self.rows("SELECT token_type, tokens FROM pl_usage ORDER BY token_type")

    def test_p121_ac1_keep_message_removes_a_type_the_newest_reading_lacks(self):
        """p121.usagefix.ac1: AC1: keep_message sets a message's rows to its final counts: a type the newest reading lacks is removed."""
        self.keep(reply("m1", input_tokens=5, output_tokens=2, cache_read_input_tokens=9))
        self.assertEqual(self.usage_rows(), [("cache_read", 9), ("input", 5), ("output", 2)])
        msg = {"id": "m1", "model": "claude-opus-5-5", "card": "claude-opus-5-5", "at": 1, "tokens": {"input": 6}}
        self.port.write(lambda con, rec: usage.keep_message(con, "s1", "s1.jsonl", msg))
        self.assertEqual(self.usage_rows(), [("input", 6)])

    def test_p121_ac2_all_writes_moved_to_1h_keep_only_the_1h_row(self):
        """p121.usagefix.ac2: AC2: a message whose cache writes all moved to 1 hour keeps only its cache_write_1h row."""
        self.keep(reply("m1", cache_creation_input_tokens=100))
        self.assertEqual(self.usage_rows(), [("cache_write", 100)])
        msg = next(usage.messages([json.loads(reply("m1", cache_creation_input_tokens=100, cache_creation={
            "ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 100}))]))
        self.assertEqual(msg["tokens"], {"cache_write_1h": 100})
        self.port.write(lambda con, rec: usage.keep_message(con, "s1", "s1.jsonl", msg))
        self.assertEqual(self.usage_rows(), [("cache_write_1h", 100)])

    def double(self):
        """The ledger's double: cache_write equal to cache_write_1h, and the transcript with all writes at 1 hour."""
        self.path.write_text(reply("m1", cache_creation_input_tokens=100, cache_creation={
            "ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 100}) + "\n", encoding="utf-8")
        self.port.touch_session("s1")
        self.port.write(lambda con, rec: usage.keep_message(con, "s1", "s1.jsonl", {
            "id": "m1", "model": "claude-opus-5-5", "card": "claude-opus-5-5", "at": 1,
            "tokens": {"cache_write": 100, "cache_write_1h": 100}}))
        self.assertEqual(self.usage_rows(), [("cache_write", 100), ("cache_write_1h", 100)])

    def test_p121_ac3_backfill_with_write_settles_a_kept_message_to_its_transcript(self):
        """p121.usagefix.ac3: AC3: usage_backfill with write true settles each kept message its transcript holds to its counts."""
        self.path.write_text(reply("m1", input_tokens=5, output_tokens=2) + "\n", encoding="utf-8")
        self.port.touch_session("s1")
        self.port.write(lambda con, rec: usage.keep_message(con, "s1", "s1.jsonl", {
            "id": "m1", "model": "claude-opus-5-5", "card": "claude-opus-5-5", "at": 1,
            "tokens": {"input": 3, "output": 2, "cache_read": 4}}))
        run = caller(self.claude_dir)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            run("ledger", "usage_backfill", write=True)
        self.assertEqual(self.usage_rows(), [("input", 5), ("output", 2)])

    def test_p121_ac4_the_double_this_ledger_holds_is_repaired(self):
        """p121.usagefix.ac4: AC4: a test rebuilds the double (cache_write equal to cache_write_1h) and sees it repaired."""
        self.double()
        run = caller(self.claude_dir)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.folder)}):
            run("ledger", "usage_backfill", write=True)
            run("ledger", "usage_backfill", write=True)
        self.assertEqual(self.usage_rows(), [("cache_write_1h", 100)])


if __name__ == "__main__":
    unittest.main()
