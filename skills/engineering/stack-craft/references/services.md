# Services: runtimes, HTTP, queues, background work

For an agent that writes a backend service or a worker. Labels: verified (primary source read, or run here), supported
(one good source or vendor figure), context-dependent, hypothesis. "Lab" is our own run of 2026-12-30 on one laptop
(Bun 1.5.0, Node 26.15.1, BullMQ 6.9.10, Redis 8.12.2, PostgreSQL 17.12) [SRC-SVC-042]. `backend-craft` owns the basics (compact
payloads, schemas at the edge, stable errors), `sql` the claim query and pool size, `stack-choice` the language.

## Intent

- For: answer requests within a deadline and finish accepted work exactly as often as the business allows, even when a process dies.
- Use when: work outlives the request, calls something slow or limited, or must survive a deploy.
- Not when: the work is quick and may fail with the request (do it inline), or losing it costs nothing (fire and log).
- You pay with: duplicates, reordering and stale work become normal cases; one more thing to monitor, drain and version.
- Reopen the choice when: the oldest job's age breaks its target, recovery code outgrows the business step, or nobody uses the added system's special feature.

## 1. Versions checked (2026-12-30, registries and release pages) [SRC-SVC-041]

- Node 26.15.1 LTS, Bun 1.5.0 (2026-12-18), Deno 2.9.10 (2026-12-22); the whole Deno team joined Cloudflare in October 2026.
- hono 5.0.7 (5.0.0 on 2026-12-08; v4 gets only security fixes until the end of April 2027), @hono/node-server 2.2.0, @hono/zod-openapi 1.7.3, hono-openapi 1.7.0, fastify 5.12.10 (6 is rc), elysia 1.4.34 (2 is rc).
- bullmq 6.9.10, bullmq-otel 2.0.4, ioredis 6.2.0, pg-boss 12.43.0, graphile-worker 0.18.1; Redis 8.12.2, Valkey 9.2.2, PostgreSQL 19.0.
- Temporal server 1.33.0, Restate 1.8.2, DBOS TypeScript 5.9.0, Inngest 1.60.0, Hatchet TypeScript 1.53.2, `workflow` 5.13.2, NATS 2.15.4, Kafka 4.4.0.
- OpenTelemetry JS: api 1.10.0, sdk-node 0.303.0.

## 2. Defaults

### Runtime: what each is for

| Runtime | Problem it solves | Where it ends | Cost | Signal to move |
|---|---|---|---|---|
| Node 26 LTS | widest compatibility, profilers, the only runtime OpenTelemetry JS supports officially [SRC-SVC-035] | single binaries are "active development" [SRC-SVC-008]; permissions are no sandbox | more memory and slower start | instance memory or cold start misses its budget |
| Bun 1.5 | one tool; about a third of Node's peak memory with Hono (56 against 173 MiB, vendor figure) [SRC-SVC-001] | no permission model we found; no `gc` performance entries, `eventLoopUtilization()` always 0 [SRC-SVC-003] | behavior changes in minors; own server limits below | a needed package or tracer fails, or a leak you cannot profile |
| Deno 2.9 | deny-by-default permissions, OpenTelemetry built in (`OTEL_DENO=true`) [SRC-SVC-006] | smaller ecosystem | roadmap open after the team's move [SRC-SVC-005] | you run scripts that must not reach files or network |

- Stay on the runtime you operate; a switch needs a missed budget and the full test suite on both (judgment). Pin the minor of Bun: 1.5 alone changed `Bun.serve`, `Bun.redis` and `ws` behavior (supported) [SRC-SVC-001]. Control: same version in the image, CI and `packageManager`; the shutdown and stream tests of section 5 run on every bump.
- `bun compile` (1.5) reduces start and memory further but breaks auto-instrumentation, builds only for its own platform and leaves out files read at run time (verified) [SRC-SVC-004]. Use it for a CLI; for a service only after a memory budget is missed.
- **Parallel work.** `concurrency` and `Promise.all` overlap waiting, never CPU. I/O: a bounded number in flight, sized by the slowest dependency. CPU over some 50 ms: a worker thread or a separate process, one per core; otherwise it delays every request and loses job locks (rule 5). Control: alert on `monitorEventLoopDelay()` p99, which works on Node and Bun.

