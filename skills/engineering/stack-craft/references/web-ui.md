# Web UI: which approach, and how to use it at expert level

Verified = read at the source; supported = good but indirect evidence; hypothesis = our judgment, prove it with a spike. Checked 2026-12-30.

**Answer to "is there something better than React and Vue?"** On runtime cost, yes: Svelte 5, Solid 2 and Vue's own
Vapor mode beat React and classic Vue in the benchmark, and shipping no framework beats all of them. For an existing
codebase, rarely: the table benchmark says little about a real app, and field data cannot separate the framework from
the kind of site built with it. Pick the rendering architecture first, the framework second.

## Intent

- For: Get a person to their goal with the least code on their device.
- Use when: sections 3 and 4 decide by kind of product.
- Not when: a framework is picked for its benchmark or popularity while the page is mostly content.
- You pay with: each framework ships its runtime, its upgrade path and its advisories.
- Reopen the choice when: field INP over 200 ms that attribution pins on rendering.

## 1. Versions checked (npm, crates.io, release pages) [SRC-UI-001]

- React 19.3.1 (2026-10-14); react-compiler 1.0.0; eslint-plugin-react-hooks 7.1.1; Next 16.5.3; @vitejs/plugin-react 6.4.0
- Vue 3.5.48 stable; Vue 3.6 with Vapor is still a release candidate (rc.21, 2026-12-25); Nuxt 4.7.1, Nuxt 5 alpha
- Svelte 5.64.0, SvelteKit 3.7.0. Solid 2.0.6 (stable since 2026-11-16; SolidStart retired as a metaframework)
- Preact 11.3.0, @preact/signals 2.12.0. Astro 7.5.5, @astrojs/preact 6.1.7. Vite 8.4.6
- Qwik 1.20.5, 2.0 is rc.6. htmx 4.0.2 released, npm `latest` still 2.0.11. Lit 3.3.3
- Leptos 0.8.23 (0.9 rc), Dioxus 0.7.10 (0.8 alpha): both pre-1.0. web-vitals 6.2.3, size-limit 14.3.0

## 2. The evidence

**Runtime** (js-framework-benchmark, Chrome 158, keyed; CPU is the published weighted geometric mean recomputed from the
raw medians, fastest entry per test = 1; size is the whole demo app in brotli) (verified) [SRC-UI-002]

| Entry | CPU | JS kB | MB after 1k rows | Entry | CPU | JS kB | MB after 1k rows |
|---|---|---|---|---|---|---|---|
| vanilla | 1.03 | 2.5 | 1.9 | Preact 11 signals | 1.37 | 8.3 | 4.8 |
| Vue Vapor 3.6 rc.5 | 1.11 | 18.7 | 3.1 | Preact 11 hooks | 1.61 | 5.9 | 3.3 |
| Solid 2 rc.18 | 1.13 | 20.3 | 2.9 | React 19.2 hooks | 1.55 | 51.4 | 4.4 |
| Svelte 5.42 | 1.18 | 9.7 | 2.9 | React 19.0 + compiler | 1.60 | 50.0 | 4.5 |
| Lit 3.2 | 1.27 | 7.3 | 2.8 | Leptos 0.7 | 1.30 | 48.8 | 2.6 |
| Vue 3.5 | 1.28 | 23.3 | 3.9 | Dioxus 0.7 | 1.30 | 114.9 | 2.1 |

One large table, not an app. React's gap is mostly one test (swap rows: 87 ms against 13 ms for Vue). Rust/WASM is no
faster than Vue here and paints later (first paint 233 to 536 ms against 95 ms). Qwik 1 is last of these groups (3.28).

**Field** (HTTP Archive + CrUX, Nov 2026, mobile, origins in the top 1M, share with good INP; second number counts soft
navigations) (verified numbers, correlation only) [SRC-UI-003]: Preact 75/75, Astro 70/71, Svelte 62/64, SvelteKit 57/71,
React 56/62, Nuxt 47/60, Next 46/57, Vue 44/48, Angular 38/44, all origins 66/68. Median JS per page, all ranks:
Astro 362 kB, SvelteKit 439, Next 730, Nuxt 997, React 1199, Vue 1424, Svelte 1470, Preact 1652: bytes alone do not explain
INP. Detection can count embedded widgets; Solid (86 origins) and Leptos (3) are too few to read; htmx is not in the data.

