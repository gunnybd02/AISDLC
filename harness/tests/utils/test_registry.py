"""The registry of sessions (utils/sessions/registry.py, ledger table pl_sessions, schema version 3): kept by the hook from
the answers of create_session, get_session, list_sessions and archive_session, read by sessions.list."""
import json
import sqlite3
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions.sessions import List
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.utils.contracts import ActionContext, Event
from harness.utils.ledger import db
from harness.utils.ledger.upgrade import upgrade
from harness.utils.sessions import registry

PREFIX = "mcp__claude-code-remote__"
KID, OTHER, PARENT = "session_01KIDKIDKID", "session_01OTHEROTHER", "session_01PARENTPARENT"
COLUMNS = ["sid", "host", "role", "parent", "plan", "model", "state", "first_at", "last_at", "cost_usd"]


def seen(port, tool, response, sid=None):
    registry.keep(port, Event(kind="PostToolUse", tool=PREFIX + tool, input={"session_id": sid} if sid else {},
                              response=response))


def answer(sid, status="running", **more):
    return json.dumps({"id": sid, "status": status, "session_context": {"model": "claude-sonnet-5-5"}, **more})


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))

    def rows(self):
        return {r["sid"]: r for r in registry.listed(self.port)}

    def test_p152_ac1_schema_version_3_adds_the_table_of_sessions(self):
        """p152.registry.ac1: AC1: schema version 3 adds one table of sessions: id, host, role, parent, plan, model, state,
        first and last seen, cost."""
        self.assertGreaterEqual(db.latest(), 3)  # plan 212 added version 4
        added = [s for s in db.blocks()[3] if s.startswith("CREATE TABLE")]
        self.assertEqual(len(added), 1)
        con = sqlite3.connect(":memory:")
        for sql in db.statements():
            con.execute(sql)
        self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(pl_sessions)")], COLUMNS)
        self.assertNotEqual(db.pinned(2), db.pinned(3))

    def test_p152_ac2_the_four_answers_each_keep_a_row(self):
        """p152.registry.ac2: AC2: the hook keeps a row per session from the answers of create_session, get_session,
        list_sessions and archive_session."""
        seen(self.port, "create_session", answer(KID, "pending"))
        seen(self.port, "get_session", answer(OTHER, parent_session_id=PARENT, cost_usd=1.25), OTHER)
        listing = json.dumps({"sessions": [{"id": PARENT, "status_bucket": "working"},
                                           {"id": "session_01THIRDTHIRD", "status_bucket": "blocked"}]})
        seen(self.port, "list_sessions", listing)
        seen(self.port, "archive_session", answer(KID, "completed"), KID)
        rows = self.rows()
        self.assertEqual(set(rows), {KID, OTHER, PARENT, "session_01THIRDTHIRD"})
        self.assertEqual(rows[KID]["state"], "archived")
        self.assertEqual((rows[OTHER]["parent"], rows[OTHER]["cost_usd"], rows[OTHER]["model"]),
                         (PARENT, 1.25, "claude-sonnet-5-5"))
        self.assertEqual((rows[PARENT]["state"], rows["session_01THIRDTHIRD"]["state"]), ("running", "waiting"))
        self.assertEqual({r["host"] for r in rows.values()}, {"cloud"})

    def test_p152_ac3_a_row_is_updated_never_doubled_and_no_answer_no_row(self):
        """p152.registry.ac3: AC3: a session's row is updated, never doubled: the newest answer gives its state and last
        seen, no answer, no row."""
        seen(self.port, "get_session", answer(KID, "running", cost_usd=0.5), KID)
        first = self.rows()[KID]
        seen(self.port, "get_session", answer(KID, "completed", cost_usd=2.0), KID)
        seen(self.port, "get_session", json.dumps({"id": KID}), KID)  # an answer without a state keeps the state
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[KID]["state"], rows[KID]["cost_usd"]), ("ended", 2.0))
        self.assertEqual(rows[KID]["first_at"], first["first_at"])
        self.assertGreaterEqual(rows[KID]["last_at"], first["last_at"])
        for tool, nothing in (("get_session", "Session not found"), ("list_sessions", "[]"), ("create_session", "{}"),
                              ("archive_session", {"error": "denied"})):
            seen(self.port, tool, nothing, OTHER)
        seen(self.port, "get_session", answer(OTHER), "session_01SOMEONEELSE")  # an answer about another session
        self.assertEqual(set(self.rows()), {KID})
        registry.keep(self.port, Event(kind="PostToolUse", tool="mcp__other__get_sessions_list", input={}, response=answer(OTHER)))
        registry.keep(self.port, Event(kind="PreToolUse", tool=PREFIX + "get_session", input={}, response=answer(OTHER)))
        self.assertEqual(set(self.rows()), {KID})

    def test_p152_ac3_a_child_of_a_plan_is_a_child_and_keeps_none_of_the_words(self):
        """p152.registry.ac3: a session a child of a plan runs in has role child and its plan; titles are not kept."""
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
            "VALUES ('u1', 20, 'kid1', 'u', 'running', 0, ?, '', '', '', 5100)", (KID,)))
        seen(self.port, "get_session", answer(KID, title="secret words"), KID)
        row = self.rows()[KID]
        self.assertEqual((row["role"], row["plan"]), ("child", "20"))
        self.assertNotIn("secret", json.dumps(row))

    def test_p152_ac4_sessions_list_reads_the_rows_and_names_the_refresh_and_writes_nothing(self):
        """p152.registry.ac4: AC4: sessions.list (read) gives the registry's rows and the one list_sessions call that
        refreshes them, it writes nothing."""
        seen(self.port, "get_session", answer(KID), KID)
        before = self.port.rows("SELECT count(*) AS n FROM pl_logs")[0]["n"], self.rows()
        text = List().run(ActionContext({"ledger": self.port}), {})
        self.assertEqual(List.effect, "read")
        self.assertIn(KID, text)
        self.assertEqual(text.count("list_sessions"), 1)
        self.assertEqual((self.port.rows("SELECT count(*) AS n FROM pl_logs")[0]["n"], self.rows()), before)
        empty = List().run(ActionContext({"ledger": LedgerPort(copy_tree(self))}), {})
        self.assertIn("no session is registered", empty)
        self.assertIn("list_sessions", empty)

    def test_p152_ac6_a_version_2_ledger_upgrades_to_version_3_with_every_row_kept(self):
        """p152.registry.ac6: AC6: an older ledger upgrades to version 3 with every row kept, each changed file stays at
        most 400 lines."""
        con = sqlite3.connect(tree(self, {}) / "old.db", isolation_level=None)
        for sql in db.statements(2):
            con.execute(sql)
        con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('a', 'x', 1)")
        con.execute("INSERT INTO sessions (sid, started_at, last_at) VALUES ('s1', 1, 2)")
        self.assertEqual(upgrade(con), (2, db.latest()))  # to version 3, and on to the latest (plan 212: 4)
        self.assertEqual(db.version_of(con), db.latest())
        self.assertEqual(con.execute("SELECT count(*) FROM pl_logs WHERE uid = 'a'").fetchone()[0], 1)
        self.assertEqual(con.execute("SELECT sid FROM sessions").fetchall(), [("s1",)])
        self.assertEqual(con.execute("SELECT count(*) FROM pl_sessions").fetchone()[0], 0)
        con.close()
        from harness.tests import CODE_DIR
        for rel in ("harness/utils/ledger/schema.sql", "harness/utils/sessions/registry.py", "harness/mcp/actions/sessions.py",
                    "harness/assemble/engine/runner.py", "harness/utils/ledger/join.py", "harness/nets/layout.json"):
            self.assertLessEqual(len((CODE_DIR / rel).read_text(encoding="utf-8").splitlines()), 400, rel)

    def test_p212_schema_version_4_adds_the_replies_and_an_older_ledger_keeps_every_row(self):
        """s1.registry.schema-four: the latest schema version is 4, which adds pl_replies, and a version 3 ledger
        upgrades to it with every row kept."""
        self.assertEqual(db.latest(), 4)
        self.assertEqual([s.split(" (")[0] for s in db.blocks()[4]],
                         ["CREATE TABLE pl_replies", "CREATE INDEX pl_replies_turn ON pl_replies"])
        con = sqlite3.connect(tree(self, {}) / "v3.db", isolation_level=None)
        self.addCleanup(con.close)
        for sql in db.statements(3):
            con.execute(sql)
        con.execute("INSERT INTO pl_sessions (sid, first_at, last_at) VALUES ('s1', 1, 2)")
        con.execute("INSERT INTO pl_prompts (sid, n, text, chars, cut, from_peer, source, uuid, at) VALUES "
                    "('s1', 1, 'hi', 2, 0, 0, 'live', '', 3)")
        self.assertEqual(upgrade(con), (3, 4))
        self.assertEqual(con.execute("SELECT sid FROM pl_sessions").fetchall(), [("s1",)])
        self.assertEqual(con.execute("SELECT text FROM pl_prompts").fetchall(), [("hi",)])
        self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(pl_replies)")],
                         ["uid", "sid", "n", "text", "chars", "cut", "at"])
        self.assertNotEqual(db.pinned(3), db.pinned(4))


class PlatformWordsTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))

    def test_s1_the_platforms_status_words_give_each_listed_session_its_state(self):
        """s1.registry.words (plan 153): the answer shapes seen live in plan 152: a list_sessions answer {ccr: {data}}
        with session_status SESSION_STATUS_... and status_bucket SESSION_STATUS_BUCKET_...; archived wins, then the
        bucket, then the status."""
        rows = [{"id": KID, "session_status": "SESSION_STATUS_IDLE", "status_bucket": "SESSION_STATUS_BUCKET_COMPLETED",
                 "parent_session_id": PARENT},
                {"id": OTHER, "session_status": "SESSION_STATUS_ARCHIVED",
                 "status_bucket": "SESSION_STATUS_BUCKET_COMPLETED", "parent_session_id": PARENT},
                {"id": PARENT, "session_status": "SESSION_STATUS_PENDING",
                 "status_bucket": "SESSION_STATUS_BUCKET_WORKING"}]
        seen(self.port, "list_sessions", json.dumps({"ccr": {"data": rows, "has_more": False}}))
        states = {r["sid"]: r["state"] for r in registry.listed(self.port)}
        self.assertEqual(states, {KID: "ended", OTHER: "archived", PARENT: "running"})
        for bucket, state in (("BLOCKED", "waiting"), ("REVIEW_READY", "waiting"), ("FAILED", "ended")):
            seen(self.port, "get_session", json.dumps({"ccr": {"id": KID, "session_status": "SESSION_STATUS_IDLE",
                                                                "status_bucket": f"SESSION_STATUS_BUCKET_{bucket}"}}), KID)
            self.assertEqual({r["sid"]: r["state"] for r in registry.listed(self.port)}[KID], state, bucket)
        seen(self.port, "get_session", json.dumps({"ccr": {"id": KID, "session_status": "SESSION_STATUS_RUNNING"}}), KID)
        self.assertEqual({r["sid"]: r["state"] for r in registry.listed(self.port)}[KID], "running")


if __name__ == "__main__":
    unittest.main()
