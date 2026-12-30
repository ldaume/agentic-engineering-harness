# Python: operations scripts, hooks and small tools

Scope: mostly standard-library scripts with unittest; sometimes a tool with dependencies. Marks: verified (read at the
source or run in a probe on 2026-12-30), supported, context-dependent, hypothesis.

## Intent

- For: The shortest path from an idea to a working script, and the home of data and model libraries.
- Use when: operations scripts, data work, model training, a library that exists only there.
- Not when: a long-running service with a tight memory or latency budget, or a UI.
- You pay with: types are optional, start time and CPU cost more.
- Reopen the choice when: start time or CPU still dominates after lazy imports.

## 1. Versions checked (2026-12-30)

- Python 3.15.3 (3.15.0 on 2026-10-09), 3.14.11. Bugfix branches: 3.13, 3.14, 3.15; 3.11 and 3.12 security only; 3.10 has
  reached end of life [SRC-PY-001] [SRC-PY-003] [SRC-PY-020]
- uv 0.14.0, ruff 0.17.8 [SRC-PY-020]
- Type checkers: ty 1.5.0 (1.0 on 2026-12-01), pyrefly 1.5.3, mypy 2.5.0, pyright 1.1.414 [SRC-PY-020] [SRC-PY-009]
- pytest 9.2.0, hypothesis 6.179.0, pydantic 2.14.4 [SRC-PY-020]

Know the interpreter that really runs the script. macOS still ships `/usr/bin/python3` as 3.9.6 (verified on Darwin 27.2),
and `#!/usr/bin/env python3` takes whatever PATH offers. State the floor in the script and test on it.

## 2. Defaults

Interpreter
- New service or tool: 3.14 or 3.15. Machine-wide script: write for the oldest interpreter it can meet; the floor decides
  the syntax, not taste. Control: `ruff check --target-version py3XX` and one CI job on the floor version.
- Free threading is supported, but single-thread code runs 1 to 8 percent slower and an extension that is not ready turns
  the GIL back on (verified) [SRC-PY-004]. Use it only for CPU-bound threads you have measured.
- JIT: still called experimental in 3.15, with a mean gain of 7 to 8 percent on x86-64 Linux and single cases from 15
  percent slower to over 100 percent faster (verified) [SRC-PY-001]. Never a reason to choose or to tune.
- Template strings (3.14) return a `Template`, not a string; they help only when a library consumes them, for example for
  SQL or HTML. Do not write your own processor for one call (verified; advice is judgment) [SRC-PY-005].

Startup time (it counts for hooks and CLIs that start on every action)
- 3.15 has `lazy import x` at module level. On an older floor it is a SyntaxError; there use
  `__lazy_modules__ = ["urllib.request", "tempfile"]` above ordinary imports, which older versions ignore (verified,
  probed on 3.9.6 and 3.15.3) [SRC-PY-001] [SRC-PY-021]. A lazy import fails at first use, so import what must exist eagerly.
- Probe with unused `urllib.request`, `tempfile`, `subprocess`, `argparse`: 43 ms down to 20 ms median of 60 runs; a bare
  interpreter takes 16 ms (verified on one laptop under load) [SRC-PY-021].

Dependencies
- A script stays standard library until a dependency removes real risk. With a dependency: inline metadata (PEP 723),
  `uv run --script`, and `uv lock --script` for a lockfile beside it (verified) [SRC-PY-006].
- Projects: `uv sync --locked` in CI, `[tool.uv] exclude-newer = "7 days"` as cooldown, `uv audit` for known
  vulnerabilities, `[tool.uv.audit] malware-check = true` for a check during sync (off by default) (verified) [SRC-PY-007].

Lint and types
- ruff without a `select`: since 0.16 the default set has 413 rules instead of 59, including parts of B, S, UP, SIM, BLE
  and PLW1510 (verified) [SRC-PY-008]. An old `select = ["E", "F"]` now switches checks off: remove it, use
  `extend-select`. E711, E712, E721 and F403 left the default set.
- One type checker as the gate. New or untyped code: ty, fast and usable without
  annotations. It never reports a missing annotation; add ruff's ANN rules for that (verified) [SRC-PY-009] [SRC-PY-021].
  Existing mypy or pyright setup: keep it. Plugins or strict legacy config: mypy (judgment).
- Conformance: pyrefly 1.5.0 99.7, ty 1.0.0 96.9, pyright 95.9, mypy 2.4.0 75.7 percent. The table's owners advise against
  choosing by it (verified) [SRC-PY-010]. False positives on your own code decide.
- Typing that pays: public function signatures, `TypedDict` or a dataclass for JSON that travels through several
  functions, `Literal` plus `assert_never` for closed sets, `NewType` for ids. Annotating locals or test bodies does not
  (judgment). A function returning `str | bool` costs every caller a check: split it.

Data shapes
- Inside the program: `@dataclass(frozen=True, slots=True, kw_only=True)` (3.10+). At a trust boundary: pydantic v2 if it is
  already there or the shape is nested, else an explicit parse function. Dataclasses check nothing at runtime, and pydantic
  converts input unless strict mode is on (verified) [SRC-PY-011]. Parse once with `model_validate_json`; build a
  `TypeAdapter` once at module level (verified) [SRC-PY-011].