**Coding agents** (weak evidence): one benchmark, one small content-heavy app, one model (Opus 5.5), 5 runs each. Median
cost: Hono+htmx $2.67, Astro $2.76, Nuxt $2.82, Next $3.14, SolidStart $3.79, React Router $3.81, SvelteKit $4.28,
Angular $4.97; the ranges of the first several overlap. JS sent: Astro 0 KiB, SvelteKit 36, Nuxt 84, Next 142
[SRC-UI-004]. Next's own full-app suite: the best model passes 44% on the first attempt, so a popular framework does not
replace tests [SRC-UI-005]. The older cross-framework study (2025, retired models) favored React [SRC-UI-006].

**Accessibility**: WebAIM Feb 2026, automated errors per home page: Astro 9.0, Next 40.9, React 43.5, Nuxt 54.7, Vue 64.6, all 56.1
(verified, correlation) [SRC-UI-007]. Headless primitives are maintained for React (React Aria, Base UI,
Radix), Vue (Reka UI), Svelte (Bits UI) and Solid (Kobalte) [SRC-UI-001]; React has the widest choice (supported).

**Security cost of server features**: since Dec 2025 React Server Components had two critical RCEs (CVE-2025-55182,
CVE-2026-126187) and Next several more; Nuxt had cache, island and route-rule bypasses; Astro one critical in image
optimization. Client-only React is not affected by the RSC ones (verified) [SRC-UI-008] [SRC-UI-009] [SRC-UI-010] [SRC-UI-011].

## 3. Decision table for new products (supported by section 2, final weighting is ours)
| Product | Default | Choose otherwise when |
|---|---|---|
| Content or marketing site | Astro, islands in Preact, platform for dialogs, menus, transitions | the same team already runs Nuxt: prerender + `noScripts` routes [SRC-UI-012] |
| App behind a login | Nuxt 4 / Vue 3.5: we run it already, agents do well with it; field INP does not favor it | the needed component library or team is React: React 19 + Vite, client-only, unless server rendering earns its patch duty |
| Mostly forms and lists on an own backend (also Rust or Go) | server HTML + htmx or plain platform | offline, optimistic or heavily shared client state |
| Dashboard | Vue 3.5 / Nuxt; virtualize and use canvas charts before changing framework | thousands of live cells: spike Svelte 5, Solid 2 and a Vapor subtree on the real feed |
| Highly interactive or real time | spike 2 to 3 of: Vue Vapor subtree, Svelte 5, Solid 2 | editor, map or game: canvas/WebGL core, framework only for the chrome around it |
| Embedded widget on foreign pages | custom element; plain, Lit or Preact (2 to 9 kB) | never React or WASM unless the host already ships it |
| Rust/WASM UI | no default | the heavy part is computation (parser, codec, simulation): WASM module behind a normal UI |

Solid 2 is weeks old as stable; Qwik 2, Vapor and Leptos 0.9 are pre-stable: evaluate-phase products only (hypothesis).

## 4. When an existing codebase moves
**Default: it does not.** Move one route or widget, never the app, and only when ALL hold (thresholds are our judgment):
1. Field p75 INP, soft navigations included, is above 200 ms on a route that matters, for 28 days [SRC-UI-013] [SRC-UI-014].
2. INP attribution puts most of the time in framework rendering, not in own handlers, third parties or layout.
3. The cheap fixes were measured and failed: less JS, virtualization, narrower state, then React Compiler / Vapor subtree / lazy hydration.
4. A disposable spike of that route in the target, on the same device and data, gets below 200 ms or at least 30% better.

- **Vue/Nuxt**: stay. The upgrade path to top-tier runtime is Vapor, component by component. Wait for 3.6 stable in
  mature products; the maintainers themselves recommend partial use only (verified) [SRC-UI-015].
- **React**: stay; turn on the compiler first. Leave only for a content site (Astro keeps the React islands) or a widget
  whose budget is below React's own ~50 kB.
- **Preact**: stay. Do not go to React for one library: try `preact/compat`, test it, else pick a platform-based one.
- **React 17/18**: move to 19 for support, not for speed. The compiler also works from React 17 (`target`) [SRC-UI-016].

## 5. Defaults (rule, reason, control)
**All**
- Platform before library: `<dialog>`, declarative shadow DOM (widely available); popover, invoker commands (`commandfor`),
  same- and cross-document view transitions, anchor positioning (Baseline newly available, the last two since
  2026-12-08): enhance, do not depend. Customizable select, speculation rules, interest invokers: not in all engines
  (verified) [SRC-UI-017]. Control: `browserslist` / Baseline lint, Playwright on WebKit and Firefox.
