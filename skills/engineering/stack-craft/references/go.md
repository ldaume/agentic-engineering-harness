# Go: small services and CLIs

Scope: one binary, few dependencies. No Go codebase of ours was measured; read this as defaults for a new one. Marks:
verified (read at the source or run in a probe on 2026-12-30), supported, context-dependent, hypothesis.

## Intent

- For: A small network service or CLI that compiles in seconds, ships as one file, and reads the same everywhere.
- Use when: infrastructure tools, glue between services, many concurrent connections.
- Not when: a web product already lives in TypeScript, or invariants must sit in the type system.
- You pay with: weaker types, a garbage collector, and one more language to operate.
- Reopen the choice when: a third language that only one small service still justifies.

## 1. Versions checked (2026-12-30)

- Go 1.27.5 (2026-12-08, security fixes in net/http and encoding/json); 1.26.12 is the other supported line [SRC-GO-001]
- govulncheck (x/vuln) 1.11.0, golangci-lint 2.16.0, staticcheck 0.8.2, x/sync 0.25.0 [SRC-GO-015]
- SQLite drivers: modernc.org/sqlite 1.64.0 (no cgo), mattn/go-sqlite3 1.14.55 (cgo) [SRC-GO-015]

## 2. Defaults

Module and toolchain
- A major release is supported until two newer ones exist, so upgrade twice a year; patch releases often carry security fixes
  (verified) [SRC-GO-001]. `go mod init` writes the previous minor as `go` version: raise it on purpose for a program,
  because it also selects runtime behavior (verified) [SRC-GO-003].
- After each toolchain upgrade run `go fix ./...` on a clean tree; since 1.26 it holds the modernizers (verified)
  [SRC-GO-003] [SRC-GO-005]. Control: CI runs `go fix -diff ./...` and expects no output.
- Standard library first: `net/http` routing with methods and wildcards, `log/slog`, `encoding/json`, `testing`, and since 1.27
  `uuid`. A web framework needs a reason (judgment) [SRC-GO-002].
- Every build is locked by `go.mod` and checked by `go.sum` (verified) [SRC-GO-012]. The Go module reference names no
  release cooldown, so keep that rule in the update bot.

Errors
- Add context, wrap with `%w` only when callers may depend on the cause; `%v` keeps an implementation detail private
  (verified) [SRC-GO-006]. Handle or return, never log and return.
- `errors.AsType[*MyErr]` (1.26) instead of `errors.As` with a target variable (verified) [SRC-GO-003]. Control: the
  `errorlint` linter.

Context and goroutines
- `ctx context.Context` is the first parameter of anything that waits; do not store it in a struct (verified) [SRC-GO-007].
  Every outbound call has a deadline.
- Write synchronous functions; the caller adds concurrency (verified) [SRC-GO-008]. Whoever starts a goroutine knows how
  it ends. Use `errgroup.WithContext` plus `SetLimit` for bounded fan-out, `sync.WaitGroup.Go` (1.25) when no error comes back
  (verified) [SRC-GO-004] [SRC-GO-013].
- The classic leak: first error returns early while the others block on an unbuffered channel. Buffer it to the number of
  senders or cancel and wait. Control: `testing/synctest` reports it as a deadlock, probed [SRC-GO-016]; in a running
  service the `goroutineleak` profile (1.27) finds many, but not leaks reachable from globals (verified) [SRC-GO-002].

HTTP service
- `http.ListenAndServe` has no timeouts. Build `http.Server` with `ReadHeaderTimeout`, `IdleTimeout`, and per-route limits;
  wrap bodies in `MaxBytesHandler` (verified) [SRC-GO-009]. Own `http.Client` with a timeout, never the default one.
- Cookie-authenticated routes: `http.CrossOriginProtection` (1.25) instead of a token library (verified) [SRC-GO-004].
- Shutdown: `signal.NotifyContext`, then `srv.Shutdown(ctx)` with a fresh context and a deadline. It does not end hijacked
  connections such as WebSockets; tell those yourself (supported) [SRC-GO-009].
- Files below a directory with outside names: `os.OpenRoot`, which refuses paths and symlinks that leave it (verified)
  [SRC-GO-010].
- JSON at a trust boundary: `encoding/json/v2` (1.27) rejects duplicate names and invalid UTF-8 by default; v1 keeps its old
  behavior although v2 now powers it (verified) [SRC-GO-002]. Unknown fields need an explicit option in either.

Logs
- `slog` with a JSON handler, `InfoContext` where a context exists, attributes instead of formatted text. Types that hold a
  secret implement `LogValuer` (verified) [SRC-GO-011]. Control: the `sloglint` linter and a test that logs the type.

Interfaces
- Define them where they are used, with the methods used there; return concrete types; none only for mocking (verified)
  [SRC-GO-008]. Generic methods exist since 1.27 but cannot satisfy an interface (verified) [SRC-GO-002].

