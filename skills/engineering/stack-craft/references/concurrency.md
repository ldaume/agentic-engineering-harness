# Concurrency: parallel work inside one process or one machine

For an agent that knows the primitives. Labels: verified (primary source read, or run here), supported, context-dependent, hypothesis. "Lab" is our own run of 2026-12-30 on a shared 10-core Apple silicon laptop, at most 6 workers, short runs [SRC-CON-001]: read ratios, not absolute numbers. Work that must survive the process belongs to the `services` reference. The basics stay in rust (Async), go (Context and goroutines), swift and kotlin (Concurrency, Coroutines), python (free threading) and sql (Transactions and concurrency).

## Intent

- For: Finish independent work sooner, or keep one thread responsive, without changing the result.
- Use when: a measurement shows waiting that can overlap, or CPU work that is large, divisible and misses a budget.
- Not when: the steps depend on each other, the limit is a database or a remote service, or batching removes the work.
- You pay with: nondeterministic order, partial failure, cancellation paths, memory per worker, harder tests.
- Reopen the choice when: throughput stays flat while p99 grows, or a batch or index makes the serial version fast enough.

## 1. Versions checked (2026-12-30)

- Node docs 26.15.1 (lab 26.15.1), bun lab 1.4.5, deno lab 2.9.6 [SRC-CON-002] [SRC-CON-001]
- Python 3.15.3, anyio 4.17.0 [SRC-CON-010] [SRC-CON-013]; Go 1.27.5, x/sync 0.25.0 [SRC-CON-018]
- tokio 1.55.1, rayon 1.12.0, loom 0.7.3, shuttle 0.9.12 [SRC-CON-015] [SRC-CON-016] [SRC-CON-017] [SRC-CON-040]
- PostgreSQL 19 docs [SRC-CON-023]; piscina 5.4.0, p-limit 7.3.3, fast-check 5.0.1 [SRC-CON-049]

## 2. Decide first

1. **Remove the work.** One query for N ids, one call with many paths, a cache for equal requests. N parallel round trips are still N round trips (judgment). Control: a test that counts queries or calls.
2. **Waiting or computing?** Compare CPU time with wall time. CPU near zero is waiting: overlap it. CPU near wall is computing: async changes nothing. Lab: 16 CPU tasks in `asyncio.TaskGroup` took 1240 ms, serial 1236 ms (verified).
3. **Cap the hope.** Amdahl: with 20 percent serial work four cores give at most 2.5x. Beyond that, contention flattens the curve and coordination between workers bends it down (verified) [SRC-CON-009].
4. **Check the grain.** Below about 100 microseconds of work per task, starting or messaging costs more than it saves (lab: 1,000 square roots 1 us serial, 48 us on four new threads; break-even near 50 us of work).

| Form | Problem it solves | Ends where | Costs | Signal: up, or back down |
|---|---|---|---|---|
| Async, one thread | many waits | a step computes too long | code split at awaits | loop delay p99 over budget: move that step out |
| Bounded fan-out | N independent waits | the other side's capacity | a limit, partial failure | raise while throughput grows; p99 up and throughput flat: go back |
| Worker pool | CPU work that blocks a loop | cores, copy cost | memory per worker, messages | queue wait grows and cores are free: add; copy over 10 percent of the task: transfer or go back |
| Data parallelism | one large divisible computation | memory bandwidth, serial part | reduction order | speedup below half the cores: larger chunks or fewer threads |
| SIMD | the same arithmetic on dense arrays | branches, pointer chasing | unsafe or per-target code | profile shows one tight loop; no gain after layout change: leave it |
| GPU (WebGPU) | huge uniform arithmetic | transfer, availability | second code path, shaders | CPU SIMD version misses the budget; upload dominates: back |
| Other process | crashes, leaks and hard kills stay contained (no sandbox by itself) | serialization | start time, memory | one task can kill or leak; no isolation need: threads |
| Queue | work outlives the request or needs retry | - | delivery semantics, operations | lost work on restart: see `services` |

The thresholds in the last column are judgment. SIMD: let the compiler vectorize a plain slice loop first. WebGPU is not Baseline (verified) [SRC-CON-006], so it always needs a CPU fallback.

