# Swift and native macOS apps

Checked 2026-12-30. "Probe" means run here on macOS 27.2.1 with Xcode 27.3 on a disposable package; it is one machine and one toolchain.

## Intent

- For: A Mac or iPhone app that behaves like part of the system.
- Use when: native windows, menus, audio, sensors, energy use matter.
- Not when: a web page does the job, or the same app must run on other platforms first.
- You pay with: Apple's yearly SDK rhythm and platform-only skills.
- Reopen the choice when: the app no longer uses anything native.

## 1. Versions checked

- Swift 6.4.4, 2026-12-16; ships in Xcode 27.3. Swift 6.5 is in the changelog, not released [SRC-SW-001] [SRC-SW-002].
- There is no "Swift 7 mode": the strictest language mode is 6; newer behavior arrives as named upcoming features [SRC-SW-002].
- macOS 27 SDK. Xcode 27 runs on Apple silicon only; a deployment target of 27.0 no longer builds Universal by default [SRC-SW-004].
- SwiftPM 6.4 builds with Swift Build by default; `--build-system native` is deprecated (verified, probe) [SRC-SW-001].
- swift-format ships in the toolchain as `swift format`. SwiftLint 0.65.1, 2026-08-21, is a separate dependency [SRC-SW-011] [SRC-SW-012].

## 2. Defaults

**Build settings**
- `swift-tools-version: 6.2` or newer, so isolation and warning settings live in the manifest and Linux CI compiles with the same rules (verified) [SRC-SW-003]. Control: compiler.
- UI and executable targets: `.defaultIsolation(MainActor.self)`. Core and library targets: leave it `nonisolated`; Apple recommends main-actor-by-default for the app module and UI modules, not for general libraries (verified) [SRC-SW-005] [SRC-SW-006]. Control: compiler.
- Every target: `NonisolatedNonsendingByDefault`, `InferIsolatedConformances`, `.treatAllWarnings(as: .error)`. Add `ExistentialAny`, `MemberImportVisibility`, `InternalImportsByDefault` where the codebase already does (context-dependent). Migrate one feature at a time: `swift package migrate --to-feature <Name>` (verified, probe: command exists).
- `.strictMemorySafety()` only on targets that hold unsafe pointers or parse untrusted bytes. The release post calls it opt-in for the strongest security needs (supported) [SRC-SW-003].

**Concurrency**
- Start on the main actor. Introduce concurrency only when a trace shows the main thread is the problem (supported) [SRC-SW-006].
- Move CPU work off with `@concurrent` on the one function that computes. `Task {}` does not leave the actor; `Task.detached` drops priority and context and is rarely the answer. Control: review of `Task.detached`, then the Hangs trace.
- Let ownership flow before adding `Sendable`: value types, then main-actor classes (implicitly Sendable), then `Mutex` from `Synchronization`, then an actor. `@unchecked Sendable` and `nonisolated(unsafe)` need the invariant in a comment. Control: grep gate in CI on new occurrences, plus the thread sanitizer.
- Cleanup that must finish: `defer { await ... }` with `withTaskCancellationShield` (Swift 6.4) (verified) [SRC-SW-001]. The shield is for short cleanup, not for ignoring cancellation.
- Untyped `throws` stays the default. Use `throws(E)` only when callers in the same package handle every case, in pass-through generics, or in constrained code (verified) [SRC-SW-007]. Control: review; no lint exists.

