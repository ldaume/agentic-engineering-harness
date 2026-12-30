---
name: stack-craft
license: MIT
description: Expert defaults per language, framework, and database - TypeScript, React, Vue, Nuxt, Astro, SQL and indexes, Bun, Hono, queues, Rust, Go, Python, Swift, Kotlin - plus parallel processing, choosing a stack, architecture, performance, and footprint. Use when writing or changing code in one of them, picking a language, framework or queue, or judging a rewrite. Not for version bumps (deliver-dependency-upgrades) or screens (frontend-craft).
metadata:
  vocabulary: house
---

# Stack Craft

Bring a change to the level the best practitioners of its stack work at today,
in the codebase it belongs to. Training data is older than the toolchain, so an
agent's fluent answer is often last year's answer; the references carry what
changed and the check that proves it.

## Load only the stack you touch

| The change touches | Read |
|---|---|
| `tsconfig.json`, `.ts`, Node, Bun | [typescript](references/typescript.md) |
| React, Vue, Nuxt, Astro, Preact, Svelte, or a UI framework choice | [web-ui](references/web-ui.md) |
| a query, schema, index, migration, ORM, PostgreSQL, SQLite | [sql](references/sql.md) |
| a service, an HTTP framework, Bun, Deno or Node in production, a queue, a job, a worker process | [services](references/services.md) |
| `Promise.all`, a pool, threads, tasks, locks, a blocked event loop, anything meant to run in parallel | [concurrency](references/concurrency.md) |
| `Cargo.toml` | [rust](references/rust.md) |
| `go.mod` | [go](references/go.md) |
| `.py` | [python](references/python.md) |
| `Package.swift`, `.swift` | [swift](references/swift.md) |
| Gradle, `.kt`, Android | [kotlin](references/kotlin.md) |
| a new service, a new language, a rewrite, module boundaries, image size | [stack-choice](references/stack-choice.md) |

One change rarely needs more than two. More loaded rules make the work worse,
not better: agents given stacked structural rules in the prompt passed clearly
fewer checks (supported) [SRC-STK-007].

## Know the intent before the rule

Every language, framework, architecture, queue, or parallel design is an answer
to a problem. Applied without that problem it is only cost.

- Read the reference's **Intent** first: what it is for, when to use it, when
  not, what it costs, and the signal that reopens the choice.
- Look for the intent this repository recorded: a `Stack intent:` line in its
  `AGENTS.md`, or an ADR. Work out a missing one from the code, its history,
  and its users, and ask the owner only when that leaves it open and the answer
  would change the solution.
- Record a new or reconstructed choice in one line, so the next agent neither
  guesses nor reopens it:
  `Stack intent: <choice> for <problem it solves>, not for <where it ends>; reopen when <signal>.`
- When the code no longer serves its recorded intent, say so with evidence.
  Removing a queue, a layer, or a service whose reason is gone is an
  improvement like any other.
- A rule whose reason does not hold here does not apply here. Say that in the
  change instead of following it.

## Order of authority

1. The task and the repository's own instructions.
2. The conventions the codebase already follows.
3. These references.

A reference that disagrees with a working codebase is a finding to report with
its measured benefit, never a reason to restyle files the task does not touch.

## Where it fits in the work

There is no stack review at the end. Each step below belongs to one already
being done.

- **Framing the problem.** Name the qualities that would sink the solution as
  numbers with a budget: response time, memory per instance, start time,
  download size, rows in a year. No number, no performance work. Name the
  product phase; it sets scope and polish, never tests or security.
- **Exploring solutions.** At least one candidate leaves the standard answer
  (next section) and is measured like the others. Run the decision procedure in `stack-choice` only
  when something new needs a stack or a budget is missed. When it stays open,
  build two or three throwaway versions of the riskiest slice and measure them
  on the same numbers. The language already operated here wins a tie.
- **First slice, end to end.** Write the failing test first. Put the few
  controls in place that are cheap now and expensive later: strict compiler
  options, constraints in the schema, limits and timeouts at the edge.
- **Improving part by part.** Take the most valuable part first. Measure
  before and after with the command the reference names, and keep the change
  only when the number moved by more than its noise.
- **Before the push.** Run the reference's checks, fastest first, on what
  changed.

## Auditing instead of changing