## 3. Traps: before -> now

- `x := x` in loops -> needless since 1.22; `for i := range n` works (verified) [SRC-GO-010].
- `for i := 0; i < b.N; i++` -> `for b.Loop()` (1.24); `context.Background()` in tests -> `t.Context()` (1.24) [SRC-GO-010].
- `time.Sleep` in tests -> `synctest.Test` with a fake clock. Mutex waits and real network I/O do not count as blocked there;
  use `httptest.NewTestServer` with its in-memory network (1.27) (verified) [SRC-GO-002] [SRC-GO-014].
- `tools.go` with blank imports -> `go get -tool` and `go tool` (1.24) [SRC-GO-010]. Exception: golangci-lint asks for its
  released binary and warns against tool directives (verified) [SRC-GO-017].
- `automaxprocs` -> remove it: since 1.25 GOMAXPROCS follows the cgroup CPU limit on Linux and tracks changes. It reads the
  limit, not the CPU request (verified) [SRC-GO-004].
- `ptr(v)` helpers -> `new(v)` (1.26); `omitempty` on structs and times -> `omitzero` (1.24) (verified) [SRC-GO-003] [SRC-GO-010].
- `fmt.Sprintf("%s:%d", host, port)` -> `net.JoinHostPort`; vet reports it (verified) [SRC-GO-004].
- Using a result before checking `err` -> panics since 1.25 where older compilers hid it (verified) [SRC-GO-004].
- `GODEBUG=asynctimerchan`, `tls10server`, `tlsrsakex` -> removed in 1.27; an old value fails the build (verified)
  [SRC-GO-002].
- golangci-lint v1 configuration -> v2 format: `linters.default: standard` is errcheck, govet, ineffassign, staticcheck,
  unused (verified) [SRC-GO-017].

## 4. Performance and footprint

- Static binary: `CGO_ENABLED=0 go build -trimpath -ldflags="-s -w"`. Probe with a minimal `net/http` and `slog` server for
  linux/amd64: 9.9 MB plain, 6.7 MB stripped (verified) [SRC-GO-016]. Runtime image `distroless/static`, nonroot; it brings CA
  certificates and time zones, which `scratch` does not (supported) [SRC-GO-018].
- cgo decides the image: `mattn/go-sqlite3` needs a C toolchain and libc, `modernc.org/sqlite` keeps the static build. Compare
  both on your own queries first (context-dependent) [SRC-GO-015].
- Garbage collector: leave `GOGC` alone. In a container with a fixed limit set `GOMEMLIMIT` to 90 to 95 percent of it. Not
  with `GOGC=off` when the memory is shared, and it is a soft limit (verified) [SRC-GO-019]. Green Tea is the default since
  1.26, with 10 to 40 percent less collector overhead in heavy use (supported, vendor numbers) [SRC-GO-003].
- Measure before tuning: `go test -bench . -count 10` with `benchstat`; `pprof` for CPU and heap. Act when the difference is
  significant and the path matters, not on one run.

## 5. Checks, fastest first

1. `gofmt -l .` and `go vet ./...`
2. `go test ./...`, then `go test -race ./...`. The race detector needs cgo, costs 2 to 20 times the time and 5 to 10
   times the memory (verified) [SRC-GO-020]: run it in CI on the concurrent packages at least.
3. `golangci-lint run` with `standard` plus `errorlint`, `bodyclose`, `noctx`, `sloglint`, `gosec` (selection is judgment)
4. `govulncheck ./...`: reports only vulnerable code you can reach. With JSON, SARIF or OpenVEX output it exits 0 even
   with findings, so gate on the text mode; calls through reflection stay invisible (verified) [SRC-GO-021]
5. `go test -fuzz=FuzzX -fuzztime=30s ./pkg` for parsers; commit what lands in `testdata/fuzz`. Without `-fuzz` the corpus runs as
   ordinary tests (verified) [SRC-GO-022]
6. `go mod tidy -diff` and `go fix -diff ./...`

## 6. Fit

- Good for a small network service, a CLI, or glue around cloud APIs that must compile fast and ship as one file.
  Prefer Rust when memory ceilings, invariants in types or hostile binary input dominate; prefer the language the codebase
  already has when neither argument is measured. A third language costs CI, updates and review skill.
- Early phase: skip interfaces, benchmarks and extra linters. Timeouts, body limits, `-race` on concurrent code and
  govulncheck stay from the first slice.
- Left out: frameworks, gRPC, ORMs, generics design, assembly and SIMD, Kubernetes operators.
- Open: json/v2 left its experiment only in August 2026 and got security fixes in 1.27.5 (verified) [SRC-GO-001]; behavior
  under hostile input has little public track record.
