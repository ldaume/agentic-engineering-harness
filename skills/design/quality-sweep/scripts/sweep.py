#!/usr/bin/env python3
"""Quality sweep: run the design loop and the writing gate on every page a change reaches.

    sweep.py scope [--base REF | --all]          print the URLs a change reaches
    sweep.py run   [--base REF | --all | --url /path ...] [--jev] [--audience TEXT]
    sweep.py judge --url /path --rule RULE --verdict pass|fail --reason TEXT
                                                  record your verdict on a screenshot question Jev
                                                  could not decide (open the shots it names first)
    sweep.py keep  --rule RULE --reason TEXT [--url /path] [--everywhere]
                                                  move the last run's new failures of RULE into
                                                  the baseline with the reason
    sweep.py check [--base REF]                   exit 1 when watched files changed and no
                                                  passing sweep covers the current tree

Scope follows impact, not the diff: a changed page reaches its own URL, a changed component,
layout, style or module reaches every page that imports it (relative imports and configured
aliases, followed transitively), and a file outside the import graph (content, data) reaches
the pages a config rule maps it to. Dynamic routes are swept through their configured sample
URLs. Config: `.quality-sweep.json` at the repository root (see references/config.md).

`run` builds and serves the site itself (the configured `build` and `serve`) and stops the
server afterwards; it refuses when something already answers at `base_url`, because a server
left running holds an old build (`--reuse-server` when you started it for this very tree). Each page gets the design
loop (design-review) and the writing gate (writing-core); failing design findings and writing
errors are compared with the kept findings in `quality-sweep-baseline.json`, and any finding
not kept there fails the run. Writing warnings and advisory design findings are listed for a
person to judge and never fail it. Evidence goes to `.quality-sweep/evidence.json` with a
fingerprint of every watched file, so `check` can tell whether it still covers the tree.
Exit code 1 on a new failure.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CONFIG_FILE = ".quality-sweep.json"
BASELINE_FILE = "quality-sweep-baseline.json"
OUT_DIR = ".quality-sweep"
EVIDENCE = OUT_DIR + "/evidence.json"
PAGE_EXT = {".astro", ".md", ".mdx", ".html", ".svelte", ".vue", ".tsx", ".jsx"}
SOURCE_EXT = PAGE_EXT | {".ts", ".js", ".mjs", ".cjs", ".css", ".scss", ".json"}
RESOLVE_EXT = ["", ".ts", ".tsx", ".js", ".mjs", ".jsx", ".astro", ".css", ".scss", ".md", ".mdx", ".vue", ".svelte", ".json",
               "/index.ts", "/index.js", "/index.astro"]
IMPORT = re.compile(r"""(?:\bfrom|\bimport|@import|\brequire\()\s*\(?\s*['"]([^'"]+)['"]""")
LAYOUT = re.compile(r"""^layout:\s*['"]?([^'"\s]+)""", re.M)  # Markdown pages name their layout in frontmatter
HERE = Path(__file__).resolve().parent
CHECKER_RULES = "sweep."
# Rules about the phone width: no defect on a fixed layout such as an A4 one-pager (config `fixed`).
RESPONSIVE = {"wcag.reflow", "wcag.overflow", "layout.phone"}
PHONE_MAX_PX = 600  # a viewport or width band below this is a phone width


def phone_only(finding, below=PHONE_MAX_PX):
    """True when the design loop saw the finding only below `below` px ("390 light", "360-456 px", "phone-light")."""
    where = (finding.get("detail") or {}).get("where")
    items = where if isinstance(where, list) else [w.strip() for w in str(where or "").split(",") if w.strip()]
    def phone(item):
        if item.startswith("phone"):
            return True
        widths = [int(n) for n in re.findall(r"\d+", item.split(" ")[0])]
        return bool(widths) and max(widths) < below
    return bool(items) and all(phone(i) for i in items)


# The known fix per rule, handed to the agent with each new failure so the fix loop applies it
# instead of asking. A rule missing here needs judgment; content and brand choices are asked.
REMEDIES = {
    "layout.alignment": "put the cards on CSS subgrid (grid-row: span N; grid-template-rows: subgrid) so matching parts share rows",
    "tell.misaligned-cards": "put the cards on CSS subgrid (grid-row: span N; grid-template-rows: subgrid) so matching parts share rows",
    "type.small-text": "raise the text to at least 12 px; if it no longer fits, cut content (ask which) rather than shrink it",
    "type.widow": "text-wrap: balance on headings, text-wrap: pretty on copy; reword only if one long word remains",
    "layout.edge-near-miss": "line the text edges up exactly: same padding, or pull chips out by border plus padding",
    "type.scale-near-duplicate": "merge the two near sizes into one step of the type scale",
    "wcag.contrast": "darken or lighten the token until the pair reaches 4.5:1 (3:1 for large text) in both schemes",
    "wcag.targets": "give the target at least 24x24 px, or 24 px of space to its neighbors",
    "wcag.non-text-contrast": "raise the border or icon color to 3:1 against its background",
    "wcag.overflow": "let the content wrap or scroll inside its own box at that width",
    "wcag.reflow": "let the layout reflow to one column at 320 px without horizontal scrolling",
    "render.hidden-at-rest": "keep the content visible without scrolling or script; animate only transform and opacity",
    "render.text-occluded": "move or resize the box that covers the text, or give it a lower stacking order",
    "tell.glow": "drop the coloured glow; use a border or a plain shadow",
    "tell.gradient": "replace the decorative gradient with a solid surface from the palette",
    "tell.emoji-icons": "use the installed icon set or no icon",
    "tell.centered": "left-align running text in a reading column; center only short, isolated elements",
    "tell.ai-sparkle": "drop the sparkle or star icon; name what the feature does",
    "tell.logo-wall": "replace the logo row with one named, checkable proof",
    "design.color": "reduce to the palette's neutrals plus one accent used for emphasis",
    "design.cta": "give the main action the one filled primary style; make the others links or secondary",
    "design.balance": "spread the content across the grid or narrow the container",
}

DOCUMENT = "pdf:"  # a PDF in the pages folder: text gate only, since no DOM or browser view is reliable  # a checker that crashed or a page that did not answer: never kept


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def load_config(repo):
    path = Path(repo) / CONFIG_FILE
    if not path.exists():
        return None
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg.setdefault("aliases", {}); cfg.setdefault("routes", {}); cfg.setdefault("skip", []); cfg.setdefault("extra", [])
    bad = [r for r in cfg.get("roots", []) if r.strip("./") == "" or r.startswith(("/", ".."))]
    if not cfg.get("roots") or bad:
        raise SystemExit(f"{CONFIG_FILE}: roots must name source folders inside the repository, not {bad or 'nothing'}")
    return cfg


def watched(cfg, rel):
    return any(rel == r or rel.startswith(r.rstrip("/") + "/") for r in cfg["roots"]) or any(fnmatch.fnmatch(rel, e["glob"]) for e in cfg["extra"])


def tree_files(repo):
    names = git(repo, "ls-files", "-z", "-co", "--exclude-standard").split("\0")
    return [f for f in names if f and (os.path.islink(Path(repo) / f) or (Path(repo) / f).is_file())]


def fingerprint(repo, cfg):
    """sha256 over each watched path, NUL, its bytes (a symlink: its target text, as git stores it), NUL.
    The harness push hook recomputes this byte for byte; change both together."""
    h = hashlib.sha256()
    for rel in sorted(f for f in tree_files(repo) if watched(cfg, f)):
        path = Path(repo) / rel
        h.update(rel.encode() + b"\0")
        if os.path.islink(path):
            h.update(os.readlink(path).encode())
        else:
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 16), b""):
                    h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()


