"""The life of a lane (plan 196, utils/orchestra/lanelife.py): the order words and the folder of a lane; a stop to a
lane that ended sends no message (plan 199)."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from harness.assemble.engine.ports import LedgerPort
from harness.utils.orchestra import lanelife, lanes, orders
from harness.utils.plan import tickets
from harness.tests.e2e import copy_tree
from harness.tests.utils import test_review as review_tests


class LaneLifeTest(unittest.TestCase):
    def test_p196_lifetest_ac1_fix_words_hold_the_reason_and_hand_back_again(self):
        """p196.lifetest.ac1: the fix text formatted with a reason holds that reason, and the words say to hand back
        again."""
        text = lanelife.ORDER_WORDS["fix"].format(body="X")
        self.assertIn("X", text)
        self.assertIn("hand back again", text)

    def test_p196_lifetest_ac2_folder_for_outside_a_clone_is_lanes_beside_the_work(self):
        """p196.lifetest.ac2: a folder in no clone, with plan 7 and name hug, gives <folder>/lanes/p7-hug."""
        with tempfile.TemporaryDirectory() as work:
            self.assertEqual(lanelife.folder_for(work, 7, "hug"), Path(work) / "lanes" / "p7-hug")


class LaneStopTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))

    def lane(self, name, agent, **held):
        """A lane bound to its agent, its ticket holding its role and what it did (handback, asks)."""
        self.port.write(lambda con, rec: lanes.bind(con, "s1", name, agent, 1))
        lane = lanes.key("s1", name)
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank(lane), "child": {"name": name}, **held}))

    def test_s5_lanelife_ended_stop_sends_no_message_a_running_lane_gets_one(self):
        """s5.lanelife.ended-stop (plan 199): a stop to a lane that handed back, asked, or whose crew entry ended is
        taken in its ticket and asks no SendMessage; a running lane still gets the SendMessage call and TaskStop."""
        self.lane("hug", "a1", handback={"at": 5})
        self.lane("nod", "a2", asks=[{"at": 5}])
        self.lane("bow", "a3")
        self.lane("wave", "a4")
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("s1"), "crew": {
            "wave": {"sid": "s1~wave", "state": "accepted"}}}))
        for name in ("hug", "nod", "wave"):
            with self.subTest(name=name):
                said = lanelife.order(self.port, "s1", name, "stop")
                self.assertIn(f"The stop of lane {name} is taken in its ticket.", said)
                self.assertIn("no message is sent", said)
                self.assertNotIn("SendMessage:", said)
                self.assertEqual(orders.wait_of(self.port.ticket(lanes.key("s1", name))), "stopped")
        running = lanelife.order(self.port, "s1", "bow", "stop")
        self.assertIn('SendMessage: {"to": "a3", "message": "Stop now', running)
        self.assertIn("TaskStop", running)
        fix = lanelife.order(self.port, "s1", "hug", "fix", "AC1 fails.")  # a fix wakes an ended lane on purpose
        self.assertIn('SendMessage: {"to": "a1"', fix)


class LaneForgetTest(review_tests.Scenario):
    """A parent with one card (review_tests.Scenario): forgotten as a child, or as a lane (its crew entry's session a
    lane's key)."""

    def test_s1_lanelife_forget_words_a_lane_is_told_in_lane_words(self):
        """s1.lanelife.forget-words (plan 211): forget of a lane answers that its card is not built and that the close
        ends its card plan and removes its clone, with no spawn or archive words; a child's answer is unchanged."""
        from harness.utils.orchestra import review
        child = review.forget(self.port, "s1", "hello", "it will not come back")
        self.assertIn("spawn it again", child)
        self.assertIn("stays until the user agrees to archive it", child)
        fresh = self.port.ticket("s1")
        crew = {**fresh["crew"], "hello": {**fresh["crew"]["hello"], "sid": lanes.key("s1", "hello"), "state": "running"}}
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "crew": crew}))
        said = review.forget(self.port, "s1", "hello", "it will not finish")
        self.assertTrue(said.startswith("hello forgotten: its card is not built. The close ends its card plan "
                                        "abandoned and removes its clone"))
        self.assertIn("no message is sent", said)  # its stop: a lane taken as ended
        for word in ("spawn", "stays until the user agrees to archive"):
            self.assertNotIn(word, said)


