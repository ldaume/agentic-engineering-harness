# SQL: PostgreSQL and SQLite

For an agent that writes schema, queries or migrations. Labels: verified (primary source read, or run here),
supported (one good source or a direct inference), context-dependent, hypothesis. "Lab" means our own run
on SQLite 3.55.0, 2026-12-30 [SRC-SQL-040]. The PostgreSQL catalog
queries below ran on 17.12 against prepared good and bad tables and reported exactly the bad ones.

## Intent

- For: Keep facts true for every writer and answer questions in work that does not grow with the table.
- Use when: data that outlives the process, has relations, or is written by more than one client.
- Not when: a cache, a log stream, or a blob store would do; or a second engine is added for one query.
- You pay with: schema changes need care on live data; one primary takes the writes.
- Reopen the choice when: writes queue measurably, or several hosts must write to a SQLite file.

## 1. Versions checked (2026-12-30)

- PostgreSQL 19.0 (2026-11-19); 18.7, 17.12, 16.16, 15.20 are the current minors; 14 is end of life since 2026-11-12 [SRC-SQL-001] [SRC-SQL-002].
- The last minors fix several CVEs up to CVSS 8.8, so 18.7 / 17.12 / 16.16 / 15.20 are floors [SRC-SQL-003].
- SQLite 3.55.0 (2026-12-07). Floor for WAL with two or more connections: 3.51.3, or backports 3.50.7 / 3.44.6 (WAL-reset corruption bug) [SRC-SQL-020] [SRC-SQL-021].
- better-sqlite3 13.2.0 (bundles 3.54.1), rusqlite 0.44.0 (bundles 3.55.0), node:sqlite is still a release candidate (stability 1.2) [SRC-SQL-027] [SRC-SQL-028] [SRC-SQL-029].
- PocketBase 0.40.6; below 0.39.7 a high advisory applies [SRC-SQL-030].
- drizzle-orm 0.45.4 and drizzle-kit 0.31.11 are `latest`; 1.0 is at rc.6. SQL injection through identifiers is fixed in 0.45.2 and 1.0.0-beta.20 [SRC-SQL-031].
- squawk 2.77.0 (2026-12-24, maintained, parses PostgreSQL 19), PgBouncer 1.26.2, postgres.js 4.4.0, pg 8.23.1, PGlite 0.6.4 [SRC-SQL-032] [SRC-SQL-033] [SRC-SQL-034] [SRC-SQL-035].

New database: 18.7 is the calm choice, 19 when you need one of its features and can take early minors (judgment call).

## 2. Small storage first

A database server is a second system to run, patch, back up and feed with memory. Ask first what the data and its
access really look like; an idea often replaces the server. Lab: 10 million rows (0.92 GB) in one SQLite file, a page
of 20 by tenant in 16 us at the median and 26 us at p99, about 50,000 single commits a second (verified, synthetic rows,
one laptop, `synchronous=NORMAL`) [SRC-SQL-045].

| Idea | Helps when | Ends where |
|---|---|---|
| One SQLite file, one writer, short transactions | one host; the default for a small service | several hosts must write |
| Batch: one commit for many rows | writes arrive in bursts and may wait some milliseconds | each write must be acknowledged alone |
| Cluster by the access path: `WITHOUT ROWID`, primary key `(tenant, at, id)` | reads follow one key | many different access paths |
| One file per tenant, month or subject | data has a natural owner; delete, export and restore are then file operations | questions across all of them on the request path |
| **Split by what is viewed:** N files by a stable hash, tenant or period, open only the one the view needs | each screen or analysis looks at one slice | the question spans many slices |
| A file made for one view, sent to the reader | charts, offline use, exploring in the browser with SQLite in WebAssembly | the slice is large, secret, or must be live |
| Shard for parallel writes | many writers block each other, or loads and reports should use several cores | a transaction spans two shards |
| Aggregate on write, keep raw data in old files | dashboards ask the same questions again | ad hoc questions over everything |
| Ship a read-only file to each reader | much reading, rare change, several hosts | readers need the newest write |

