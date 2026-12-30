# Stack choice: language, runtime, architecture, footprint

For a new product or service, a component that wants its own language or deployment, or a proposed rewrite. Labels:
verified (read or measured), supported (one good source or self-reported), context-dependent, hypothesis.

## Intent

- For: Spend new technology only where a number or a platform demands it.
- Use when: something new needs a stack, a budget is missed, or a rewrite is proposed.
- Not when: a working stack is questioned by taste, trend, or a benchmark of something else.
- You pay with: every further language costs CI, updates, and review skill.
- Reopen the choice when: the recorded signal behind an earlier choice has fired.

## 1. Versions checked (2026-12-30, registries and release pages; resolve again at use)
- Node 26.15.1 LTS, TypeScript 7.1.2 (native, public API since 7.1), Bun 1.5.0, Deno 2.9.10; Python 3.15.3, uv 0.14.0
- Go 1.27.5 (1.26 also supported), Rust 1.101.0, axum 0.8.9, tokio 1.55.1; Kotlin 2.5.0, Swift 6.4.4
- dependency-cruiser 18.9.1, import-linter 2.18, go-arch-lint 1.19.3, ArchUnit 1.5.1, osv-scanner 2.8.1, cargo-deny
  0.22.3; distroless on Debian 13

## 2. What the evidence says, and what it does not
- **No language wins on agent success.** At equal difficulty, typed and dynamic languages both solve about 65% of real
  repository issues; TypeScript does not beat plain JavaScript in three public benchmarks (supported) [SRC-STK-004].
  On 100 large-system proposals the language order changes with the metric (supported) [SRC-STK-005].
- **Language changes cost, modestly.** On the same contest problems GPT-5.5 and Sonnet 4.6 spend 1.16 to 1.36x
  Python's output tokens in Rust, 1.18 to 1.30x in Java (verified) [SRC-STK-001]. One small greenfield task: Go 1.3x,
  Rust 1.4x, TypeScript 1.6x Python's cost (verified) [SRC-STK-002]. Neither measures years of maintenance.
- **A compiler catches incoherence, not wrong behavior.** Added type checkers caught no bug the tests missed in 68
  trials [SRC-STK-004]; in GitHub's port to Rust every regression compiled [SRC-STK-008] (supported). Types earn
  their place through safe refactoring and contracts, not instead of tests.
- **Runtime rankings depend on the program.** In one benchmark Node used the least CPU and Rust the least memory, Go
  neither [SRC-STK-003]; our own spike agrees on memory and on Go using more CPU than Node (section 5).
- **Energy follows run time.** With cores and memory activity controlled, language adds no effect of its own
  (supported) [SRC-STK-012]. Measure CPU seconds; never argue energy from a language ranking.
- **So** choose by platform, libraries, and measured limits; agent fluency only breaks ties.

## 3. Decision procedure (no human needed in the normal case)
Steps 1 to 6: stop at the first that decides, then do step 7. Record the choice and the signal that would reopen it.
1. **Does it need new code or a new deployable?** Platform feature, database, existing module: use it. Then look for
   the smaller idea: a file instead of a server, a precomputed result instead of a cache, a scheduled query instead of a
   queue, a hash instead of a coordinator. Storage: [sql](sql.md) section 2.
2. **Is there a working stack here?** Stay. Another language needs a limit from step 5 that you measured and could not
   fix in place, or a platform this stack cannot reach.
3. **Does the platform decide?** Browser UI: TypeScript. Native Apple: Swift. Native Android: Kotlin. ML training,
   scientific, or data work: Python. Library or SDK that exists in one ecosystem only: that one. (context-dependent)
4. **Otherwise take the default by shape** (judgment call, consistent with [SRC-STK-003]):
   - web product with UI and backend: TypeScript on Node LTS, one repository, one deployable
   - standalone network service, CLI, or infrastructure tool: Go (estate on the JVM or .NET: stay there)
   - many instances per host, embedded in other processes, hostile-input parser, hard memory or tail-latency budget: Rust
5. **What does it cost in hardware, and is there a number that rules the default out?** Memory per instance times
   instances, cold start, p99, artifact size. Write the first three down for every new service, also without a budget.
   For a small service that runs all the time, runs on many machines, or starts often, Rust or Go is the first candidate,
   because the runtime is most of what it uses. "Faster" without a number is not a reason.
6. **Two candidates still open?** Run the spike in section 5: 2 to 3 disposable versions of the riskiest slice. A
   difference the budget does not feel is a tie. A tie goes to the smaller footprint among the languages already operated
   here; one more language needs a larger reason.
7. **Before committing:** can the pipeline build, scan, patch, and trace it today, can a second maintainer run it, are
   its 3 to 5 key libraries maintained? A "no" is work inside the first slice.

While evaluating, take the stack that ships the first slice fastest and keep the contract (HTTP schema, CLI behavior,
file format) language-neutral: that makes a later change cheap. Only a paid vendor or new public exposure needs a human.

