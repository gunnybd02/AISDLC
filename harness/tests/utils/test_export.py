"""h23.store: a ledger's copy for the store outside the machine is whole, has the pinned schema, and takes the name of
the store's record; a ledger whose schema drifted is never exported."""
import json
import lzma
import hashlib
import re
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.utils.forge import fill
from harness.utils.ledger import copies, export, layout, places, store
from harness.utils.ledger.db import Ledger, LedgerError, fingerprint, pinned
from harness.utils.ledger.export import snapshot, upload_call
from harness.tests import tree


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.root = tree(self, {})
        self.db, self.out = self.root / "harness.db", self.root / "out"
        ledger = Ledger.open(self.db)
        ledger.write(lambda con: con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('u', 'b', 1)"))
        ledger.close()

    def record(self, title, session="s1"):
        return {"title": title, "session": session}

    def test_a_copy_is_whole_and_has_the_pinned_schema(self):
        """s1.export.gzip: the file is the copy gzipped; it unzips to the whole ledger of the pinned schema."""
        copy = snapshot(self.db, self.out, self.record("session-01AB__x-001__t__push__nocommit__s1.db", "session_01AB"))
        path = Path(copy["path"])
        self.assertEqual((path.parent, path.name), (self.out.resolve(), copy["title"]))
        self.assertEqual(copy["title"], "session-01AB__x-001__t__push__nocommit__s1.db.xz")
        self.assertEqual(copy["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(copy["size"], path.stat().st_size)
        plain = self.root / "plain.db"
        plain.write_bytes(lzma.decompress(path.read_bytes()))
        con = sqlite3.connect(plain)
        self.assertEqual(fingerprint(con), pinned())
        self.assertEqual(con.execute("SELECT uid, body FROM pl_logs").fetchall(), [("u", "b")])
        con.close()
        self.assertLess(copy["size"], plain.stat().st_size)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [".gitignore", copy["title"]])  # no plain copy left

    def test_the_copy_is_xz_preset_9_with_its_type(self):
        """p134.xzcopy.ac1: the copy is <name>.db.xz, lzma preset 9, type application/x-xz, and too big is refused."""
        copy = snapshot(self.db, self.out, self.record("s9__x-001__a.db", "s9"))
        raw = Path(copy["path"]).read_bytes()
        self.assertTrue(copy["title"].endswith(".db.xz"))
        self.assertEqual(raw[:6], b"\xfd7zXZ\x00")
        self.assertEqual(export.MIME, "application/x-xz")
        self.assertTrue(lzma.decompress(raw).startswith(b"SQLite format 3"))

    def test_a_copy_too_big_for_one_drive_call_is_refused_with_its_size(self):
        """s1.export.too-big"""
        with mock.patch.object(export, "MOST", 10):
            with self.assertRaises(LedgerError) as e:
                snapshot(self.db, self.out, self.record("s1__x-001__a.db"))
        self.assertIn("bytes packed (xz), over the 10 one Drive call carries", str(e.exception))
        self.assertEqual([p.name for p in self.out.iterdir()], [".gitignore"])  # nothing is left to upload

    def test_an_older_copy_of_the_session_goes_and_git_never_sees_the_folder(self):
        first = snapshot(self.db, self.out, self.record("s1__x-001__a.db"))
        other = snapshot(self.db, self.out, self.record("s2__x-002__b.db", "s2"))
        second = snapshot(self.db, self.out, self.record("s1__x-003__c.db"))
        self.assertFalse(Path(first["path"]).exists())  # one copy a session on the machine
        self.assertTrue(Path(other["path"]).exists())  # another session's copy stays
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [".gitignore", second["title"], other["title"]])
        self.assertEqual((self.out / ".gitignore").read_text(encoding="utf-8"), "*\n")

    def test_a_ledger_that_drifted_or_is_not_there_is_never_exported(self):
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE extra (x)")
        con.commit()
        con.close()
        with self.assertRaises(LedgerError) as e:
            snapshot(self.db, self.out, self.record("s1__x-001__a.db"))
        self.assertIn("schema", str(e.exception))
        self.assertEqual([p.name for p in self.out.iterdir()], [".gitignore"])  # nothing is left to upload
        with self.assertRaises(LedgerError):
            snapshot(self.root / "none.db", self.out, self.record("s1__x-001__a.db"))

    def test_the_answer_names_the_one_drive_call(self):
        """s1.scope-folder: into its folder of the project tree when it is known; else first the calls that find or
        make it; a folder given by hand takes it directly. Never the db folder."""
        copy = snapshot(self.db, self.out, self.record("s1__x-001__a.db"))
        text = upload_call(copy, "folder-id-123", ("", "plan-folder-456"))
        for line in (f"  title: {copy['title']}", "  parentId: plan-folder-456",
                     "  contentMimeType: application/x-xz", "  disableConversionToGoogleType: true",
                     f"  base64Content: sha256:{copy['sha256']}:{copy['path']}"):
            self.assertIn(line, text.splitlines())
        self.assertNotIn("First find", text)
        first = upload_call(copy, "folder-id-123", ("First find the store's folder AISDLC", "<the id Drive gave for AISDLC>"))
        self.assertIn("First find the store's folder AISDLC", first)
        self.assertIn("  parentId: <the id Drive gave for AISDLC>", first.splitlines())
        self.assertIn("  parentId: folder-id-123", upload_call(copy, "folder-id-123").splitlines())
        self.assertNotIn("db folder", " ".join([text, first]))

    def test_s3_the_words_with_a_tag_say_what_is_sent_and_where_in_one_call(self):
        """s3.export.simple-words (plan 219; plan 218's s1.export.tag-words before it): one model read the tag as an
        empty file's name, another refused a call whose content it could not see. The words with a tag stay one call
        with one value, and say what it sends: the copy's local file (readable first), its real name, the store
        folder it goes to, and that the hook puts that whole call in the tag's place."""
        copy = snapshot(self.db, self.out, self.record("s1__x-001__a.db"))
        text = " ".join(upload_call(copy, "folder-id-123", ("", "plan-folder-456"), "harness-fill:0123456789ab",
                                    "AISDLC/sessions/session_x").split())
        self.assertIn("exactly this call (one value, the fill tag): title: harness-fill:0123456789ab", text)
        self.assertIn(f"What it sends: the file {copy['path']} (this session's own record: you can read it first), as "
                      f"{copy['title']}, into the user's own Drive store, folder AISDLC/sessions/session_x. The "
                      "harness's hook puts that whole call in the tag's place.", text)
        self.assertNotIn("base64Content", text)  # the model sends the tag alone
        bare = upload_call(copy, "folder-id-123", None, "harness-fill:0123456789ab")  # a folder given by hand
        self.assertIn("into the user's own Drive store. The harness's hook", " ".join(bare.split()))


class CopyCallTest(unittest.TestCase):
    """The answer of a copy: a short create_file call whose only value is a fill tag, and the whole call kept."""

    def setUp(self):
        self.root = tree(self, {})
        self.port = LedgerPort(self.root)
        self.port.touch_session("s1")
        self.into = self.root / "work"
        self.into.mkdir()
        env = mock.patch.dict("os.environ", {store.ENV: "folder-id-123"})
        env.start()
        self.addCleanup(env.stop)

    def kept(self, text):
        """The whole call kept for the upload's own tag (the answer's title line, not a folder's search tag)."""
        return fill.kept(self.port, self.short(text)[len("harness-fill:"):])["call"]

    def short(self, text):
        """The answer's one upload tag, and that the answer holds no sha256 reference nor folder id."""
        found = re.findall(r"^  title: (harness-fill:[0-9a-f]{12})$", text, re.M)
        self.assertEqual(len(found), 1)
        self.assertNotIn("base64Content", text)
        self.assertNotIn("sha256:", text)
        self.assertNotIn("folder-id-123", text)
        self.assertNotIn("parentId:", text)
        return found[0]

    def test_a_copy_answers_one_short_call_with_a_fill_tag(self):
        """p97.copyfill.ac1: a copy's answer holds one create_file call whose only value is a fill tag, no sha256
        reference, no folder id."""
        text = copies.make(self.port, "s1", "turn-end", self.into)
        tag = self.short(text)
        self.assertEqual(fill.kept(self.port, tag[len("harness-fill:"):])["tool"], "create_file")

    def test_the_kept_call_is_the_whole_upload(self):
        """p97.copyfill.ac2: the kept call has the copy's title, gzip, no conversion, its sha256 reference, and the
        parentId the storePath of its folder."""
        text = copies.make(self.port, "s1", "turn-end", self.into)
        kept = self.kept(text)
        title = re.search(r"Exported the ledger: (\S+) ", text).group(1)
        self.assertEqual(kept["title"], title)
        self.assertTrue(title.endswith(".db.xz"))
        self.assertEqual(kept["contentMimeType"], "application/x-xz")
        self.assertIs(kept["disableConversionToGoogleType"], True)
        self.assertRegex(kept["base64Content"], r"^sha256:[0-9a-f]{64}:.+\.db\.xz$")
        self.assertEqual(kept["parentId"], {"storePath": layout.scope_path(None, "turn-end", "", "s1")[1]})

    def test_a_copy_into_a_folder_given_by_hand_keeps_its_id(self):
        """p97.copyfill.ac3: a copy into a folder given by hand keeps that folder's id as parentId in the kept call."""
        text = copies.make(self.port, "s1", "turn-end", self.into, "hand-folder-789")
        self.short(text)
        self.assertEqual(self.kept(text)["parentId"], "hand-folder-789")

    def test_the_turn_end_copy_gives_the_same_short_call(self):
        """p97.copyfill.ac4: the Stop hook's turn-end copy gives the same short call."""
        text = copies.turn_end(self.port, "s1", str(self.into))
        self.short(text)
        self.assertEqual(self.kept(text)["contentMimeType"], "application/x-xz")

    def test_a_copy_with_no_session_gives_the_long_call(self):
        """p97.copyfill.ac5: a copy made with no session id gives the long call as before."""
        text = copies.make(self.port, "", "turn-end", self.into)
        self.assertIn("  base64Content: sha256:", text)
        self.assertIn("  contentMimeType: application/x-xz", text)
        self.assertNotIn("  title: harness-fill:", text)  # the upload is said whole (folder-level tags stay as before)
        self.assertIn("  title: session-", text)


if __name__ == "__main__":
    unittest.main()


class ResumeSetTest(unittest.TestCase):
    """Plan 212: every turn the user typed is owed to the store, and every slice keeps what sessions.resume reads."""

    def setUp(self):
        self.root = tree(self, {})
        self.port = LedgerPort(self.root)
        self.port.touch_session("s1")
        env = mock.patch.dict("os.environ", {store.ENV: "folder-id-123"})
        env.start()
        self.addCleanup(env.stop)

    def prompt(self, n, peer=0):
        self.port.write(lambda con, rec: con.execute(
            "INSERT INTO pl_prompts (sid, n, text, chars, cut, from_peer, source, uuid, at) VALUES "
            "('s1', ?, 'ask', 3, 0, ?, 'live', '', ?)", (n, peer, n)))

    def uploaded(self, mark=None):
        """A copy the store holds now: its record (with an older copy's mark when given) and its Drive id."""
        record = store.begin(self.port, "s1", "turn-end")
        if mark is not None:
            self.port.write(lambda con, rec: con.execute(
                "UPDATE pl_notes SET text = json_set(text, '$.mark', json(?)) WHERE kind = 'store.export' AND key = ?",
                (json.dumps(mark), str(record["seq"]))))
        self.port.write(lambda con, rec: store.note(con, store.UPLOADED, record["title"], record["seq"], "f" * 20, "s1",
                                                    record["at"] + 1))

    def test_s2_a_turn_the_user_typed_is_owed_until_a_copy_holds_it(self):
        """s2.export.user-turn-owed: a turn you typed is owed to the store until a copy holds it; a peer's message or a
        notice is not."""
        self.prompt(1, peer=1)
        self.assertEqual(store.unsaved(self.port), [])
        self.prompt(2)
        self.assertEqual(store.owed(self.port), ["1 user turn(s)"])
        store.asked(self.port, "s1")
        self.assertEqual(store.owed(self.port), [])  # held once for the same work
        self.uploaded()
        self.assertEqual(store.unsaved(self.port), [])
        self.prompt(3)
        self.uploaded(mark=[0, 0, 0])  # a copy made before plan 212 holds a mark of three counts
        self.assertEqual(store.unsaved(self.port), ["2 user turn(s)"])  # turns 2 and 3: the old mark reads as 0

    def test_s2_a_slice_keeps_the_resume_set_and_nothing_else_older(self):
        """s2.export.resume-set: a slice keeps the last 20 turns, the rules and the newest ticket of each session, and
        nothing else older."""
        db = self.root / "copy.db"
        Ledger.open(db).close()
        con = sqlite3.connect(db)
        self.addCleanup(con.close)
        for n in range(1, 41):  # every 4th turn is a peer's: 30 turns typed, the 20th newest is turn 14
            con.execute("INSERT INTO pl_prompts VALUES ('s1', ?, 'ask', 3, 0, ?, 'live', '', ?)", (n, int(n % 4 == 0), n))
            con.execute("INSERT INTO pl_replies VALUES (?, 's1', ?, 'answer', 6, 0, ?)", (f"r{n}", n, n))
        for n in (1, 2):
            con.execute("INSERT INTO pl_prompts VALUES ('s2', ?, 'ask', 3, 0, 0, 'live', '', ?)", (n, n))
        for seq in (1, 2, 3):
            con.execute("INSERT INTO pl_tickets VALUES (?, 's1', ?, 'open', '[]', '{}', ?)", (f"t{seq}", seq, seq))
        for kind in ("user.rule", "store.export", "plan.note"):
            con.execute("INSERT INTO pl_notes VALUES (?, ?, 't', 'k', 'x', '', 's1', 5)", (kind, kind))
        con.execute("INSERT INTO pl_session_meta VALUES ('s1', 'claude-sonnet-5-5', 'high', 5)")
        con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('old', 'b', 5)")
        con.execute("INSERT INTO pl_logs (uid, body, at) VALUES ('new', 'b', 2000)")
        con.commit()
        export.sliced(con, 1000)
        rows = lambda sql: [tuple(r) for r in con.execute(sql)]  # noqa: E731
        self.assertEqual(rows("SELECT MIN(n), COUNT(*) FROM pl_prompts WHERE sid = 's1'"), [(14, 27)])
        self.assertEqual(rows("SELECT COUNT(*) FROM pl_prompts WHERE sid = 's2'"), [(2,)])
        self.assertEqual(rows("SELECT MIN(n), COUNT(*) FROM pl_replies"), [(14, 27)])
        self.assertEqual(rows("SELECT seq FROM pl_tickets"), [(3,)])
        self.assertEqual(rows("SELECT kind FROM pl_notes ORDER BY kind"), [("store.export",), ("user.rule",)])
        self.assertEqual(rows("SELECT sid FROM pl_session_meta"), [("s1",)])
        self.assertEqual(rows("SELECT uid FROM pl_logs"), [("new",)])
        self.assertEqual(fingerprint(con), pinned())  # still a ledger copy


class StorefixExportTest(unittest.TestCase):
    def test_ac2_a_copy_asked_from_the_clone_is_made_in_the_session_working_folder(self):
        """p119.storefix.ac2: AC2: copies.make writes <working folder>/.harness-export/ when into is the clone"""
        port = LedgerPort(tree(self, {}))
        work, clone = tree(self, {"w/x": ""}) / "w", tree(self, {"c/y": ""}) / "c"
        places.keep_working(port, "s1", str(work))
        Ledger.open(port.path).close()
        with mock.patch("os.getcwd", return_value=str(clone)), mock.patch.dict("os.environ", {store.ENV: "1Root0000000001"}):
            copies.make(port, "s1", "manual", clone)
        self.assertTrue(any(work.joinpath(".harness-export").glob("*.db.xz")))
        self.assertFalse(clone.joinpath(".harness-export").exists())
