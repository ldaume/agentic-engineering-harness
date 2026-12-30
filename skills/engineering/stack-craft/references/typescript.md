# TypeScript, end of 2026

For an agent that knows the language. Only what changes a decision. Repository
conventions win over this file; `backend-craft` owns boundary rules,
`scaffold-monorepo` the workspace setup, `shift-left-security` dependency
threats. "Lab" is our own probe of 2026-12-30 [SRC-TS-024].

## Intent

- For: One language from browser to server, with contracts the compiler checks across that border.
- Use when: a web product with UI and backend; shared schemas; a team or codebase already on it.
- Not when: memory per instance or start time has a hard budget it misses; heavy computation on the request path.
- You pay with: runtime cost and a large package supply chain.
- Reopen the choice when: a measured budget the runtime itself misses, not a query or a payload.

## 1. Versions checked (2026-12-30, registry and release pages)

- TypeScript 7.1.2 (2026-12-17, Go, with a new API); 7.0 (2026-07-08) had no API; 6.0.3 is the last line with the old JS API; 5.9.3 before it.
- Node 26.15.1 Active LTS (Lithium), 24.24.0 and 22.24.0 maintenance; 22 ends 2027-04-30 [SRC-TS-025].
- pnpm 12.31.0 (Rust rewrite), bun 1.5.0 (`bun check` exists since 1.4.3).
- zod 4.6.7, valibot 1.6.0, @standard-schema/spec 1.1.0, vitest 5.1.2.
- typescript-eslint 8.79.0, oxlint 1.100.0, oxlint-tsgolint 7.1.2000, tsrs 7.1.0, Biome 2.6.12, knip 6.59.0.
- hono 5.0.7, drizzle-orm 0.45.4 (1.0 is still rc), bullmq 6.9.10: see [services](services.md).

## 2. Defaults

### Pick the compiler per repository

| Repository | Type checker today |
| --- | --- |
| plain TS on Node, or a bundler without its own file format | `typescript@7.1` (verified) [SRC-TS-003] |
| Bun service | `bun check` (a port of the Go compiler; add `--all`, it shortens the list) or `tsc` 7.1; both found the same 63 errors in one of our services (supported, lab) [SRC-TS-018] |
| Vue, Nuxt | TypeScript 6.0. `vue-tsc` 3.4.5 allows 7 in its peer range but crashes on 7.1.2 (verified, lab); `@vue/content-mapper` is alpha |
| Astro | TypeScript 6.0: `@astrojs/check` 0.9.12 peers on `^5 \|\| ^6` (verified) [SRC-TS-025] |
| Svelte | 7.1 is in the peer range of `svelte-check` 4.8.2 (supported) [SRC-TS-025] |
| typed ESLint | 6.0 installed as `typescript`, 7.1 beside it for `tsc` (verified) [SRC-TS-005] |

- Go 5.9 -> 6.0 -> 7.1, not in one jump: 6.0 names each deprecated option, 7 only removes it (verified) [SRC-TS-001] [SRC-TS-002]. Control: `tsc` on 6.0 with no `ignoreDeprecations` in any tsconfig; it does not silence anything in 7.
- Side by side: `"typescript": "npm:@typescript/typescript6@^6.0.2"` (binary `tsc6`) plus `"@typescript/native": "npm:typescript@^7.1.2"` (binary `tsc`) (verified) [SRC-TS-002].

### tsconfig that earns its cost

```jsonc
{ "compilerOptions": {
  "target": "es2025", "module": "nodenext",  // bundler or Bun: "preserve" + "moduleResolution": "bundler"
  "types": ["node"],                          // [] is the default since 6.0
  "noUncheckedIndexedAccess": true, "exactOptionalPropertyTypes": true, // not part of strict
  "verbatimModuleSyntax": true, "erasableSyntaxOnly": true,             // Node runs the file as is
  "noImplicitReturns": true, "noFallthroughCasesInSwitch": true, "noImplicitOverride": true,
  "allowImportingTsExtensions": true, "noEmit": true, "skipLibCheck": true } }
```

