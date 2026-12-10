"""Contract tests for rules the coding-discipline Skill must keep stating."""

from __future__ import annotations

import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/engineering/coding-discipline/SKILL.md"


class NamedFormIsPartOfTheRequest(unittest.TestCase):
    def test_given_a_request_naming_a_control_when_the_agent_plans_the_change_then_it_builds_that_one(self) -> None:
        planning = SKILL.read_text(encoding="utf-8").split("## Think before coding")[1].split("\n## ")[0]
        rule = " ".join(planning.split())
        self.assertIn("A form the request names is a requirement", rule)
        self.assertIn("Build that one", rule)
        self.assertIn("get agreement before building anything else", rule)
        self.assertIn("never ship a substitute", rule)


if __name__ == "__main__":
    unittest.main()