def _resolve(repo, src, spec, aliases):
    spec = spec.split("?")[0]
    if spec.startswith("."):
        base = (Path(repo) / src).parent / spec
    else:
        hit = next((a for a in sorted(aliases, key=len, reverse=True) if spec == a or (a.endswith("/") and spec.startswith(a))), None)
        if hit is None:
            return None
        base = Path(repo) / aliases[hit] / spec[len(hit):] if hit.endswith("/") else Path(repo) / aliases[hit]
    for ext in RESOLVE_EXT:
        p = Path(os.path.normpath(str(base) + ext))
        if p.is_file():
            try:
                return p.relative_to(Path(repo).resolve()).as_posix()
            except ValueError:
                return None  # resolves outside the repository
    return None


def importers(repo, cfg):
    repo = Path(repo).resolve()
    rev = {}
    # tsconfig-style keys ("@/*": "src/*") mean the same prefix as "@/": "src/".
    aliases = {k[:-1] if k.endswith("/*") else k: v[:-1] if k.endswith("/*") and v.endswith("/*") else v for k, v in cfg["aliases"].items()}
    for rel in tree_files(repo):
        if Path(rel).suffix not in SOURCE_EXT or os.path.islink(repo / rel) or not any(rel.startswith(r.rstrip("/") + "/") for r in cfg["roots"]):
            continue
        text = (repo / rel).read_text(encoding="utf-8", errors="ignore")
        for spec in IMPORT.findall(text) + (LAYOUT.findall(text) if rel.endswith((".md", ".mdx")) else []):
            target = _resolve(repo, rel, spec, aliases)
            if target:
                rev.setdefault(target, set()).add(rel)
    return rev