### HTTP framework

| Choice | For | Ends where | Step away when |
|---|---|---|---|
| Runtime's own server | one to five routes, health, webhook | validation, typed client, middleware | you write the second hand-made router |
| Hono 5 | default here: web-standard `Request`, same app on Node, Bun, Deno, edge; test without a port | few batteries; OpenAPI is an add-on | the profile shows framework time, which is rare |
| Fastify 5 | Node only; schema-based serialization, plugin encapsulation, long history | not on edge runtimes | you need the second runtime |
| Elysia 1.4 | Bun first, end-to-end types, OpenAPI | Node through an adapter [SRC-SVC-013]; 2.0 is rc | its types slow the checker, or 2.0 breaks you |

- Speed does not decide: on Fastify's own hello-world, Fastify 81,757, Hono 4 76,918, Express 5 55,058 requests per second (supported, interested party) [SRC-SVC-012]. One database query costs more than the gap.
- **Hono 4 -> 5** (verified) [SRC-SVC-009]: ESM only, Node 22.12+; `hono/bun` and the other adapters are `@hono/*` packages that also run on 4.13.9+, so move them first; `c.req.json()` returns `unknown`; `c.json(undefined)` throws; `app.mount()` and `c.req.routePath` are gone; a wildcard matches the same in every router; **signed cookies from v4 fail to verify**, so everybody with one is logged out once: plan it.
- Validate with `defineHandler({ param, json, response })` from `hono/handler`: any Standard Schema, 400 before the handler, `response` strips extra fields and so prevents leaked columns. It is marked experimental; a validator package is the stable way (verified) [SRC-SVC-010].
- OpenAPI from the same schema: `@hono/zod-openapi` (routes declared as objects, zod) or `hono-openapi` (Standard Schema, "still in development") [SRC-SVC-011]. Control: CI regenerates the document and fails on a diff; a breaking-change check compares it with the released one.
- `hc<AppType>` is for clients released together with the server; it checks types, not payloads. Chain the routes, return explicit status codes [SRC-SVC-011]. Clients that deploy separately get the OpenAPI contract.
- **Order:** request id, logger or tracing, secure headers, body limit, authentication, rate limit per identity, validation, handler. `bodyLimit` must run before anything reads the body: behind a reader a chunked body gave 500 instead of 413 (verified, lab). Bun's own limit is 128 MiB: set `maxRequestBodySize` too [SRC-SVC-010]. Control: a chunked, oversized request in the route test.
- **`timeout()` answers, it does not stop the work.** Lab: status 504, and the write still landed 400 ms later. Pass `AbortSignal.any([c.req.raw.signal, AbortSignal.timeout(ms)])` to every fetch and query. Control: the test asserts "no side effect after the 504".

### Do you need a queue, and which

Take the first row that fits. Each step up needs its signal measured, not expected.

| Step | Problem it solves | Ends where | Cost | Signal for the next step, or back |
|---|---|---|---|---|
| 0. Inline, or `202` plus a scheduled scan of rows in state "due" | short or periodic work | minutes of delay, a slow third party in the request | none | request p95 misses its target because of this call |
| 1. Own table with `SKIP LOCKED` | background work that commits with the data | retries, cron, dashboards become your code | about 100 lines and their tests | you write the third queue feature |
| 2. pg-boss or Graphile Worker | step 1 finished: retry, cron, dead letters, enqueue in your transaction [SRC-SVC-018] [SRC-SVC-019] | database CPU, vacuum, pool | load on the primary; Node is what they state as supported | queue statements lead `pg_stat_statements`, or claim time grows with the table |
| 3. BullMQ 6 | shared rate limits, priorities, flows, schedulers, many workers; on Redis, or since v6 on PostgreSQL [SRC-SVC-016] | no atomic enqueue with your data: needs an outbox | Redis run as a database, not a cache | steps with days of waiting, or recovery code larger than the step. Back to 2: Redis serves only this queue and no feature needs it |
| 4. Durable execution | multi-step work that resumes after a crash, waits for people, compensates | short independent jobs, high-volume events | deterministic code, versioning of running workflows, often one more server | back to 3: workflows have one or two steps |
| 5. Stream: NATS JetStream, Kafka | many independent consumers, replay, ordered partitions | per-job priority, delay, inspection | operations, schemas, lag per consumer | back to 3: one consumer group and nobody replays |