## 3. Rules for every stack

1. **Every fan-out has a limit, and the limit belongs to the resource**, not to the call site: two callers with 32 each are 64. Lab against a server with 32 slots, 10 ms each: 8 in flight 660/s, 32 2,430/s, 64 2,985/s, 120 2,965/s with p99 45 instead of 24 ms. 8,000 at once: 228 of 8,000 succeeded, the rest got connection resets, here from the listen backlog of 128 (verified). Control: a test with a fake that records peak concurrency; ban a bare `Promise.all(xs.map(async` on unbounded input.
2. **A socket limit is not a work limit.** With the client capped at 32 sockets but 8,000 promises started, 5,636 requests hit their 1 s timeout while waiting in line (verified, lab). Start the clock when work starts; keep a separate overall deadline.
3. **Bound the queue too.** Every channel, queue and pool backlog has a maximum and a defined answer when full: wait, reject or drop. Python's `asyncio.Queue()` is infinite by default (verified) [SRC-CON-051]. Control: a load test with a memory ceiling.
4. **Children end before the parent returns.** The first error cancels siblings, and the parent waits for them. Report one cause and keep the rest. Choose on purpose: all or nothing, or a result per item.
5. **Cancellation is cooperative.** Compute loops check it; threads and blocking calls do not stop. A timed-out write is "unknown": make it idempotent. Control: a test that cancels at each await and then checks invariants.
6. **Atomic access is not an atomic decision.** Read, decide, write across an await, an actor hop or two atomics loses updates without any data race. Lab: two withdrawals of 80 from 100 both succeeded in plain JS on one thread, in a Swift actor and with Go atomics (verified). Fix: one atomic step (`UPDATE ... WHERE`, compare-and-swap, reserve before the await) or a lock around the decision.
7. **Store results by input index**, not by arrival. Floating-point sums change with the split (lab: differs in the 15th digit), so use fixed chunks or compare with a tolerance (verified). Give each task its own random seed.
8. **Partial results are idempotent**: a stable key per item, checkpoint after the effect, a rerun skips what is done.
9. **One lock at a time**, else one global order. Never hold a lock or a pooled connection while waiting for another of the same kind. Safe pool size is `threads * (connections per task - 1) + 1` (supported) [SRC-CON-025].

## 4. Per stack

### TypeScript on Node, Bun, Deno

- **`Promise.all` does not stop the others.** Lab, all three runtimes: after the first rejection the three siblings still ran to the end (verified). `allSettled` is for independent items, and its result must be read: an ignored rejection is a silent failure. Default for a list (lab-tested on all three; `p-limit` only limits, it does not cancel by itself):

```ts
export async function mapLimit<T, R>(items: readonly T[], limit: number, outer: AbortSignal,
  fn: (item: T, signal: AbortSignal) => Promise<R>): Promise<R[]> {
  if (!Number.isInteger(limit) || limit < 1) throw new RangeError("limit must be a positive integer")
  const stop = new AbortController(), signal = AbortSignal.any([outer, stop.signal])
  const out = new Array<R>(items.length); let next = 0
  const lane = async () => { while (next < items.length) {
    signal.throwIfAborted(); const i = next++; out[i] = await fn(items[i]!, signal) } }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, () =>
    lane().catch(e => { stop.abort(e) }))) // every lane has ended here
  signal.throwIfAborted(); return out // throws the first error
}
```