def page_urls(cfg, rel):
    pages = cfg["pages_dir"].rstrip("/") + "/"
    if rel.startswith(pages) and rel.endswith(".pdf") and not any(fnmatch.fnmatch(rel, g) for g in cfg["skip"]):
        return [DOCUMENT + rel]
    if not rel.startswith(pages) or Path(rel).suffix not in PAGE_EXT or any(fnmatch.fnmatch(rel, g) for g in cfg["skip"]):
        return []
    if rel in cfg["routes"]:
        return list(cfg["routes"][rel])
    parts = list(Path(rel[len(pages):]).with_suffix("").parts)
    if any("[" in p for p in parts):
        return []  # dynamic route without configured samples: nothing to visit
    if parts and parts[-1] == "index":
        parts.pop()
    return ["/" + "/".join(parts)]


def scope(repo, cfg, changed):
    if CONFIG_FILE in changed:
        return all_urls(repo, cfg)  # the config decides what a page is, so every page is in question
    rev = importers(repo, cfg)
    seen, todo = set(), [c for c in changed if watched(cfg, c)]
    for c in changed:
        todo += [p for e in cfg["extra"] if fnmatch.fnmatch(c, e["glob"]) for p in e["pages"]]
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += rev.get(x, ())
    return sorted({u for rel in seen for u in page_urls(cfg, rel)})


def all_urls(repo, cfg):
    return sorted({u for rel in tree_files(repo) for u in page_urls(cfg, rel)})


def resolve_base(repo, base):
    """The base as a commit sha, so no ref name ever reaches git as an option."""
    if base.startswith("-") or not re.fullmatch(r"[\w./@^~-]+", base):
        raise SystemExit(f"refusing base {base!r}: not a plain ref name")
    try:
        return git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", base + "^{commit}").strip()
    except subprocess.CalledProcessError:
        raise SystemExit(f"base {base!r} is not a commit here; fetch it first")


def changed_files(repo, base):
    committed = git(repo, "diff", "-z", "--name-only", f"{resolve_base(repo, base)}...HEAD").split("\0")
    tokens, pending = git(repo, "status", "--porcelain", "-z", "-uall").split("\0"), []
    while tokens:
        t = tokens.pop(0)
        if len(t) > 3:
            pending.append(t[3:])
            if "R" in t[:2] or "C" in t[:2]:
                tokens.pop(0)  # a rename's or copy's source path follows
    return sorted({f for f in committed + pending if f})


def kept_key(f):
    return f.get("rule", ""), f.get("element", "")


def new_failures(failures, kept):
    def is_kept(f):
        return any(kept_key(k) == kept_key(f) and k.get("url", "*") in ("*", f["url"]) for k in kept)
    return [f for f in failures if not is_kept(f)]


def load_baseline(repo):
    path = Path(repo) / BASELINE_FILE
    kept = json.loads(path.read_text(encoding="utf-8")).get("kept", []) if path.exists() else []
    checker = [k for k in kept if str(k.get("rule", "")).startswith(CHECKER_RULES)]
    if checker:
        raise SystemExit(f"{BASELINE_FILE}: a checker error ({checker[0]['rule']}) cannot be kept; fix the run instead")
    missing = [k for k in kept if not k.get("reason")]
    if missing:
        raise SystemExit(f"{BASELINE_FILE}: every kept finding needs a reason; missing on {missing[0]}")
    return kept


def _version_key(path):
    return tuple(int(n) if n.isdigit() else 0 for n in path.name.split("."))


