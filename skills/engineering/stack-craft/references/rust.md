# Rust: services and CLIs

Scope: one binary with axum, tokio and SQLite, or a CLI. Marks: verified (read at the source or run in a probe on
2026-12-30), supported (source says so, not reproduced), context-dependent, hypothesis.

## Intent

- For: Predictable memory and latency, with whole classes of defects refused by the compiler.
- Use when: many instances per host, embedding in other processes, hostile input, no pauses allowed.
- Not when: the problem is still being discovered, or the service mostly waits for a database.
- You pay with: slower builds and more tokens per change.
- Reopen the choice when: change speed suffers and no budget needs it any more.

## 1. Versions checked (2026-12-30)

- Rust 1.101.0 (2026-12-24), edition 2024 (since 1.85) [SRC-RS-001] [SRC-RS-006]
- tokio 1.55.1 (2026-12-27); LTS lines 1.51.x to March 2027 and 1.53.x to September 2027 [SRC-RS-010]
- axum 0.8.9 (2026-04-14), 0.9 unreleased; tower-http 0.7.1; tokio-util 0.7.20 [SRC-RS-014] [SRC-RS-030]
- rusqlite 0.44.0 (bundles SQLite 3.55.0); sqlx 0.9.1 [SRC-RS-016] [SRC-RS-030]
- cargo-deny 0.22.3, cargo-audit 0.23.0, cargo-nextest 0.9.155, insta 1.49.0, proptest 1.12.0,
  cargo-mutants 27.1.0, thiserror 2.0.27, anyhow 1.0.105, jiff 1.1.1 [SRC-RS-030]

## 2. Defaults

Toolchain and dependencies
- Pin the exact toolchain and set `rust-version`: point releases 1.97.1, 1.98.1 and 1.99.1 each fixed a miscompilation,
  so take point releases quickly (verified) [SRC-RS-001]. Control: pinned toolchain file plus the update bot.
- Cooldown in Cargo itself (1.100+): `.cargo/config.toml` with `[registry] global-min-publish-age = "7 days"`. The
  resolver skips younger versions, transitive ones too (verified, probed) [SRC-RS-002] [SRC-RS-031]. An update bot's own
  age rule can miss a whole-lockfile refresh; this one covers it. Builds with `--locked` accept a young locked version, but a
  plain `cargo update` takes it back out, a fresh security fix included. Keep the wait equal to the bot's, and in Renovate set
  `toolSettings.minimumReleaseAgeExcludeSecurityUpdates`, or cargo refuses the bot's young security fixes.
  Urgent fix: `CARGO_RESOLVER_INCOMPATIBLE_PUBLISH_AGE=allow cargo update <crate> --precise <version>`.
- `[lints.cargo] unused_dependencies = "deny"` (1.100+) replaces most of cargo-machete and cargo-udeps, but it does not
  check dev-dependencies (verified, probed) [SRC-RS-003] [SRC-RS-031].
- cargo-deny, with `unsound = "all"`: the default `workspace` fails only for direct dependencies, so an unsound transitive
  crate passes silently. `unmaintained` has the same default; keep that one if noise outweighs value (verified)
  [SRC-RS-018]. Give each ignore a `reason` and an `expiry`. cargo-audit adds nothing on top for the lockfile
  (judgment: both read RustSec).
- Dates: `jiff` or `time`; `chrono` is unmaintained since RUSTSEC-2026-0543 (verified) [SRC-RS-019].

Lints (in `Cargo.toml`, not in flags)
- `unsafe_code = "forbid"` where the crate needs none. Otherwise `clippy::undocumented_unsafe_blocks = "deny"` and Miri on
  that crate (verified that both exist) [SRC-RS-008] [SRC-RS-021].
- Pedantic as a group with priority -1 plus named opt-outs; pick from `restriction` one by one, never the group
  (verified) [SRC-RS-007]. Worth picking: `unwrap_used` (tests exempt through `clippy.toml`), `let_underscore_must_use`,
  `allow_attributes_without_reason` (context-dependent) [SRC-RS-008] [SRC-RS-009].