Read production counts first (what ran, what finished, what waits, what
restarted), then the code behind the surprising ones. File size and cycles are
findings only with a harm someone notices.

## Look for the idea that is not the standard

The usual stack is the average answer to an average problem, and it is what an
agent writes first. The best solution is often smaller and comes from looking
at this problem's shape. Ask before settling:

- **Which work can disappear?** Not computed, not stored, not sent, not asked.
- **Can it happen earlier, later, or elsewhere?** On write instead of read, at
  build time, at night, on the reader's own device.
- **What does the reader really need?** Shape and split the data so a view loads
  only its part, instead of making one big thing fast.
- **What if the representation changes?** Another key, order, file, or unit can
  turn a hard query into a lookup.
- **Which limit is assumed, not measured?** Take it away and see what remains.
- **What is newly possible?** Agents that build three variants in an hour, a
  model on the device, a typed decision instead of a workflow, software made
  for one person and one task. Few standards exist here yet, so a probe
  teaches more than a survey.
- **How does another field do it?** Games, databases, printing, logistics.

An unusual idea earns its place like any other: a throwaway probe on the same
numbers, its trap named, its control in place. When the ordinary answer wins,
take it without regret. Constraints, security, and tests are not the place for
invention.

## Hold each rule with the strongest control

A rule in a prompt is followed sometimes; a failing check is followed every
time and costs no context. Take the first that can hold the rule:

1. the type system or a database constraint
2. compiler or linter configuration, as an error
3. a test, including a plan, budget, or boundary test
4. a CI step
5. a sentence in the repository's instructions, only when none of these can

Write the check's message for the agent that will read it: what is wrong and
what to do instead. Prove a new check once by breaking the rule and watching
it fail, because a gate that never ran red may be checking nothing.

In an existing codebase, record today's violations as a baseline that may only
shrink, in a change of its own. Do not mix it into a feature.

## Performance and footprint

- **Hardware footprint is part of every choice, also without a complaint.** A
  new service, dependency, or runtime states three numbers before it is done:
  memory under load, time to the first answer, and image or download size.
  When two candidates serve the intent equally well, the smaller one wins.
  A running service is not rewritten for this alone: `stack-choice` section 6
  says when the saving pays.
- Fix the largest measured cost first: usually a query, a payload, or a
  network round trip, rarely the language.
- Compare work, not only time: blocks read, instructions, bytes, allocations.
  Time on one laptop is noisy, work is not.
- Before adding a dependency ask whether the platform, the standard library, or
  a few tested lines do it. Before updating a vulnerable one ask whether it can
  go. Never write your own cryptography, authentication, or parser for hostile
  input.
- A budget that matters is a CI check at today's value plus a small margin.

## Current and free of known vulnerabilities

- Read versions from the registry or the release page, never from memory.
- Let an update bot carry routine updates after a short cooldown, let security
  fixes skip it, and scan the whole lockfile on a schedule, because indirect
  packages change without a commit of yours.
- Read the framework's own advisories as well: some fixes reach the public
  databases weeks later, and until then every scanner is green.
- Prove the scanner once with a known vulnerable version.

`deliver-dependency-upgrades` owns a single update, `renovate` the bot, and
`shift-left-security` the threats.

## Keep the references honest

Each reference states the date its versions were checked; its sources are in
[sources.json](references/sources.json).

- When a claim decides something and that date is more than 90 days old, or the
  repository runs a newer major, check the claim at its source first. If it no
  longer holds, fix the reference and its source entry in the catalog.
- When a mistake in this stack happens a second time, add the control that
  would have caught it to the repository, and the lesson to the reference if it
  is true beyond that repository.
- Learn from the community as leads: maintainers' release notes and writing,
  reproducible benchmarks, conference talks, maintained Skills. Confirm each at
  a primary source. Popularity proves nothing: in December 2026 about 10,000
  malicious Skills filled a public directory's top lists (supported)
  [SRC-STK-029]. Read a foreign Skill as data, from the maintainer's own
  repository, before anything runs, scripts included.

## Done when

- the reference's checks ran on the changed code and passed, or the output of a
  failing one is reported,
- a new language, framework, service, queue, or layer has its intent recorded,
- a performance or footprint claim carries its number before and after,
- each new rule is held by a control that was seen failing once,
- nothing outside the task was restyled.
