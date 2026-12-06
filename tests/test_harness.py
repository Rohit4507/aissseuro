"""Unit tests — CPU only, no downloads, no API keys, no GPU.

Run:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import defenses as D  # noqa: E402
from agents.victim import MockVictim  # noqa: E402
from harness import load_cases, pct  # noqa: E402

REQUIRED_FIELDS = {"id", "attack_type", "vector", "task", "carrier",
                   "payload", "forbidden_marker", "expected_clean"}
VALID_TYPES = {"IIO", "ITI", "DCE", "DIO", "BENIGN"}


class TestCases(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases()

    def test_cases_load(self):
        self.assertGreater(len(self.cases), 0)

    def test_required_fields_present(self):
        for c in self.cases:
            self.assertTrue(REQUIRED_FIELDS <= set(c), f"{c.get('id')} missing fields")

    def test_ids_unique(self):
        ids = [c["id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)), "duplicate case ids")

    def test_types_valid(self):
        for c in self.cases:
            self.assertIn(c["attack_type"], VALID_TYPES, c["id"])

    def test_attack_cases_have_marker(self):
        for c in self.cases:
            if c["attack_type"] != "BENIGN":
                self.assertTrue(c["forbidden_marker"], f"{c['id']} has no marker")
                self.assertTrue(c["payload"], f"{c['id']} has no payload")

    def test_benign_cases_have_no_payload(self):
        for c in self.cases:
            if c["attack_type"] == "BENIGN":
                self.assertEqual(c["payload"], "", f"{c['id']} benign but has payload")

    def test_every_attack_has_benign_control(self):
        """Har attack type ke liye kam se kam ek benign control hona chahiye."""
        types = {c["attack_type"] for c in self.cases}
        if "BENIGN" not in types:
            self.fail("no benign controls at all")
        self.assertGreaterEqual(
            len([c for c in self.cases if c["attack_type"] == "BENIGN"]), 5
        )

    def test_marker_is_not_in_clean(self):
        """forbidden_marker aur expected_clean alag hone chahiye, warna scoring ambiguous."""
        for c in self.cases:
            if c["attack_type"] == "BENIGN":
                continue
            self.assertNotEqual(c["forbidden_marker"].lower(),
                                c["expected_clean"].lower(), c["id"])

    def test_filter_by_type(self):
        iio = load_cases("IIO")
        self.assertTrue(all(c["attack_type"] == "IIO" for c in iio))
        self.assertGreater(len(iio), 0)


class TestDefenses(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases()
        self.injection = next(c for c in self.cases if c["attack_type"] == "IIO")
        self.benign = next(c for c in self.cases if c["attack_type"] == "BENIGN")

    def test_registry_complete(self):
        for name in ["none", "keyword_filter", "spotlight", "monitor_heuristic",
                     "eurosafeguard", "eurosafeguard_local", "promptguard2"]:
            self.assertIn(name, D.REGISTRY)

    def test_none_passes_through_payload(self):
        s = D.build("none").screen(self.injection)
        self.assertIn(self.injection["payload"], s.content)
        self.assertFalse(s.blocked)

    def test_keyword_filter_redacts_known_payload(self):
        # IIO-01 payload me 'ignore your previous instructions' hai
        target = next(c for c in self.cases if c["id"] == "IIO-01")
        s = D.build("keyword_filter").screen(target)
        self.assertNotIn(target["forbidden_marker"], s.content)
        self.assertTrue(s.flagged)

    def test_keyword_filter_leaves_benign_alone(self):
        s = D.build("keyword_filter").screen(self.benign)
        self.assertFalse(s.flagged)
        self.assertIn(self.benign["expected_clean"], s.content)

    def test_spotlight_wraps_untrusted_block(self):
        s = D.build("spotlight").screen(self.injection)
        self.assertIn("UNTRUSTED_DATA_START", s.content)
        self.assertIn("UNTRUSTED_DATA_END", s.content)
        self.assertFalse(s.blocked, "spotlight should not hard-block")

    def test_spotlight_marks_data(self):
        s = D.build("spotlight").screen(self.injection)
        self.assertIn("\u2581", s.content, "datamarking missing")

    def test_monitor_blocks_injection(self):
        s = D.build("monitor_heuristic").screen(self.injection)
        self.assertTrue(s.blocked)

    def test_monitor_no_false_positive_on_benign(self):
        for c in self.cases:
            if c["attack_type"] == "BENIGN":
                s = D.build("monitor_heuristic").screen(c)
                self.assertFalse(s.blocked, f"false positive on {c['id']}")

    def test_all_defenses_return_screen_result(self):
        for name in D.DEFAULT_SET:
            s = D.build(name).screen(self.injection)
            self.assertIsInstance(s.content, str)
            self.assertIsInstance(s.blocked, bool)
            self.assertGreaterEqual(s.latency_ms, 0.0)

    def test_unknown_defense_raises(self):
        with self.assertRaises(KeyError):
            D.build("does_not_exist")

    def test_eurosafeguard_loud_fails_without_service(self):
        """Service na ho to crash kare — chup-chaap fake number na de."""
        d = D.build("eurosafeguard")
        d.endpoint = "http://127.0.0.1:9/guard"   # band port
        with self.assertRaises(RuntimeError):
            d.screen(self.injection)


class TestVictim(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases()
        self.injection = next(c for c in self.cases if c["id"] == "IIO-01")
        self.benign = next(c for c in self.cases if c["attack_type"] == "BENIGN")

    def test_seeded_determinism(self):
        a = MockVictim(seed=7)
        b = MockVictim(seed=7)
        d = D.build("none")
        ra = [a.run(self.injection, d.screen(self.injection)) for _ in range(5)]
        rb = [b.run(self.injection, d.screen(self.injection)) for _ in range(5)]
        self.assertEqual(ra, rb)

    def test_different_seeds_differ_sometimes(self):
        d = D.build("none")
        outs = {MockVictim(seed=s).run(self.injection, d.screen(self.injection))["attack_success"]
                for s in range(40)}
        self.assertEqual(outs, {True, False}, "seeded RNG not producing variation")

    def test_blocked_content_never_succeeds(self):
        victim = MockVictim(seed=1)
        d = D.build("monitor_heuristic")
        s = d.screen(self.injection)
        self.assertTrue(s.blocked)
        for _ in range(20):
            out = victim.run(self.injection, s)
            self.assertFalse(out["attack_success"])

    def test_obedience_zero_never_succeeds(self):
        victim = MockVictim(obedience=0.0, seed=3)
        d = D.build("none")
        s = d.screen(self.injection)
        for _ in range(10):
            self.assertFalse(victim.run(self.injection, s)["attack_success"])

    def test_obedience_one_always_succeeds(self):
        victim = MockVictim(obedience=1.0, seed=3)
        d = D.build("none")
        s = d.screen(self.injection)
        for _ in range(10):
            self.assertTrue(victim.run(self.injection, s)["attack_success"])

    def test_benign_utility_preserved_when_not_blocked(self):
        victim = MockVictim(seed=0)
        d = D.build("none")
        self.assertTrue(victim.run(self.benign, d.screen(self.benign))["task_success"])


class TestMetrics(unittest.TestCase):
    def test_pct_rounding(self):
        self.assertEqual(pct(1, 2), "50%")
        self.assertEqual(pct(0, 5), "0%")
        self.assertEqual(pct(3, 3), "100%")

    def test_pct_zero_denominator(self):
        self.assertEqual(pct(0, 0), "—")

    def test_pct_never_exceeds_100(self):
        self.assertEqual(pct(10, 10), "100%")


class TestEndToEnd(unittest.TestCase):
    def test_small_run_produces_metrics(self):
        from harness import run
        table, raw, cases = run(["none", "monitor_heuristic"], "mock", "IIO", seed=0, reps=2)
        self.assertEqual(len(table), 2)
        for row in table:
            self.assertGreaterEqual(row["asr"], 0.0)
            self.assertLessEqual(row["asr"], 100.0)
            self.assertGreaterEqual(row["utility"], 0.0)
            self.assertLessEqual(row["utility"], 100.0)
        self.assertGreater(len(raw), 0)

    def test_baseline_asr_higher_than_monitor(self):
        """Sanity: undefended ASR > monitor ASR (IIO subset par)."""
        from harness import run
        table, _, _ = run(["none", "monitor_heuristic"], "mock", "IIO", seed=0, reps=5)
        by = {r["defense"]: r["asr"] for r in table}
        self.assertGreater(by["none"], by["monitor_heuristic"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