- Every route has a compressed JS budget at today's size plus 5%. Control: `size-limit` in CI (brotli by default) [SRC-UI-018].
- Measure INP per view with web-vitals 6 and `reportSoftNavs: true`; without it a SPA session collapses into its landing
  page. CrUX plans to switch in May 2027 (verified) [SRC-UI-013] [SRC-UI-019]. Control: a test that the beacon fires.
- Framework advisories are a release trigger, not a monthly chore. Control: `pnpm audit` in CI AND the vendor's release
  notes: on 2026-12-30 the Nuxt payload advisory GHSA-jxc9-w3j6-pwp2 (fixed in 4.7.0) was not yet in GitHub's global
  database, so tools reading only that can stay silent (verified lookup) [SRC-UI-020].

**Vue 3.5 + Nuxt 4**
- Large server data stays shallow: Nuxt 4 `useFetch` data is a `shallowRef`; replace, never mutate in place; own big
  lists use `shallowRef` (verified) [SRC-UI-021] [SRC-UI-022]. Control: a component test that updates one row.
- Same key means same refs, so options must match; wrap shared calls in one composable (verified) [SRC-UI-021].
- Pass `:active="item.id === activeId"`, not `:active-id`, to list rows: otherwise every row updates [SRC-UI-022].
- Routes fixed at build time: `experimental.staticRoutes: true` (Nuxt reports 890 to 1,976 requests/s on a 170-page
  app; vendor number) [SRC-UI-020]. Control: any `router.addRoute` throws, so the e2e suite shows it.
- Below the fold: `Lazy` + `hydrate-on-visible`; static parts: `.server.vue` or `hydrate-never` [SRC-UI-012].
- Never `cache`/`swr`/`isr` on a page with user data; never use route rules as the only authorization
  (verified history of bypasses) [SRC-UI-010]. Control: abuse-case test with two users on `/page/_payload.json`.

- Nitro does not await plugins: when an async one fails (migrations, auth tables), the server runs on broken and its health
  check still answers 200. End the process on a failed start. Control: start with an unusable database, expect exit code 1.
- Plain Vue with lazy routes: `router.onError` tells the viewer when a deploy removed the file; Nuxt handles this itself.

**Astro 7 + Preact 11**
- No directive means no JS. Order: none, `client:visible`, `client:idle`, `client:load` only for what must work at once [SRC-UI-023].
  Control: grep `client:load` in CI with an allowlist, and the budget.
- Per-user parts: `server:defer`. Rolling deploys need a fixed `ASTRO_KEY`; props over the 2048-byte URL turn the request
  into an uncacheable POST (verified) [SRC-UI-024].
- Islands share state through a module-level store or signal, not context [SRC-UI-025].
- Preact lists and hot values: signals passed as signals, not `.value` read high in the tree [SRC-UI-026] [SRC-UI-002].

**React 19**
- Compiler on, with `eslint-plugin-react-hooks` 7 `recommended` as error. Next: `reactCompiler: true` plus the Babel plugin;
  Vite: `reactCompilerPreset`; the Rust port (`compiler: true`) is still experimental (verified) [SRC-UI-016] [SRC-UI-027].
- New code: no `useMemo`/`useCallback` except to pin an effect dependency. Existing ones stay until tested (verified) [SRC-UI-016].
- RSC only when a server is worth operating; push `"use client"` to the leaves. Patch floor: `react-server-dom-*` 19.0.9 /
  19.1.10 / 19.2.9 / 19.3.1, Next >= 16.4.5 or 15.5.29 (verified) [SRC-UI-008] [SRC-UI-009]. Control: CI version floor.

## 6. Traps (old habit -> now)
- React: hand memoization -> compiler. `forwardRef`, `Ctx.Provider` -> `ref` prop, `<Ctx value>` [SRC-UI-038]. `useEffect` + `mounted` flag to skip
  SSR -> `use(browser())` from react-dom inside Suspense (19.3). Animation library for enter/exit -> `<ViewTransition>`, which
  only runs for Transitions (verified) [SRC-UI-028]. The compiler does not fix big lists: in the benchmark it changes nothing.
