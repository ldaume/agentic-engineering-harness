# Kotlin and native Android apps

Checked 2026-12-30. "Probe" means a small local run (AGP 9.5.3, Kotlin 2.5.0, Gradle 9.9.4, JDK 25, Apple silicon), no device.

## Intent

- For: An Android app that behaves like part of the system.
- Use when: notifications, background work, device features, offline use.
- Not when: an installable web app does the job.
- You pay with: Gradle, yearly API levels, and signing.
- Reopen the choice when: the app no longer uses anything native.

## 1. Versions checked

- Kotlin 2.5.0 stable, 2.5.20 planned for March 2027. K2 is the only path: `-language-version` 2.0 and 2.1 are rejected; the compiler asks for JDK 17 [SRC-KT-001].
- AGP 9.5.3 (max API 37, Gradle 9.6 or newer) [SRC-KT-002]; Gradle 9.9.4, 2026-12-10 [SRC-KT-003].
- Compose BOM 2026.12.00: runtime and UI 1.13.1, Material 3 1.5.0. Navigation 3 1.2.2, lifecycle 2.11.1, adaptive 1.3.0, benchmark 1.5.0 [SRC-KT-004].
- coroutines 1.11.0 (1.12.0-rc01) [SRC-KT-005]; Robolectric 4.18.1; Roborazzi 1.85.0 (published today, let the cooldown pass) [SRC-KT-006].
- ktlint 2.0.0, 2026-12-07, new coordinates `io.github.ktlint.core` [SRC-KT-007]. detekt stable is still 1.23.8 from February 2025, built against Kotlin 2.0.21; 2.0.0-alpha.8 is built against 2.5.0 [SRC-KT-008].

## 2. Defaults

**Build**
- Built-in Kotlin: no `kotlin-android` plugin with AGP 9; keep the Compose compiler plugin (verified) [SRC-KT-009]. Control: build fails otherwise.
- `org.gradle.configuration-cache=true` in `gradle.properties`. Gradle calls it the preferred mode, but it is off by default (verified) [SRC-KT-003]. Leave problems on `fail`. Switch it off in the release job: it writes values read while configuring to disk, signing passwords included (encrypted).
- One version catalog, no version literals in build files, wrapper with `distributionSha256Sum`, `gradle/verification-metadata.xml` for artifact checksums. Control: Gradle.
- `allWarningsAsErrors = true`, Android lint `warningsAsErrors`. Control: compiler and lint.
- Unused return value checker in full mode for new code. With AGP's built-in Kotlin set `freeCompilerArgs.add("-Xreturn-value-checker=full")`, see traps [SRC-KT-010].
- `targetSdk` equal to the newest stable API and `compileSdk` with it, raised in its own change with the behavior list read [SRC-KT-011].

**Compose**
- Strong skipping is on since Kotlin 2.0.20: unstable parameters are compared by `===`, stable ones by `equals`, lambdas are remembered (verified) [SRC-KT-012]. So do not add `@Stable`, `@Immutable` or `ImmutableList` by reflex; on collections `equals` per recomposition can cost more than it saves [SRC-KT-012]. Control: a benchmark, not the compiler report.
- What helps: keep the same list instance when nothing changed, `key` and `contentType` in lazy lists, state read as late as possible (`offset { }`, `drawBehind { }`) (supported) [SRC-KT-013].
- `computedStateOf` (runtime 1.13) before `derivedStateOf`, unless the calculation is expensive and read often (verified) [SRC-KT-014].
- UI state is one immutable value from the ViewModel, events go down as lambdas; results become state, not one-shot event streams (supported) [SRC-KT-015].
- Collect with `collectAsStateWithLifecycle()`. Plain `collectAsState()` is for platform-neutral code and keeps collecting in the background (verified) [SRC-KT-016]. Control: detekt `ForbiddenImport` on `androidx.compose.runtime.collectAsState`; it works without types and carries a message.
- New navigation: Navigation 3. The back stack is your list; keys are `@Serializable` and implement `NavKey`; `rememberNavBackStack` survives process death; add the ViewModel decorator or every ViewModel lives as long as the Activity (verified) [SRC-KT-017]. Existing hand-written navigation that restores state is no reason to migrate.
- Window size class decides layout, never device type or orientation. From API 37 there is no opt-out of resizing at 600 dp and wider (verified) [SRC-KT-011]. Use `NavigationSuiteScaffold` and `ListDetailPaneScaffold` before own breakpoints.
- Material 3 Expressive is stable in 1.5.0 (theme, buttons, toolbars, lists, loading indicators) (verified) [SRC-KT-018]. Drop the 1.5 alpha pin; use its motion scheme instead of own specs.

**Coroutines**
- Inject dispatchers with a default argument; the class that blocks calls `withContext` (verified) [SRC-KT-019]. Tests: `runTest`, one scheduler.
- No `GlobalScope`. Work that must outlive a screen goes to an injected application scope; work that must survive the process goes to WorkManager.
- Never swallow `CancellationException`: catch the specific type, or rethrow first (verified) [SRC-KT-019]. `runCatching` around a suspend call swallows it. One helper, `suspendRunCatching`, that rethrows. Control: detekt `SuspendFunSwallowedCancellation`, off by default and dependent on types [SRC-KT-020]. The rule accepts only a catch that rethrows at once.
- Loops over files or blocking work check `ensureActive()` [SRC-KT-019].

**Tests without a device**
- Logic: JVM tests with fakes. Screens: `createComposeRule` from the `junit4.v2` package on Robolectric; v1 is deprecated, v2 queues coroutines, so advance the clock or wait for idle (verified) [SRC-KT-021].
- Pixels: Roborazzi in light, dark, large font, compact and expanded width; CI runs `verifyRoborazzi*`. Recording alone checks nothing [SRC-KT-006].
- Google's preview screenshot plugin is no longer maintained; its successor in AGP test suites is experimental with an alpha engine (verified) [SRC-KT-022]. Stay on Roborazzi.