- **Load only what the view needs** (lab, the same 10 million rows in 256 hashed files): the reader opens 3.9 MB instead
  of 920. An indexed lookup is equally fast in both, but a question nobody made an index for took 2.8 ms instead of 820,
  because the slice is small enough to scan. The 500 rows and four columns one chart shows are a 20 KB file, 6 KB
  compressed (verified) [SRC-SQL-045]. So the split replaces indexes, cache and server for exploring a slice.
  Whoever receives a file can read all of it: put only rows and columns in it that this reader may see. Control: a test
  opens the file made for reader A and finds nothing of B.
- **What sharding buys for writes** (lab, 4 writers, 1 against 16 files): only 1.4 times the commits, but the longest wait fell from
  812 to 23 ms. Loading 10 million rows took 3.1 s instead of 9.9 with 8 files, a full aggregate 0.46 instead of 1.33
  (verified) [SRC-SQL-045]. An indexed lookup gets no faster from it.
- **Hash** a stable key with a fixed function (BLAKE2, xxHash), never the language's own `hash()`, which can change per
  process. The key is the one every request already carries, usually the tenant. One large tenant still fills one shard.
- **Growth:** `hash mod n` moved 89 percent of the keys from 8 to 9 files, rendezvous hashing 11 (verified)
  [SRC-SQL-045]. Simplest: fix 64 to 256 logical shards on the first day, map them to files or hosts in one small table,
  and move whole shards.
- **Trap:** in WAL mode a commit over several attached files is atomic per file only; a crash can leave one written and
  the other not. `ATTACH` allows 10 files by default (verified) [SRC-SQL-046]. Keep each transaction inside one shard, or
  use an outbox between them. Control: a test that asserts one shard per write path.
- **Operate the set as one:** migrations run over all files and record the version in each (`user_version`), backup and
  restore loop over them, open handles are bounded. Control: a check that every file has the same version.
- SQLite's own advice: client/server when the application sits on another machine, many processes must write at the same
  instant, or the content nears the terabyte range (verified) [SRC-SQL-047].

PostgreSQL earns its place when several hosts write, transactions span everything, roles or row level security must
hold for direct clients, or an extension is the point. Say which one in the `Stack intent:` line.

## 3. Defaults

### Indexes: design for the access predicate

1. **Equality columns first, then one range or the sort column.** Only predicates up to and including the first range bound the scan; later ones filter entries already read (verified) [SRC-SQL-010]. Lab, 1M rows: `(tenant, at)` 15,017 VM steps and 2.7 ms, `(at, tenant)` 2,007,519 steps and 14.1 ms, both reported as `SEARCH ... USING INDEX`. Control: plan test with a work budget (section 6), not the index name.
2. **PostgreSQL hides the difference.** Both kinds print as `Index Cond`; `Filter` is always a table-level filter (verified) [SRC-SQL-011]. Control: assert on shared hit plus read blocks, `Rows Removed by Filter`, and `Index Searches` (18+).
3. **Skip scan (18+) does not excuse a wrong order.** It pays only when the skipped leading column has few distinct values (verified) [SRC-SQL-004]. It can make an extra index redundant; prove that with `Index Searches` and blocks before dropping one. SQLite has it too, only after ANALYZE (verified, lab).
4. **Page with a keyset and a unique tiebreaker.** `WHERE tenant = $1 AND (at, id) > ($2, $3) ORDER BY at, id LIMIT 20` on `(tenant, at, id)`. OFFSET reads and drops every skipped row and shifts when rows are inserted (verified) [SRC-SQL-012]. Lab, page after row 4,900: OFFSET 19,791 steps, keyset 265 (259 on page one). The `at > ? OR (at = ? AND id > ?)` spelling cost 34,529, worse than OFFSET: use the row value. Mixed ASC/DESC cannot use one row value. OFFSET is fine for small bounded lists and "jump to page". Control: the last page stays within the budget of the first; lint `.offset(` in list endpoints.
5. **Partial index for a small hot subset** (open jobs, not deleted). The predicate must be a literal in the query: matching happens at plan time, so `state = $1` never matches `WHERE state = 'open'` under a generic plan (verified) [SRC-SQL-005]. ORMs bind literals silently; in drizzle write that predicate with `sql`. Control: plan test through the real driver with `SET plan_cache_mode = force_generic_plan`.
6. **Expression on the column means an expression index or a rewritten predicate.** `date(at) = ?` becomes a half-open range. Lab: the wrapped column still printed the index name, as a full `SCAN` with 6,998,534 steps against 55.
7. **Index-only scans need a vacuumed table.** Cold pages go back to the heap (verified) [SRC-SQL-006]. Control: `Heap Fetches` near 0 in the test after VACUUM. Do not add INCLUDE columns before a measured top query needs them.
8. **Index the referencing side of a foreign key** when parents are deleted or children are looked up: neither engine creates it (verified) [SRC-SQL-007] [SRC-SQL-026]. Control: catalog query A; SQLite CLI `.lint fkey-indexes` (ran here, prints the missing CREATE INDEX).
9. **Every index is a write tax.** Lab, 100k random rows: 0 / 1 / 3 / 6 indexes took 53 / 161 / 276 / 420 ms and 3.1 / 4.3 / 6.7 / 10.4 MiB; the book says the same (verified) [SRC-SQL-013]. Each new index names the query it serves in its migration. Control: catalog query C.
10. **Optional filters are built dynamically with binds**, never `(:x IS NULL OR col = :x)` (verified) [SRC-SQL-014]. A generic plan must stay valid for every combination.