def find_script(skill, rel, here=HERE):
    # The flat Skill store (~/.agents/skills/<name>), the catalog (skills/<family>/<name>), or a
    # plugin cache (cache/<marketplace>/<plugin>/<version>/<name>, one plugin per family), where
    # the newest cached version of the sibling plugin wins.
    for root in [here.parents[1], *sorted(here.parents[2].glob("*"))]:
        if (root / skill / rel).is_file():
            return root / skill / rel
    if len(here.parents) > 3:
        depth = len(Path(rel).parts) + 1  # from the script up to the version directory
        cached = sorted((p.parents[depth - 1] for p in here.parents[3].glob(f"*/*/{skill}/{rel}")), key=_version_key)
        if cached:
            return cached[-1] / skill / rel
    raise SystemExit(f"{skill}/{rel} not found beside this Skill; install {skill}")


def slug(url):
    return url.replace(DOCUMENT, "pdf_").strip("/").replace("/", "_") or "_home"


def design_loop(cfg, node="node"):
    script = find_script("design-review", "scripts/design-loop.mjs")

    def check(url, out):
        out = Path(out)
        report = out / "design-loop.json"
        report.unlink(missing_ok=True)  # an old report must never stand in for a crashed run
        proc = subprocess.run([node, str(script), cfg["base_url"].rstrip("/") + url, "--out", str(out)], capture_output=True, text=True)
        if proc.returncode not in (0, 1) or not report.exists():
            return [{"rule": "sweep.error", "element": "design-loop", "status": "fail", "detail": (proc.stderr or proc.stdout)[-400:]}]
        data = json.loads(report.read_text(encoding="utf-8"))
        visual = (data.get("tiers") or {}).get("visual", "ran")
        state = [] if visual == "ran" else [{"rule": "sweep.visual", "element": "", "status": "skipped", "detail": {"reason": visual}}]
        found = state + [{"rule": f["rule"], "element": str(f.get("evidence", {}).get("element") or f.get("evidence", {}).get("diagram") or ""),
                  "status": f.get("status"), "detail": f.get("evidence", {})} for f in data.get("findings", []) if f.get("status") != "unsure"]
        # Questions neither Jev nor a model decided: the agent running the sweep opens the shots and judges.
        return found + [{"rule": u["rule"], "element": "", "status": "open", "detail": {"question": u.get("instructions", ""), "shots": u.get("shots", [])}}
                        for u in data.get("unsure", [])]
    return check


def guess_lang(text):
    words = re.findall(r"[a-zäöüß]+", text.lower())
    de = sum(w in {"und", "der", "die", "das", "ich", "mit", "für", "nicht", "ist", "zu"} for w in words)
    en = sum(w in {"and", "the", "of", "i", "with", "for", "not", "is", "to", "that"} for w in words)
    return "de" if de > en else "en"


def writing_gate(cfg, jev=False, audience=None, repo="."):
    script = find_script("writing-core", "scripts/quality_gate.py")
    opts = cfg.get("writing", {})

    def gate(cmd, path):
        if opts.get("facts"):
            cmd += ["--facts", opts["facts"]]
        if jev:
            cmd += ["--jev", "--audience", audience or opts.get("audience", "visitors of this site")]
        proc = subprocess.run(cmd + [str(path)], capture_output=True, text=True)
        try:
            return json.loads(proc.stdout)
        except ValueError:
            return {"errors": ["sweep.error: writing gate did not run: " + (proc.stderr or proc.stdout)[-300:]], "warnings": []}

    def check(url, out):
        Path(out).mkdir(parents=True, exist_ok=True)
        if url.startswith(DOCUMENT):
            proc = subprocess.run(["pdftotext", "-layout", str(Path(repo) / url[len(DOCUMENT):]), "-"], capture_output=True, text=True)
            if proc.returncode != 0 or not proc.stdout.strip():
                return {"errors": [f"sweep.error: pdftotext could not read {url}: {proc.stderr[-200:]}"], "warnings": []}
            text = Path(out) / "document.txt"
            text.write_text(proc.stdout, encoding="utf-8")
            return gate([sys.executable, str(script), "--artifact", opts.get("document_artifact", "prose"), "--lang", guess_lang(proc.stdout)], text)
        try:
            html = urllib.request.urlopen(cfg["base_url"].rstrip("/") + url, timeout=30).read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            return {"errors": [f"sweep.http: {url} answered HTTP {error.code}"], "warnings": []}
        except (urllib.error.URLError, OSError) as error:
            return {"errors": [f"sweep.http: {url} did not answer ({error})"], "warnings": []}
        page = Path(out) / "page.html"
        page.write_text(html, encoding="utf-8")
        lang = (re.search(r"<html[^>]*\blang=[\"']?([a-z]{2})", html, re.I) or [None, "en"])[1].lower()
        return gate([sys.executable, str(script), "--artifact", opts.get("artifact", "website_content"), "--html", "--lang", lang], page)
    return check