- `fn` must pass the signal on (`fetch`, timers, `pipeline`), else the parent waits for it. Combine with `AbortSignal.timeout`.
- Permits, locks and workers: `using permit = await sem.acquire()` releases on throw (verified, lab, all three). `await using worker = new Worker(...)` terminates it (Node 24.2+) (verified) [SRC-CON-002].
- CPU work: a fixed worker pool. Lab, 64 tasks of 80 ms: loop 5.2 s and blocked, pool of 4 1.4 s, pool of 6 1.0 s, loop free. For 64 tasks of 0.1 ms a new worker each took 110 ms against 6 ms on the loop (verified). Node says the same: pool, and no workers for I/O [SRC-CON-002].
- `piscina` when you need abort and `maxQueue`; aborting a running task stops its thread. Its default maximum is 1.5 times the available parallelism: set it yourself (verified) [SRC-CON-007]. Bun calls `Worker` experimental, termination above all, and ignores `resourceLimits` (verified) [SRC-CON-048] [SRC-CON-005].
- Message cost, lab: 200,000 small objects blocked the sender 20 ms and took 54 ms; a 50 MB buffer 3.6 ms copied, 0.07 ms transferred. Send transferable buffers or a file path, not object graphs (verified).
- `SharedArrayBuffer` with `Atomics` only for a counter, flag or ring buffer measured as needed. In-process `locks` in Node is experimental (verified) [SRC-CON-002].
- **The hidden pool:** file system, `dns.lookup`, zlib and async crypto share 4 libuv threads. Lab: four `pbkdf2` made one `fs.stat` wait 284 ms instead of 0.6; with `UV_THREADPOOL_SIZE=8` 0.4 ms (verified) [SRC-CON-035]. Bun and Deno did not show it.
- Streams: `pipeline` with a signal, never bare `pipe` or ignored `write()` results. `readable.map(fn, { concurrency })` is bounded, default 1 [SRC-CON-004].
- **Signal: event-loop delay.** `monitorEventLoopDelay({ samplePerIteration: true })` (26.5+). The default timer mode missed a 500 ms block that came right after `enable()` or `reset()` and reported 12 ms (verified, lab), so a scrape that resets can hide it. Do not compare the two modes [SRC-CON-003]. In Bun `eventLoopUtilization()` always returns zeros (verified) [SRC-CON-005].
- Context: `AsyncLocalStorage.run` for request id and tenant; `withScope` is experimental, the TC39 proposal is stage 2 (verified) [SRC-CON-034] [SRC-CON-050]. Context does not cross a worker message; send it.

### Browser, Vue, React, Astro

- Tasks over 50 ms block input. Yield about every 50 ms, not per item, with `scheduler.yield()`; Safari lacks it, so fall back to `setTimeout`. `isInputPending` is no longer advised (verified) [SRC-CON-026].
- Yielding keeps the page responsive but takes longer in total. A computation over some 100 ms goes to a Web Worker; drawing goes there through `OffscreenCanvas` (Baseline) (verified for availability) [SRC-CON-027]. `SharedArrayBuffer` needs cross-origin isolation headers, which can break embeds (verified for the need) [SRC-CON-052].
- React: `startTransition` makes rendering interruptible, not faster or parallel; not for text inputs; wrap updates after an await again (verified) [SRC-CON-028]. In Vue render less, or yield (judgment).
- **Waterfalls first.** Start independent requests before the first await; Nuxt: one `useAsyncData` with `Promise.all` and its `signal` (verified) [SRC-CON-029]. React 19 shows the fallback before it renders suspended siblings, so start fetches above the boundary, in the loader or server component (supported) [SRC-CON-044]. Control: a test with delayed fakes asserts total time near the slowest request.
- Out-of-order answers: abort the previous request, or ignore any but the latest. Control: resolve the second before the first.
- Builds: Astro `build.concurrency` is 1 and the docs advise leaving it; cache or batch data calls first (verified) [SRC-CON-030]. Nitro prerenders with concurrency 1 by default; raise it only when pages wait on a source that can take it (verified default) [SRC-CON-045].

### Python