- Override with `#[expect(lint, reason = "...")]`: it warns once the reason is gone (supported) [SRC-RS-009].
- `CARGO_BUILD_WARNINGS=deny` in CI (1.97+) instead of `RUSTFLAGS=-Dwarnings`, which also changes flags for dependencies
  and so invalidates their cache (setting probed; cache effect supported, not measured) [SRC-RS-002] [SRC-RS-031].

Errors and types
- Domain and library code: one `thiserror` enum per boundary, variants the caller acts on; `anyhow` only where the error
  ends (main, CLI, jobs) (supported) [SRC-RS-009] [SRC-RS-030]. One `IntoResponse` impl maps errors to status codes, logs the
  source, and answers with a stable code. Control: an API test per code.
- A newtype earns its place when two values of the same primitive meet in one signature or an invariant exists; keep the
  field private and let the constructor return `Result` (supported) [SRC-RS-009] [SRC-RS-022]. Typestate only for a protocol
  where a wrong order is costly and the states are known at compile time; else an enum (judgment).
- Take `&str`, `&[T]`, `impl AsRef<Path>`; return owned values. A lifetime parameter on a public struct needs a measured
  reason. `clone()` of an `Arc` or a short string is fine; clone in a hot loop needs a profile (judgment).

Async
- Any await can be the last one: a timeout, a lost `select!` branch or `abort` drops the future there. `read_exact`,
  `write_all` and `Mutex::lock` are not cancel safe; `mpsc::recv` is (verified) [SRC-RS-011]. Keep multi-step state
  changes in one transaction or in a spawned task that owns them.
- `spawn_blocking` cannot be aborted once it runs: after a request timeout the write still commits (verified, probed)
  [SRC-RS-012] [SRC-RS-031]. So a timed-out write is "unknown", not "failed": give writes an idempotency key.
- The blocking pool defaults to 512 threads and then queues (verified) [SRC-RS-013]. Bound CPU work with a `Semaphore`;
  long-lived loops get `std::thread` [SRC-RS-012].
- `std::sync::Mutex` for short sections without await, tokio's only when the guard must live across an await (verified)
  [SRC-RS-013]. Control: `clippy::await_holding_lock`, on by default [SRC-RS-008].
- Shutdown: signal, cancel a `CancellationToken`, stop accepting, wait on a `TaskTracker` under a deadline, checkpoint, exit
  (verified) [SRC-RS-015]. `with_graceful_shutdown` waits for open connections, so SSE and WebSocket handlers must watch
  the token. Dropping the runtime waits without limit for started blocking work; `shutdown_timeout` caps it (verified)
  [SRC-RS-012]. Control: a test that keeps a stream open, sends the signal and asserts exit within the deadline.
- No bare `tokio::spawn` for work that matters: its panic and error vanish with the handle. Track it and log the result.
  Control: `tokio::spawn` under `disallowed-methods` in `clippy.toml`, denied in the server module, and
  `#[expect(clippy::disallowed_methods, reason = "...")]` for each task that may be cut off.
- Look for "marker stored first, work spawned after": a stop in between makes the loss permanent. Store the marker last, or
  wait for the work at shutdown.

axum and SQLite
- Set limits yourself: `DefaultBodyLimit` (2 MB default, only for extractors built on `Bytes`), and
  `TimeoutLayer::with_status_code` on non-streaming routes (verified) [SRC-RS-014] [SRC-RS-030].
- rusqlite for one SQLite file with your own SQL; sqlx when you want queries checked at compile time or use Postgres
  (context-dependent) [SRC-RS-016] [SRC-RS-030]. SQLite calls block in both designs; rusqlite makes that visible.
- One writer connection behind a mutex, a few read-only ones, all inside `spawn_blocking`. Writes start with
  `TransactionBehavior::Immediate`: a deferred transaction that reads first can fail with SQLITE_BUSY on upgrade, and
  waiting cannot fix that (verified) [SRC-RS-017]. Control: put `read` and `write` in one module, ban
  `rusqlite::Connection::open` elsewhere through `disallowed-methods` in `clippy.toml` [SRC-RS-008].
- Set `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout` per connection. Need SQLite 3.51.3 or later (or backports 3.50.7,
  3.44.6): earlier versions carry the WAL-reset corruption bug with two or more connections (verified) [SRC-RS-017].
  With `bundled` the crate version decides it. A reader that never ends stops the WAL from being reset (verified).

## 3. Traps: before -> now