- Changed defaults since 6.0: `strict` true, `module` esnext, `target` the newest stable year, `types` `[]`, `rootDir` the config's folder, `noUncheckedSideEffectImports` true (verified) [SRC-TS-001]. State `target`: the default moves with the compiler (7.1 adds es2026) [SRC-TS-003].
- `tsc --init` in 7.1.2 writes `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`: the team's own starting point is stricter than `strict` (verified, lab).
- Emitting packages: drop `noEmit`, set `rootDir: "./src"`, use `rewriteRelativeImportExtensions`. Add `isolatedDeclarations` only when another tool emits the declarations; the TypeScript team calls it case by case (verified) [SRC-TS-010].
- `skipLibCheck` also hides errors in your own `.d.ts` files (supported) [SRC-TS-004]. Control: put own types in `.ts`.
- One tsconfig per runtime environment (server, browser, tests), joined by references (verified) [SRC-TS-011].

### Type design

- **State as a discriminated union**, never several booleans or optional fields that depend on each other. Every switch ends in `default: x satisfies never` (verified) [SRC-TS-009]. Control: the compiler, plus `switch-exhaustiveness-check`, which by default does not accept a `default` as handling a union member [SRC-TS-015].
- **Lookup instead of switch** for plain mappings: `{...} as const satisfies Record<Kind, X>` reports missing and extra keys and keeps the literal types (verified) [SRC-TS-008].
- **Infer inside, annotate at the edge**: let locals infer; annotate exported functions whose inferred type is large or crosses a package. It also speeds up declaration emit (supported) [SRC-TS-004].
- **Brand** an id or unit only where two values of the same primitive meet and a mix-up costs something (`UserId` and `TenantId`, cents and euros). The parser is the only place that casts (context-dependent). Control: the schema's `.brand()`; review any other `as UserId`.
- **`const T extends readonly X[]`** when a shared function needs the caller's literals, instead of `as const` at every call (verified) [SRC-TS-007]. It only affects literals written in the call, not a variable passed in.
- **Do not write a type guard TypeScript infers**: since 5.5 `xs.filter(x => x !== undefined)` narrows by itself (verified) [SRC-TS-010]. A hand-written `x is T` is an unchecked cast.
- **Conditional, mapped, template literal types** pay off when one source of truth (routes, schema, event map) derives types for many call sites. They cost more than they give when they have one caller, imitate a runtime parser, or need `as unknown as` inside. Rule: at most one level of `infer`, a name, and a type test (`expectTypeOf` in vitest) (judgment, context-dependent).
- Extend with `interface A extends B, C`, not `B & C & {}`: conflicts are reported and relations are cached (supported) [SRC-TS-004].

### Errors as values

- Expected outcomes the caller must handle (not found, conflict, declined) return `{ ok: true; value } | { ok: false; error }` with a discriminated `error`. Defects and broken invariants throw. At the outer edge, one handler maps both (judgment, context-dependent).
- Start with that four-line type. A library earns its place when many fallible steps chain: `better-result` 3 has generator composition and keeps defects apart from typed errors [SRC-TS-019]. `neverthrow` last released in 2025-02 [SRC-TS-025]. Effect is an architecture, adopted by a repository decision, never inside a feature.
- Rethrow with `new Error("what was attempted", { cause })`. Control: `only-throw-error`, `no-floating-promises`.

### Runtime validation

- Schema first, type inferred from it; one library per repository. Accept `StandardSchemaV1` in a shared helper instead of a library type; zod and valibot both implement it (verified, lab) [SRC-TS-014].
- Server: zod. Its author's cold start figures make the size irrelevant there (supported) [SRC-TS-012]. Browser: measure, then valibot or `zod/mini` (section 4).
- `z.object` and `v.object` strip unknown keys silently; use `z.strictObject` where an unknown key is a caller's mistake (verified, lab) [SRC-TS-013].
- With `exactOptionalPropertyTypes`, `.optional()` still allows `undefined`; write `.exactOptional()` for "absent or a value" (verified, lab).
- `z.compile(schema)` only on a measured hot path: 1.8x on 5 keys, about 7 KB gzip more, built with `new Function`, so a strict CSP turns it off; compile the final schema, derived ones are not compiled (supported) [SRC-TS-012].

### Node as the platform