- `TaskGroup`, not `gather`: after the first error `gather` let three siblings finish, `TaskGroup` cancelled all (verified, lab) [SRC-CON-010]. It has no limit: add a `Semaphore`, or workers on `Queue(maxsize=n)`. 3.15 adds `TaskGroup.cancel()` for "enough found" (verified) [SRC-CON-010].
- Swallowed `CancelledError` makes `asyncio.timeout` hang; the loop holds tasks weakly, so keep a reference to `create_task` results (verified) [SRC-CON-010]. Control: `asyncio.run(main(), debug=True)` in tests logs callbacks over 100 ms [SRC-CON-011].
- CPU work on the normal build, lab with 4 workers: serial 1236 ms, threads 1193, interpreters 340, processes 350. Start plus four trivial tasks: interpreters 20 ms, processes 101 (verified). `InterpreterPoolExecutor` (3.14+) is the first try for pure Python; arguments are pickled and nothing mutable is shared. Extension modules may not support it, and it is no security boundary (verified) [SRC-CON-012] [SRC-CON-037].
- Process pools: `fork` is no default anywhere since 3.14 (`forkserver`, `spawn` on macOS and Windows), so guard `__main__` and pass state by argument (verified) [SRC-CON-036]. `map(..., buffersize=n)` (3.14+) stops it from reading the whole input; set `chunksize` for tiny tasks (processes only) (verified) [SRC-CON-012].
- Free-threaded build: built-in containers lock themselves, shared iterators are not safe; use explicit locks (verified) [SRC-CON-014].
- anyio when a library must run on trio too, or you need cancel scopes that keep cancelling (level instead of once) (verified) [SRC-CON-013].

### Rust

- CPU work beside tokio: rayon pool, result back through a `oneshot`; or `spawn_blocking` behind a semaphore (verified) [SRC-CON-015] [SRC-CON-047]. Never call rayon directly in an async handler: it blocks that runtime thread.
- One-off split over borrowed data: `std::thread::scope`, no dependency; rayon when chunks are uneven or the pattern repeats. Its iterators rule out data races, not logic races or order effects (verified) [SRC-CON-016].
- `JoinSet` aborts its tasks on drop and returns in completion order: carry the index. It has no limit; use a semaphore or `buffer_unordered` (verified for the first two) [SRC-CON-046]. Use bounded `mpsc`; `unbounded_channel` needs a written reason.
- Shared counters: count locally, merge once. Lab, 5 million increments on 4 threads: mutex 46 to 58 ms, one atomic 38 to 44, neighboring atomics 51 to 58, padded to 128 bytes 2.1; a single thread 8 (verified). So four contending threads were slower than one, and false sharing cost as much as a lock.
- `Relaxed` for counters only; publishing data needs release and acquire. Own lock-free code only with a loom test.

### Go, Swift, Kotlin (what their references lack)

- Go: `errgroup` keeps only the first error; collect others by index with `errors.Join`. `Go` blocks at the limit, so do not start group work from inside a group task. CPU fan-out: limit `runtime.GOMAXPROCS(0)`, chunks instead of one goroutine per item. Equal concurrent reads: `singleflight` (supported) [SRC-CON-018] [SRC-CON-038].
- Swift: a task group has no width. Lab: 500 tasks ran at once; `if i >= 8 { await group.next() }` before `addTask` held 8 (verified). Long-lived accept loops: `withDiscardingTaskGroup`, else finished tasks pile up (verified) [SRC-CON-020]. Actors are reentrant: check state again after every await (verified) [SRC-CON-041]. Synchronous CPU loops: `DispatchQueue.concurrentPerform`, with at least three times as many iterations as cores (supported) [SRC-CON-021], off the main actor.
- Kotlin: `limitedParallelism(1)` is no mutex: it limits threads, not coroutines, and others enter at each suspension. Limit concurrent calls with `Semaphore.withPermit`, protect state with `Mutex` (verified) [SRC-CON-022]. Views of `Dispatchers.IO` are not capped by its 64 threads, so size one per resource (verified) [SRC-CON-042]. `coroutineScope` for all or nothing, `supervisorScope` for independent items.

### PostgreSQL and SQLite: the real ceiling

- Application parallelism ends at the pool. 200 tasks on 10 connections are 10 tasks and a queue; size the fan-out to the pool, leave room for requests, and count all instances against `max_connections` (100 by default) (verified default) [SRC-CON-023]. Pool size: sql rule 21.
- One parallel query with 4 workers may use up to 5 times the CPU and memory, and `work_mem` counts per worker. Default is 2 workers per gather, 8 worker processes per cluster (verified) [SRC-CON-023]. Good for reports, risky with many clients: set it to 0 on the request role, raise it for the report role (judgment).
- Queries that write or lock rows, and cursors, get no parallel plan (verified) [SRC-CON-024]. Check `Workers Launched` against `Workers Planned` in `EXPLAIN ANALYZE`.
- SQLite in WAL: readers scale, writers do not. Lab: reads 2,479/s with 1 process, 9,191/s with 4; writes about 101,000 to 104,000/s with 1 to 6, while the longest wait rose from 5 ms to 1.2 to 1.4 s (verified). There is one writer at a time, and the busy handler sleeps and retries instead of queueing fairly (fairness is our inference) [SRC-CON-054]. Send writes through one writer and batch them.

