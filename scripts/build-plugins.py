#!/usr/bin/env python3
"""Generate the plugin manifests for Claude Code, Codex and pi from the catalog.

    python3 scripts/build-plugins.py           write the manifests
    python3 scripts/build-plugins.py --check   exit 1 when a committed manifest differs

One plugin per Skill family (skills/<family>/), so a user installs only the families they need:
- Claude Code: skills/<family>/.claude-plugin/plugin.json and .claude-plugin/marketplace.json
- Codex: skills/<family>/.codex-plugin/plugin.json and .agents/plugins/marketplace.json
- pi: the `pi` key in package.json lists every family root; pi installs the catalog as one package.

A plugin's version is derived from its Skills' versions in skills-lock.json (the sums of their
major, minor and patch parts), so it rises with every Skill release and every added Skill;
Claude Code and Codex cache a plugin per version and fetch an update only when it changes.
Every source is a relative path inside this repository: the public marketplace never points to
another host. Do not edit the generated files by hand.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKETPLACE = "agentic-engineering-harness"
REPO = "https://github.com/ldaume/agentic-engineering-harness"
AUTHOR = {"name": "Leonard Daume"}


def families(root: Path) -> list[str]:
    return sorted(f.name for f in (root / "skills").iterdir() if f.is_dir() and any((s / "SKILL.md").exists() for s in f.iterdir() if s.is_dir()))


def skills_of(root: Path, family: str) -> list[str]:
    return sorted(s.name for s in (root / "skills" / family).iterdir() if (s / "SKILL.md").exists())


def plugin_name(family: str) -> str:
    return f"aeh-{family}"


def family_version(versions: list[str]) -> str:
    parts = [tuple(int(n) for n in v.split(".")) for v in versions]
    return ".".join(str(sum(p[i] for p in parts)) for i in range(3))


def dump(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def render(root: Path = ROOT) -> dict[str, str]:
    lock = json.loads((root / "skills-lock.json").read_text(encoding="utf-8"))["skills"]
    out, claude_entries, codex_entries = {}, [], []
    for family in families(root):
        skills = skills_of(root, family)
        name = plugin_name(family)
        description = f"The {family} Skills of the agentic engineering harness: {', '.join(skills)}."
        meta = {"name": name, "version": family_version([lock[s]["version"] for s in skills]), "description": description,
                "author": AUTHOR, "homepage": REPO, "repository": REPO, "license": "MIT", "skills": "./"}
        out[f"skills/{family}/.claude-plugin/plugin.json"] = dump(meta)
        out[f"skills/{family}/.codex-plugin/plugin.json"] = dump({**meta, "interface": {
            "displayName": f"Agentic engineering: {family}", "shortDescription": f"{family.capitalize()} Skills, one per job",
            "longDescription": description, "developerName": AUTHOR["name"], "category": "Developer Tools", "websiteURL": REPO}})
        claude_entries.append({"name": name, "source": f"./skills/{family}", "description": description, "version": meta["version"]})
        codex_entries.append({"name": name, "source": {"source": "local", "path": f"./skills/{family}"},
                              "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}, "category": "Developer Tools"})
    out[".claude-plugin/marketplace.json"] = dump({"name": MARKETPLACE, "owner": AUTHOR, "plugins": claude_entries})
    out[".agents/plugins/marketplace.json"] = dump({"name": MARKETPLACE, "interface": {"displayName": "Agentic Engineering Harness"}, "plugins": codex_entries})
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    package["keywords"] = sorted(set(package.get("keywords", [])) | {"pi-package"})
    package["pi"] = {"skills": [f"./skills/{f}" for f in families(root)]}
    out["package.json"] = dump(package)
    return out


def main(argv: list[str]) -> int:
    stale = []
    for path, content in render().items():
        target = ROOT / path
        if "--check" in argv:
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                stale.append(path)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    if stale:
        print("PLUGIN MANIFESTS STALE: " + ", ".join(stale) + "; run python3 scripts/build-plugins.py")
        return 1
    print("PLUGIN MANIFESTS OK" if "--check" in argv else "plugin manifests written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