class LaneSweepTest(unittest.TestCase):
    """The close removes lane folders of older closed plans (plan 276)."""

    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lanes = self.root / "lanes"
        self.lanes.mkdir()
        self.origin = self.root / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        seed = self.root / "seed"
        self.run_git(self.root, "clone", "-q", str(self.origin), str(seed))
        (seed / "a.txt").write_text("a")
        self.run_git(seed, "add", ".")
        self.run_git(seed, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
        self.run_git(seed, "push", "-q", "origin", "HEAD:main")

    def run_git(self, folder, *words):
        subprocess.run(["git", "-C", str(folder), *words], check=True, capture_output=True)

    def clone(self, name):
        folder = self.lanes / name
        self.run_git(self.root, "clone", "-q", str(self.origin), str(folder))
        return folder

    def closed(self, *numbers):
        """Closure rows (pl_plan_closures) for these plan numbers."""
        def change(con, rec):
            for n in numbers:
                con.execute("INSERT INTO pl_plan_closures (uid, sid, plan_id, plan_no, choice, at) "
                            "VALUES (?, 's', ?, ?, 'delivered', 1)", (f"u{n}", f"pd-{n}", n))
        self.port.write(change)

    def ticket(self):
        mine = self.lanes / "p9-mine"
        return {"plan": {"id": 9}, "rootId": 9, "crew": {"mine": {"sid": "x", "lane": {"folder": str(mine)}}}}

    def test_p276_lanesweep_ac1_close_removes_a_clean_pushed_clone_of_an_older_plan(self):
        """p276.lanesweep.ac1: close removes a lanes-folder clone of an older closed plan with no change and nothing
        unpushed."""
        old = self.clone("p3-old")
        self.closed(3)
        said = lanelife.finish(self.port, self.ticket())
        self.assertFalse(old.exists())
        self.assertTrue(any("p3-old" in line and "removed" in line for line in said))

    def test_p276_lanesweep_ac2_a_changed_unpushed_or_no_upstream_clone_is_kept_with_why(self):
        """p276.lanesweep.ac2: a clone with a change, an unpushed commit or no upstream is kept, and close names it
        with why."""
        dirty = self.clone("p3-dirty")
        (dirty / "a.txt").write_text("b")
        ahead = self.clone("p4-ahead")
        (ahead / "b.txt").write_text("b")
        self.run_git(ahead, "add", ".")
        self.run_git(ahead, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "y")
        loose = self.clone("p5-loose")
        self.run_git(loose, "checkout", "-q", "-b", "nowhere")
        self.closed(3, 4, 5)
        said = "\n".join(lanelife.finish(self.port, self.ticket()))
        for folder, why in ((dirty, "a change"), (ahead, "not pushed"), (loose, "no upstream")):
            with self.subTest(folder=folder.name):
                self.assertTrue(folder.exists())
                self.assertRegex(said, f"{folder.name}.*kept: .*{why}")

    def test_p276_lanesweep_ac3_an_open_plan_or_oddly_named_folder_is_untouched(self):
        """p276.lanesweep.ac3: a folder of a plan still open, or not named p<plan>-<name>, is kept untouched."""
        open_plan = self.clone("p7-live")
        odd = self.clone("scratch")
        unknown = self.clone("p8-unknown")  # a clean pushed clone of a plan with no closure row
        self.closed(7)
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.blank("s7"), "state": tickets.OPEN,
                                                            "phase": "execute", "rootId": 7,
                                                            "plan": {"id": 7, "type": tickets.APPROVED_PLAN}}))
        self.assertIn(7, lanelife.open_numbers(self.port))
        said = lanelife.finish(self.port, self.ticket())
        self.assertTrue(open_plan.exists() and odd.exists() and unknown.exists())
        self.assertFalse(any(w in line for line in said for w in ("p7-live", "scratch", "p8-unknown")))


if __name__ == "__main__":
    unittest.main()
