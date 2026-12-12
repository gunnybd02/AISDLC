"""speed.tiers: every test module belongs to one of four tiers, the tiers split the suite with nothing twice, and the flow
tier stays small."""
import unittest

from harness.tests import parallel

MAX_FLOW = 8  # modules that run a whole path, as Claude Code runs it: dear, so few
SLOW = ("assemble/test_cli_live.py", "assemble/test_live_mcp.py", "e2e/test_doctor.py")  # each runs the doctor many times


def tiers():
    """{module file relative to the tests folder: its tier}."""
    return {p.relative_to(parallel.START).as_posix(): parallel.tier_of(p, parallel.START)
            for p in parallel.START.rglob("test_*.py")}


class TiersTest(unittest.TestCase):
    def test_every_module_has_one_of_the_four_tiers(self):
        """speed.tier-known: a TIER line that names no tier would run in no run that names its tier."""
        for rel, tier in tiers().items():
            with self.subTest(module=rel):
                self.assertIn(tier, parallel.TIERS)

    def test_the_tiers_split_the_suite_with_no_module_in_two(self):
        """speed.tier-split: the modules of each tier together are the modules of the whole suite."""
        whole = parallel.modules(parallel.START, parallel.TOP)
        parts = [parallel.modules(parallel.START, parallel.TOP, [t]) for t in parallel.TIERS]
        self.assertEqual(sorted(sum(parts, [])), sorted(whole))
        self.assertEqual(len(set(sum(parts, []))), len(whole))

    def test_the_flow_tier_has_at_most_eight_modules(self):
        """speed.flow-small: a flow module runs a whole path through the entries, so the tier is kept short."""
        flow = [rel for rel, tier in tiers().items() if tier == "flow"]
        self.assertLessEqual(len(flow), MAX_FLOW, flow)
        self.assertTrue(flow)

    def test_a_module_with_no_line_takes_the_tier_of_its_folder(self):
        """speed.tier-folder: nets guard, e2e and features seam, every other folder unit."""
        for rel, tier in tiers().items():
            lines = (parallel.START / rel).read_text(encoding="utf-8").splitlines()
            if any(line.startswith("TIER = ") for line in lines):
                continue
            folder = rel.split("/")[0] if "/" in rel else ""
            with self.subTest(module=rel):
                self.assertEqual(tier, {"nets": "guard", "e2e": "seam", "features": "seam"}.get(folder, "unit"))

    def test_the_modules_that_run_the_doctor_often_are_not_in_the_unit_tier(self):
        """speed.slow-not-unit: the unit tier is what a lane runs, so it leaves them out."""
        found = tiers()
        for rel in SLOW:
            with self.subTest(module=rel):
                self.assertNotEqual(found[rel], "unit")


if __name__ == "__main__":
    unittest.main()
