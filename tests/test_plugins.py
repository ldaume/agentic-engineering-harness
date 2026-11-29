"""The plugin manifests for Claude Code, Codex and pi are generated from the catalog; these checks keep them true."""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_plugins", ROOT / "scripts" / "build-plugins.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def skill_dirs() -> set[str]:
    return {p.parent.relative_to(ROOT).as_posix() for p in (ROOT / "skills").glob("*/*/SKILL.md")}


class Manifests(unittest.TestCase):
    def test_given_the_catalog_when_the_manifests_are_generated_then_the_committed_files_match_byte_for_byte(self):
        for path, content in build.render(ROOT).items():
            self.assertTrue((ROOT / path).exists(), f"{path} is missing; run python3 scripts/build-plugins.py")
            self.assertEqual((ROOT / path).read_text(encoding="utf-8"), content, f"{path} is stale; run python3 scripts/build-plugins.py")

    def test_given_every_skill_when_the_plugins_are_read_then_each_belongs_to_exactly_one_plugin_on_every_host(self):
        claude = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        codex = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text())
        pi = json.loads((ROOT / "package.json").read_text())["pi"]["skills"]
        def covered(roots):
            return sorted(d.relative_to(ROOT).as_posix() for r in roots for d in (ROOT / r).resolve().iterdir() if (d / "SKILL.md").exists())
        self.assertEqual(covered(e["source"] for e in claude["plugins"]), sorted(skill_dirs()))
        self.assertEqual(covered(e["source"]["path"] for e in codex["plugins"]), sorted(skill_dirs()))
        self.assertEqual(covered(pi), sorted(skill_dirs()))

    def test_given_the_marketplaces_when_their_sources_are_read_then_every_source_is_a_relative_path_inside_this_public_repository(self):
        # Private and client work live on other, non-public hosts, so the public marketplace may
        # never point anywhere but into this repository.
        claude = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        codex = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text())
        sources = [e["source"] for e in claude["plugins"]] + [e["source"]["path"] for e in codex["plugins"]]
        sources += [e["source"]["source"] for e in codex["plugins"]]
        for source in sources:
            self.assertIsInstance(source, str)
            if source == "local":
                continue
            self.assertTrue(source.startswith("./skills/"), source)
            self.assertNotIn("..", source)
            self.assertTrue((ROOT / source).resolve().is_relative_to(ROOT), source)


class Versions(unittest.TestCase):
    def test_given_the_marketplaces_when_their_names_are_read_then_the_marketplace_and_every_plugin_carry_the_author_name(self):
        claude = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        codex = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text())
        for market in (claude, codex):
            self.assertEqual(market["name"], "ldaume")
            for entry in market["plugins"]:
                self.assertTrue(entry["name"].startswith("ldaume-"), entry["name"])

    def test_given_a_skill_release_when_the_family_version_is_derived_then_it_rises_in_semver_order(self):
        before = build.family_version(["1.4.0", "2.9.3"])
        for bumped in (["1.4.1", "2.9.3"], ["1.5.0", "2.9.3"], ["2.0.0", "2.9.3"], ["1.4.0", "3.0.0"]):
            after = build.family_version(bumped)
            self.assertGreater(tuple(map(int, after.split("."))), tuple(map(int, before.split("."))), bumped)

    def test_given_a_new_skill_in_a_family_when_the_version_is_derived_then_it_rises(self):
        self.assertGreater(tuple(map(int, build.family_version(["1.0.0", "1.0.0"]).split("."))),
                           tuple(map(int, build.family_version(["1.0.0"]).split("."))))


class Readmes(unittest.TestCase):
    def test_given_each_family_plugin_when_the_readmes_are_read_then_the_root_and_the_family_readme_name_its_install_line(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for family in build.families(ROOT):
            name = build.plugin_name(family)
            self.assertIn(f"/plugin install {name}@", readme, name)
            self.assertIn(f"codex plugin add {name}@", readme, name)
            family_readme = (ROOT / "skills" / family / "README.md").read_text(encoding="utf-8")
            self.assertIn(f"/plugin install {name}@", family_readme, family)


if __name__ == "__main__":
    unittest.main()