- Node runs `.ts` by itself, stable since 24.12, and never type checks (verified) [SRC-TS-006]. For scripts and services without decorators, `tsx` and a build step can go. Limits: no `.tsx`, enums, parameter properties, runtime namespaces, tsconfig `paths`, or `.ts` below `node_modules`; imports need the `.ts` extension. Linked workspace packages work, because their real path is outside `node_modules` (verified, lab).
- Aliases: `package.json` `"imports": { "#/*": "./src/*" }` works in Node and TypeScript 6+ (verified) [SRC-TS-001]. `paths` works only where a bundler repeats it.
- `node --test` fits a small package without a transform. `mock.module` is still "early development" and coverage experimental, so an app on vitest stays there (verified) [SRC-TS-017].
- `node --permission` with explicit `--allow-fs-read`, `--allow-net` is stable and catches accidents. Node says it does not stop malicious code; it is no sandbox for agent output or plugins (verified) [SRC-TS-016]. Find the needed grants with `--permission-audit`.
- Built in on Node 26: `Temporal`, `Map.getOrInsert`, `RegExp.escape`, `Error.isError` (verified, lab). `Error.isError` is not Baseline in browsers [SRC-TS-025].

### Lint with types

- The rules that find real bugs need types: `no-floating-promises`, `no-misused-promises`, `await-thenable`, `switch-exhaustiveness-check`, `only-throw-error`. Without them an unawaited promise passes every gate.
- oxlint: `oxlint --type-aware` with `oxlint-tsgolint` (60 of 62 typed rules) or `tsrs` (verified) [SRC-TS-020]. Default here: `oxlint-tsgolint`; try `tsrs` when time or memory hurts, since its speed figures come from its makers and 7.1 is its first stable release [SRC-TS-021].
- Of the five, oxlint enables only `no-floating-promises` and `await-thenable` by default, as warnings with exit code 0. Name all five as `error`, or pass `--deny-warnings` as well (verified, lab).
- For Vue, Astro and Svelte files use typescript-eslint: oxlint's type-aware mode does not read them (supported). In a Nuxt repository give it one `tsconfig.lint.json` through `project`; `projectService` loads a program per tsconfig and can run a CI job out of memory. Include the browser tests in it, or a missing `await expect` goes unseen.
- Set `ignoreVoid: false`: `void` counts as handled by default and hid a real defect. The rules do not read templates, so an async handler in `@click` handles its own error.
- typescript-eslint supports `<6.1.0`; its TypeScript 7 backend is experimental and not faster without `--concurrency` (verified) [SRC-TS-005]. Keep it where Vue or custom rules need it.
- Biome's `noFloatingPromises`, `noMisusedPromises` and `useExhaustiveSwitchCases` are still nursery: fine as formatter and linter, not as the typed gate (verified) [SRC-TS-022].

### Dead code and supply chain

- `knip` 6 parses with oxc, so the TypeScript version does not matter to it. Add `knip --production`: the plain run counts a test as a user and keeps dead code alive (verified) [SRC-TS-023].
- pnpm 12 defaults: one day `minimumReleaseAge`, unreviewed build scripts fail the install, no git or tarball subdependencies. Not default: set `trustPolicy: no-downgrade` (verified) [SRC-TS-026]. Pin `packageManager`; then a misspelled setting is an error, not a silent gap [SRC-TS-026].
- Bun has no cooldown by default and allows scripts of a built-in package list. Set `[install] minimumReleaseAge = 86400` (seconds; pnpm counts minutes) and `"trustedDependencies": []` or your own list (verified) [SRC-TS-027].
- A lockfile scanner must read pnpm's two-document lockfile; one that does not reports zero dependencies and passes (verified) [SRC-TS-026]. Prove the CVE gate once with a known bad version.

## 3. Traps: before -> now

- `"baseUrl": "."` with `"@/*": ["src/*"]` -> no `baseUrl`, `"@/*": ["./src/*"]`; an error in 7 [SRC-TS-001].
- `moduleResolution: "node"`, `target: "es5"`, `outFile`, `esModuleInterop: false`, `module Foo {}` -> removed [SRC-TS-001].
- "Cannot find name 'process'" after the upgrade -> add `types`, not an install [SRC-TS-001].
- Output in `dist/src` after the upgrade -> set `rootDir` [SRC-TS-001].
- `tsc file.ts` beside a tsconfig -> error; use `-p`, or `--ignoreConfig` on purpose [SRC-TS-001].
- `tsc --noEmit` on a root config with `"files": []` and references -> checks nothing, exit 0. Use `tsc -b` or the framework's command (verified, lab).
- Two TypeScript versions installed under aliases -> `node_modules/.bin/tsc` was the old one in our lab. Print `tsc -v` in the CI step.
- `import ts from "typescript"` in a script -> 7.1 has `typescript/sync`, `typescript/async`, `typescript/ast`; `API` and programs hold native memory, so declare them with `using` [SRC-TS-003].
- `tsc --runExternalCode` for content mappers executes packages: never on an untrusted pull request with secrets [SRC-TS-003].
- `z.coerce.boolean()` on an env value: `"false"` becomes `true` -> `z.stringbool()` (verified, lab).
- `import { z } from "zod"` in code bundled by esbuild ships every locale (92 KB gzip instead of 25) -> `import * as z from "zod"`. Rolldown (Vite 8) drops them either way (verified, lab).
- `A.extend().extend()` chains -> `z.object({ ...A.shape, ...B.shape, x })`; chained `extend` grows quadratically for the checker, and 49 in a row failed with TS2589 (verified, lab) [SRC-TS-013].
- `JSON.parse(s) as T`, `as unknown as T` -> parse with the schema; each cast needs a reason in the diff.
- `enum` and `constructor(private x)` -> `as const` object with a union type, plain fields; held by `erasableSyntaxOnly`.

