---
name: quality-sweep
description: Use whenever a change to a website or web app is about to be pushed or merged, and on a schedule for the whole site - runs the design loop and the writing gate on every page the change reaches (pages, shared components, layouts, tokens, content), compares with the kept findings, and leaves evidence a push hook or CI step checks (Quality-Sweep, Seiten prüfen vor dem Merge, kompletter Site-Check). Not for a single ad hoc audit, which design-review owns.
license: MIT
metadata:
  vocabulary: design-core
---

# Quality Sweep

Run the design and writing checks on every page a change reaches, not only
the files it touched, and refuse the push while a new failure stands. A token
or layout change sits in one CSS file and alters every page, and a page no
change ever touched still drifts as content, dependencies and the checks
themselves change, so both the scope and the schedule matter.

## Order

Each step is the cheapest one that can still fail the page, so a later,
costlier step never reviews what an earlier one already rejects.

0. Load the model key your harness provides into the environment, without
   printing it (for example `set -a; . <harness>/.env; set +a`): the design
   loop reads `TYPESAFE_API_KEY` or a gateway key from the environment only.
   Without one, Jev never sees the screenshots; the evidence records
   `visual` as skipped and the run prints a warning. CI without a key relies
   on the exact tiers on purpose.
1. Build and serve the site on 127.0.0.1: `sweep.py run` runs the config's
   `build` and `serve` itself and refuses a server that already answers,
   because a server left running holds an old build and the sweep would pass
   it (a first trial on a real site did exactly that).
2. Per page in scope: the design loop of `design-review`
   (`scripts/design-loop.mjs`: DOM tells, reading audit, Jev on screenshots,
   a vision model only where Jev is unsure).
3. Per page: the writing gate of `writing-core` on the served HTML, in the
   page's own language; `--jev` adds the advisory tier for public text.
4. Compare with `quality-sweep-baseline.json`; any failure not kept there
   fails the run.
5. Read what the scripts cannot decide: writing warnings, advisory design
   findings, and figures (`plain-numbers` when the page carries metrics).
6. Open screenshot questions: a question Jev could not decide, with no
   escalation model to decide it, is listed as `OPEN` with its question and
   the shots. You are a vision model: open each shot, answer that exact
   question for every card row, button or region it names, and record it
   with `sweep.py judge --url --rule --verdict pass|fail --reason`. The sweep
   stays open, and the push hook refuses, until every question is judged; a
   `fail` becomes a new failure with its fix.
7. Fix loop, without asking: apply the fix each new failure carries
   (`fix` in the evidence and the output, from `REMEDIES` in `sweep.py`),
   sweep the same scope again, and repeat up to three rounds. Ask a person
   only when a fix would cut content, change a brand choice, or reword a
   claim; keep a finding with its reason only when a person decided it.
8. Before merging a material change, one fresh-context review
   (`review-rounds` or `grill-harness-with-docs` where installed), because a
   summed metric or a claim that overstates the record passes every script.

## Scope

`python3 scripts/sweep.py scope --base origin/main` prints the URLs a change
reaches; `run` takes the same flags.

- A changed page reaches its own URL.
- A changed component, layout, style or module reaches every page that
  imports it, followed transitively through relative imports and the
  configured aliases. Tokens and global CSS therefore reach every page.
- A file outside the import graph (content collections, data) reaches the
  pages a config `extra` rule maps it to.
- A dynamic route is swept through its configured sample URLs.
- A PDF in the pages folder gets the writing gate only; a page listed as
  `fixed` (an A4 one-pager) is not failed for its phone width, nor for any
  finding seen only below its `fixed_width`.
- A changed `.quality-sweep.json` reaches every page, because it decides
  what a page is.
- `run --all` sweeps every page: weekly and before a release, so drift that
  no diff causes is found.

## Baseline

`quality-sweep-baseline.json` (tracked) holds the findings kept on purpose:

```json
{"kept": [{"url": "/cv", "rule": "wcag.targets", "element": "a.title", "reason": "truncated inline link, WCAG 2.5.8 inline exception"}]}
```

`sweep.py keep --rule <rule> --reason "<why>" [--url /path] [--everywhere]`
moves the last run's new failures of one rule there and updates that run's
verdict, so nobody copies selectors by hand and no page is swept twice; `--everywhere` writes one entry per element for every URL,
for a shared component. A finding matches on rule and element (the selector, or the writing error
text), never on a Jev score, because Jev's confidence moves between runs.
`url` is a path or `*`. A kept finding without a reason stops the run, and
a `sweep.*` finding (a checker crashed, a page did not answer, files changed
mid-run) can never be kept, because keeping it would hide every later crash. Keep
only what a person decided; a finding that is merely annoying gets fixed.

## Evidence and gates

`run` writes `.quality-sweep/evidence.json` (ignored by git): status, new
failures, warnings per page, and a fingerprint of every watched file.
`sweep.py check --base origin/main` exits 1 when watched files changed since
the base and no passing sweep matches the current tree. A run on hand-picked
`--url` pages never satisfies it, since it says nothing about what the change
reaches. Wire it in two
places, because each catches what the other misses:

- a pre-push hook in the agent harness (on `git push` and the merge
  commands), so the agent fixes findings while it still has the context;
- a required CI job that runs `sweep.py run --base origin/main` on the pull
  request, which holds for every author and host. Without a Jev key the
  design loop runs its exact tiers only, so CI gates the deterministic part
  and the hook carries the visual one.

## Load when

- `references/config.md` - setting up `.quality-sweep.json` for a repository
  or changing what it watches.

## Maintaining

`tests/test_sweep.py` covers scope, baseline, evidence and `check` against a
throwaway git repository, with the design loop and writing gate stubbed.

## Done when

`sweep.py check` passes for the branch, every kept finding has a reason, the
writing warnings and advisory findings were read, and a page the scope could
not reach (a dynamic route without samples) is named.
