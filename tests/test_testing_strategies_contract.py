"""Contract tests for rules the testing-strategies Skill must keep stating."""

from __future__ import annotations

import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/testing/testing-strategies/SKILL.md"


class AFakeSpeaksTheProducersWireFormat(unittest.TestCase):
    def test_given_a_fake_of_an_external_producer_when_a_test_relies_on_it_then_its_format_comes_from_the_producer(self) -> None:
        rules = SKILL.read_text(encoding="utf-8").split("\n## Rules")[1].split("\n## ")[0]
        rule = " ".join(rules.split())
        self.assertIn("A fake of an external producer emits the producer's exact wire format", rule)
        self.assertIn("captured real payload or the producer's source", rule)
        self.assertIn("each kind of caller", rule)


if __name__ == "__main__":
    unittest.main()