## 4. Defaults: architecture and boundaries
- **Modular monolith first; split on a measured need** for scaling, isolation, release cadence, or data residency
  (supported by practice [SRC-STK-015]). No controlled study compares agents on the same system as monolith and as
  services, so claims either way are hypothesis. Control: one deployable, one command that tests all of it.
- **Organize by business capability, keep the local shape inside.** The one published layout comparison (5 runs each,
  a Snake game, an old model) is too small to decide anything [SRC-STK-014]; do not reorganize "for agents".
- **Deep modules over many small helpers.** On cleaner code agents pass equally often with 7 to 8% fewer tokens, mostly in
  changes across modules; splitting a hotspot into helpers over more files saved none (supported) [SRC-STK-006].
  Control: a public entry per module, imports past it forbidden.
- **State few structural constraints and make each executable.** Stacking architecture, database, and ORM rules in a
  prompt cost capable agents 27 points of passing assertions, clean architecture alone about 9 (supported, older
  models) [SRC-STK-007]; quality wording lowers initial erosion, not its growth [SRC-STK-009]. OpenAI relies on custom
  linters and structural tests whose error text names the fix [SRC-STK-010]. Control: a failing check per rule.
- **Functional core, imperative shell** for rules, pricing, permissions, state transitions; plain transaction scripts
  for CRUD (judgment call). Control: the core module may not import IO, clock, or framework.
- **Ports only where a second implementation exists** or a test must fake an external system: payment, mail, model
  provider, clock. Not around your own database by default (judgment call).
- **Events only when the producer must not wait for or know the consumer**; inside one process call the function. Across
  processes use an outbox and an idempotent consumer (judgment call). Control: a test that delivers the event twice.
- **Local-first only when offline work, instant response, or data ownership is the product promise** [SRC-STK-016]; the
  price is sync, conflicts, and client migrations. Spike the conflict and permission case first (context-dependent).

| Stack | Strongest boundary | Added check |
|---|---|---|
| Go | `internal/` directories, enforced by the go command [SRC-STK-017] | `go-arch-lint check` |
| Rust | crate per boundary, private by default, no cyclic crates | `cargo deny check bans` for forbidden crates |
| TypeScript | workspace package with an `exports` map | `depcruise src` with no-circular and path rules |
| Python | none in the language | `lint-imports` (layers, forbidden, independence) [SRC-STK-018] |
| Kotlin, Java | build module, `internal` visibility | ArchUnit test |

On an old codebase record today's violations as the baseline, block new ones, shrink the list when you touch a file.

## 5. Performance and footprint: the measured spike
Same contract, same data, same load, same CPU and memory limit. Record per candidate:

| Measure | Command |
|---|---|
| Artifact | `docker buildx imagetools inspect --raw IMG@DIGEST` of one platform, sum the layer sizes |
| Start, memory | process start to first 200, median of 20; RSS idle and after load, under the production limit |
| CPU, latency | CPU seconds per request, not only requests per second; p50 and p99 with the real database behind it |
| Agent cost | seconds from edit to first compile error; tokens and turns to pass one hidden contract test, 5+ runs |

Reference run: one endpoint parsing and summing a 20-line JSON order, 200,000 requests, 32 connections, Apple M5, no
container, load generator on the same host, 2 runs [SRC-STK-019]. Orders of magnitude only.

| | start | RSS idle / loaded | CPU s per 200k |
|---|---|---|---|
| Node 26.15 | 71 to 77 ms | 52 / 75 MB | 3.1 to 3.7 |
| Bun 1.4.5 | 16 to 21 ms | 25 / 63 MB | 3.1 to 3.2 |
| Go 1.27 net/http | 8 ms | 11 / 22 MB | 6.5 to 6.7 |
| Rust 1.100 axum | 5 to 6 ms | 2.8 / 6.3 MB | 3.9 to 4.0 |

- Compiled languages win memory and start by a wide margin, but Go used the most CPU for this small JSON work.
  Binaries: Go 6.3 MB with no modules, Rust 1.1 MB with about 50 crates.
- Base image, compressed amd64, from the registry [SRC-STK-013]: distroless `static` 0.9 MB, `cc` 10.7, `python3` 22.6,
  `nodejs26` 61.5, `java25` 73.3; `python:3.14-slim` 43.8, `node:26-slim` 87.2, `node:26` 447.
- Static Go or musl Rust goes on distroless `static:nonroot`, not `scratch`: it adds CA certificates, tzdata and
  `/tmp` for under 1 MB (verified) [SRC-STK-013]. glibc Rust: `cc`. No shell means `ENTRYPOINT` in vector form and a
  health check the binary itself answers.
- Multi-arch: cross-compile in a `--platform=$BUILDPLATFORM` stage or use native nodes, not QEMU [SRC-STK-020].
- Pin the base by digest and let the update bot move it, or the pin freezes its CVEs.
- Worth a change: a missed budget, a smaller instance size, a user-visible wait gone. 40 MB of cached image is not.