- `/:id` and `/*rest` routes -> `/{id}` and `/{*rest}`; the old form panics at startup (verified) [SRC-RS-014].
- `#[async_trait]` by reflex -> native `async fn` in traits; the macro only where you need `dyn`.
- `once_cell`, `lazy_static` -> `std::sync::LazyLock`; `matches!` in asserts -> `assert_matches!` (1.96) [SRC-RS-001].
- `impl Trait + '_` or the `Captures` trick -> edition 2024 captures all lifetimes; narrow with `use<..>` (verified)
  [SRC-RS-006]. `if let` and tail-expression temporaries now drop earlier, so a lock guard lives shorter than in old
  examples: re-read code moved from edition 2021 (verified) [SRC-RS-006].
- `let _ = fallible();` -> handle or log it. `let _ = guard;` drops at once; name it `_guard`.
- tokio `full` implies `parking_lot` -> no longer since 1.55; and list only the features you use (verified) [SRC-RS-010].
- `CARGO_INCREMENTAL=0` in CI -> default under `CI` since 1.99 (verified) [SRC-RS-001].
- Configuring lld by hand on x86-64 Linux -> default since 1.90 (verified) [SRC-RS-005].

## 4. Performance and footprint

- Binary: `ls -l target/release/<bin>`, `cargo tree -e features`, `cargo tree -d`. Order of levers: drop features and crates,
  `strip = true`, `lto = "thin"`, then try `codegen-units = 1` and `lto = "fat"`. `opt-level = "z"` is not always smaller than
  "s" and costs speed: measure both (supported) [SRC-RS-020]. Act on 10 percent or more (judgment).
- Do not set `panic = "abort"` in a server for size: one handler bug then ends every connection (behavior change stated by
  the source; the advice is judgment) [SRC-RS-020].
- Compile time: `cargo build --timings`. `[profile.dev] debug = "line-tables-only"` and `debug = false` for dependencies is
  Cargo's own advice (verified) [SRC-RS-004]. Cranelift still needs nightly there. Splitting a crate pays when one crate
  dominates the timings.
- Memory: RSS under load, not at idle. mimalloc: Microsoft reports up to 25 percent on allocating paths (supported)
  [SRC-RS-009]; with musl test it first, on glibc only after a measurement.
- Image: `distroless/cc` for a glibc build, `distroless/static` (about 2 MiB) for a static musl build (verified)
  [SRC-RS-023]. Cache dependencies with cargo-chef; build stage glibc must not be newer than the runtime's.
- Latency: p99 with a writer active, because the single SQLite writer is the first queue. Then a flame graph.

## 5. Checks, fastest first

1. `cargo fmt --check` and `cargo check --all-targets --locked` (reports unused dependencies too)
2. `CARGO_BUILD_WARNINGS=deny cargo clippy --all-targets --locked`
3. `cargo nextest run --locked`, plus `cargo test --doc`: nextest runs no doctests (verified) [SRC-RS-024]
4. `cargo insta test --unreferenced=reject` when snapshots changed; review each diff, never accept in bulk [SRC-RS-025]
5. `cargo deny check`; on a schedule as well, since advisories arrive without a commit
6. For parsers, codecs and state machines: `proptest`, with its regression files committed [SRC-RS-026]
7. For unsafe code: `MIRIFLAGS="-Zmiri-many-seeds=0..16" cargo +nightly miri test`; it does not catch every violation [SRC-RS-021]
8. Now and then: `cargo mutants --in-diff <diff>` to see whether the tests notice a change [SRC-RS-027]

## 6. Fit

- Not Rust: a script glued to other commands, a UI, or a problem still being discovered where compile time slows the loop.
  Choose it for a long-running small service, a CLI people install, or parsing hostile input.
- Early phase: `anyhow` everywhere and `clone()` freely are fine. Tests, limits, `Immediate` and cancellation rules are not
  optional at any phase. Newtypes, workspace splits and allocator work follow evidence.
- An existing service keeps its error type, pool design and time crate until a measured or security reason appears.
- Left out: embedded, FFI, macros, custom allocators (stable since 1.100, no use here), io_uring, other web frameworks.
- Open: no independent benchmark was found that settles rusqlite against sqlx for one small file (hypothesis: the write
  pattern matters more than the crate).