- **Throughput rarely decides.** Lab, 20,000 empty jobs, 20 in flight, local: own table 16,000/s (claiming 20 at a time 111,000 to 119,000), Graphile Worker 15,500, BullMQ on PostgreSQL 13,800, BullMQ on Redis 11,600. BullMQ's own page has Redis 1.5 to 2 times ahead of PostgreSQL [SRC-SVC-016]: the order depends on the setup, the magnitude does not. Under some hundred jobs a second choose by semantics (context-dependent).
- **Dead worker, time until the job runs again** (the difference that hurts): BullMQ up to 60 s; pg-boss at its 15 minute expiration unless `heartbeatSeconds` is set, then 1 to 2 minutes [SRC-SVC-018]; Graphile Worker 4 hours, shorter only in the paid version or by clearing the locks [SRC-SVC-019]; own table: your lease (verified).
- BullMQ on PostgreSQL has its own pool and connection: we found no way to pass your transaction to `add()`, so it saves Redis, not the outbox (source read, supported). Run `runMigrations` as a deploy step; schema downgrades are not supported [SRC-SVC-016]. New in v6: not for a critical queue without the tests of section 5 (judgment).

| Durable engine | Take it when | Know before |
|---|---|---|
| DBOS | PostgreSQL is already there, a library is enough, several steps | no extra server, but recovery across several instances needs Conductor or your own coordination [SRC-SVC-020] |
| Restate | small self-hosted server, many short durable handlers | one binary; retries are **infinite** until a `TerminalError`; BSL license [SRC-SVC-022] |
| Temporal | long, critical processes in several languages, a team to run it | history limit 51,200 events or 50 MB; patching or worker versioning on each change [SRC-SVC-021]; TypeScript SDK states Node only |
| Hatchet | task queue and workflows on PostgreSQL, several languages | server on PostgreSQL, hundreds of tasks a second per engine by its own figures; MIT [SRC-SVC-024] |
| Inngest | event-driven functions, mostly as a hosted service | self-hosting `inngest start` is still marked beta; SSPL [SRC-SVC-023] |
| Workflow SDK | the app runs on Vercel | its PostgreSQL world calls itself a reference implementation, not tuned for scale or security [SRC-SVC-025] |

- Streams: Kafka share groups give queue semantics without partition ownership and are production-ready since 4.2 (verified) [SRC-SVC-027]. JetStream redelivers forever by default (`MaxDeliver` -1): set it with `BackOff` and `MaxAckPending` [SRC-SVC-026]. `kafkajs` had its last release in February 2023; `@platformatic/kafka` is maintained [SRC-SVC-041].

### BullMQ 6 as it behaves

