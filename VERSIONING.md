# Skill Versioning

## Purpose

This is the maintainer's release procedure; consumers can skip to
[Consumers](#consumers).

Version Skills independently so consumers can pin, review, and update only the
capabilities they use. `skills-lock.json` is the canonical catalog index and
declares the current version of every local Skill.

## Versions and Tags

Use Semantic Versioning per Skill:

- major - incompatible invocation, ownership, authority, completion, output,
  or other behavior change
- minor - backward-compatible capability or workflow expansion
- patch - correction with no intended behavior change

Release tags use:

```text
<skill-name>-v<major>.<minor>.<patch>
```

Tags are immutable and point to the commit containing the matching
`skills-lock.json` version and Skill content. A change to one Skill does not
require version bumps for unrelated Skills.

## Release Sequence

1. Review the changed Skill's behavior contract and provenance.
2. Update only its version in `skills-lock.json`, above the version on the
   current base and past every existing tag:
   `scripts/check-version-bumps.py` refuses a pull request otherwise, because
   two changes raising the same Skill to the same version merge without a
   conflict and leave one of them outside the tag. Then run
   `python3 scripts/build-plugins.py`: the family's plugin version is derived
   from its Skills' versions, and Claude Code and Codex fetch a plugin update
   only when that version changes.
3. Run the Fast Check from [`AGENTS.md`](./AGENTS.md) plus the checks
   that list requires for a new or changed Skill (provenance, install,
   activation).
4. Commit and push the coherent release state.
5. Wait for the validation workflow to pass on that exact commit for every
   supported client.
6. Create and push the matching per-Skill tag on that commit.
7. Verify the remote tag resolves to the validated commit.
8. Create the matching GitHub Release from that tag with concise notes covering
   behavior changes, upgrade impact, and the exact install or pin reference.

Do not create or move a tag for an uncommitted tree. Do not claim done after a
`skills-lock.json` version bump until steps 5-8 are finished for every bumped
Skill on the validated commit, or a named blocker is recorded in the pull request or the release issue.
Add catalog-wide releases only if evidence shows real bulk consumers;
independent Skill tags are the default.

The tag and `skills-lock.json` are the technical release sources. The GitHub
Release is their human-readable projection. Do not backfill historical tags
only to populate the Releases page; maintain this projection for new per-Skill
releases from `scaffold-harness-v1.27.0` onward.

If tag publication succeeds but GitHub Release creation fails, keep the tag
immutable and retry the missing projection. Before completion, verify an
existing Release targets the same tag; never move or recreate the tag as
recovery.

## Retiring a Skill

Remove the Skill directory and its `skills-lock.json` entry in the same commit,
and list it in its category README with its last public tag. Do not delete or
move that tag: consumers pinned to it keep working, and the README row tells
them the line is no longer maintained.

## Consumers

Pin managed Skills to exact per-Skill tags and record the resolved commit when
the target copies dependency content. Keep target-specific wrappers outside
managed directories.

Use
[`update-harness`](./skills/engineering/update-harness/SKILL.md) to check,
classify, synchronize, and verify updates.

The Skills CLI's own lockfiles and update behavior may evolve independently.
Do not treat them as a reproducible target manifest unless the installed CLI
version demonstrably supports restore and exact source refs.