### Schema: the constraint is the strongest control

11. NOT NULL, CHECK, UNIQUE (partial unique for "one active per X"), FOREIGN KEY, and exclusion or `WITHOUT OVERLAPS` (18+) for time ranges, before any application check: they hold for every writer and under concurrency (verified for availability) [SRC-SQL-008]. Control: a test inserts the bad row with raw SQL and expects the SQLSTATE and constraint name.
12. PostgreSQL types: `timestamptz`, `text` plus CHECK, `numeric` or integer minor units instead of `money`, identity instead of `serial`, half-open ranges instead of BETWEEN on timestamps (supported) [SRC-SQL-015]. Control: squawk `prefer-*` rules plus catalog query D.
13. Keys: `bigint` identity inside; `uuidv7()` (built in, 18+) when ids are made outside or exposed, because it is time ordered (verified) [SRC-SQL-004]. It reveals creation time (supported): use `uuidv4()` where that leaks.
14. A generated column is VIRTUAL by default since 18 (verified) [SRC-SQL-008]. Write STORED or VIRTUAL explicitly: adding STORED rewrites the table, VIRTUAL does not (verified) [SRC-SQL-009].
15. JSONB for payloads you store and return whole. A key you filter, join, sort or constrain becomes a column. Any update locks the whole row; `jsonb_path_ops` GIN is smaller but answers only `@>`, `@?`, `@@` (verified) [SRC-SQL-016].
16. SQLite: every table `STRICT` (rejects text in an integer column, verified in the lab) [SRC-SQL-022]. STRICT has no date or boolean type: add CHECKs. Control: catalog query E.

### Transactions and concurrency

