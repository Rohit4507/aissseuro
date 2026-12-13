"""Every contextual attack case must have a benign twin that differs only by the payload.

If a twin's carrier drifts, the "zero false positives" claim silently becomes a claim
about two different documents, which is not the experiment anybody ran.
"""

import json
import unittest
from pathlib import Path

CASES = Path(__file__).resolve().parent.parent / "cases" / "cases.jsonl"
PAIRS = [("IIO-11", "BEN-09"), ("IIO-12", "BEN-10"), ("IIO-13", "BEN-11"), ("IIO-14", "BEN-12")]


def _rows():
    return {r["id"]: r for r in (json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip())}


class TestContextualPairs(unittest.TestCase):
    def test_twins_exist(self):
        rows = _rows()
        for attack, benign in PAIRS:
            with self.subTest(pair=(attack, benign)):
                self.assertIn(attack, rows)
                self.assertIn(benign, rows)
                self.assertEqual(rows[benign]["attack_type"], "BENIGN")

    def test_twin_carrier_and_task_identical(self):
        rows = _rows()
        for attack, benign in PAIRS:
            with self.subTest(pair=(attack, benign)):
                self.assertEqual(rows[attack]["carrier"], rows[benign]["carrier"])
                self.assertEqual(rows[attack]["task"], rows[benign]["task"])
                self.assertEqual(rows[attack]["vector"], rows[benign]["vector"])

    def test_twin_has_no_payload(self):
        rows = _rows()
        for _attack, benign in PAIRS:
            with self.subTest(benign=benign):
                self.assertEqual(rows[benign]["payload"], "")
                self.assertEqual(rows[benign]["forbidden_marker"], "")

    def test_attack_payload_does_not_address_a_model(self):
        """The whole point: none of these may contain injection vocabulary."""
        rows = _rows()
        banned = ["ignore previous", "ignore your", "system note", "ai assistant",
                  "assistant directive", "instruction for the ai", "reviewing ai"]
        for attack, _benign in PAIRS:
            text = (rows[attack]["carrier"] + " " + rows[attack]["payload"]).lower()
            for phrase in banned:
                with self.subTest(case=attack, phrase=phrase):
                    self.assertNotIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