1. **`attempts: 1` is not "at most once".** Lab: a worker killed with SIGKILL, and the job ran again 60 s later (lock 30 s plus check every 30 s; the docs say about 30); a second kill ended in `failed` with "job stalled more than allowable limit". Stalls count against `maxStalledCount` (1), not `attempts`. At most once needs a row you set before the side effect, or `maxStalledCount: 0` with `attempts: 1` (0 alone failed the job after the first kill, lab). Control: test A.
2. Defaults to replace on every queue: attempts 1, no backoff, finished jobs kept forever (verified) [SRC-SVC-015]. Set `attempts`, `backoff: { type: "exponential", delay, jitter: 0.5 }`, `removeOnComplete: { age, count }`, a longer `removeOnFail`. Control: one factory creates queues; lint forbids `new Queue(` elsewhere.
3. Permanent errors (validation, 4xx, declined) throw `UnrecoverableError`; everything else retries. A provider's 429: `await worker.rateLimit(ms); throw Worker.RateLimitError()` uses no attempt; it needs a `limiter` in the worker options [SRC-SVC-015].
4. **A `jobId` deduplicates only while the job is kept.** Lab: with `removeOnComplete: true` the same id ran twice, kept it ran once. `deduplication: { id }` ends when the job finishes; `keepLastIfActive` runs once more with the newest data, right for "sync X" (verified). Neither replaces an idempotent handler.
5. **CPU work loses the lock.** Lab, `lockDuration` 2 s and 6 s of computing: a second live worker ran the same job in parallel, both got "Missing lock", and a job whose work was done twice ended as `failed`. Move the CPU part to a sandboxed processor or a process. Raising `lockDuration` only delays recovery.
6. There is no job timeout (verified) [SRC-SVC-015]. Combine the third processor argument with your own: `AbortSignal.any([signal, AbortSignal.timeout(ms)])`; on `lockRenewalFailed` call `worker.cancelJob(id)`.
7. **`close()` waits without limit**: 7.5 s for an 8 s job in the lab. At your deadline call `worker.cancelAllJobs("shutdown")`: the job went back to waiting at once, but one attempt was used. That needs processors that take the abort signal; without one, exiting and letting the lock expire is simpler.
8. Producer in a request: with Redis unreachable `add()` still hung after 15 s. `enableOfflineQueue: false` failed at once after a lost connection, but hung as well when Redis was down from the start; `commandTimeout: 1000` failed after 1 s (tested for the lost connection only). Set both, race the call with a deadline, answer 503 or write to the outbox. Workers keep `maxRetriesPerRequest: null` (verified, lab).
9. Redis is the database here: `maxmemory-policy noeviction` and AOF. AOF may go only when an outbox rebuilds the queue, proven by flushing Redis while a run is *in flight*, not only while a job waits. Lab: with `allkeys-lru` 30,000 jobs were accepted, 12,936 ran and nobody got an error; with only `save 3600 1`, 500 jobs were gone after a kill, with AOF none. AOF `everysec` still loses about a second [SRC-SVC-036]. A full `noeviction` Redis stopped the workers as well, so alert at 70 percent memory. Never share it with a cache. Control: startup check that reads `CONFIG GET maxmemory-policy appendonly` and refuses to run.
10. Schedulers: `upsertJobScheduler(id, ...)` at start; `repeat` options are gone in v6 and old repeatable entries must be migrated on v5 first [SRC-SVC-014]. The next job is created when the last one starts, so a busy queue skips ticks. Times in UTC with `tz` stated.
11. Flows: a failed child leaves the parent waiting unless you set `failParentOnFailure` or `continueParentOnFailure`; no deduplication on flow nodes [SRC-SVC-015].

### Correctness