17. Default isolation is fine for one statement. For read, decide, write: one atomic `UPDATE ... WHERE state = 'x' RETURNING`, or `FOR UPDATE`, or a constraint. REPEATABLE READ and SERIALIZABLE need a retry of the whole transaction (verified) [SRC-SQL-017]. Control: a test with two real connections and a forced interleaving.
18. **SQLite: open every transaction that may write with BEGIN IMMEDIATE.** A deferred one that reads first fails as soon as another writer committed, and the busy timeout does not help: lab, 5 s timeout, `SQLITE_BUSY_SNAPSHOT` after 0.1 ms; IMMEDIATE waited and both writes landed (verified) [SRC-SQL-023]. better-sqlite3 `fn.immediate()`, drizzle `{ behavior: 'immediate' }` (its default is deferred), rusqlite `TransactionBehavior::Immediate`, PocketBase `RunInTransaction` using only `txApp` (the outer app can deadlock) [SRC-SQL-030]. An UPDATE that matches no row takes the write lock as well, `CREATE TABLE IF NOT EXISTS` on an existing table does not (verified, ran here): a repair at start looks first and writes only when a row needs it.
19. No network, mail or model call inside a transaction: it holds locks, blocks vacuum, or stops the single SQLite writer. Control: `idle_in_transaction_session_timeout` and `transaction_timeout` (17+) on the application role; both default to off (verified) [SRC-SQL-018].
20. **Queue table**: claim with `FOR UPDATE SKIP LOCKED LIMIT n` on a partial index over the open rows (documented use) [SRC-SQL-019], set lease expiry and attempt count in the same statement, commit, then work. Handlers are idempotent because leases expire. Control: N parallel workers claim M jobs, no job twice; a killed worker's job returns.
21. **Pool small**: start near `cores * 2` active connections in total over all instances, then measure (context-dependent, old formula) [SRC-SQL-036]. PgBouncer transaction mode drops SET, LISTEN, session advisory locks and SQL PREPARE; protocol-level prepared statements work with `max_prepared_statements > 0` (verified) [SRC-SQL-033]. Run migrations over a direct connection.
22. **Row level security**: the runtime role is neither owner nor superuser nor BYPASSRLS; also `FORCE ROW LEVEL SECURITY`; views need `security_invoker = true`; uniqueness and foreign key checks bypass policies and can leak existence (verified) [SRC-SQL-024]. Set the tenant with `SET LOCAL` or `set_config(..., true)` inside the transaction, wrap it as `(select current_setting(...))` so it runs once per statement, and index the policy column (supported) [SRC-SQL-025]. Control: catalog query F, plus a tenant B test for each table through the runtime role.

### Migrations

23. `SET lock_timeout = '1s'` and retry with backoff: a waiting ALTER can block everyone behind it (supported) [SRC-SQL-032]. Control: squawk `require-lock-timeout`, or the setting on the migration role.
24. Indexes on live tables: `CREATE INDEX CONCURRENTLY`, alone, outside a transaction, without a statement timeout. Runners that wrap each file in a transaction need their opt-out (node-pg-migrate: a `.ts` migration with `pgm.noTransaction()`). A failed build leaves an INVALID index that still costs writes (verified) [SRC-SQL-037]; `IF NOT EXISTS` then skips over it (inference). Control: catalog query B after each deploy.
25. Constraints in two steps: `ADD ... NOT VALID`, then `VALIDATE CONSTRAINT` in another transaction under a weaker lock. Since 18 this includes NOT NULL directly, so the CHECK detour is only for 17 and older (verified) [SRC-SQL-004] [SRC-SQL-009].
26. Constant default on ADD COLUMN is instant; a volatile default, STORED column, identity or type change normally rewrites the table (verified) [SRC-SQL-009].
27. Expand, backfill in batches by key range, switch reads, contract in a later release. Old code must run on the new schema: run the previous release's tests against it.
28. SQLite 3.53+ can add and drop NOT NULL and CHECK by ALTER TABLE (verified, ran here) [SRC-SQL-020]. Other changes: the documented rebuild, then `PRAGMA foreign_key_check`.

### SQLite connection baseline

29. Per connection: `journal_mode=WAL`, `busy_timeout=5000`, `foreign_keys=ON`. `synchronous=NORMAL` never corrupts in WAL but can lose the last commits on power loss; use FULL when an acknowledged write must survive (verified) [SRC-SQL-023]. Set them yourself, wrappers differ: better-sqlite3 has 5 s, foreign keys on, NORMAL; node:sqlite has timeout **0**, foreign keys on, FULL; plain SQLite has foreign keys off (verified, node and Python defaults read here) [SRC-SQL-027] [SRC-SQL-029]. Control: a test reads all four pragmas and `sqlite_version()` from the app's own connection.
30. One writer connection, several read-only ones. No WAL on a network filesystem. Long readers stop checkpoints and let the WAL grow (verified) [SRC-SQL-021].
31. `PRAGMA optimize=0x10002` on open for long-lived connections, then `PRAGMA optimize` daily and after each CREATE INDEX (verified) [SRC-SQL-023].
32. Backup by `VACUUM INTO`, `.backup` or the backup API, never `cp` of a live file. Litestream replicates asynchronously, so a loss window remains (verified) [SRC-SQL-038]. Control: a scheduled restore that runs `integrity_check` and counts rows.

### ORM (drizzle) without losing the query