def run(repo, cfg, urls, design, writing, mode="scoped"):
    repo = Path(repo)
    kept = load_baseline(repo)
    failures, pages, open_questions, visual = [], {}, [], "ran"
    started = fingerprint(repo, cfg)
    fixed = {u for rel in tree_files(repo) if any(fnmatch.fnmatch(rel, g) for g in cfg.get("fixed", [])) for u in page_urls(cfg, rel)}
    for url in urls:
        out = repo / OUT_DIR / "pages" / slug(url)
        found = [] if url.startswith(DOCUMENT) else design(url, out / "design")
        skipped = next((f for f in found if f.get("rule") == "sweep.visual"), None)
        if skipped and visual == "ran":
            visual = skipped["detail"]["reason"]
        if url in fixed:
            found = [dict(f, status="n/a: fixed layout") if f.get("rule") in RESPONSIVE or phone_only(f, cfg.get("fixed_width", PHONE_MAX_PX)) else f for f in found]
        gate = writing(url, out / "writing")
        fails = [dict(f, url=url, tool="design") for f in found if f.get("status") == "fail"]
        open_questions += [{"url": url, "rule": f["rule"], "question": f["detail"].get("question", ""), "shots": f["detail"].get("shots", [])}
                           for f in found if f.get("status") == "open"]
        fails += [dict(url=url, tool="writing", rule=e.split(":", 1)[0].strip(), element=e.split(":", 1)[-1].strip()) for e in gate.get("errors", [])]
        failures += fails
        pages[url] = {"failures": len(fails), "advisory": [f["rule"] for f in found if f.get("status") != "fail"], "warnings": gate.get("warnings", []),
                      "design": "not run: PDF, so layout, contrast and screenshots are not checked" if url.startswith(DOCUMENT) else "ran"}
    if fingerprint(repo, cfg) != started:
        failures.append({"url": "*", "tool": "sweep", "rule": "sweep.changed", "element": "watched files changed during the sweep; run it again"})
    fresh = [dict(f, fix=REMEDIES.get(f["rule"])) for f in new_failures(failures, kept)]
    evidence = {
        "status": "fail" if fresh else "open" if open_questions else "pass", "fingerprint": started, "mode": mode,
        "open": open_questions, "judged": [], "visual": visual,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "urls": urls,
        "new_failures": fresh, "kept": len(failures) - len(fresh), "pages": pages,
    }
    (repo / OUT_DIR).mkdir(exist_ok=True)
    (repo / OUT_DIR / ".gitignore").write_text("*\n")
    (repo / EVIDENCE).write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    return evidence


def check(repo, base):
    cfg = load_config(repo)
    if cfg is None:
        return True, "no " + CONFIG_FILE + ": nothing to sweep"
    touched = [f for f in git(repo, "diff", "-z", "--name-only", f"{resolve_base(repo, base)}...HEAD").split("\0") if f and watched(cfg, f)]
    if not touched:
        return True, "no watched file changed since " + base
    hint = f"run `python3 {Path(__file__).resolve()} run --base {base}` and fix or keep what it finds"
    path = Path(repo) / EVIDENCE
    if not path.exists():
        return False, f"{len(touched)} watched file(s) changed since {base} ({touched[0]}, ...) and no sweep ran; {hint}"
    evidence = json.loads(path.read_text(encoding="utf-8"))
    if evidence.get("mode") not in ("scoped", "all"):
        return False, f"the last sweep ran on hand-picked URLs (--url), which does not cover a change; {hint}"
    if evidence.get("fingerprint") != fingerprint(repo, cfg):
        return False, f"the last sweep ({evidence.get('at')}) is older than the current tree; {hint}"
    if evidence.get("status") == "open":
        q = evidence["open"][0]
        return False, (f"{len(evidence['open'])} screenshot question(s) Jev could not decide, first {q['url']} {q['rule']}: open "
                       f"{', '.join(q['shots']) or 'the shots'}, answer \"{q['question']}\", and record it with "
                       f"`sweep.py judge --url {q['url']} --rule {q['rule']} --verdict pass|fail --reason ...`")
    if evidence.get("status") != "pass":
        first = (evidence.get("new_failures") or [{}])[0]
        return False, f"the last sweep found {len(evidence.get('new_failures', []))} new failure(s), first {first.get('url')} {first.get('rule')} {first.get('element')}; fix them or keep them with a reason in {BASELINE_FILE}"
    return True, f"sweep at {evidence['at']} covers the current tree"