## 4. Performance and footprint

- Checker: `tsc --noEmit --extendedDiagnostics` (Files, Instantiations, Check time, Memory). First `--listFilesOnly` for files that do not belong. Setting `types` alone saved 20 to 50 percent in projects the team looked at [SRC-TS-001]. Then `--generateTrace <dir>`.
- 7 against 6: 8 to 12x on full builds; 7.1 took 17 to 54 percent off 7.0 and used 27 to 49 percent less memory, all vendor figures [SRC-TS-002] [SRC-TS-003]. In CI set `--checkers` to the cores you have: more costs memory, and a fixed number keeps results equal across machines [SRC-TS-002].
- Type cost, lab: a template literal over three 26-letter unions makes 18,425 types; four fail with TS2590. A branded string with a parser costs 155. Investigate a change that adds more than 20 percent instantiations (our threshold, hypothesis).
- Validator in the browser, two-field login schema, minified and gzip, esbuild / Rolldown (lab): zod 25.0 / 22.2 KB, `zod/mini` 5.1 / 4.9 KB, valibot 1.4 / 1.4 KB. Worth a change on a public first-load page; not in an admin tool that already ships zod. Two libraries in one bundle is the worst case.
- Zod's own page calls the size rarely relevant, valibot's page the opposite; both are interested parties [SRC-TS-012] [SRC-TS-028]. The size on your route decides.

## 5. Checks at the moment of change, fastest first

```sh
pnpm exec oxlint --type-aware --deny-warnings <changed files>   # typed bugs
pnpm exec tsc -v && pnpm exec tsc -b --noEmit     # single config: tsc --noEmit -p . ; Bun: bun check
pnpm exec vitest run --since-last-run             # 5.1, experimental; the full `vitest run` before the push
pnpm exec knip && pnpm exec knip --production
pnpm install --frozen-lockfile && pnpm audit --audit-level high && pnpm audit signatures
```

- `bun check` writes errors to stdout and its summary to stderr, and a failed setup reads "checked 0 files": a gate needs `2>&1` and must require a completed run. Bun installs `@types/bun` beside each workspace, so a root config names it by path in `types`.
- `oxlint-tsgolint` is a glibc binary: on Alpine it fails with a misleading ENOENT until `gcompat` is installed. Give the typed rules their own config when one tsconfig exists only after a framework build (Nuxt).
- `await server.stop()` in Bun before closing database connections; without it a request in flight gets a 500.
- Prove a gate once: put `const x: number = "a"` and an unawaited promise into a file it should cover and see it fail. `oxlint --type-check` covers only files oxlint lints, so it does not replace `tsc` (verified) [SRC-TS-020].

## 6. Fit

- Existing repository: turn on `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes` or a typed rule as its own change with a ratchet, not inside a feature. Do not rewrite enums or classes that no runtime trips over.
- Phase: in evaluation keep `strict`, one parser at the boundary and the unawaited promise rule; brands and type tests can wait. Tests and security do not.
- Decorator frameworks (Nest, TypeORM) cannot run on Node's type stripping; keep their compiler [SRC-TS-006].
- Left out: compiling TypeScript to native code (`bun compile`, `tsn`): new this month, vendor figures only. `wshobson/agents` typescript-advanced-types: correct but a textbook of generics; it has no TypeScript 6 or 7, prefers type-level builders and a hand-written form validator over a schema, and names type cost without a way to measure it [SRC-TS-029].
- Unsettled: whether `tsrs` or `tsc` will be the common checker in a year; whether errors as values lower defect rates (we found practice, no study).
