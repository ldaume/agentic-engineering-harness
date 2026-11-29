import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sweep  # noqa: E402

CONFIG = {
    "roots": ["src"],
    "pages_dir": "src/pages",
    "aliases": {"@lib/": "src/lib/"},
    "routes": {"src/pages/project/[slug].astro": ["/project/one"]},
    "skip": ["src/pages/api/**"],
    "extra": [{"glob": "content/projects/**", "pages": ["src/pages/project/[slug].astro"]}],
    "base_url": "http://127.0.0.1:4399",
}

FILES = {
    "src/layouts/Main.astro": "---\nimport Footer from '../components/Footer.astro';\n---\n",
    "src/components/Footer.astro": "<footer/>",
    "src/components/Card.astro": "---\nimport { t } from '@lib/i18n';\n---\n",
    "src/lib/i18n.ts": "export const t = 1;\n",
    "src/pages/index.astro": "---\nimport Main from '../layouts/Main.astro';\n---\n",
    "src/pages/en/cv.astro": "---\nimport Main from '../../layouts/Main.astro';\nimport Card from '../../components/Card.astro';\n---\n",
    "src/pages/project/[slug].astro": "---\nimport Main from '../../layouts/Main.astro';\n---\n",
    "src/pages/api/search.ts": "export const POST = 1;\n",
    "content/projects/one.md": "# One\n",
    "README.md": "readme\n",
}


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def make_repo():
    repo = Path(tempfile.mkdtemp())
    for name, body in FILES.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(body)
    (repo / sweep.CONFIG_FILE).write_text(json.dumps(CONFIG))
    git(repo, "init", "-q", "-b", "main")
    git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "add", "-A")
    git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "base")
    return repo


def commit(repo, name, body):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(body)
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "change")