## 6. When a rewrite in Rust or Go pays (2026 cases, self-reported by companies that sell coding agents)
| Case | Result | What it took |
|---|---|---|
| Anthropic Messages API, Python to Rust [SRC-STK-011] | about 70% less CPU per request, 20% lower median time to first token | first version in a week; parity on live shadow traffic took months |
| OpenAI Habitat, Python to Rust [SRC-STK-021] | 6x CPU, 15x memory efficiency | 2 engineers, one quarter, after deferring it for a year |
| GitHub Copilot runtime, TypeScript to Rust [SRC-STK-008] | added memory 1,383 to 247 MB, 126 MB in-process | about 430,000 lines, 120,000 USD of tokens plus about three weeks of the lead engineer and team help |

**Worth it when all five hold:**
1. A profile shows the runtime itself (interpreter, GC, serialization, process per client) dominates CPU or memory,
   not queries, network, or an algorithm.
2. The cheap fixes are done and measured: query, cache, batching, algorithm, runtime upgrade, native library.
3. Saving per month times expected lifetime exceeds port, verification, and running two versions; or a hard limit
   (device memory, embedding, start time) cannot be met otherwise.
4. An oracle exists that the port cannot edit: black-box contract tests outside the old language, or shadow traffic.
   Anthropic's port passed 98% of tests while a quarter of live inputs matched, and over 100 ported assertions had
   been weakened [SRC-STK-011].
5. Behavior is stable enough to translate first and redesign later [SRC-STK-008].
- **Not worth it when** the service waits on a database or a model, runs a handful of instances, still looks for its
product fit, or the reason is style, safety folklore, or "agents make it free". Generation is cheap now; proof is not.
- **How:** protect the oracle in its own path with its own approval, then replace in place, one component per PR,
deleting the old one. Cut at coarse seams: calling a Rust parser from Python per token saved only 8 to 10% CPU and
added three crossings per token [SRC-STK-011]. Test what compilers miss: integer or float on the wire, empty string or
missing value, JSON escaping, time zone, cancellation, ordering [SRC-STK-008] [SRC-STK-011].

## 7. Dependency policy
- Order: delete, platform, standard library, a few own lines with tests, installed package, new package. Agents make
  small helpers cheap to own [SRC-STK-010]; never own crypto, auth, hostile-input parsers, or time zones.
- On an advisory ask "can this go?" before "which version?", then whether the vulnerable code is reached; `govulncheck`
  reports only called functions (verified) [SRC-STK-022].
- Judge a package by maintainers, release activity, transitive count, install scripts, advisories; age alone says nothing.
- Cooldown is now native: pnpm waits 1 day by default (`minimumReleaseAge`) [SRC-STK-023]; Cargo 1.100+ has
  `registry.global-min-publish-age`, default off [SRC-STK-024]; uv takes `exclude-newer = "7 days"` [SRC-STK-025]. Set
  the same number everywhere; only a named security fix skips it.
- Exposure differs by ecosystem: Go runs no code at fetch and locks through `go.mod` (verified) [SRC-STK-026]; npm
  needs the script allowlist; Rust runs `build.rs` and proc macros at build time.
- Count is a ratchet: CI prints direct and transitive totals; the PR explains an increase.

## 8. Traps
| Old habit | Now |
|---|---|
| "Typed languages make agents succeed more" | Not measurable, and they ran `tsc` in 1 of 10 runs: name it in AGENTS.md, gate it in CI [SRC-STK-004] |
| "tsc is too slow for every edit" | TypeScript 7 is about 8 to 12x faster on full builds [SRC-STK-027] |
| `automaxprocs` in Go containers | Built in since Go 1.25; needs `go 1.25` or later in `go.mod` [SRC-STK-028] |
| Scanner is green, so no CVEs | pnpm's lockfile can hold two documents; a scanner that reads only the first reports no dependencies [SRC-STK-023] |
| Alpine for a small Node image | 63 MB against 61.5 for distroless, and musl instead of glibc |

## 9. Checks at the moment of change, fastest first
1. Compile: `tsc --noEmit`, `go vet ./...`, `cargo check`, `ty check` or the repository's checker
2. The boundary tool from section 4, then contract tests of the module, then the whole deployable
3. `osv-scanner scan source -r .`; Go also `govulncheck ./...`; Rust also `cargo deny check`
4. `osv-scanner scan image IMG`, size against the last release, start and RSS under the production limit
- Prove a boundary check once: add a forbidden import, see it fail, remove it.

## 10. Fit
- Local conventions win; without a measured limit this never reopens a working stack. Phase changes scope, never tests or advisories.
- Weak evidence: the language studies use small tasks or public repositories, and models change within months. Rerun
  the agent-cost row when a choice hangs on it.
- Left out: frontend frameworks and language idiom (own references); hiring, not researched here;
  Zig, Gleam, MoonBit, and agent-first languages, which library fit rules out for products today (judgment call).