**SwiftUI**
- Owner holds `@State private var model = Model()` with an `@Observable` class; children take a plain `let`, `@Bindable` only when they need a binding [SRC-SW-008]. Control: access level checked by grep, see traps.
- Read the narrowest property in each `body`. An `@Observable` collection read by every row invalidates every row; give each row its own observable or precomputed flag (verified) [SRC-SW-009]. Control: SwiftUI instrument, cause graph.
- Keep view identity stable: one view with changing modifiers instead of `if/else` with two similar views; ids from the domain, never `UUID()` made in `body`; no `AnyView` where `@ViewBuilder` works (supported) [SRC-SW-010].
- Do not store view-building closures. Call the builder in `init` and store its result; closures capture the parent and widen invalidation (verified) [SRC-SW-009].
- `onGeometryChange` with a threshold or `containerRelativeFrame` before `GeometryReader` (supported) [SRC-SW-009].
- Liquid Glass belongs to controls and navigation. Take it from standard toolbars, sidebars, sheets and `.buttonStyle(.glass)`; group the few custom `glassEffect` views in one `GlassEffectContainer`; delete custom backgrounds behind bars, sheets and popovers (verified) [SRC-SW-013]. Control: screenshots in light, dark, increased contrast, reduced transparency.

**Package layout without an Xcode project**
- Core target in plain Swift that builds on Linux; app target appended under `#if os(macOS)` in the manifest. Logic that cannot be tested in the Linux container is in the wrong target. Control: `swift test` in the pinned `swift:<version>` image.
- A script assembles the `.app`, signs, verifies. Do not hardcode `.build/release`: ask `swift build -c release --show-bin-path` (verified, probe: the path is now `.build/out/Products/Release`).
- Subprocesses: `swift-subprocess` 1.0 for new async code; leave working `Process` code alone (supported) [SRC-SW-001].

**Signing and privacy**
- Own Mac only: ad hoc signature plus `--options runtime`. Other people's Macs: Developer ID, hardened runtime, secure timestamp, no `get-task-allow`, `notarytool submit --wait`, `stapler staple` (verified) [SRC-SW-014]. A Developer ID certificate and account are owner decisions.
- App Sandbox is mandatory only for the Mac App Store (verified) [SRC-SW-015]. Outside the store, sandbox apps that parse foreign data; write the reason down when a tool cannot live in it.
- Entitlements: only those used, never a key with value false [SRC-SW-016]. Control: diff `codesign -d --entitlements -` against the checked-in file.
- Privacy manifest: the collected-data part applies on all platforms; the required-reason API part does not list macOS (verified) [SRC-SW-017]. A private Mac app that collects nothing needs no ritual manifest (inference).

## 3. Traps (before -> now)

- **Wrong SDK stamp.** SwiftPM 6.4 with Swift Build links the executable with `sdk` equal to the deployment target, not the SDK used. Probe: built with SDK 27.3, target 26.0, `dyld` reports 26.0; `--build-system native` reports 27.3. macOS gates behavior on the linked SDK: on macOS 27.2.1 `foregroundStyle` on a `TextField` prompt is ignored with stamp 26.0 and applied with 27.3 (verified by probe, no upstream issue found).
  Fix after the build, before signing: read the SDK the compiler used from the symbols, `dwarfdump --debug-info --recurse-depth=0 App.dSYM` (`DW_AT_APPLE_sdk`), and write it with `vtool -set-build-version macos <minos of the binary> <sdk> -replace`. Linker flags would state the minimum macOS a second time, and `xcrun --show-sdk-version` can disagree with the compiler: with Xcode selected, `SDKROOT` reaches only the manifest. Gate: compare the stamp with the symbols on the signed app. The right stamp switches behavior on, so look at every screen once.