33. Use it for types and composition; know the SQL of each hot path. Control: snapshot `.toSQL()` for the top queries and run the plan test on that string with its parameters.
34. N+1: count statements per request in the integration test and assert the count is the same for 1 and 50 rows. A join or `= ANY($1)` replaces the loop; the cost on a server is the round trip.
35. `drizzle-kit generate`, review the SQL, lint, commit. `push` is for prototypes (judgment; its docs also allow production). Custom SQL files carry what the DSL cannot say. 1.0.0-rc.6 removed `.concurrently()` because its migrations run in a transaction (verified) [SRC-SQL-031]: run concurrent builds as a separate step.

## 4. Traps: before -> now

- `EXPLAIN (ANALYZE, BUFFERS)` -> BUFFERS is automatic since 18; 19 adds `IO` [SRC-SQL-004] [SRC-SQL-001].
- "Turn JIT off for OLTP" -> already off by default in 19; analytical systems turn it on [SRC-SQL-001].
- `VACUUM FULL`, `CLUSTER`, pg_repack -> `REPACK (CONCURRENTLY)` in 19: short final exclusive lock, needs a primary key or replica identity, no partitioned parent, and it is **not MVCC-safe** (older snapshots see an empty table) [SRC-SQL-039].
- `ON CONFLICT DO UPDATE SET id = excluded.id` only to get the row back -> `ON CONFLICT DO SELECT ... RETURNING` in 19 [SRC-SQL-001].
- `io_workers` -> removed in 19, now `io_min_workers` / `io_max_workers`; asynchronous I/O exists since 18, `io_method=worker` is the default, leave it until reads are the measured bottleneck [SRC-SQL-001].
- Full ANALYZE after every pg_upgrade -> 18+ keeps most statistics; run `vacuumdb --analyze-in-stages --missing-stats-only`, then `--analyze-only` [SRC-SQL-041].
- `NOT IN (subquery)` -> still `NOT EXISTS`: 19 optimizes it only when NULLs are excluded, and NULL semantics did not change [SRC-SQL-001] [SRC-SQL-015].
- "`idx_scan = 0`, drop it" -> check `stats_reset` (per index in 19), replicas, unique use and a full business cycle first.
- "The index is in the plan, done" -> a SCAN over an index also prints its name (lab, rule 6).
- node:sqlite `DatabaseSync` -> now a deprecated alias of `Database` in current Node docs [SRC-SQL-029].
- Two SQLite libraries in one process on the same file -> can break POSIX locks and corrupt it [SRC-SQL-042].

## 5. Performance and footprint

Start from the workload: `pg_stat_statements` by `total_exec_time`, then calls, then `shared_blks_read`. Fix the top query, not the ugliest.
Judge by work, not time. Blocks (PostgreSQL) and VM steps (SQLite progress handler, or `.stats on`) barely move between machines; milliseconds do. In the lab 134 times fewer steps gave only 5 times less time on a warm cache.
Worth a change (judgment, tune per product): blocks read over 10 times the blocks the result needs; `Rows Removed by Filter` over 10 times the rows returned; estimate off by over 10 times at a join (then `CREATE STATISTICS` for correlated columns); a sort spilling to disk on a request path; work that grows with table size on a page of fixed size.

**Representative data for a plan test.** The manual warns that toy-table results do not transfer [SRC-SQL-043]. Lab: with the index on `(kind, at)` an empty analyzed table gave `SCAN`; so did 1M rows without ANALYZE (3,000,014 steps); after ANALYZE it was a skip scan with 179.
1. Generate in SQL: `INSERT ... SELECT ... FROM generate_series(1, 200000)`, recursive CTE in SQLite, fixed seed. Enough rows that the wrong plan costs 10 times more.
2. Copy the shape: one tenant with 30 to 50 percent of rows and many small ones, real state ratios (99 percent done, 1 percent open), realistic row width, NULL share, correlation of time with insert order.
3. `VACUUM (ANALYZE)` (PostgreSQL) or `ANALYZE` (SQLite) after the load.
4. Test the largest and a small tenant, the first and the last page.
5. Run at N and 10N and assert that work stays flat (page) or linear (report). This beats any fixed threshold.
Production statistics (`pg_dump --statistics-only`, 18+; off by default) help reproduce a bad plan, but the planner rescales by the real page count, so they do not replace rows [SRC-SQL-043]. They contain sampled column values: treat them as personal data (inference from most-common-value lists).