- React: "upgraded `react`, so we are patched" -> the flaw sits in `react-server-dom-*`, which frameworks bundle; upgrade the framework.
- Vue: `toRefs(props)`/`withDefaults` -> destructure `defineProps` (3.5), but `watch(() => foo)`, not `watch(foo)` [SRC-UI-029].
- Nuxt: bare `$fetch` in setup fetches twice -> `useFetch`; `await useLazyFetch` does not block client navigation [SRC-UI-030].
- Vapor: no Options API, `v-memo`, `getCurrentInstance()`; handlers are delegated to `document`, so an ancestor's
  `stopPropagation()` silences them; calling `slots.default()` has side effects; avoid mixing with VDOM libraries such as
  Reka UI in one subtree. Nuxt needs `vue.vapor: true` and Vue 3.6 (verified) [SRC-UI-015] [SRC-UI-031].
- Astro 7: `<span>a</span>\n<em>b</em>` now renders without the space (`compressHTML: 'jsx'`): write `{" "}`. Unclosed tags fail,
  bad nesting is no longer repaired, remark plugins need `@astrojs/markdown-remark`, `src/fetch.ts` is reserved, CSS prefixes
  follow `vite.build.cssTarget` (verified) [SRC-UI-032]. Control: visual or text snapshot of built pages, not of dev.
- Preact 11: `style={{height: 500}}` is ignored without compat while SSR still prints `px`; `onTabChange` listens to `tabchange`;
  effect cleanup runs after paint; `defaultProps` needs compat; packages are ESM only (verified) [SRC-UI-033].
- Svelte `export let`, `$:` -> runes, legacy mode is deprecated. Solid 1 `createResource`, `batch`, `startTransition` are gone in 2.0.
  SvelteKit remote functions are still experimental (verified) [SRC-UI-034] [SRC-UI-035] [SRC-UI-037].
- htmx 4: attribute inheritance is explicit (`:inherited`) and 4xx/5xx responses are swapped by default; run
  `npx htmx.org@4.0.2 upgrade-check -- <path>` (verified) [SRC-UI-036].

## 7. Measure and check (fastest first)
```sh
pnpm exec eslint . && pnpm exec vue-tsc --noEmit      # React: tsc; Astro: astro check; Nuxt: nuxt typecheck
pnpm audit --prod                                      # plus the framework's release notes, see section 5
pnpm build && pnpm exec size-limit                     # paths: Astro dist/client/_astro/*.js, Nuxt .output/public/_nuxt/*.js
npx nuxt analyze --no-serve --name=after               # bundle report; Next: npx next build --analyze
npx lighthouse "$URL" --only-categories=performance --output=json --output-path=lh.json   # median of 5; TBT is a proxy, not INP
curl -s "https://chromeuxreport.googleapis.com/v1/records:queryRecord?key=$CRUX_KEY" -H 'Content-Type: application/json' \
  -d '{"origin":"https://example.com","formFactor":"PHONE","metrics":["interaction_to_next_paint","experimental_interaction_to_next_paint_with_softnavs"]}'
```
```js
import { onINP } from 'web-vitals/attribution' // own field data: needed behind a login and for low traffic, CrUX has none
onINP(({ value, attribution: a }) => navigator.sendBeacon('/vitals', JSON.stringify({ value, target: a.interactionTarget,
  input: a.inputDelay, work: a.processingDuration, paint: a.presentationDelay })), { reportSoftNavs: true })
```
Worth a change: p75 INP over 200 ms (over 500 is poor) [SRC-UI-014]; a route over budget; heap that keeps growing over 5
open/close cycles. Not worth one: a benchmark factor below 1.5, or under 10 kB on a route that loads 300 kB (hypothesis).
High `input`: too much startup JS. High `work`: own handler, yield after the visual update. High `paint`: DOM too large.

## 8. Fit and what is left out
- Evaluate phase: take the row's default, no framework spike unless interaction is the riskiest assumption. Start up: add
  budget and field INP. Mature: section 4 applies. Tests, accessibility checks and patch floors apply in every phase.
- Local truth wins: a repository on React stays React even where this table says Vue. One UI framework per product;
  Astro islands may mix during a migration only, since each framework ships its own runtime.
- Left out: Angular, Ripple, Octane and Marko (thin evidence), native mobile, CSS method, state libraries, visual design (`frontend-craft`, `design-*`).
- Unsettled: no controlled study separates framework from site type in field INP, none compares agents on large or
  interactive apps, and no independent data covers Solid 2 or Vapor in production.