## 5. Traps: before -> now

- "Single-threaded, so no races" -> every await is an interleaving point (section 3, rule 6).
- "The race detector is green" -> it finds unsynchronized access only, on executed paths [SRC-CON-019]. Lab: `go test -race -count 2000` on the atomic check-then-act bug reported nothing; one forced interleaving failed at once (verified).
- `sleep` in a test to "let the other one run" -> a barrier, gate or virtual clock.
- `async` around a CPU loop -> a worker. Worker for I/O -> plain async.
- More workers than cores for CPU work -> cores minus what the loop and neighbors need; in a container read the CPU limit.
- Retry inside each parallel task -> retries multiply the load; one shared budget with jitter.

## 6. Checks at the moment of change, fastest first

1. **Forced interleaving**, one test per shared decision: two callers, a gate after the read, assert the invariant. See it fail once. In JS a deferred promise, in Go `synctest` (mutex waits do not count as blocked there) [SRC-CON-053], in SQL two connections.
2. **Order as a property**: fast-check `fc.scheduler()` resolves wrapped promises in generated orders and reports the failing one (verified) [SRC-CON-008]. Hypothesis stateful tests cover operation order, not thread timing.
3. **Fan-out contract**: peak never exceeds the limit, first error stops and awaits siblings, outer abort works, order kept. A plain `Promise.all` failed the limit and sibling tests, `mapLimit` passed all (verified, lab).
4. **Race sanitizers** on concurrent packages: `go test -race`, `swift test --sanitize=thread`, Rust ThreadSanitizer (nightly) for unsafe code or C [SRC-CON-019] [SRC-CON-039].
5. **Rust schedules**: loom explores all of them within a preemption bound (2 or 3 finds most bugs); keep models tiny. shuttle samples at random, scales further, and a pass is no proof (verified) [SRC-CON-017] [SRC-CON-040]. JVM: Lincheck for own concurrent structures [SRC-CON-043].
6. **Stress**: repeat with random delays and a printed seed; a flaky concurrency test is a finding, never a retry.
7. **Knee test**, when a limit or pool changes: 1, 2, 4, 8 and more in flight; record throughput, p99, errors, memory. Take the smallest value within about 5 percent of the best throughput (judgment). In the lab run that was 64, not 120. Commit the table beside the constant.

## 7. Several coding agents on one codebase

- Dependency-aware split, own worktrees and tested merges beat one agent by 14.7 points on library tasks, but cost more and saved little time (supported) [SRC-CON-031].
- In one example repository 4 agents reached 92.1 percent and 8 agents 44.3, because several edited the same file (one case) [SRC-CON-031].
- Two requests that need the same code changed in opposite ways: one agent with both solved 62 percent, two in parallel 16; knowing of each other hardly helped, taking turns helped more (supported) [SRC-CON-032].
- A clean merge proves little: with changed shared helpers 97 percent of built cases broke, but only 1 of 834 runs on real merged pairs (supported) [SRC-CON-033].
- So: parallel only across files and interfaces that are settled, otherwise in turn; run the full tests on the merged result.

## 8. Fit

- Early phase: a serial loop is the right first slice while it meets the budget. Limits, timeouts, cancellation and rule 6 count from the first parallel line.
- Existing code keeps its pool or limiter library; add missing cancellation there before introducing a second one.
- No new language for speed before the serial profile, the query and the grain were checked.
- Not measured here: WebGPU, SIMD, free-threaded Python, rayon, loom, Kotlin, PostgreSQL, browsers. Those statements rest on documentation.
- Left out: distributed locks, queues, actor frameworks, NUMA, lock-free design, Effect and RxJS.
- Open: how interpreters behave with common C extensions; fairness of SQLite writers outside this laptop; long-term evidence on parallel agents in real teams.