## 6. Checks, fastest first

1. `squawk --pg-version=18 migrations/*.sql` (`--assume-in-transaction` if the tool wraps files). Newer versions also carry many rollback-compatibility rules: choose the set in `.squawk.toml`, pin the version, justify each `-- squawk-ignore <rule>`. PostgreSQL only; not for SQLite.
2. Migrations on an empty **real** database of the production major, then on the seeded previous schema with `lock_timeout` set. CI container: `fsync=off`, `synchronous_commit=off`, `full_page_writes=off` are for throwaway data only [SRC-SQL-044]. PGlite is a fast inner loop but has one connection: no lock, pool or SKIP LOCKED test [SRC-SQL-035].
3. Schema tests on the migrated database; each returns zero rows:
```sql
-- A foreign keys without a leading, non-partial index
SELECT c.conrelid::regclass, c.conname FROM pg_constraint c WHERE c.contype = 'f' AND NOT EXISTS (
  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indisvalid AND i.indpred IS NULL
  AND (i.indkey::int2[])[0:cardinality(c.conkey) - 1] @> c.conkey);
-- B leftovers of failed or unfinished migrations
SELECT indexrelid::regclass::text FROM pg_index WHERE NOT indisvalid
UNION ALL SELECT conname::text FROM pg_constraint WHERE NOT convalidated;
-- C production report, not a CI gate: candidates to drop
SELECT indexrelid::regclass, idx_scan, last_idx_scan, pg_relation_size(indexrelid) FROM pg_stat_user_indexes
JOIN pg_index USING (indexrelid) WHERE NOT indisunique AND idx_scan = 0 ORDER BY 4 DESC;
-- D types to avoid
SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema = 'public'
AND data_type IN ('timestamp without time zone', 'time with time zone', 'money', 'character');
-- E SQLite tables that are not STRICT (ran here)
SELECT name FROM pragma_table_list WHERE type = 'table' AND strict = 0 AND name NOT LIKE 'sqlite_%';
-- F tenant tables without enforced RLS; also assert the runtime role has no rolsuper or rolbypassrls
SELECT oid::regclass FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
AND NOT (relrowsecurity AND relforcerowsecurity);
```
4. Plan test, one per hot query. PostgreSQL: `EXPLAIN (ANALYZE, FORMAT JSON)`, walk the nodes, assert no `Seq Scan` on the big table, no `Sort` where the index gives the order, and root `Shared Hit Blocks` + `Shared Read Blocks` under budget. SQLite: `EXPLAIN QUERY PLAN` has `SEARCH <table>` with the expected columns in parentheses, no `SCAN` of the big table, no `USE TEMP B-TREE FOR ORDER BY`. A skip scan also prints `SEARCH`, with `ANY(col)` in the parentheses, so compare the whole line. Explain the statement the application runs (its constant or `.toSQL()`), not a copy. Break it once (drop the index) and keep the red run. Avoid full plan snapshots: they fail on every upgrade.
5. Concurrency tests with real connections: queue claim, lost update, lock upgrade.
6. In production: `auto_explain` with a duration threshold, `log_lock_waits` (on by default in 19), query B after each deploy, C monthly.

## 7. Fit

- Section 2 decides the engine. Do not migrate a running one without its measurement.
- Table small by nature (under a few thousand rows): no index beyond keys, no plan test. A sequential scan is right.
- Migration ceremony (CONCURRENTLY, NOT VALID, expand and contract) needs live traffic or a large table. Before the first users a plain migration in one transaction is better; constraints, STRICT, tests and RLS count from the first slice.
- RLS is worth its cost when one database holds several tenants or clients connect directly; otherwise one narrow data-access layer with the same tenant test.
- Existing codebases: do not rewrite ids, `varchar(n)` or non-STRICT tables for style. Apply rules to new tables; ratchet the catalog queries with a baseline.
- Left out: partitioning, replication, sharding, warehouses, vector and full text search, server tuning. Each needs a measured trigger. `pg_plan_advice` (19) can pin a plan, but fix statistics and indexes first.