def keep(repo, rule, reason, url=None, everywhere=False):
    """Move the last sweep's new failures of one rule into the baseline, each with the reason."""
    if not reason.strip():
        raise SystemExit("a kept finding needs a reason")
    if rule.startswith(CHECKER_RULES):
        raise SystemExit(f"{rule} means a checker crashed or a page did not answer; fix the run, it cannot be kept")
    repo = Path(repo)
    evidence = json.loads((repo / EVIDENCE).read_text(encoding="utf-8"))
    path = repo / BASELINE_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"kept": []}
    added = 0
    for f in evidence["new_failures"]:
        if f["rule"] != rule or (url and f["url"] != url):
            continue
        entry = {"url": "*" if everywhere else f["url"], "rule": f["rule"], "element": f["element"], "reason": reason.strip()}
        if not any(kept_key(k) == kept_key(entry) and k.get("url", "*") in ("*", entry["url"]) for k in data["kept"]):
            data["kept"].append(entry)
            added += 1
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Keeping changes no page, so the sweep stands; only its verdict moves.
    before = len(evidence["new_failures"])
    evidence["new_failures"] = new_failures(evidence["new_failures"], data["kept"])
    evidence["kept"] += before - len(evidence["new_failures"])
    evidence["status"] = "fail" if evidence["new_failures"] else "open" if evidence.get("open") else "pass"
    (repo / EVIDENCE).write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    return added


def judge(repo, url, rule, verdict, reason):
    """Record the agent's verdict on a screenshot question Jev could not decide."""
    if not reason.strip():
        raise SystemExit("a judged question needs a reason: what you saw on the shot")
    if verdict not in ("pass", "fail"):
        raise SystemExit("verdict is pass or fail")
    repo = Path(repo)
    evidence = json.loads((repo / EVIDENCE).read_text(encoding="utf-8"))
    match = [q for q in evidence.get("open", []) if q["url"] == url and q["rule"] == rule]
    if not match:
        raise SystemExit(f"no open question {rule} on {url}")
    evidence["open"] = [q for q in evidence["open"] if q not in match]
    if verdict == "fail":
        evidence["new_failures"].append({"url": url, "tool": "agent", "rule": rule, "element": "", "detail": {"reason": reason.strip()}, "fix": REMEDIES.get(rule)})
    else:
        evidence.setdefault("judged", []).append({"url": url, "rule": rule, "reason": reason.strip()})
    evidence["status"] = "fail" if evidence["new_failures"] else "open" if evidence["open"] else "pass"
    (repo / EVIDENCE).write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    return evidence["status"]


def default_base(repo):
    try:
        return git(repo, "rev-parse", "--abbrev-ref", "origin/HEAD").strip()
    except subprocess.CalledProcessError:
        return "origin/main"


def up(url):
    try:
        urllib.request.urlopen(url, timeout=3)
        return True
    except urllib.error.HTTPError:
        return True  # something answers, even if not with 200
    except Exception:
        return False