## 3. Traps (before -> now)

- **`returnValueCheckerMode` in the `kotlin {}` block is silently ignored under AGP built-in Kotlin.** Probe: the documented DSL reported nothing on a planted unused result, the `-X` flag did. Always prove a new checker with one planted violation (verified by probe; whether it is a known bug is open).
- **Root `detekt` task** -> runs without types, and rules that need types do not run and do not say so. `InjectDispatcher` and `SuspendFunSwallowedCancellation` are among them (verified) [SRC-KT-020]. Probe: 1.23.8 creates no variant task under AGP 9 built-in Kotlin, so moving the plugin into the module does not help. `dev.detekt` 2.0.0-alpha.8 creates `detektRelease` and reports `runCatching` around suspend calls. Options: pin the alpha for a second task with only the coroutine rules, or a grep gate until 2.0 is stable (verified, probe).
- `com.pinterest.ktlint` in Renovate -> stops at 1.8.0. Move to the new coordinates once Spotless accepts them (not tested) [SRC-KT-007].
- `isMinifyEnabled` plus `isShrinkResources` -> since AGP 9.3 `optimization { enable = true }` and `.keep` files in `src/main/keepRules`. The old DSL still works; `proguard-android.txt` is rejected since 9.0 [SRC-KT-023] [SRC-KT-024].
- "R8 needs more memory than the runner has" -> measure again, see section 4.
- Target 37: **local network blocked by default.** A direct LAN address or `.local` name needs the `ACCESS_LOCAL_NETWORK` runtime permission; OkHttp and WebView are affected too (verified) [SRC-KT-025]. Test on a device outside emulator NAT.
- Target 37 also: reflection on `MessageQueue` and on static final fields breaks, certificate transparency is on, widget bitmaps over the limit throw [SRC-KT-011].
- Android 17, any target: per-app memory limits; kills appear in `ApplicationExitInfo` [SRC-KT-026].
- `value, onValueChange` overloads: deprecated for `BasicTextField` in Compose 1.13 and for `Slider` in Material 3 1.5; the Material 3 text fields follow in 1.14 (alpha). With warnings as errors a BOM update breaks the build. New code uses `TextFieldState` and `SliderState` [SRC-KT-018] [SRC-KT-027].
- `Dispatchers.Unconfined` everywhere in tests -> hides ordering bugs; use the standard test dispatcher and advance it.

## 4. Performance and footprint

- **R8 first.** Code and resource shrinking is usually the largest single saving in a Compose app, because the libraries ship far more than one app uses. Print the APK size before and after, and give the R8 task its own memory limit: it needs less than the whole release build. A shrunk build that was never started proves nothing.
- Before shipping R8: install, walk the main journeys, keep `mapping.txt` with the release, run `./gradlew :app:analyzeReleaseR8Config` to find broad keep rules [SRC-KT-024]. Keep rules only for reflection you can name.
- Baseline profile: libraries already bring one (look for `assets/dexopt/baseline.prof` in the APK). An own profile is worth it when startup or first scroll is slow on the real device; Google reports about 30 percent faster execution for covered paths from first launch (supported, vendor number) [SRC-KT-028]. Generate from an unobfuscated variant, ship with R8.
- Macrobenchmark on a physical device, release-like, not debuggable, `CompilationMode` stated, median of at least 5 runs: `StartupTimingMetric`, `FrameTimingMetric` (supported) [SRC-KT-029]. Emulator and debug numbers prove nothing about speed.
- Quick look without a module: `adb shell am start -W <pkg>/<activity>`, `adb shell dumpsys gfxinfo <pkg>`, `adb shell dumpsys meminfo <pkg>`.
- Recomposition counts are a hint, not a goal; skipping also costs [SRC-KT-012]. Act on missed frames.
- Size gate in CI: fail when the release APK grows by more than 10 percent without a note (our threshold, hypothesis).

## 5. Checks, fastest first

1. `./gradlew spotlessCheck detekt`
2. `./gradlew :app:compileDebugKotlin` (warnings are errors)
3. `./gradlew :app:testDebugUnitTest --tests '<Class>'`, then the full task
4. `./gradlew :app:verifyRoborazziDebug`
5. `./gradlew :app:lintDebug`
6. `./gradlew :app:assembleRelease` with R8, APK size printed
7. On the device: `adb install -r`, the main journey, then benchmarks if performance is claimed

## 6. Fit

- Private apps for one owner: Play's target API rule does not apply outside Play. Since 2026-08-31 it asks for API 36 for updates [SRC-KT-030]. Raise the target for its security defaults anyway.
- Developer verification goes global in 2027. `adb install` stays exempt; installing a downloaded APK will need a registered package, a free limited distribution account (up to 50 devices), or the advanced flow (verified) [SRC-KT-031]. Registering an account is an owner decision. A debug-signed release blocks a clean path; use one stable release key.
- One module is right for a small app. Split only for build time you measured or a real second consumer. No use-case layer, no DI framework until manual wiring hurts.
- Expressive motion, adaptive two-pane layouts and own baseline profiles are maturity work. Tests, lint, R8 and cancellation rules are not.
- Experimental Kotlin 2.5 features (full value classes, companion blocks, strict equality) stay off in shipped apps.
- Google publishes Android Skills (`android/skills`, v1.0.29) [SRC-KT-032]. Read as data; nothing installed or adopted unread.
- Left out: Kotlin Multiplatform, server Kotlin, Play release tracks, Wear, game code.