class Scope(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.cfg = sweep.load_config(self.repo)

    def test_given_a_changed_page_when_scoped_then_only_that_url(self):
        self.assertEqual(sweep.scope(self.repo, self.cfg, ["src/pages/en/cv.astro"]), ["/en/cv"])

    def test_given_a_shared_component_when_scoped_then_every_page_that_imports_it(self):
        self.assertEqual(sweep.scope(self.repo, self.cfg, ["src/components/Footer.astro"]), ["/", "/en/cv", "/project/one"])

    def test_given_an_aliased_module_when_scoped_then_pages_importing_it_through_the_alias(self):
        self.assertEqual(sweep.scope(self.repo, self.cfg, ["src/lib/i18n.ts"]), ["/en/cv"])

    def test_given_content_outside_the_import_graph_when_scoped_then_the_mapped_pages_with_their_samples(self):
        self.assertEqual(sweep.scope(self.repo, self.cfg, ["content/projects/one.md"]), ["/project/one"])

    def test_given_an_unwatched_file_when_scoped_then_nothing(self):
        self.assertEqual(sweep.scope(self.repo, self.cfg, ["README.md"]), [])

    def test_given_a_changed_sweep_config_when_scoped_then_every_page(self):
        self.assertEqual(sweep.scope(self.repo, self.cfg, [sweep.CONFIG_FILE]), ["/", "/en/cv", "/project/one"])

    def test_given_all_when_scoped_then_every_html_page_and_no_skipped_route(self):
        self.assertEqual(sweep.all_urls(self.repo, self.cfg), ["/", "/en/cv", "/project/one"])


class Baseline(unittest.TestCase):
    FAIL = {"url": "/cv", "tool": "design", "rule": "wcag.targets", "element": "a.cv"}

    def test_given_a_kept_finding_when_compared_then_it_is_not_new(self):
        kept = [{"rule": "wcag.targets", "element": "a.cv", "url": "/cv", "reason": "inline link"}]
        self.assertEqual(sweep.new_failures([self.FAIL], kept), [])

    def test_given_a_kept_finding_for_every_url_when_compared_then_it_is_not_new_anywhere(self):
        kept = [{"rule": "wcag.targets", "element": "a.cv", "url": "*", "reason": "inline link"}]
        self.assertEqual(sweep.new_failures([dict(self.FAIL, url="/en/cv")], kept), [])

    def test_given_a_finding_on_another_element_when_compared_then_it_is_new(self):
        kept = [{"rule": "wcag.targets", "element": "a.other", "url": "*", "reason": "x"}]
        self.assertEqual(sweep.new_failures([self.FAIL], kept), [self.FAIL])


class Run(unittest.TestCase):
    def test_given_stubbed_checks_when_swept_then_evidence_lists_new_failures_and_fails(self):
        repo = make_repo()
        cfg = sweep.load_config(repo)
        design = lambda url, out: [{"rule": "tell.glow", "element": "h1", "status": "fail"}] if url == "/" else []
        writing = lambda url, out: {"errors": ["forbidden claim"] if url == "/en/cv" else [], "warnings": ["ai-tell: x"]}
        evidence = sweep.run(repo, cfg, ["/", "/en/cv"], design=design, writing=writing)
        self.assertEqual(evidence["status"], "fail")
        self.assertEqual({(f["url"], f["tool"]) for f in evidence["new_failures"]}, {("/", "design"), ("/en/cv", "writing")})
        self.assertEqual(evidence["fingerprint"], sweep.fingerprint(repo, cfg))
        self.assertTrue((repo / sweep.EVIDENCE).exists())


class Keep(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        cfg = sweep.load_config(self.repo)
        design = lambda url, out: [{"rule": "type.widow", "element": "h3", "status": "fail"}, {"rule": "tell.glow", "element": "h1", "status": "fail"}]
        sweep.run(self.repo, cfg, ["/", "/en/cv"], design=design, writing=lambda u, o: {"errors": [], "warnings": []})

    def kept(self):
        return json.loads((self.repo / sweep.BASELINE_FILE).read_text())["kept"]

    def test_given_new_failures_when_one_rule_is_kept_then_only_its_findings_land_in_the_baseline_with_the_reason(self):
        sweep.keep(self.repo, "type.widow", "left for a type pass")
        self.assertEqual(self.kept(), [{"url": "/", "rule": "type.widow", "element": "h3", "reason": "left for a type pass"},
                                       {"url": "/en/cv", "rule": "type.widow", "element": "h3", "reason": "left for a type pass"}])

    def test_given_the_same_element_on_many_pages_when_kept_everywhere_then_one_entry_for_every_url(self):
        sweep.keep(self.repo, "type.widow", "shared heading", everywhere=True)
        sweep.keep(self.repo, "type.widow", "shared heading", everywhere=True)
        self.assertEqual(self.kept(), [{"url": "*", "rule": "type.widow", "element": "h3", "reason": "shared heading"}])

    def test_given_a_kept_rule_when_swept_again_then_only_the_other_rule_is_new(self):
        sweep.keep(self.repo, "type.widow", "left for a type pass")
        evidence = sweep.run(self.repo, sweep.load_config(self.repo), ["/"], design=lambda u, o: [{"rule": "type.widow", "element": "h3", "status": "fail"}],
                             writing=lambda u, o: {"errors": [], "warnings": []})
        self.assertEqual(evidence["status"], "pass")

    def test_given_every_new_failure_kept_when_the_evidence_is_read_then_it_passes_without_another_sweep(self):
        sweep.keep(self.repo, "type.widow", "left for a type pass")
        self.assertEqual(json.loads((self.repo / sweep.EVIDENCE).read_text())["status"], "fail")
        sweep.keep(self.repo, "tell.glow", "brand glow, decided")
        evidence = json.loads((self.repo / sweep.EVIDENCE).read_text())
        self.assertEqual((evidence["status"], evidence["new_failures"]), ("pass", []))
        self.assertTrue(sweep.check(self.repo, "HEAD")[0])

    def test_given_no_reason_when_kept_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            sweep.keep(self.repo, "type.widow", " ")


class Serve(unittest.TestCase):
    def test_given_a_server_already_answering_when_a_sweep_starts_then_it_refuses_instead_of_sweeping_a_stale_build(self):
        import http.server, threading
        server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            cfg = dict(CONFIG, base_url=f"http://127.0.0.1:{server.server_port}", serve="true")
            with self.assertRaises(SystemExit) as caught:
                sweep.serve(make_repo(), cfg)
            self.assertIn("already answers", str(caught.exception))
            self.assertIsNone(sweep.serve(make_repo(), cfg, reuse=True))
        finally:
            server.shutdown()


class Stop(unittest.TestCase):
    def test_given_a_serve_command_that_detaches_its_server_when_the_sweep_stops_it_then_the_port_is_free(self):
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
        detach = (f"{sys.executable} -c \"import subprocess, sys, time; subprocess.Popen([sys.executable, '-m', 'http.server', '{port}', "
                  f"'--bind', '127.0.0.1'], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(30)\"")
        cfg = dict(CONFIG, base_url=f"http://127.0.0.1:{port}", serve=detach)
        proc = sweep.serve(make_repo(), cfg)
        self.assertTrue(sweep.up(cfg["base_url"]))
        sweep.stop(proc, cfg["base_url"])
        self.assertFalse(sweep.up(cfg["base_url"]))


class Hardening(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.cfg = sweep.load_config(self.repo)
        self.clean = lambda u, o: {"errors": [], "warnings": []}

    def test_given_a_base_that_looks_like_an_option_when_resolved_then_it_is_refused(self):
        with self.assertRaises(SystemExit):
            sweep.resolve_base(self.repo, "--output=/tmp/planted")

    def test_given_a_ref_name_when_resolved_then_a_commit_sha(self):
        self.assertRegex(sweep.resolve_base(self.repo, "main"), r"^[0-9a-f]{40}$")

    def test_given_a_crashing_design_loop_when_an_old_report_exists_then_the_crash_fails_the_page(self):
        out = self.repo / sweep.OUT_DIR / "pages" / "_home" / "design"
        out.mkdir(parents=True)
        (out / "design-loop.json").write_text(json.dumps({"findings": []}))
        check = sweep.design_loop(dict(self.cfg, base_url="http://127.0.0.1:9"), node="false")
        self.assertEqual(check("/", out)[0]["rule"], "sweep.error")

    def test_given_a_checker_error_when_kept_then_it_is_refused(self):
        sweep.run(self.repo, self.cfg, ["/"], design=lambda u, o: [{"rule": "sweep.error", "element": "design-loop", "status": "fail"}], writing=self.clean)
        with self.assertRaises(SystemExit):
            sweep.keep(self.repo, "sweep.error", "hide crashes", everywhere=True)

    def test_given_a_baseline_that_keeps_a_checker_error_when_loaded_then_it_is_refused(self):
        (self.repo / sweep.BASELINE_FILE).write_text(json.dumps({"kept": [{"url": "*", "rule": "sweep.http", "element": "", "reason": "x"}]}))
        with self.assertRaises(SystemExit):
            sweep.load_baseline(self.repo)

    def test_given_a_run_on_hand_picked_urls_when_checked_then_it_does_not_cover_the_change(self):
        git(self.repo, "branch", "base")
        commit(self.repo, "src/components/Footer.astro", "<footer>new</footer>")
        sweep.run(self.repo, self.cfg, ["/"], design=lambda u, o: [], writing=self.clean, mode="urls")
        ok, message = sweep.check(self.repo, "base")
        self.assertFalse(ok)
        self.assertIn("hand-picked", message)

    def test_given_the_tree_changes_during_the_sweep_when_it_ends_then_it_fails(self):
        def design(url, out):
            (self.repo / "src/components/Footer.astro").write_text("<footer>edited mid-sweep</footer>")
            return []
        self.assertEqual(sweep.run(self.repo, self.cfg, ["/"], design=design, writing=self.clean)["status"], "fail")

    def test_given_a_page_that_answers_404_when_gated_then_it_is_a_failure_not_a_crash(self):
        import http.server, threading
        server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            gate = sweep.writing_gate(dict(self.cfg, base_url=f"http://127.0.0.1:{server.server_port}"))
            result = gate("/no-such-page-xyz", self.repo / sweep.OUT_DIR / "w")
            self.assertTrue(result["errors"][0].startswith("sweep.http"))
            self.assertTrue(sweep.up(f"http://127.0.0.1:{server.server_port}/no-such-page-xyz"))
        finally:
            server.shutdown()

    def test_given_tsconfig_style_alias_keys_when_scoped_then_they_resolve(self):
        cfg = dict(self.cfg, aliases={"@lib/*": "src/lib/*"})
        self.assertEqual(sweep.scope(self.repo, cfg, ["src/lib/i18n.ts"]), ["/en/cv"])

    def test_given_a_root_of_the_whole_repository_when_loaded_then_it_is_refused(self):
        (self.repo / sweep.CONFIG_FILE).write_text(json.dumps(dict(CONFIG, roots=["."])))
        with self.assertRaises(SystemExit):
            sweep.load_config(self.repo)

    def test_given_a_non_ascii_page_when_scoped_then_it_is_found(self):
        commit(self.repo, "src/pages/café.astro", "---\nimport Main from '../layouts/Main.astro';\n---\n")
        self.assertIn("/café", sweep.scope(self.repo, self.cfg, ["src/components/Footer.astro"]))

    def test_given_a_markdown_page_with_a_layout_when_the_layout_changes_then_the_page_is_reached(self):
        commit(self.repo, "src/pages/notes.md", "---\nlayout: ../layouts/Main.astro\n---\n# Notes\n")
        self.assertIn("/notes", sweep.scope(self.repo, self.cfg, ["src/components/Footer.astro"]))

    def test_given_a_watched_symlink_when_fingerprinted_then_its_target_text_counts_not_the_target(self):
        os.symlink("/etc/hosts", self.repo / "src/lib/link.ts")
        first = sweep.fingerprint(self.repo, self.cfg)
        os.remove(self.repo / "src/lib/link.ts"); os.symlink("/etc/passwd", self.repo / "src/lib/link.ts")
        self.assertNotEqual(first, sweep.fingerprint(self.repo, self.cfg))


class Documents(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.cfg = dict(sweep.load_config(self.repo), fixed=["src/pages/en/cv.astro"])
        self.clean = lambda u, o: {"errors": [], "warnings": []}

    def test_given_a_fixed_layout_page_when_swept_then_phone_width_findings_do_not_fail_it(self):
        found = [{"rule": r, "element": "main", "status": "fail"} for r in ("wcag.reflow", "layout.phone", "wcag.overflow", "type.small-text")]
        evidence = sweep.run(self.repo, self.cfg, ["/en/cv"], design=lambda u, o: found, writing=self.clean)
        self.assertEqual([f["rule"] for f in evidence["new_failures"]], ["type.small-text"])
        self.assertIn("wcag.reflow", evidence["pages"]["/en/cv"]["advisory"])

    def test_given_a_fixed_layout_page_when_a_finding_appears_only_at_phone_width_then_it_does_not_fail(self):
        found = [
            {"rule": "render.text-occluded", "element": "p", "status": "fail", "detail": {"where": ["390 light", "390 dark"]}},
            {"rule": "type.widow", "element": "h3", "status": "fail", "detail": {"where": ["360-456 px"]}},
            {"rule": "type.widow", "element": "h2", "status": "fail", "detail": {"where": ["360-1576 px"]}},
            {"rule": "tell.glass", "element": "div", "status": "fail", "detail": {"where": "desktop-light, phone-light"}},
        ]
        evidence = sweep.run(self.repo, self.cfg, ["/en/cv"], design=lambda u, o: found, writing=self.clean)
        self.assertEqual(sorted(f["element"] for f in evidence["new_failures"]), ["div", "h2"])

    def test_given_a_fixed_layout_with_its_width_when_a_finding_appears_only_below_it_then_it_does_not_fail(self):
        cfg = dict(self.cfg, fixed_width=900)
        found = [
            {"rule": "layout.alignment", "element": "span", "status": "fail", "detail": {"where": ["616-840 px"]}},
            {"rule": "layout.alignment", "element": "h3", "status": "fail", "detail": {"where": ["616-1592 px"]}},
        ]
        evidence = sweep.run(self.repo, cfg, ["/en/cv"], design=lambda u, o: found, writing=self.clean)
        self.assertEqual([f["element"] for f in evidence["new_failures"]], ["h3"])

    def test_given_a_responsive_page_when_a_finding_appears_only_at_phone_width_then_it_still_fails(self):
        found = [{"rule": "render.text-occluded", "element": "p", "status": "fail", "detail": {"where": ["390 light"]}}]
        self.assertEqual(sweep.run(self.repo, self.cfg, ["/"], design=lambda u, o: found, writing=self.clean)["status"], "fail")

    def test_given_a_responsive_page_when_swept_then_phone_width_findings_still_fail(self):
        found = [{"rule": "wcag.reflow", "element": "main", "status": "fail"}]
        self.assertEqual(sweep.run(self.repo, self.cfg, ["/"], design=lambda u, o: found, writing=self.clean)["status"], "fail")

    def test_given_a_pdf_in_the_pages_folder_when_scoped_then_it_is_a_document_entry(self):
        commit(self.repo, "src/pages/cv.pdf", "%PDF-1.4")
        self.assertIn("pdf:src/pages/cv.pdf", sweep.scope(self.repo, self.cfg, ["src/pages/cv.pdf"]))

    def test_given_a_pdf_entry_when_swept_then_only_the_writing_gate_runs_and_the_report_says_so(self):
        seen = []
        design = lambda u, o: seen.append(u) or []
        evidence = sweep.run(self.repo, self.cfg, ["pdf:src/pages/cv.pdf"], design=design, writing=lambda u, o: {"errors": ["forbidden: x"], "warnings": []})
        self.assertEqual(seen, [])
        self.assertIn("not run", evidence["pages"]["pdf:src/pages/cv.pdf"]["design"])
        self.assertEqual(evidence["new_failures"][0]["tool"], "writing")

    def test_given_german_or_english_text_when_the_language_is_guessed_then_it_matches(self):
        self.assertEqual(sweep.guess_lang("Ich baue Produkte und die Teams, die sie mit der Zeit tragen."), "de")
        self.assertEqual(sweep.guess_lang("I build products and the teams that carry them over time."), "en")


class Remedies(unittest.TestCase):
    def test_given_a_new_failure_with_a_known_fix_when_swept_then_the_evidence_names_the_fix(self):
        repo = make_repo()
        found = [{"rule": "layout.alignment", "element": "article", "status": "fail"}, {"rule": "x.unknown", "element": "p", "status": "fail"}]
        evidence = sweep.run(repo, sweep.load_config(repo), ["/"], design=lambda u, o: found, writing=lambda u, o: {"errors": [], "warnings": []})
        fixes = {f["rule"]: f.get("fix") for f in evidence["new_failures"]}
        self.assertIn("subgrid", fixes["layout.alignment"])
        self.assertIsNone(fixes["x.unknown"])

    def test_given_the_remedy_table_when_read_then_every_entry_is_a_rule_id_with_an_instruction(self):
        for rule, fix in sweep.REMEDIES.items():
            self.assertRegex(rule, r"^[a-z]+\.[a-z-]+$")
            self.assertGreater(len(fix), 20, rule)


class OpenQuestions(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "branch", "base")
        commit(self.repo, "src/components/Footer.astro", "<footer>new</footer>")
        self.cfg = sweep.load_config(self.repo)
        design = lambda url, out: [{"rule": "tell.misaligned-cards", "element": "", "status": "open",
                                    "detail": {"question": "Does a line miss the same part of a neighboring card?", "shots": ["/tmp/desktop-light.png"]}}]
        self.evidence = sweep.run(self.repo, self.cfg, ["/"], design=design, writing=lambda u, o: {"errors": [], "warnings": []})

    def test_given_a_screenshot_question_jev_could_not_decide_when_checked_then_the_sweep_waits_for_the_agent(self):
        self.assertEqual(self.evidence["status"], "open")
        self.assertEqual(self.evidence["open"][0]["shots"], ["/tmp/desktop-light.png"])
        ok, message = sweep.check(self.repo, "base")
        self.assertFalse(ok)
        self.assertIn("judge", message)

    def test_given_the_agent_judges_it_clean_with_a_reason_when_checked_then_it_passes(self):
        sweep.judge(self.repo, "/", "tell.misaligned-cards", "pass", "cards line up on a subgrid, checked on the desktop shot")
        evidence = json.loads((self.repo / sweep.EVIDENCE).read_text())
        self.assertEqual((evidence["status"], evidence["open"]), ("pass", []))
        self.assertEqual(evidence["judged"][0]["reason"], "cards line up on a subgrid, checked on the desktop shot")
        self.assertTrue(sweep.check(self.repo, "base")[0])

    def test_given_the_agent_judges_it_broken_when_read_then_it_is_a_new_failure_with_its_fix(self):
        sweep.judge(self.repo, "/", "tell.misaligned-cards", "fail", "key-figure labels sit 14 px apart")
        evidence = json.loads((self.repo / sweep.EVIDENCE).read_text())
        self.assertEqual(evidence["status"], "fail")
        self.assertEqual(evidence["new_failures"][0]["tool"], "agent")
        self.assertIn("subgrid", evidence["new_failures"][0]["fix"])

    def test_given_no_reason_when_judged_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            sweep.judge(self.repo, "/", "tell.misaligned-cards", "pass", "")


class VisualTier(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.cfg = sweep.load_config(self.repo)
        self.clean = lambda u, o: {"errors": [], "warnings": []}

    def test_given_the_design_loop_skipped_its_screenshot_tier_when_swept_then_the_evidence_says_so(self):
        design = lambda url, out: [{"rule": "sweep.visual", "element": "", "status": "skipped", "detail": {"reason": "skipped: no model key"}}]
        evidence = sweep.run(self.repo, self.cfg, ["/", "/en/cv"], design=design, writing=self.clean)
        self.assertEqual(evidence["visual"], "skipped: no model key")
        self.assertEqual(evidence["status"], "pass")  # CI without a key still passes on the exact tiers

    def test_given_the_screenshot_tier_ran_when_swept_then_the_evidence_says_ran(self):
        evidence = sweep.run(self.repo, self.cfg, ["/"], design=lambda u, o: [], writing=self.clean)
        self.assertEqual(evidence["visual"], "ran")


class FindScript(unittest.TestCase):
    def layout(self, paths):
        root = Path(tempfile.mkdtemp())
        for rel in paths:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("")
        return root

    def test_given_plugins_installed_per_family_when_a_sibling_script_is_looked_up_then_it_is_found_in_the_other_plugin(self):
        # Claude Code and Codex cache each plugin as cache/<marketplace>/<plugin>/<version>/<skill>.
        root = self.layout(["cache/ldaume/ldaume-design/30.1.2/quality-sweep/scripts/sweep.py",
                            "cache/ldaume/ldaume-writing/5.9.1/writing-core/scripts/quality_gate.py",
                            "cache/ldaume/ldaume-writing/5.8.0/writing-core/scripts/quality_gate.py"])
        here = root / "cache/ldaume/ldaume-design/30.1.2/quality-sweep/scripts"
        self.assertEqual(sweep.find_script("writing-core", "scripts/quality_gate.py", here),
                         root / "cache/ldaume/ldaume-writing/5.9.1/writing-core/scripts/quality_gate.py")

    def test_given_the_flat_skill_store_or_the_catalog_when_looked_up_then_both_still_work(self):
        flat = self.layout(["skills/quality-sweep/scripts/sweep.py", "skills/writing-core/scripts/quality_gate.py"])
        self.assertEqual(sweep.find_script("writing-core", "scripts/quality_gate.py", flat / "skills/quality-sweep/scripts"),
                         flat / "skills/writing-core/scripts/quality_gate.py")
        catalog = self.layout(["skills/design/quality-sweep/scripts/sweep.py", "skills/writing/writing-core/scripts/quality_gate.py"])
        self.assertEqual(sweep.find_script("writing-core", "scripts/quality_gate.py", catalog / "skills/design/quality-sweep/scripts"),
                         catalog / "skills/writing/writing-core/scripts/quality_gate.py")


class Check(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        git(self.repo, "branch", "base")
        self.cfg = sweep.load_config(self.repo)

    def write_evidence(self, status="pass"):
        sweep.run(self.repo, self.cfg, ["/"], design=lambda u, o: [], writing=lambda u, o: {"errors": [], "warnings": []})
        if status != "pass":
            path = self.repo / sweep.EVIDENCE
            data = json.loads(path.read_text()); data["status"] = status; path.write_text(json.dumps(data))

    def test_given_no_watched_change_since_base_when_checked_then_it_passes_without_evidence(self):
        commit(self.repo, "README.md", "changed\n")
        self.assertEqual(sweep.check(self.repo, "base")[0], True)

    def test_given_a_watched_change_and_no_evidence_when_checked_then_it_fails(self):
        commit(self.repo, "src/components/Footer.astro", "<footer>new</footer>")
        ok, message = sweep.check(self.repo, "base")
        self.assertFalse(ok)
        self.assertIn("no sweep", message)

    def test_given_evidence_from_before_the_last_change_when_checked_then_it_fails(self):
        self.write_evidence()
        commit(self.repo, "src/components/Footer.astro", "<footer>newer</footer>")
        ok, message = sweep.check(self.repo, "base")
        self.assertFalse(ok)
        self.assertIn("older than", message)

    def test_given_passing_evidence_for_the_current_tree_when_checked_then_it_passes(self):
        commit(self.repo, "src/components/Footer.astro", "<footer>new</footer>")
        self.write_evidence()
        self.assertEqual(sweep.check(self.repo, "base")[0], True)

    def test_given_failing_evidence_for_the_current_tree_when_checked_then_it_fails(self):
        commit(self.repo, "src/components/Footer.astro", "<footer>new</footer>")
        self.write_evidence(status="fail")
        self.assertFalse(sweep.check(self.repo, "base")[0])

    def test_given_a_repository_without_config_when_checked_then_it_passes(self):
        (self.repo / sweep.CONFIG_FILE).unlink()
        self.assertEqual(sweep.check(self.repo, "base")[0], True)


if __name__ == "__main__":
    unittest.main()