def serve(repo, cfg, reuse=False):
    """Build and serve the site for this run only: a server that already answers may hold an old build."""
    if up(cfg["base_url"]):
        if reuse:
            return None
        raise SystemExit(f"something already answers at {cfg['base_url']}; it may serve an old build. Stop it, or pass "
                         "--reuse-server when you built and started it for exactly this tree")
    if not cfg.get("serve"):
        raise SystemExit(f"nothing answers at {cfg['base_url']} and the config has no serve command")
    if cfg.get("build"):
        subprocess.run(shlex.split(cfg["build"]), cwd=repo, check=True)
    proc = subprocess.Popen(shlex.split(cfg["serve"]), cwd=repo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(120):
        if up(cfg["base_url"]):
            return proc
        time.sleep(0.5)
    stop(proc, cfg["base_url"])
    raise SystemExit(f"the serve command did not answer at {cfg['base_url']} within 60 s")


def stop(proc, base_url):
    try:
        os.killpg(proc.pid, 15)  # the serve command's whole session
    except OSError:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    # A package runner may start the server in a session of its own (pnpm does), so it outlives
    # the group. The port was free when this run started, so whatever listens there now is ours.
    port = urllib.parse.urlsplit(base_url).port
    if port is None:
        return  # no explicit port: never guess which local listener is ours
    port = str(port)
    for _ in range(20):
        if not up(base_url):
            return
        try:
            pids = subprocess.run(["lsof", "-ti", "tcp:" + port, "-sTCP:LISTEN"], capture_output=True, text=True).stdout.split()
        except OSError:
            break  # no lsof (a CI container ends with the job anyway)
        for pid in pids:
            try:
                os.kill(int(pid), 15)
            except (OSError, ValueError):
                pass
        time.sleep(0.5)
    if up(base_url):
        print(f"warning: the server still answers at {base_url}; stop it before the next sweep", file=sys.stderr)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["scope", "run", "check", "keep", "judge"])
    p.add_argument("--verdict", choices=["pass", "fail"], help="judge: your verdict on the open screenshot question")
    p.add_argument("--rule", help="keep: the rule whose new failures move into the baseline")
    p.add_argument("--reason", help="keep: why they stay; required")
    p.add_argument("--everywhere", action="store_true", help="keep: one entry per element for every URL")
    p.add_argument("--base")
    p.add_argument("--all", action="store_true")
    p.add_argument("--url", action="append", default=[])
    p.add_argument("--jev", action="store_true", help="advisory Jev tier of the writing gate (the design loop uses Jev whenever a key is set)")
    p.add_argument("--audience")
    p.add_argument("--repo", default=".")
    p.add_argument("--reuse-server", action="store_true", help="sweep a server you started for exactly this tree instead of building")
    a = p.parse_args(argv)
    repo = Path(git(a.repo, "rev-parse", "--show-toplevel").strip())
    base = a.base or default_base(repo)
    if a.command == "check":
        ok, message = check(repo, base)
        print(("OK: " if ok else "QUALITY SWEEP MISSING: ") + message)
        return 0 if ok else 1
    if a.command == "judge":
        if not (a.url and a.rule and a.verdict):
            raise SystemExit("judge needs --url, --rule, --verdict and --reason")
        print(f"recorded; sweep status now {judge(repo, a.url[0], a.rule, a.verdict, a.reason or '')}")
        return 0
    if a.command == "keep":
        if not a.rule:
            raise SystemExit("keep needs --rule and --reason")
        print(f"kept {keep(repo, a.rule, a.reason or '', a.url[0] if a.url else None, a.everywhere)} finding(s) in {BASELINE_FILE}")
        return 0
    cfg = load_config(repo)
    if cfg is None:
        raise SystemExit(f"no {CONFIG_FILE} in {repo}")
    urls = a.url or (all_urls(repo, cfg) if a.all else scope(repo, cfg, changed_files(repo, base)))
    if a.command == "scope":
        print("\n".join(urls))
        return 0
    if not urls:
        print("no page reached by the change")
    server = serve(repo, cfg, a.reuse_server) if any(not u.startswith(DOCUMENT) for u in urls) else None
    try:
        evidence = run(repo, cfg, urls, design=design_loop(cfg), writing=writing_gate(cfg, a.jev, a.audience, repo),
                       mode="urls" if a.url else "all" if a.all else "scoped")
    finally:
        if server:
            stop(server, cfg["base_url"])
    for f in evidence["new_failures"]:
        print(f"NEW {f['url']} {f['tool']} {f['rule']} {f['element']}" + (f"\n    fix: {f['fix']}" if f.get("fix") else ""))
    if evidence["visual"] != "ran":
        print(f"WARNING: Jev did not look at the screenshots ({evidence['visual']}); load the model key your harness provides and sweep again")
    for q in evidence["open"]:
        print(f"OPEN {q['url']} {q['rule']}: {q['question']}\n    look at: {', '.join(q['shots'])}")
    warned = sum(len(p["warnings"]) for p in evidence["pages"].values())
    print(f"{evidence['status'].upper()}: {len(urls)} page(s), {len(evidence['new_failures'])} new failure(s), {len(evidence['open'])} open screenshot question(s), {evidence['kept']} kept, {warned} writing warning(s) to judge; {EVIDENCE}")
    return 1 if evidence["status"] != "pass" else 0


if __name__ == "__main__":
    sys.exit(main())