Subprocess and files
- `subprocess.run([...], check=True, timeout=N, capture_output=True, text=True, encoding="utf-8")`. Write `check=False` when
  you read the return code. Control: PLW1510 (default) for `check`; we found no ruff rule for a missing timeout, so an
  AST test of about ten lines holds it (verified for `check`) [SRC-PY-008] [SRC-PY-012].
- A timeout kills the direct child only. In the probe the grandchild lived on. For shells and test runners start with
  `Popen(..., start_new_session=True)` and on timeout `os.killpg(proc.pid, signal.SIGKILL)` (verified, probed)
  [SRC-PY-012] [SRC-PY-021].
- No `shell=True` with a value you did not write; S602 is not in the default set, add it (verified)
  [SRC-PY-008]. For git and similar tools put `--` before user-supplied paths.
- State files: write to a temporary file in the same directory, flush, `os.fsync`, then `os.replace`, which is atomic on one
  filesystem (verified) [SRC-PY-013]. Two processes: `fcntl.flock` on a separate lock file, never on the file you replace.
- Untrusted path: `(root / name).resolve()` first, then `is_relative_to(root.resolve())`; `is_relative_to` alone compares
  text and ignores `..` (verified) [SRC-PY-014].
- `tarfile.extractall(path, filter="data")`, explicit until the floor is 3.14, where it became the default. It blocks the
  worst cases, not all (verified) [SRC-PY-015].
- Always pass `encoding="utf-8"`. UTF-8 is the default only from 3.15 on (verified) [SRC-PY-001]. Control: PLW1514, which
  fires for targets below 3.15 and is a preview rule [SRC-PY-008].

Tests
- unittest is fine for standard-library scripts: `subTest`, `enterContext`, `addClassCleanup`, `--durations` (verified)
  [SRC-PY-016]. Move to pytest for fixtures or parametrization you would otherwise rebuild; it runs unittest classes as is.
- Hypothesis for parsers, round trips and "any order of operations" (stateful tests) [SRC-PY-017].
- A hook or CLI is tested as a process: stdin, exit code, stdout, stderr. Import the function for the edge cases.

## 3. Traps: before -> now

- `pip install` and `requirements.txt` -> `uv add`, `uv.lock`; `black`, `isort`, `flake8` -> ruff.
- `Optional[X]`, `List[X]` -> `X | None`, `list[X]` (3.10+; on 3.9 only in annotations with the future import).
- `from __future__ import annotations` everywhere -> needless from 3.14 on, annotations are evaluated lazily (verified)
  [SRC-PY-003]. Keep it while the floor is lower.
- `cProfile` first -> `python -m profiling.sampling run script.py`, or `dump <pid>` for a hung process (3.15); needs root on
  macOS (verified) [SRC-PY-018].
- `object()` as a missing-value marker -> `sentinel` builtin on 3.15; constant dict -> `frozendict` (verified) [SRC-PY-001].
- `isinstance(x, dict)` -> misses `frozendict`; use `Mapping` in library code (verified) [SRC-PY-001].
- `tempfile.mktemp`, fixed names under `/tmp` -> `TemporaryDirectory` or `mkstemp` (verified) [SRC-PY-013].
- `except Exception: pass` in a hook -> decide fail open or fail closed, write the reason to stderr, test that path.
- `assert` for validation -> disappears under `-O`; raise.

## 4. Performance and footprint

- `python3 -X importtime script.py 2>&1 | sort -t'|' -k2 -n | tail` shows the costly imports (verified flag) [SRC-PY-019].
  A script that runs on every action deserves work above about 50 ms; a nightly job does not (judgment).
- Batch processes: one `git` call with many paths beats many calls. Count spawns before tuning Python.
- Keep standard library while the work is I/O. Rewrite in Rust or Go when startup or CPU still dominates after lazy imports,
  and a measurement says so.
- Image: slim base with pinned digest, `uv sync --locked --no-dev`, `UV_COMPILE_BYTECODE=1` for faster starts [SRC-PY-007].

## 5. Checks, fastest first

1. `ruff check` and `ruff format --check` (pin the version; the default set changes between minors)
2. `ty check` or `uv check`, which runs ty today (verified) [SRC-PY-007]
3. `python3 -X warn_default_encoding -W error::EncodingWarning -m unittest` on a floor below 3.15 [SRC-PY-019]
4. `python3 -m unittest discover -s tests --durations 10`, then the same on the floor interpreter
5. `uv audit` where a lockfile exists, also on a schedule

## 6. Fit

- One script with no dependencies needs no `pyproject.toml`, no virtual environment and no package layout. Add a
  `ruff.toml` with `target-version` once there are several.
- Turning ruff or ty on in an old codebase: fix the rules that find bugs (PLW1510, BLE001, union attribute errors), record the
  rest as a baseline that may only shrink. No mass reformat inside a feature change.
- Early phase: skip types inside functions and skip Hypothesis. Never skip timeouts, atomic writes or path checks.
- Left out: web frameworks, data science, asyncio, packaging for PyPI, C extensions.
- Open: whether ty or pyrefly will be the long-term default; both reached 1.0 in 2026, so evidence is thin.