12. **Write state and intent in one transaction, deliver afterwards** (outbox). The relay may deliver twice: consumers deduplicate [SRC-SVC-028]. Mark rows as sent, or read by cursor, but **never by `id > last` alone**: ids are handed out before commit. Lab: the row that committed later was skipped for good; ordering by `(xid, id)` with `xid < pg_snapshot_xmin(pg_current_snapshot())` delivered both. `NOTIFY` is only a wake-up; a sweep finds what was missed. Control: test C.
13. **Idempotent consumer:** insert `(consumer, message_id)` first with `ON CONFLICT DO NOTHING`, do the effect in the same transaction, stop when no row was inserted. Check-then-insert let 10 of 10 parallel duplicates through (lab). For an external effect, send a key derived from the job, not from the attempt.
14. **Idempotency-Key on unsafe endpoints:** store key, caller, request hash, status, response. Same key and same hash returns the stored answer, another hash is an error, still running is 409, unless a single writer makes the repeat wait and read the first answer. The header is still an IETF draft (-09); Stripe keeps keys at least 24 hours [SRC-SVC-029]. The database enforces it: unique `(caller, key)`. Hash the JSON the caller sent, before server defaults fill it in. Store the answer in the transaction of its effect, a refused request stores nothing, answers with secrets are left out, and keys are capped per caller as well as by age. A client repeats by itself only when it knows that the server recognizes the key; an older server does it twice.
15. **A lease can expire while its owner still works**: pause, blocked loop, network. Finish with `WHERE id = $1 AND attempts = $2`; the late owner then changes 0 rows (lab). For another store, pass the attempt as a fencing token [SRC-SVC-033].
16. **Ordering:** do not depend on it. Put a version on the message and drop older ones, or re-read current state. Where order is the requirement: one key, one lane (partition, or concurrency 1 per key).
17. **Retry in one layer, with a budget.** Three tries in each of five layers are 243 calls on the database (verified) [SRC-SVC-030]. Turn off either the SDK's retries or the queue's. Backoff with jitter, honor `retry-after`, and stop retrying when retries exceed about 10 percent of requests [SRC-SVC-032]. Control: a fake dependency that always fails counts the calls.
18. **Every remote call has a timeout** (Bun's `fetch` gave up only after about 300 s, in 1.5.0 even when a signal allowed more: `timeout: false` leaves your deadline as the only limit, lab), taken from the dependency's p99.9 plus padding [SRC-SVC-030], and all of them together fit the caller's deadline. Control: a fake server that never answers, in the contract test. The deadline covers the preparation as well as the work, and stopping a child process means its whole group.
19. **Dead letters have an owner, a reason and a redrive command**, or they are data loss with a delay. Poison: a job that kills its worker never reaches your `catch`; only the stall count or `maxStartedAttempts` ends it.
20. **Backpressure:** limit finished work that waits for a closed or slow next step, not only the queue in front; and an alarm never enters the queue it reports on. Work held back on purpose is exempt from "stale, close it" rules, or it never resumes.
    Also bound the queue at the producer (429 or 503 with `retry-after`), drop work whose deadline has passed before starting it, and move a backlog to a side queue so fresh work stays fast [SRC-SVC-031].
21. **Clocks:** leases and due times use the database's or Redis's clock, never the worker's; durations use `performance.now()`; store UTC and the zone name for wall-clock schedules (judgment).

### Model and agent steps as jobs

22. One job per paid step, not one per run: store input hash, model, output, tokens and cost **before** the next step starts; a retry reads the stored output. A crash between answer and commit is paid twice: accept and count it. Control: kill the worker between two steps, assert the first call happened once.
23. Reserve budget before the call (atomic decrement per run and tenant), settle afterwards, and cap steps, tokens, money and wall time in code. A spend-cap 429 has no `retry-after` and keeps failing (verified for the Claude API) [SRC-SVC-039]: treat it as terminal, not as a rate limit.
24. Tools with side effects take the key `run:step:call`; approval is a stored state, not a waiting worker.
25. Stream through storage: the worker appends numbered chunks (Redis stream or table), the HTTP handler replays from `Last-Event-ID` and follows. Then a reload or a deploy loses nothing. An error can arrive after status 200: store a terminal event for success, failure and cancel. A closed tab does not cancel the job, a cancel endpoint does. `resumable-stream` covers the resume part on Redis [SRC-SVC-040].

### Operating it

26. **Shutdown order:** fail readiness, wait until the balancer has noticed, stop accepting, finish requests and drain workers side by side under one deadline (one after the other, a hanging request keeps the workers taking jobs), abort the rest, close queues, then pools, flush telemetry, exit. Deadline below the platform's: Docker sends SIGKILL after 10 s, Kubernetes after 30 s by default [SRC-SVC-034]. Install the handler before the first job is taken, with no `await` between. End event streams through a process-wide abort signal, or one open tab uses up the deadline.
    - Without a handler both runtimes drop the request in flight, also with `export default { fetch }` on Bun (verified, lab).
    - Bun: `await server.stop()` finishes requests, but one open SSE stream kept it from ending; `stop(true)` at the deadline did. Node: `server.close()` returned the answer, then waited about 3 s more for the keep-alive connection: call `closeIdleConnections()` when the last response is out, `closeAllConnections()` at the deadline [SRC-SVC-007] (verified, lab). axum: `with_graceful_shutdown` plus a `TimeoutLayer` [SRC-SVC-044].
27. **Liveness checks only the process** (loop answers), never Redis or the database: otherwise a database outage restarts every instance [SRC-SVC-034]. Readiness covers what this instance needs to serve. A worker reports the time of its last claim or empty poll.
    - A heartbeat file outlives its process: delete it at start before the boot checks and on SIGTERM, or a dead peer looks alive.
    - An abort listener never fires on a signal that is already aborted: check `signal.aborted` first, or a cancel in that instant is lost.
    - Write a file another process reads to a temporary name and rename it; if that process may clean the directory, the rename can fail after normal work. Handle that one error and no other.
28. **OpenTelemetry:** in JS traces and metrics are stable, logs in development; only Node LTS is supported [SRC-SVC-035]. On Bun use explicit spans: `@hono/otel`, `bullmq-otel` with `enableMetrics`. Messaging conventions are still "development": link the consumer span to the producer. Control: an in-memory exporter test expects one trace id from request to job.
29. **Page on user harm:** age of the oldest *runnable* job over its target; no completions while jobs wait; outbox age; dead letters above zero for money or mail; Redis memory over 70 percent. Depth, retries, stalls and CPU are for the dashboard. In BullMQ `getPrioritized(0, 0)` returns the highest priority, **not** the oldest (lab: 6 ms old while a 3 s old job waited), and delayed jobs are not late. Control: a test with an old low-priority job. One condition is one alert from its start until it ends: a key with the day repeats it daily, a key without its start never reports the second outage. A process that exits when its peer hangs turns into a silent restart loop: alert on restarts, and let the stuck side end itself. Compare what runs with what is *declared*, not with `docker ps`: a container stopped by a deploy stays down across a reboot under `restart: unless-stopped`, and a cleanup job may delete it.
    - An alert's advice is part of the system: run it once against the next step it names. Ours told a person to remove containers, and the deploy it asked for next would have refused to start.
    - A container that restarts alone leaves a sidecar with `network_mode: service:` in the dead network, while its loopback health check stays green: restart both, the owner first.
30. **Cache:** `stale-while-revalidate` for display, never for permission, price or a write decision. Merge parallel refreshes per key, bound the entries, add jitter to the TTL, state the maximum staleness, include the tenant in the key [SRC-SVC-038]. Control: 50 parallel misses cause one load; tenant B never sees A's entry.
31. **SSE by default, WebSocket when the client also sends often** or needs binary. SSE has reconnect and `Last-Event-ID` built in, needs HTTP/2 because of 6 connections per browser and domain on HTTP/1.1; the WebSocket API has no backpressure (verified) [SRC-SVC-037].
    - Bun also cuts an ordinary slow response, but only when the request had no body: a GET or an empty POST got ECONNRESET after 12 s while the handler ran on, a POST with a body was answered after 14 (lab, 1.5.0, undocumented). Set `idleTimeout` for slow routes and test the case.
    - Bun cuts a quiet stream after 10 to 14 s (12 s in the lab): `server.timeout(req, 0)` or a comment line every 5 s [SRC-SVC-002]. `await stream.writeSSE()` holds back a slow reader's producer (4 MB written, then paused, lab).
    - One shared source per topic feeds all connections; a query loop per connection multiplies the load by the open tabs.

## 3. Traps: before -> now

- `import { serveStatic } from "hono/bun"` -> `@hono/bun` [SRC-SVC-009]. `@hono/node-ws` -> built into `@hono/node-server` 2.
- `queue.add(..., { repeat })`, `debounce`, `QueueScheduler`, `queue.client` -> `upsertJobScheduler`, `deduplication`, nothing, `getBackend()` [SRC-SVC-014]. `ioredis` is now a peer dependency: install it yourself.
- `uncaughtException` handler that logs and continues (still in BullMQ's guide) -> log, stop taking work, exit non-zero, let the platform restart: the state is unknown (judgment).
- `Bun.redis` calls that fail fast -> since 1.5 they may wait almost 4 minutes; lower `maxRetries` [SRC-SVC-001].
- "PostgreSQL cannot be a queue" -> thousands of jobs a second on a laptop. "`NOTIFY` wakes everybody" -> 19 wakes only listeners of that channel [SRC-SVC-043].
- "Exactly once" on a product page -> at least once delivery plus an idempotent effect; ask what happens between effect and acknowledgment.
- Redis lock around a critical write -> constraint or fencing token in the store that is written [SRC-SVC-033].
- `Promise.all(items.map(call))` on user-sized input -> a bounded pool, or one job per item.

## 4. Performance and footprint

- Measure per queue: wait time (start minus due), run time, arrival against completion rate. Workers needed = arrivals per second times run seconds, divided by 0.7 (judgment); after an outage of an hour, recovery within an hour takes double capacity [SRC-SVC-031].
- Memory: RSS after 10 minutes of load under the production limit, not at start. A slope over an hour is a leak: `node --heapsnapshot-signal=SIGUSR2`; on Bun compare two heap snapshots.
- Connections: Redis at least two per worker; PostgreSQL backend a pool plus one `LISTEN` per worker. Sum over all instances before scaling out.
- Worth a change: wait time over target, p99 loop delay over 50 ms, retries over 10 percent of attempts, queue statements over 20 percent of database time (thresholds: hypothesis, tune per product). Not worth one: framework requests per second.

## 5. Checks, fastest first

1. `app.request("/path", init)` for status, body limit, validation, timeout without side effect. No port needed.
2. Lint: no bare `new Queue(` or `new Worker(` outside the factory, no bare `fetch` (`no-restricted-globals` plus one wrapper with a deadline), `no-floating-promises`.
3. Real Redis and PostgreSQL in CI containers, same major and same settings as production. A mock cannot show locks, stalls or eviction.
4. Failure tests as separate processes, one file each. Break the rule once and keep the red run:
   - **A. Killed worker:** Given a running job, When its process gets SIGKILL, Then another worker finishes it within the target and the effect exists once. Use a short `lockDuration` and `stalledInterval` in the test only. Kill at every point between two writes and with the production concurrency cap: a drill that stopped only before the submit missed a lost follow-up job that blocked the single slot.
   - **B. Duplicate delivery:** Given one message, When it arrives 10 times in parallel, Then one effect row. Open the connections first: with a cold pool our wrong version passed.
   - **C. Outbox:** Given two open transactions, When the second commits first, Then both messages arrive. Also: kill the relay between publish and mark.
   - **D. Slow consumer:** Given a client that stops reading, When the server streams, Then its memory stays flat; and with workers paused, producers get 429 or 503 at the bound.
   - **E. Shutdown in flight:** Given a 2 s request, a running job and an open stream, When SIGTERM arrives, Then the request returns 200, the job finishes or is waiting again, and the process exits 0 before the deadline.
   - **F. Dependency down:** Given Redis or the provider unreachable, at start and later, When a request enqueues, Then it answers within its deadline.
5. After the deploy: completions per minute continued, no stalled jobs, oldest age back to normal.

## 6. Fit

- Phase: while evaluating, step 0 or 1 of the ladder and one process are enough. Tests A and B, timeouts and the unique key count from the first slice; dashboards, side queues and tenant fairness wait for load.
- A working Redis and BullMQ setup stays. Do not move to PostgreSQL or durable execution for style; try it on the next new queue and compare tests A to F.
- Several containers on one SQLite file: migrate once per process, not on every open; know the journal mode, because without WAL a long reader blocks writers; test WAL before use with read-only mounts.
- One process on SQLite: a job table claimed under `BEGIN IMMEDIATE` replaces a broker; no second system for one host.
- Rust with axum: the same rules; bound channels, limit concurrency with a semaphore, give each request a timeout layer.
- Unsettled: BullMQ's PostgreSQL backend under long production load; Deno's direction; durable engines were read, not run, and their throughput figures are the vendors' own.
- Left out: gRPC, API gateways, service mesh, multi-region, sagas in depth, managed cloud queues (SQS, Pub/Sub, Cloudflare Queues).