- **`@State` default runs on every view init** -> with Xcode 27 `@State` is a macro that evaluates it once, also on older systems [SRC-SW-018]. Only when the property is `private`: five inits of a view created 5 models with an internal `@State`, 0 with a private one (verified, probe). An older SDK keeps the old behavior.
- Setting a `@State` in `init` that also has a default value -> compile error now; drop the default [SRC-SW-018].
- `UIDesignRequiresCompatibility` to postpone Liquid Glass -> ignored when building for macOS 27 [SRC-SW-019].
- Command Line Tools alone build a SwiftUI app -> the 27 SDK needs the `@State` macro plugin from Xcode (hypothesis, not re-tested).
- "nonisolated async runs in the background" -> only without `NonisolatedNonsendingByDefault`. With it the function stays on the caller's actor; the same code changes thread by flag (verified, probe) [SRC-SW-020].
- `Task { try work() }` swallowed the error -> 6.4 warns (`NoUseUnstructuredThrowingTask`), which is an error under warnings-as-errors. Handle the error inside; `_ =` only hides it [SRC-SW-002].
- `ObservableObject`, `@Published`, `@StateObject` -> `@Observable` with `@State`. `PreviewProvider` -> `#Preview`. `FileDocument` -> `Document` [SRC-SW-004] [SRC-SW-018].
- Menu item icons -> hidden by default on macOS 27 (whether the SDK or the running system decides was not settled); an icon-only item needs explicit visibility [SRC-SW-018].
- `altool` -> gone since 2023, use `notarytool` [SRC-SW-014]. Intel software stops with macOS 28 [SRC-SW-018].
- XCTest for new tests -> Swift Testing: `#expect`, `arguments:`, `processExitsWith:` for `precondition` paths (verified, probe). XCTest stays for UI automation. The final XCTest line "Executed 0 tests" is normal; read the Swift Testing summary.

## 4. Performance and footprint

Measure a release build, same data, three runs, before and after.

- Hangs: `xcrun xctrace record --template 'Time Profiler' --instrument Hangs --output run.trace --launch -- App.app/Contents/MacOS/App`, then `xcrun xctrace triage run.trace --style hangs --format markdown`. New in 27.3, readable by an agent, needs both instruments (verified, probe on a trivial process) [SRC-SW-021].
- SwiftUI: template `SwiftUI`, then `xctrace show --object-graph` for the cause graph. Instruments marks a body over 500 microseconds orange and over 1000 red; fix red ones on a repeated path first (verified) [SRC-SW-009].
- Memory: `footprint -p App`, not RSS; `leaks App`, `heap App`; `footprint --sample 5` during a long run. Worth a change: growth that does not level off (our rule).
- Energy: `sudo powermetrics --samplers tasks --show-process-energy -n 3`, app idle and window closed. The number is a relative proxy, so compare builds on the same machine [SRC-SW-022]. Idle CPU above zero usually means a timer or a repeating animation.
- Size: `strip -x` before signing; Swift release binaries carry large local symbol tables, so expect about half the size and measure yours. `-Osize` rarely adds much after stripping. Release builds already write a `.dSYM` beside the program: keep it with the app, and let the packaging script fail when its UUID differs.

## 5. Checks, fastest first

1. `swift format lint --strict --recursive Package.swift Sources Tests`
2. `swift build` (warnings are errors)
3. `swift test --filter <Suite>`, then `swift test`; flaky: `--maximum-repetitions 50 --repeat-until fail`
4. The same tests in the pinned Linux image
5. `swift test --sanitize=thread` when a lock, `@unchecked Sendable` or a callback thread changed
6. Bundle, then `codesign --verify --strict`, the entitlement diff and the SDK stamp gate
7. `xctrace` and `footprint` only when the change claims or risks performance

## 6. Fit

- Never flip isolation settings together with a feature. They change where code runs; separate commit, tests before and after.
- `maxWidth` layouts, glass and motion polish belong to mature products. Tests, signing checks and warnings-as-errors apply from the first slice.
- SwiftLint: skip while compiler plus `swift format` hold the rules. Add it for a rule you can name, such as banning `Task.detached`.
- Architecture frameworks (TCA and similar): left out. `@Observable` plus a plain core target covers small apps; adopt only where the codebase already did.
- SBOM: `swift package generate-sbom --sbom-spec cyclonedx` exists since 6.4 (verified, probe). Pointless for a package without dependencies.
- Not covered: iOS, SwiftData, App Store submission, Embedded Swift, Instruments on Linux.
- Practitioner guides [SRC-SW-023] agree on Observation and avoiding `AnyView`, but contain blanket bans (all GCD, all `onTapGesture`) without evidence. Not adopted.
- Not settled: whether the SDK stamp is a bug or intended; how much `defaultIsolation` costs in large mixed modules; no independent benchmark of Liquid Glass cost on macOS was found.
