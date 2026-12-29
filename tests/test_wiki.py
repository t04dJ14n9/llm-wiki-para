"""Tests for skills/llm-wiki-para/scripts/wiki.py. Standard library only: python tests/test_wiki.py -v"""
from __future__ import annotations

import atexit
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import textwrap
import unittest
from pathlib import Path
from unittest import mock


def rmtree(path):
    """Remove a tree, clearing read-only bits (git objects on Windows) and
    retrying while a background `git lfs pull` may still be writing."""
    import stat
    import time

    def clear(func, target, exc):
        # Only a read-only file that could not be deleted is worth a retry
        # here; anything else goes back to the retry loop below.
        if func not in (os.unlink, os.remove, os.rmdir):
            raise exc if isinstance(exc, BaseException) else exc[1]
        os.chmod(target, stat.S_IWRITE)
        func(target)

    for _ in range(5):
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=clear)
            else:
                shutil.rmtree(path, onerror=clear)
            return
        except OSError:
            time.sleep(0.5)
    shutil.rmtree(path, ignore_errors=True)

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "skills" / "llm-wiki-para" / "scripts" / "wiki.py"
HAS_GIT = shutil.which("git") is not None


def load_kb():
    """wiki.py as a module, for what a separate process can't show."""
    spec = importlib.util.spec_from_file_location("wiki", KB)
    module = importlib.util.module_from_spec(spec)
    sys.modules["wiki"] = module
    spec.loader.exec_module(module)
    return module


def note(type_, title, description, body="", **extra):
    lines = ["---", f"type: {type_}", f"title: {title}", f"description: {description}", "status: draft"]
    lines += [f"{k.replace('_', '-') if k.startswith('x_') else k}: {v}" for k, v in extra.items()]
    lines += ["---", body]
    return "\n".join(lines) + "\n"


class KbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kb-test-"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.vaults = self.home / "vaults"
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home), "USERPROFILE": str(self.home), "KB_VAULTS_DIR": str(self.vaults),
            "GIT_AUTHOR_NAME": "kb test", "GIT_AUTHOR_EMAIL": "kb@example.invalid",
            "GIT_COMMITTER_NAME": "kb test", "GIT_COMMITTER_EMAIL": "kb@example.invalid",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(self.home / ".gitconfig"),
            "PYTHONUTF8": "1", "WIKI_RELEASE_URL": "",
        })
        for key in ("CODEX_HOME", "VAULT_ROOT", "CODE_ROOT", "XDG_STATE_HOME", "PLUGIN_ROOT"):
            self.env.pop(key, None)
        (self.home / ".gitconfig").write_text("[init]\n\tdefaultBranch = main\n[protocol \"file\"]\n\tallow = always\n", encoding="utf-8")

    def tearDown(self):
        rmtree(self.tmp)

    def kb(self, *args, cwd=None, ok=True, input=None):
        r = subprocess.run([sys.executable, str(KB), *args], cwd=str(cwd or self.tmp), env=self.env,
                           capture_output=True, text=True, encoding="utf-8", input=input)
        if ok is True and r.returncode != 0:
            self.fail(f"wiki {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        return r

    def git(self, cwd, *args, ok=True):
        r = subprocess.run(["git", *args], cwd=str(cwd), env=self.env, capture_output=True, text=True, encoding="utf-8")
        if ok and r.returncode != 0:
            self.fail(f"git {' '.join(args)} failed:\n{r.stdout}\n{r.stderr}")
        return r

    prepared = {}  # vault name -> a fresh vault from wiki.py init, copied for each test because init is slow

    def init(self, name="personal", *extra):
        v = self.vaults / name
        if extra or v.exists() or "VAULT_ROOT" in self.env:
            self.kb("init", name, "--description", "Test knowledge.", *extra)
            return v
        if name not in self.prepared:
            self.kb("init", name, "--description", "Test knowledge.")
            keep = Path(tempfile.mkdtemp(prefix="kb-prepared-"))
            atexit.register(rmtree, keep)
            shutil.copytree(v, keep / name, symlinks=True)
            self.prepared[name] = keep / name
        else:
            shutil.copytree(self.prepared[name], v, symlinks=True)
        return v

    def write(self, vault, rel, text):
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p


class TestInit(KbCase):
    def test_creates_layout(self):
        v = self.init()
        for rel in ("index.md", "AGENTS.md", ".wiki/config.yaml", ".gitattributes", ".gitignore",
                    ".obsidian/app.json", ".markdownlint-cli2.jsonc", ".wiki/clipper/wiki-web-page.json",
                    "resources/moc.md", "resources/index.md"):
            self.assertTrue((v / rel).exists(), rel)
        self.assertTrue((v / "assets").is_dir())
        self.assertFalse((v / "resources/notes/assets").exists())
        self.assertNotIn("assets/", (v / "index.md").read_text(encoding="utf-8"))
        self.assertFalse((v / "assets/index.md").exists())
        self.assertEqual({p.relative_to(v).as_posix() for p in v.rglob("index.md")},
                         {"index.md", "resources/index.md"})
        root = (v / "index.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^- .*?\]\(([^)]+)\)", root, re.M), ["/resources/index.md"])
        resources = (v / "resources/index.md").read_text(encoding="utf-8")
        self.assertNotRegex(root.partition("\n---\n")[2], r"(?m)^#{1,6}\s")
        self.assertTrue(resources.startswith("## draft\n\n- [moc](/resources/moc.md) - "))
        self.assertEqual(re.findall(r"^- .*?\]\(([^)]+)\)", resources, re.M), ["/resources/moc.md"])
        self.kb("index", "--check", cwd=v)
        self.assertNotIn("TODO:", (v / "index.md").read_text(encoding="utf-8"))
        self.assertFalse((v / "wiki/index.md").exists())
        self.assertFalse((v / "inbox/index.md").exists())
        idx = (v / "index.md").read_text(encoding="utf-8")
        self.assertIn('okf_version: "0.3"', idx)
        self.assertIn("description: Test knowledge.", idx)
        self.assertFalse((v / "CLAUDE.md").exists())  # Claude Code 2.1.277+ reads AGENTS.md itself
        app = json.loads((v / ".obsidian/app.json").read_text(encoding="utf-8"))
        self.assertEqual(app["attachmentFolderPath"], "assets")
        self.assertTrue(app["useMarkdownLinks"])
        self.assertEqual(app["newLinkFormat"], "absolute")
        self.assertEqual((app["newFileLocation"], app["newFileFolderPath"]), ("folder", "inbox"))
        daily = json.loads((v / ".obsidian/daily-notes.json").read_text(encoding="utf-8"))
        self.assertEqual(daily, {"folder": "daily", "format": "YYYY-MM-DD"})
        self.assertIn("/^assets\\/.*\\.md$/", app["userIgnoreFilters"])
        vs = json.loads((v / ".vscode/settings.json").read_text(encoding="utf-8"))
        self.assertTrue(vs["explorer.fileNesting.enabled"])
        self.assertEqual(vs["explorer.fileNesting.patterns"], {"index.md": "*.md", "AGENTS.md": "index.md"})
        self.assertNotIn("files.exclude", vs)
        self.assertIs(vs["explorer.fileNesting.expand"], False)
        self.assertNotIn("lumiere.markdown.links.folderNote", vs)
        self.assertTrue(vs["search.exclude"]["assets/**"])
        self.assertTrue(vs["search.exclude"][".obsidian/**"])
        self.assertTrue(vs["search.exclude"]["archives/**"])
        self.assertNotIn("projects/**", vs["search.exclude"])
        self.assertNotIn("explorer.sortOrder", vs)
        attrs = (v / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("*.pdf filter=lfs", attrs)
        self.assertIn("assets/** filter=lfs", attrs)
        self.assertNotIn("assets/**/*.md", attrs)
        self.assertIn(".wiki/cache/", (v / ".gitignore").read_text(encoding="utf-8"))
        clip = json.loads((v / ".wiki/clipper/wiki-web-page.json").read_text(encoding="utf-8"))
        self.assertEqual(clip["name"], "wiki web page (personal)")
        self.assertEqual(clip["path"], "inbox")
        self.assertEqual(self.kb("check", "--vault", "personal").returncode, 0)

    def test_idempotent_and_never_overwrites(self):
        v = self.init()
        (v / "AGENTS.md").write_text("my own rules\n", encoding="utf-8")
        app = json.loads((v / ".obsidian/app.json").read_text(encoding="utf-8"))
        app["attachmentFolderPath"] = "attachments"
        app["theme"] = "obsidian"
        (v / ".obsidian/app.json").write_text(json.dumps(app), encoding="utf-8")
        r = self.kb("init", "personal")
        self.assertIn("nothing to add", r.stdout)
        self.assertIn("attachmentFolderPath", r.stdout)
        self.assertEqual((v / "AGENTS.md").read_text(encoding="utf-8"), "my own rules\n")
        app2 = json.loads((v / ".obsidian/app.json").read_text(encoding="utf-8"))
        self.assertEqual(app2["attachmentFolderPath"], "attachments")
        self.assertEqual(app2["theme"], "obsidian")

    def test_fills_in_an_existing_folder(self):
        v = self.vaults / "old"
        self.write(v, "projects/x/overview.md", note("Project", "X", "An old project."))
        self.write(v, ".obsidian/app.json", '{"theme": "moonstone"}')
        self.kb("init", "old", "--lang", "zh-CN")
        self.assertIn("language: zh-CN", (v / ".wiki/config.yaml").read_text(encoding="utf-8"))
        self.assertIn("Simplified Chinese", (v / "AGENTS.md").read_text(encoding="utf-8"))
        app = json.loads((v / ".obsidian/app.json").read_text(encoding="utf-8"))
        self.assertEqual(app["theme"], "moonstone")
        self.assertTrue(app["useMarkdownLinks"])
        self.assertIn("An old project.", (v / "projects/x/index.md").read_text(encoding="utf-8"))
        self.assertEqual("- [x/](/projects/x/index.md)\n", (v / "projects/index.md").read_text(encoding="utf-8"))
        self.assertTrue((v / "index.md").read_text(encoding="utf-8").endswith(
            "\n- [projects/](/projects/index.md)\n- [resources/](/resources/index.md)\n"))

    def test_root_layout_upgrades_default_nesting_and_keeps_the_okf_index(self):
        v = self.vaults / "old"
        self.write(v, "README.md", "# My vault\n")
        settings = self.write(v, ".vscode/settings.json", json.dumps({
            "explorer.fileNesting.patterns": {"index.md": "*.md", "*.ts": "$(capture).js"},
            "files.exclude": {"**/*.tmp": True},
        }))
        self.kb("init", "old")
        vs = json.loads(settings.read_text(encoding="utf-8"))
        self.assertEqual(vs["explorer.fileNesting.patterns"], {
            "index.md": "*.md", "AGENTS.md": "index.md", "*.ts": "$(capture).js",
        })
        self.assertEqual(vs["files.exclude"], {"**/*.tmp": True})
        self.assertTrue((v / "AGENTS.md").is_file())
        self.assertEqual((v / "README.md").read_text(encoding="utf-8"), "# My vault\n")
        self.assertIn("okf_version", (v / "index.md").read_text(encoding="utf-8"))
        self.assertIn("nothing to add", self.kb("init", "old").stdout)

    def test_user_explorer_overrides_do_not_get_half_the_root_layout(self):
        for number, override in enumerate([
            {"explorer.fileNesting.patterns": {"index.md": "readme.md"}},
            {"explorer.fileNesting.patterns": {"AGENTS.md": "custom.md"}},
            {"explorer.fileNesting.enabled": False},
        ]):
            name = f"custom-{number}"
            settings = self.write(self.vaults / name, ".vscode/settings.json", json.dumps(override))
            self.kb("init", name)
            vs = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(vs.get("files.exclude"), override.get("files.exclude"))
            self.assertEqual(vs["explorer.fileNesting.patterns"],
                             {"index.md": "*.md", **override.get("explorer.fileNesting.patterns", {})})
            self.assertEqual(vs["explorer.fileNesting.enabled"], override.get("explorer.fileNesting.enabled", True))

    def test_vscode_settings_are_merged_never_overwritten(self):
        v = self.vaults / "work"
        self.write(v, ".vscode/settings.json", json.dumps({
            "editor.wordWrap": "on",
            "explorer.fileNesting.patterns": {"index.md": "log.md"},
            "search.exclude": {"node_modules": True},
            "lumiere.markdown.links.folderNote": "_index.md",
        }))
        self.kb("init", "work", "--description", "Work.")
        vs = json.loads((v / ".vscode/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(vs["editor.wordWrap"], "on")
        self.assertEqual(vs["explorer.fileNesting.patterns"], {"index.md": "log.md"})  # theirs stays
        self.assertNotIn("files.exclude", vs)
        self.assertEqual(vs["lumiere.markdown.links.folderNote"], "_index.md")  # theirs stays
        self.assertTrue(vs["explorer.fileNesting.enabled"])
        self.assertEqual(vs["search.exclude"], {"node_modules": True, "assets/**": True, "archives/**": True,
                                                ".obsidian/**": True, ".wiki/**": True, ".vscode/**": True,
                                                ".git/**": True})
        u = self.vaults / "jsonc"
        text = '{\n  // mine\n  "editor.wordWrap": "on"\n}\n'
        self.write(u, ".vscode/settings.json", text)
        r = self.kb("init", "jsonc", "--description", "C.")
        self.assertEqual((u / ".vscode/settings.json").read_text(encoding="utf-8"), text)
        self.assertIn(".vscode/settings.json is not plain JSON", r.stdout + r.stderr)

    def test_templates_option(self):
        v = self.init("t", "--templates")
        self.assertTrue((v / ".wiki/templates/paper.md").is_file())
        self.assertTrue((v / ".wiki/templates/decision.md").is_file())
        self.assertFalse((v / ".wiki/templates/tasks.md").exists())

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_git_commit_and_hook(self):
        v = self.init()
        log = self.git(v, "log", "--format=%s").stdout.strip().splitlines()
        self.assertEqual(log, ["chore(vault): set up llm-wiki-para"])
        self.assertEqual(self.git(v, "status", "--porcelain").stdout.strip(), "")
        hook = v / ".git/hooks/pre-commit"
        self.assertIn("wiki pre-commit hook", hook.read_text(encoding="utf-8"))
        # The hook regenerates the index and blocks a broken link.
        self.write(v, "resources/notes/a.md", note("Note", "A", "Note A.", "[b](/resources/notes/b.md)"))
        self.git(v, "add", "resources/notes/a.md")
        r = self.git(v, "commit", "-m", "note(a): a", ok=False)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("broken link", r.stdout + r.stderr)
        self.write(v, "resources/notes/b.md", note("Note", "B", "Note B.", "[a](/resources/notes/a.md)"))
        self.git(v, "add", "resources/notes/b.md")
        self.git(v, "commit", "-m", "note(a): a and b")
        self.assertEqual(self.git(v, "status", "--porcelain").stdout.strip(), "")
        self.assertIn("/resources/notes/b.md", (v / "resources/notes/index.md").read_text(encoding="utf-8"))


class TestFilenameTitles(KbCase):
    def configured(self):
        v = self.init()
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: unicode\ntitles: filename\n")
        return v

    def test_title_rule_is_opt_in_and_exact(self):
        v = self.init()
        self.write(v, "areas/alpha.md", note("Area", "Alpha", "A."))
        self.kb("index", "--vault", "personal")
        self.kb("check", "--vault", "personal")
        self.write(v, ".wiki/config.yaml", "titles: filename\n")
        self.assertIn("title must match", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_fix_preserves_body_and_ignores_inbox_and_tooling(self):
        v = self.configured()
        p = self.write(v, "resources/notes/中文 资料.v2.md", "")
        raw = b"Original: sample\r\n\r\ntitle: untouched\r\n---\r\n"
        p.write_bytes(b"---\r\ntype: Article\r\ntitle: Old\r\ndescription: A.\r\n"
                      b"status: draft\r\nx-wiki-extractor: clip\r\n---\r\n" + raw)
        drops = [self.write(v, rel, note("Note", "Original", "Skip.")) for rel in
                 ("inbox/drop.md", "README.md", "assets/clip.md")]
        root = (v / "index.md").read_text(encoding="utf-8").split("---")[1]
        self.kb("check", "--fix", "--vault", "personal")
        self.assertTrue(p.read_bytes().endswith(raw))
        self.assertIn('title: "中文 资料.v2"', p.read_text(encoding="utf-8"))
        self.assertTrue(all("title: Original" in x.read_text(encoding="utf-8") for x in drops))
        self.assertEqual(root, (v / "index.md").read_text(encoding="utf-8").split("---")[1])
        self.assertNotIn("updated metadata", self.kb("check", "--fix", "--vault", "personal").stdout)
        self.kb("check", "--vault", "personal")

    def test_fix_missing_title_and_area(self):
        v = self.configured()
        self.write(v, "areas/主题.md", note("Area", "Old", "A."))
        p = self.write(v, "projects/示例/overview.md",
                       note("Project", "Example", "P.", x_wiki_area="Old").replace("title: Example\n", ""))
        self.kb("check", "--fix", "--vault", "personal")
        self.assertIn('title: "overview"', p.read_text(encoding="utf-8"))
        self.assertIn('x-wiki-area: "主题"', p.read_text(encoding="utf-8"))
        self.assertIn("[overview]", (p.parent / "index.md").read_text(encoding="utf-8"))
        self.kb("check", "--vault", "personal")

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_title_and_rename(self):
        v = self.configured()
        p = self.write(v, "areas/主题.md", note("Area", "Wrong", "A."))
        self.git(v, "add", "--", "areas/主题.md")
        p.write_text(note("Area", "主题", "A."), encoding="utf-8")
        result = self.kb("check", "--staged", "--vault", "personal", ok=False)
        self.assertIn("title must match", result.stdout)
        self.git(v, "add", "--", "areas/主题.md")
        project = self.write(v, "projects/a/todo.md", note("Todo", "todo", "T.", x_wiki_area="主题"))
        self.kb("mv", "areas/主题.md", "areas/新主题.md", "--vault", "personal")
        self.assertIn('title: "新主题"', (v / "areas/新主题.md").read_text(encoding="utf-8"))
        self.assertIn('x-wiki-area: "新主题"', project.read_text(encoding="utf-8"))
        self.kb("check", "--vault", "personal")

    def test_extract_uses_destination_stem(self):
        v = self.configured()
        self.write(v, "assets/示例.pdf", "fake")
        text = self.write(self.tmp, "paper.txt", "Body")
        args = ["extract", "/assets/示例.pdf", "--text", str(text), "--vault", "personal"]
        self.kb(*args, "--title", "Other", ok=False)
        self.kb(*args)
        self.kb(*args, "--secondary")
        for stem in ("示例", "示例.pdf"):
            p = v / "resources/notes" / (stem + ".md")
            self.assertIn(f'title: "{stem}"', p.read_text(encoding="utf-8"))


class TestProjectLogOrder(KbCase):
    def test_ascending_logs_and_fenced_examples(self):
        v = self.init()
        body = "## 条目\n\n### 1 First\n\n~~~md\n### 9 Example\n~~~\n\n### 3 Last\n"
        for name in ("tasks", "facts", "decisions"):
            self.write(v, f"archives/a/{name}.md", note(name.title(), name, "Log.", body))
        self.kb("index", "--vault", "personal")
        self.kb("check", "--vault", "personal")
        for name in ("tasks", "facts", "decisions"):
            self.write(v, f"archives/a/{name}.md", note(name.title(), name, "Log.", "### 3 Last\n\n### 1 First"))
        # facts.md puts new entries last, decisions.md first; an old tasks.md is an ordinary note.
        out = self.kb("check", "--vault", "personal", ok=False).stdout
        self.assertEqual(out.count("ascending number"), 1)
        self.assertIn("archives/a/facts.md: put project entries", out)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_migration_append_and_insert(self):
        v = self.init()
        path = "projects/p/facts.md"

        def stage(entries):
            self.write(v, path, note("Facts", "Facts", "Log.", entries))
            self.git(v, "add", "--", path)
            self.kb("index", "--staged", "--git-add", "--vault", "personal")

        stage("### 3 Last\n\n### 1 First")
        self.git(v, "commit", "-qm", "Legacy log", "--no-verify")
        stage("### 1 First\n\n### 3 Last\n\n### 4 Added")
        self.kb("check", "--staged", "--vault", "personal")
        for changed in ("### 1 First", "### 1 First\n\nedited\n\n### 3 Last", "### 1 First\n\n### 4 Last"):
            stage(changed)
            self.assertIn("append-only", self.kb("check", "--staged", "--vault", "personal", ok=False).stdout)
        stage("### 1 First\n\n### 2 Inserted\n\n### 3 Last")
        self.assertIn("append new entries last", self.kb("check", "--staged", "--vault", "personal", ok=False).stdout)
        stage("### 1 First\n\n### 3 Last\n\n### 3 Reused")
        self.assertIn("greater than 3", self.kb("check", "--staged", "--vault", "personal", ok=False).stdout)
        self.git(v, "rm", "-f", "--", path)
        self.assertIn("append-only", self.kb("check", "--staged", "--vault", "personal", ok=False).stdout)


def decision(title, description, status="stable", **extra):
    text = note("Decision", title, description, "What was decided and why.",
                x_wiki_decided='"2026-12-21"', x_wiki_decided_by='"me"', **extra)
    return text.replace("status: draft\n", f"status: {status}\n", 1)


class TestReviewDates(KbCase):
    """stale_after, wiki.py refresh, needs-review warnings and deprecated citations (issue #12)."""

    def setUp(self):
        super().setUp()
        import datetime
        import http.server
        import threading
        self.today = datetime.date.today()
        self.pages = {"/page": ("text/html; charset=utf-8", "<html><head><title>T</title><script>x=1</script></head>"
                                "<body><p>Hello   world.</p></body></html>")}
        pages = self.pages

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/moved":  # another host, as a sign-in redirect does
                    self.send_response(302)
                    self.send_header("Location", f"http://localhost:{self.server.server_address[1]}/page")
                    self.end_headers()
                    return
                if self.path not in pages:
                    self.send_error(404)
                    return
                kind, body, *short = pages[self.path]
                data = body.encode("cp1252" if "windows-1252" in kind else "utf-8")
                self.send_response(200)
                self.send_header("Content-Type", kind)
                # A third item declares more bytes than are sent, as an interrupted response does.
                self.send_header("Content-Length", str(len(data) + (short[0] if short else 0)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)
                self.close_connection = True

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.env = dict(self.env, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")

    def day(self, offset):
        import datetime
        return (self.today + datetime.timedelta(days=offset)).isoformat()

    def article(self, v, url, **extra):
        return self.write(v, "resources/notes/page.md", note("Article", "Page", "A page.",
                          f"Original: [site]({url}) <!-- markdownlint-disable-file -->\n\nHello world.\n",
                          resource=url, **extra))

    def derived(self, v, **extra):
        return self.write(v, "resources/notes/idea.md", note("Note", "Idea", "An idea.", "Based on the page.\n",
                          sources="[{resource: /resources/notes/page.md}]", **extra))

    def test_refresh_records_then_reports_unchanged_and_changed(self):
        v = self.init()
        page = self.article(v, self.base + "/page")
        self.derived(v, generated=f'{{by: test, at: "{self.day(-30)}T10:00:00+08:00"}}')
        self.write(v, "resources/moc.md", note("MOC", "moc", "Map.", "## Pages\n\n- [Page](/resources/notes/page.md)\n- [Idea](/resources/notes/idea.md)\n"))
        self.kb("index", "--vault", "personal")
        r = self.kb("refresh", "--vault", "personal")
        self.assertIn("resources/notes/page.md: first check, text recorded, next check " + self.day(90), r.stdout)
        text = page.read_text(encoding="utf-8")
        self.assertIn(f'stale_after: "{self.day(90)}"', text)
        self.assertIn("x-wiki-text-sha256: ", text)
        self.assertEqual(self.kb("refresh", "--vault", "personal").stdout.strip(), "nothing is due")
        # Markup and whitespace changes are not changes.
        self.pages["/page"] = ("text/html", "<html><body><div><b>Hello</b> world.</div></body></html>")
        r = self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn("page.md: unchanged", r.stdout)
        self.assertNotIn("needs review", self.kb("check", "--vault", "personal", ok=None).stdout)
        self.pages["/page"] = ("text/html", "<html><body><p>Hello new world.</p></body></html>")
        r = self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn("page.md: changed", r.stdout)
        self.assertIn("needs review: resources/notes/idea.md", r.stdout)
        self.assertIn(f'x-wiki-changed: "{self.today}T', page.read_text(encoding="utf-8"))
        self.assertIn("Hello world.", page.read_text(encoding="utf-8"))  # captured text is not rewritten
        check = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn(f"resources/notes/idea.md: needs review: source resources/notes/page.md changed on {self.today}", check)
        self.assertIn("wiki.py reviewed resources/notes/idea.md", check)
        self.kb("reviewed", "resources/notes/idea.md", "--vault", "personal")
        self.assertIn(f'x-wiki-reviewed: "{self.today}T', (v / "resources/notes/idea.md").read_text(encoding="utf-8"))
        self.assertNotIn("needs review", self.kb("check", "--vault", "personal", ok=None).stdout)

    def test_stale_sources_are_due_and_reported_but_dependents_wait_for_a_change(self):
        v = self.init()
        self.article(v, self.base + "/page", stale_after=f'"{self.day(0)}"', x_wiki_text_sha256="0" * 64)
        self.derived(v)
        check = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn(f"resources/notes/page.md: stale since {self.today}: wiki.py refresh resources/notes/page.md", check)
        self.assertNotIn("needs review", check)
        r = self.kb("refresh", "--dry-run", "--vault", "personal")
        self.assertIn("page.md: changed", r.stdout)
        self.assertIn(f'stale_after: "{self.day(0)}"', (v / "resources/notes/page.md").read_text(encoding="utf-8"))

    def test_review_days_override_never_and_papers(self):
        v = self.init()
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("review_days: 30\n")
        self.write(v, ".wiki/config.yaml", (v / ".wiki/config.yaml").read_text(encoding="utf-8").replace("review_days: 90\n", ""))
        page = self.article(v, self.base + "/page")
        self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn(f'stale_after: "{self.day(30)}"', page.read_text(encoding="utf-8"))
        page.write_text(page.read_text(encoding="utf-8").replace("status: draft", "status: draft\nx-wiki-review-days: 7"), encoding="utf-8")
        self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn(f'stale_after: "{self.day(7)}"', page.read_text(encoding="utf-8"))
        page.write_text(page.read_text(encoding="utf-8").replace("x-wiki-review-days: 7", "x-wiki-review-days: never"), encoding="utf-8")
        r = self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn("no next check", r.stdout)
        self.assertNotIn("stale_after", page.read_text(encoding="utf-8"))
        self.write(v, "resources/notes/paper.md", note("Paper", "Paper", "A paper.", "Text.\n", resource="https://arxiv.org/abs/0000.00000"))
        self.assertEqual(self.kb("refresh", "--vault", "personal").stdout.strip(), "nothing is due")
        page.write_text(page.read_text(encoding="utf-8").replace("x-wiki-review-days: never", "x-wiki-review-days: soon"), encoding="utf-8")
        self.assertIn("x-wiki-review-days must be", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_fetch_failure_writes_nothing(self):
        v = self.init()
        page = self.article(v, self.base + "/gone", stale_after=f'"{self.day(-1)}"')
        before = page.read_bytes()
        r = self.kb("refresh", "--vault", "personal", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("could not fetch", r.stdout)
        self.assertIn("404", r.stdout)
        self.assertEqual(before, page.read_bytes())

    def test_marking_by_hand_and_sources_without_a_url(self):
        v = self.init()
        self.write(v, "resources/notes/book.md", note("Book", "Book", "A book.", "Text.\n", stale_after=f'"{self.day(0)}"'))
        r = self.kb("refresh", "--vault", "personal")
        self.assertIn("resources/notes/book.md: no http(s) resource to fetch", r.stdout)
        self.assertIn("--changed or --unchanged", self.kb("check", "--vault", "personal", ok=None).stdout)

    def test_deprecated_sources_and_history(self):
        v = self.init()
        self.write(v, "resources/notes/old.md", note("Note", "Old", "Old idea.", "Old.\n", superseded_by="/resources/notes/new.md").replace("status: draft", "status: deprecated"))
        self.write(v, "resources/notes/new.md", note("Note", "New", "New idea.", "New.\n"))
        user = self.write(v, "resources/notes/user.md", note("Note", "User", "Uses it.", "Body.\n", sources="[{resource: /resources/notes/old.md}]"))
        check = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn("resources/notes/user.md: cites deprecated resources/notes/old.md (superseded by /resources/notes/new.md)", check)
        user.write_text(user.read_text(encoding="utf-8").replace("status: draft", "status: draft\nx-wiki-history: [/resources/notes/old.md]"), encoding="utf-8")
        self.assertNotIn("user.md: cites deprecated", self.kb("check", "--vault", "personal", ok=None).stdout)
        # Any type that links a deprecated note is warned, decisions and facts included.
        self.write(v, "projects/p/facts.md", note("Facts", "P · Facts", "Facts.", "## Entries\n\n### 1 Old\n\n[old](/resources/notes/old.md)\n"))
        self.write(v, "projects/p/decisions/002-b.md", note("Decision", "B", "B.", "Replaces [A](/projects/p/decisions/001-a.md).\n"))
        self.write(v, "projects/p/decisions/001-a.md", note("Decision", "A", "A.", "A.\n", superseded_by="/projects/p/decisions/002-b.md").replace("status: draft", "status: deprecated"))
        self.write(v, "projects/p/decisions/003-c.md", note("Decision", "C", "C.", "C.\n"))
        check = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn("projects/p/facts.md: cites deprecated resources/notes/old.md", check)
        # A superseded decision stays part of the record, so citing one is ordinary.
        self.assertNotIn("cites deprecated projects/p/decisions/001-a.md", check)

    def test_a_later_change_on_the_same_day_needs_review_again(self):
        v = self.init()
        self.write(v, "resources/notes/concept.md", note("Note", "Concept", "A concept.", "Text.\n"))
        derived = self.write(v, "resources/notes/idea.md", note("Note", "Idea", "An idea.", "Body.\n",
                             sources='[{resource: "/resources/notes/concept.md"}]',
                             generated=f'{{by: test, at: "{self.day(-1)}T00:00:01+00:00"}}'))
        self.kb("refresh", "resources/notes/concept.md", "--changed", "--vault", "personal")
        self.assertIn("idea.md: needs review", self.kb("check", "--vault", "personal", ok=None).stdout)
        self.kb("reviewed", "resources/notes/idea.md", "--vault", "personal")
        self.assertNotIn("needs review", self.kb("check", "--vault", "personal", ok=None).stdout)
        import time
        time.sleep(1.1)
        self.kb("refresh", "resources/notes/concept.md", "--changed", "--vault", "personal")
        self.assertIn("idea.md: needs review", self.kb("check", "--vault", "personal", ok=None).stdout)
        self.assertIn("x-wiki-reviewed:", derived.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("curl"), "curl not installed")
    def test_curl_reads_pages_as_urllib_does(self):
        kb = load_kb()
        self.pages["/short"] = ("text/html", "<p>cut</p>", 5)
        with mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}):
            plain = kb.fetch_text(self.base + "/page")
            with mock.patch.object(kb, "_needs_curl", return_value=True):
                self.assertEqual(kb.fetch_text(self.base + "/page"), plain)
                with self.assertRaisesRegex(OSError, "404"):
                    kb.fetch_text(self.base + "/missing")
                with self.assertRaisesRegex(ValueError, "redirected to localhost"):
                    kb.fetch_text(self.base + "/moved")
                with self.assertRaises(OSError):
                    kb.fetch_text(self.base + "/short")

    def test_curl_only_for_a_proxy_reached_over_https(self):
        kb = load_kb()
        for proxy, url, expected in (("https://proxy.invalid:8443", "https://example.com/", True),
                                     ("http://proxy.invalid:8080", "https://example.com/", False),
                                     ("https://proxy.invalid:8443", "https://inside.example.org/", False),
                                     ("", "https://example.com/", False)):
            env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
            env.update({"https_proxy": proxy, "no_proxy": ".example.org"})
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(kb._needs_curl(url), expected, (proxy, url))

    def test_quoted_source_paths_with_spaces(self):
        v = self.init()
        self.write(v, ".wiki/config.yaml", (v / ".wiki/config.yaml").read_text(encoding="utf-8") + "filenames: unicode\n")
        self.write(v, "resources/notes/Old page.md", note("Note", "Old", "Old.", "Old.\n", superseded_by='"/resources/notes/New page.md"').replace("status: draft", "status: deprecated"))
        self.write(v, "resources/notes/New page.md", note("Note", "New", "New.", "New.\n"))
        self.write(v, "resources/notes/user.md", note("Note", "User", "User.", "Body.\n", sources='[{resource: "/resources/notes/Old page.md"}]'))
        self.assertIn("user.md: cites deprecated resources/notes/Old page.md", self.kb("check", "--vault", "personal", ok=None).stdout)

    def test_quoted_charset_and_incomplete_responses(self):
        v = self.init()
        page = self.article(v, self.base + "/latin")
        self.pages["/latin"] = ('text/html; charset="windows-1252"', "<p>caf\u00e9</p>")
        self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        first = page.read_text(encoding="utf-8")
        self.pages["/latin"] = ('text/html; charset="windows-1252"', "<p>caf\u00f6</p>")
        self.assertIn("changed", self.kb("refresh", "resources/notes/page.md", "--vault", "personal").stdout)
        self.assertNotEqual(first, page.read_text(encoding="utf-8"))
        second = page.read_bytes()
        self.pages["/latin"] = ("text/html", "<p>Only a fragment.</p>", 1000)
        r = self.kb("refresh", "resources/notes/page.md", "--vault", "personal", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("could not fetch", r.stdout)
        self.assertEqual(second, page.read_bytes())

    def test_a_redirect_to_another_host_or_a_page_without_text_is_a_failed_check(self):
        v = self.init()
        self.pages["/app"] = ("text/html", "<html><head></head><body><div id=root></div><script>x</script></body></html>")
        for path, why in (("/moved", "redirected to localhost"), ("/app", "no readable text")):
            page = self.article(v, self.base + path)
            before = page.read_bytes()
            r = self.kb("refresh", "resources/notes/page.md", "--vault", "personal", ok=False)
            self.assertIn(why, r.stdout)
            self.assertEqual(page.read_bytes(), before)

    def test_text_is_read_when_the_optional_head_end_tag_is_missing(self):
        v = self.init()
        self.article(v, self.base + "/page")
        html = "<!doctype html><html><head><title>T</title><style>p{}</style><body><p>%s</p></body></html>"
        self.pages["/page"] = ("text/html", html % "One")
        self.kb("refresh", "--vault", "personal")
        self.pages["/page"] = ("text/html", html % "Two")
        self.assertIn("page.md: changed", self.kb("refresh", "resources/notes/page.md", "--vault", "personal").stdout)

    def test_refresh_refuses_a_note_it_cannot_rewrite_safely(self):
        v = self.init()
        p = v / "resources/notes/broken.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"---\ntype: Note\ntitle: Broken\ndescription: B.\nstatus: draft\n---\n\xff\xfe bad bytes\n")
        before = p.read_bytes()
        r = self.kb("refresh", "resources/notes/broken.md", "--unchanged", "--vault", "personal", ok=False)
        self.assertIn("can't be updated safely", r.stderr)
        self.assertEqual(before, p.read_bytes())

    def test_any_note_checked_by_hand_flags_the_notes_derived_from_it(self):
        v = self.init()
        concept = self.write(v, "resources/notes/concept.md", note("Note", "Concept", "A concept.", "Text.\n", stale_after=f'"{self.day(0)}"'))
        self.write(v, "projects/p/decisions/001-a.md", note("Decision", "A", "A.", "Because of the concept.\n",
                   sources="[{resource: /resources/notes/concept.md}]", generated=f'{{by: test, at: "{self.day(-10)}"}}'))
        check = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn(f"resources/notes/concept.md: stale since {self.today}: check it by hand, then run wiki.py refresh resources/notes/concept.md --changed or --unchanged", check)
        self.assertNotIn("needs review", check)
        r = self.kb("refresh", "resources/notes/concept.md", "--unchanged", "--vault", "personal")
        self.assertIn("concept.md: unchanged, no next check", r.stdout)
        self.assertNotIn("stale_after", concept.read_text(encoding="utf-8"))
        r = self.kb("refresh", "resources/notes/concept.md", "--changed", "--vault", "personal")
        self.assertIn("needs review: projects/p/decisions/001-a.md", r.stdout)
        self.assertNotIn("re-capture", r.stdout)
        self.assertIn("projects/p/decisions/001-a.md: needs review: source resources/notes/concept.md",
                      self.kb("check", "--vault", "personal", ok=None).stdout)
        self.assertIn("name the notes", self.kb("refresh", "--changed", "--vault", "personal", ok=False).stderr)


    def test_live_notes_warn_on_superseded_links_and_archives_and_records_do_not(self):
        v = self.init()
        self.write(v, "projects/p/decisions/001-old.md", note("Decision", "Old", "Old.", "2026-12-01 · superseded · me\n\nOld way.\n",
                   superseded_by='"/projects/p/decisions/002-new.md"').replace("status: draft", "status: deprecated"))
        self.write(v, "projects/p/decisions/002-new.md", note("Decision", "New", "New.",
                   "2026-12-02 · active · me\n\nReplaces [Old](/projects/p/decisions/001-old.md).\n"))
        self.write(v, "projects/p/overview.md", note("Overview", "P", "P.", "We follow [Old](/projects/p/decisions/001-old.md).\n"))
        self.write(v, "archives/q/overview.md", note("Overview", "Q", "Q.", "We followed [Old](/projects/p/decisions/001-old.md).\n",
                   stale_after=f'"{self.day(-1)}"'))
        self.write(v, "resources/notes/stale.md", note("Note", "Stale", "S.", "Text.\n", stale_after=f'"{self.day(-1)}"'))
        self.write(v, "resources/notes/uses-stale.md", note("Note", "Uses", "U.", "See [Stale](/resources/notes/stale.md).\n"))
        check = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn("warning projects/p/overview.md: cites deprecated projects/p/decisions/001-old.md "
                      "(superseded by /projects/p/decisions/002-new.md)", check)
        self.assertNotIn("archives/q/overview.md", check)  # archived: neither warned nor due
        self.assertNotIn("002-new.md: cites", check)  # a record may cite the record it replaces
        self.assertIn(f"due     resources/notes/stale.md: stale since {self.day(-1)}", check)
        self.assertNotIn("uses-stale.md: cites", check)  # a link to a stale note is no warning
        self.assertIn("1 due for a recheck", check)
        self.assertNotIn("archives/q", self.kb("refresh", "--dry-run", "--vault", "personal", ok=None).stdout)
        ov = v / "projects/p/overview.md"
        ov.write_text(ov.read_text(encoding="utf-8").replace("status: draft", "status: draft\nx-wiki-history: [/projects/p/decisions/001-old.md]"),
                      encoding="utf-8")
        self.assertNotIn("cites deprecated", self.kb("check", "--vault", "personal", ok=None).stdout)

    def test_news_and_pricing_pages_get_the_short_interval(self):
        v = self.init()
        page = self.article(v, self.base + "/page", x_wiki_review_days="pricing")
        self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn(f'stale_after: "{self.day(30)}"', page.read_text(encoding="utf-8"))
        with open(v / ".wiki/config.yaml", "a", encoding="utf-8") as f:
            f.write("review_days_short: 14\n")
        self.write(v, ".wiki/config.yaml", (v / ".wiki/config.yaml").read_text(encoding="utf-8").replace("review_days_short: 30\n", ""))
        page.write_text(page.read_text(encoding="utf-8").replace("x-wiki-review-days: pricing", "x-wiki-review-days: news"), encoding="utf-8")
        self.kb("refresh", "resources/notes/page.md", "--vault", "personal")
        self.assertIn(f'stale_after: "{self.day(14)}"', page.read_text(encoding="utf-8"))
        self.write(v, ".wiki/config.yaml", (v / ".wiki/config.yaml").read_text(encoding="utf-8").replace("review_days_short: 14", "review_days_short: soon"))
        self.assertIn("review_days_short must be", self.kb("check", "--vault", "personal", ok=False).stdout)


class TestDecisionsFile(KbCase):
    """decisions.md: numbered, newest first, prepend-only except for the status."""

    PATH = "projects/p/decisions.md"
    OLD = ("### 2 Use YAML\n\n2026-12-20 · active · me\n\nSee [A](/resources/notes/a.md).\n\n"
           "### 1 Use text\n\n2026-12-19 · active · me\n\nPlain.\n")

    def put(self, v, entries, tail=""):
        self.write(v, self.PATH, note("Decisions", "P · Decisions", "Decisions.", f"## Entries\n\n{entries}{tail}"))
        self.kb("index", "--vault", "personal")

    def start(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "P.", "[d](/projects/p/decisions.md)"))
        for name in ("a", "b"):
            self.write(v, f"resources/notes/{name}.md", note("Note", name, "N."))
        self.put(v, self.OLD, "\n[^x]: Source.\n")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "old", "--no-verify")
        return v

    def out(self, v, *args):
        return self.kb("check", "--vault", "personal", *args, ok=None).stdout

    def test_file_with_only_entries(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "P.", "[d](/projects/p/decisions.md)"))
        old = "## 1 A\n\n2026-12-20 · active · me\n\nA.\n"
        self.write(v, self.PATH, note("Decisions", "P · Decisions", "Decisions.", old))
        self.kb("index", "--vault", "personal")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "old", "--no-verify")
        new = "## 2 B\n\n2026-12-21 · active · me\n\nB.\n\n"
        self.write(v, self.PATH, note("Decisions", "P · Decisions", "Decisions.", new + old))
        self.assertIn("0 error(s)", self.out(v))
        self.write(v, self.PATH, note("Decisions", "P · Decisions", "Decisions.", new + old.replace("\nA.\n", "\nChanged.\n")))
        self.assertNotIn("0 error(s)", self.out(v))

    def test_entries_may_move_up_one_level(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "P.", "[d](/projects/p/decisions.md) [f](/projects/p/facts.md)"))
        code = "```sh\n### 9 not a heading\n```\n"
        old = f"### 2 B\n\n2026-12-20 · active · me\n\n#### Why\n\n{code}\n### 1 A\n\n2026-12-19 · active · me\n\nA.\n"
        new = f"## 2 B\n\n2026-12-20 · active · me\n\n### Why\n\n{code}\n## 1 A\n\n2026-12-19 · active · me\n\nA.\n"
        facts = "### 1 X\n\n2026-12-19 X.\n\n#### Data\n\nD.\n\n### 2 Y\n\n2026-12-20 Y.\n"
        up = "## 1 X\n\n2026-12-19 X.\n\n### Data\n\nD.\n\n## 2 Y\n\n2026-12-20 Y.\n"

        def put(decisions, found):
            self.write(v, self.PATH, note("Decisions", "P · Decisions", "Decisions.", decisions))
            self.write(v, "projects/p/facts.md", note("Facts", "P · Facts", "Facts.", found))
            self.kb("index", "--vault", "personal")

        put("## Entries\n\n" + old, "## Entries\n\n" + facts)
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "old", "--no-verify")
        put(new, up)
        self.assertIn("0 error(s)", self.out(v))
        put("## 3 C\n\n2026-12-21 · active · me\n\nC.\n\n" + new, up + "\n## 3 Z\n\n2026-12-21 Z.\n")
        self.assertIn("0 error(s)", self.out(v))
        put(new.replace("\nA.\n", "\nChanged.\n"), up)
        self.assertIn("missing or edited: 1", self.out(v))
        put(new, up.replace("D.", "E."))
        self.assertIn("append-only", self.out(v))
        put("### 3 C\n\n2026-12-21 · active · me\n\nC.\n\n" + new, up)
        self.assertIn("write entry 3 with a ## heading", self.out(v))
        put(new, up + "\n### 3 Z\n\n2026-12-21 Z.\n")
        self.assertIn("write entry 3 with a ## heading", self.out(v))

    def test_order_and_numbers_without_history(self):
        v = self.init()
        self.put(v, "### 1 A\n\nA.\n\n### 2 B\n\nB.\n")
        out = self.kb("check", "--vault", "personal").stdout  # a warning, so the check still passes
        self.assertIn(f"{self.PATH}: put the newest decision first", out)
        self.put(v, "### 2 B\n\nB.\n\n### 1 A\n\nA.\n")
        self.assertNotIn(self.PATH, "\n".join(x for x in self.out(v).splitlines() if "decision" in x and "newest" in x))
        self.put(v, "### 2 B\n\nB.\n\n### 2 A\n\nA.\n")
        self.assertIn("decision number 2 is used twice", self.kb("check", "--vault", "personal", ok=False).stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_prepend_and_status_change_pass(self):
        v = self.start()
        new = "### 3 Use TOML\n\n2026-12-21 · active · me\n\nReplaces decision-2.\n\n"
        changed = self.OLD.replace("2026-12-20 · active · me", "2026-12-20 · superseded → [decision-3](#3-use-toml) · me")
        for text in (new + self.OLD, new + changed, new + changed.replace("notes/a.md", "notes/b.md")):
            self.put(v, text, "\n[^x]: Source.\n[^y]: Another.\n")
            self.assertNotIn("prepend-only", self.out(v), text)
            self.git(v, "add", "-A")
            self.assertNotIn("prepend-only", self.out(v, "--staged"), text)
        # Reversing an oldest-first file moves whole entries and changes none.
        two, one = self.OLD.split("### 1")
        self.put(v, "### 1" + one + "\n" + two)
        self.assertNotIn("prepend-only", self.out(v))

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_edits_removals_and_low_numbers_fail(self):
        v = self.start()
        for text in (self.OLD.replace("Plain.", "Fancy."), self.OLD.replace("Use text", "Use prose"),
                     self.OLD.replace("2026-12-19", "2026-12-18"), self.OLD.replace("[A]", "[B]"),
                     self.OLD.split("### 1")[0]):
            self.put(v, text)
            self.assertIn("decisions.md is prepend-only", self.out(v), text)
            self.git(v, "add", "-A")
            self.assertIn("decisions.md is prepend-only", self.out(v, "--staged"), text)
        self.put(v, "### 0 Early\n\nNo.\n\n" + self.OLD)
        self.assertIn("number a new decision higher than 2", self.out(v))

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_archiving_keeps_history(self):
        v = self.start()
        self.kb("mv", "projects/p", "archives/p", "--vault", "personal")
        self.kb("index", "--vault", "personal")
        self.git(v, "add", "-A")
        self.assertNotIn("prepend-only", self.out(v, "--staged"))
        p = v / "archives/p/decisions.md"
        p.write_text(p.read_text(encoding="utf-8").replace("Plain.", "Fancy."), encoding="utf-8")
        self.git(v, "add", "-A")
        self.assertIn("archives/p/decisions.md: decisions.md is prepend-only", self.out(v, "--staged"))


class TestProjectArea(KbCase):
    def test_project_without_area_is_warned_once_the_vault_has_areas(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "P."))
        self.write(v, "archives/q/overview.md", note("Project", "Q", "Q."))
        self.kb("index", "--vault", "personal")
        self.assertNotIn("missing x-wiki-area", self.kb("check", "--vault", "personal").stdout)
        self.write(v, "areas/a.md", note("Area", "A", "A."))
        self.kb("index", "--vault", "personal")
        out = self.kb("check", "--vault", "personal").stdout
        self.assertIn("projects/p/overview.md: missing x-wiki-area", out)
        self.assertNotIn("archives/q/overview.md: missing x-wiki-area", out)
        self.write(v, "projects/p/overview.md", note("Project", "P", "P.", x_wiki_area="A"))
        self.assertNotIn("missing x-wiki-area", self.kb("check", "--vault", "personal").stdout)


class TestProjectLayout(KbCase):
    """todo.md, log.md and decisions/ (issue #10)."""

    def project(self, v, slug="p"):
        base = f"projects/{slug}"
        self.write(v, f"{base}/overview.md", note("Project", "P", "Project P.", textwrap.dedent(f"""\
            ## Goal

            Ship it.

            ## Related

            - [Project map](/{base}/moc.md)

            ## Records

            - [Todo](/{base}/todo.md)
            - [Log](/{base}/log.md)
            - [Decisions](/{base}/decisions/index.md)
            - [Facts](/{base}/facts.md)
            """), x_wiki_project_status="active"))
        self.write(v, f"{base}/moc.md", note("MOC", "P map", "Project map.", f"## Plan\n\n- [overview](/{base}/overview.md) - Project P.\n"))
        self.write(v, f"{base}/todo.md", note("Todo", "P · Todo", "Open work.", textwrap.dedent("""\
            - [ ] Ship the parser
              - [x] Read the first file
              - [ ] Read the second file
                - Blocked on: sample data
            - [ ] Which format comes next?
            """)))
        self.write(v, f"{base}/log.md", f"## 2026-12-21\n\n- Read the first file, see [decision-1](/{base}/decisions/001-use-plain-text.md).\n\n## 2026-12-20\n\n- Started.\n")
        self.write(v, f"{base}/decisions/001-use-plain-text.md", decision(
            "Use plain text", "Keep the format plain.", "deprecated",
            superseded_by=f"/{base}/decisions/002-use-markdown.md"))
        self.write(v, f"{base}/decisions/002-use-markdown.md", decision("Use Markdown", "Markdown replaces plain text."))
        self.write(v, f"{base}/facts.md", note("Facts", "P · Facts", "Findings.", "## Entries\n\n### 1 Found\n\n2026-12-20 It works.\n"))
        self.write(v, "areas/a.md", note("Area", "A", "An area.", f"- [P](/{base}/overview.md)"))
        self.kb("index", "--vault", "personal")
        return v / base

    def commit(self, v, message="old"):
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", message, "--no-verify")

    def check_errors(self, v, *args):
        r = self.kb("check", "--vault", "personal", *args, ok=None)
        return r.stdout

    def test_valid_project_passes_check_and_okf(self):
        v = self.init()
        base = self.project(v)
        r = self.kb("check", "--vault", "personal")
        self.assertIn("0 error(s)", r.stdout, r.stdout)
        listing = (base / "decisions/index.md").read_text(encoding="utf-8")
        self.assertEqual(listing.splitlines(), [
            "## stable", "",
            "- [002-use-markdown](/projects/p/decisions/002-use-markdown.md) - 2026-12-21 · Markdown replaces plain text.",
            "", "## deprecated", "",
            "- [001-use-plain-text](/projects/p/decisions/001-use-plain-text.md) - 2026-12-21 · Keep the format plain.",
        ])
        project_index = (base / "index.md").read_text(encoding="utf-8")
        self.assertIn("- [decisions/](/projects/p/decisions/index.md)", project_index)
        self.assertIn("- [todo](/projects/p/todo.md) - Open work.", project_index)
        for index in v.rglob("index.md"):
            self.assertNotIn("log.md", index.read_text(encoding="utf-8"), index)
        if has_okf_runtime():
            r = self.kb("check", "--okf", "--vault", "personal")
            self.assertIn("okf: 0 error(s)", r.stdout, r.stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_old_tasks_and_decisions_can_be_deleted(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project P."))
        self.write(v, "projects/p/tasks.md", note("Tasks", "P · Tasks", "Tasks.", "## Entries\n\n### 1 Task\n\n- [x] (2026-12-20) Done.\n"))
        self.write(v, "projects/p/decisions.md", note("Decisions", "P · Decisions", "Decisions.", "## Entries\n\n### 1 A\n\n2026-12-20 · active · me\n"))
        self.kb("index", "--vault", "personal")
        self.commit(v)
        (v / "projects/p/tasks.md").unlink()
        (v / "projects/p/decisions.md").unlink()
        self.kb("index", "--vault", "personal")
        self.assertNotIn("append-only", self.kb("check", "--vault", "personal").stdout)
        self.git(v, "add", "-A")
        self.assertNotIn("append-only", self.kb("check", "--staged", "--vault", "personal").stdout)

    def test_migration_may_repoint_fact_links_from_retired_records(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project P."))
        self.write(v, "projects/p/tasks.md", note("Tasks", "P · Tasks", "Tasks.", "## Entries\n\n### 1 Task\n\n- [x] (2026-12-20) Done.\n"))
        self.write(v, "projects/p/decisions.md", note("Decisions", "P · Decisions", "Decisions.", "## Entries\n\n### 1 A\n\n2026-12-20 · active · me\n\nDecided A.\n"))
        facts = self.write(v, "projects/p/facts.md", note("Facts", "P · Facts", "Facts.", "## Entries\n\n### 1 Found it\n\n"
                           "See [task-1](/projects/p/tasks.md#1-task) and [decision-1](/projects/p/decisions.md#1-a).\n"))
        self.kb("index", "--vault", "personal")
        self.commit(v)
        (v / "projects/p/tasks.md").unlink()
        (v / "projects/p/decisions.md").unlink()
        self.write(v, "projects/p/log.md", "## 2026-12-20\n\n- Task (task-1): Done.\n")
        self.write(v, "projects/p/decisions/001-a.md", note("Decision", "A", "A.", "Decided A.\n", x_wiki_decided='"2026-12-20"'))
        text = facts.read_text(encoding="utf-8")
        migrated = text.replace("/projects/p/tasks.md#1-task", "/projects/p/log.md#2026-12-20").replace(
            "/projects/p/decisions.md#1-a", "/projects/p/decisions/001-a.md")
        facts.write_text(migrated, encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.assertNotIn("append-only", self.kb("check", "--vault", "personal").stdout)
        facts.write_text(migrated.replace("[task-1]", "[task-one]"), encoding="utf-8")
        self.assertIn("append-only", self.kb("check", "--vault", "personal", ok=False).stdout)
        facts.write_text(migrated.replace("/projects/p/log.md#2026-12-20", "/projects/p/overview.md"), encoding="utf-8")
        self.assertIn("append-only", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_migration_keeps_links_that_already_use_the_new_layout(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project P."))
        self.write(v, "projects/p/tasks.md", note("Tasks", "P · Tasks", "Tasks.", "## Entries\n\n### 1 Task\n\n- [x] (2026-12-20) Done.\n"))
        self.write(v, "projects/p/decisions/002-use-markdown.md", note("Decision", "Use Markdown", "Markdown.", "Decided.\n"))
        facts = self.write(v, "projects/p/facts.md", note("Facts", "P · Facts", "Facts.", "## Entries\n\n### 1 Found it\n\n"
                           "See [decision-2](/projects/p/decisions/002-use-markdown.md) and [task-1](/projects/p/tasks.md#1-task).\n"))
        self.kb("index", "--vault", "personal")
        self.commit(v)
        (v / "projects/p/tasks.md").unlink()
        self.write(v, "projects/p/log.md", "## 2026-12-20\n\n- Task (task-1): Done.\n")
        facts.write_text(facts.read_text(encoding="utf-8").replace(
            "/projects/p/tasks.md#1-task", "/projects/p/log.md#2026-12-20"), encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.assertNotIn("append-only", self.kb("check", "--vault", "personal").stdout)
        self.git(v, "add", "-A")
        self.assertNotIn("append-only", self.kb("check", "--staged", "--vault", "personal").stdout)

    def test_log_heading_format_and_order(self):
        v = self.init()
        base = self.project(v)
        log = base / "log.md"
        cases = {
            "# Log\n\n## 2026-12-21\n\n- A.\n": "headings must be ## YYYY-MM-DD",
            "## 2026-12-21\n\n### Detail\n": "headings must be ## YYYY-MM-DD",
            "## 2026-02-30\n\n- A.\n": "headings must be ## YYYY-MM-DD",
            "## Dec 21\n\n- A.\n": "headings must be ## YYYY-MM-DD",
            "## 2026-12-20\n\n- A.\n\n## 2026-12-21\n\n- B.\n": "newest date first; 2026-12-21 follows 2026-12-20",
            "## 2026-12-21\n\n- A.\n\n## 2026-12-21\n\n- B.\n": "repeats the date 2026-12-21",
        }
        for text, message in cases.items():
            log.write_text(text, encoding="utf-8")
            out = self.check_errors(v)
            self.assertIn(message, out, text)
            self.assertIn("projects/p/log.md:", out)
        log.write_text("## 2026-12-21\n\n```sh\n# a comment, not a heading\n```\n", encoding="utf-8")
        self.assertNotIn("log.md", self.kb("check", "--vault", "personal").stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_log_is_append_only(self):
        v = self.init()
        base = self.project(v)
        self.commit(v)
        log = base / "log.md"
        committed = log.read_text(encoding="utf-8")
        passing = [
            "## 2026-12-22\n\n- New day.\n\n" + committed,
            committed.replace("- Started.\n", "- Started.\n- Also found this.\n"),
            committed.replace("## 2026-12-20\n", "## 2026-12-20\n\n- Earlier note added later.\n"),
        ]
        for text in passing:
            log.write_text(text, encoding="utf-8")
            self.assertNotIn("append-only", self.kb("check", "--vault", "personal").stdout, text)
            self.git(v, "add", "--", "projects/p/log.md")
            self.assertNotIn("append-only", self.kb("check", "--staged", "--vault", "personal").stdout, text)
        failing = [
            committed.replace("- Started.", "- Started the work."),
            committed.replace("\n- Started.\n", "\n"),
            "## 2026-12-21\n\n- Started.\n\n- Read the first file, see [decision-1](/projects/p/decisions/001-use-plain-text.md).\n",
        ]
        for text in failing:
            log.write_text(text, encoding="utf-8")
            self.assertIn("log.md is append-only", self.check_errors(v), text)
            self.git(v, "add", "--", "projects/p/log.md")
            self.assertIn("log.md is append-only", self.check_errors(v, "--staged"), text)
        log.unlink()
        self.assertIn("keep log.md", self.check_errors(v))

    def test_split_records_keep_every_entry_and_its_text(self):
        v = self.init()
        base = "projects/p"
        self.write(v, f"{base}/overview.md", note("Project", "P", "Project P."))
        self.write(v, f"{base}/decisions.md", note("Decisions", "Decisions", "All.",
                   f"## 2 Use B\n\n2026-12-21 · active · me\n\nReplaces [decision-1](/{base}/decisions.md#1-use-a).\n\n"
                   "## 1 Use A\n\n2026-12-20 · superseded → decision-2 · me\n\nA is simple.[^s]\n\n[^s]: A source.\n"))
        self.write(v, f"{base}/facts.md", note("Facts", "Facts", "Found.", "## 1 A is slow\n\n2026-12-20 Measured.\n"))
        self.write(v, "projects/q/facts.md", note("Facts", "Q facts", "Found.", f"## 1 Same\n\nSee [decision-1](/{base}/decisions.md#1-use-a).\n"))
        self.write(v, f"{base}/log.md", f"## 2026-12-21\n\n- Chose B, see [decision-2](/{base}/decisions.md#2-use-b), [fact-1](/{base}/facts.md#1-a-is-slow) in [facts](/{base}/facts.md).\n")
        self.kb("index", "--vault", "personal")
        self.commit(v)
        for name in ("decisions.md", "facts.md"):
            (v / base / name).unlink()
        new = {"decisions.md#1-use-a": "decisions/001-use-a.md", "decisions.md#2-use-b": "decisions/002-use-b.md",
               "facts.md#1-a-is-slow": "facts/001-a-is-slow.md", "facts.md)": "facts/index.md)"}
        for rel in (f"{base}/log.md", "projects/q/facts.md"):
            text = (v / rel).read_text(encoding="utf-8")
            for a, b in new.items():
                text = text.replace(a, b)
            (v / rel).write_text(text, encoding="utf-8")
        one = self.write(v, f"{base}/decisions/001-use-a.md", note("Decision", "Use A", "A.", "A is simple.[^s]\n\n[^s]: A source."))
        self.write(v, f"{base}/decisions/002-use-b.md", note("Decision", "Use B", "B.", f"2026-12-21 · active · me\n\nReplaces [decision-1](/{base}/decisions/001-use-a.md)."))
        fact = self.write(v, f"{base}/facts/001-a-is-slow.md", note("Fact", "A is slow", "Slow.", "2026-12-20 Measured.", x_wiki_found='"2026-12-20"'))
        self.kb("index", "--vault", "personal")
        self.assertIn("0 error(s)", self.kb("check", "--vault", "personal").stdout)
        self.assertEqual((v / base / "decisions/index.md").read_text(encoding="utf-8").splitlines(), [
            "## draft", "",
            f"- [002-use-b](/{base}/decisions/002-use-b.md) - 2026-12-21 · active · B.",
            f"- [001-use-a](/{base}/decisions/001-use-a.md) - A."])
        good = one.read_text(encoding="utf-8")
        one.write_text(good.replace("A is simple", "A is clever"), encoding="utf-8")
        self.assertIn("001-use-a.md: the text of decision 1 changed", self.check_errors(v))
        one.write_text(good, encoding="utf-8")
        fact.unlink()
        self.write(v, f"{base}/facts/002-other.md", note("Fact", "Other", "O.", "Other."))
        self.kb("index", "--vault", "personal")
        self.assertIn("facts.md: fact 1 is missing", self.check_errors(v))
        fact.write_text(note("Fact", "A is slow", "Slow.", "2026-12-20 Measured."), encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.git(v, "add", "-A")
        self.assertIn("0 error(s)", self.kb("check", "--staged", "--vault", "personal").stdout)
        self.commit(v)
        # Once a record is a note, its status may change, its text may not, and it stays.
        retired = good.replace("status: draft", "status: deprecated")
        one.write_text(retired, encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.assertIn("0 error(s)", self.kb("check", "--vault", "personal").stdout)
        one.write_text(retired.replace("A is simple", "A is clever"), encoding="utf-8")
        self.assertIn("the text of decision 1 changed", self.check_errors(v))
        self.git(v, "add", "-A")
        self.assertIn("the text of decision 1 changed", self.check_errors(v, "--staged"))
        one.unlink()
        self.kb("index", "--vault", "personal")
        self.assertIn("decision 1 is missing", self.check_errors(v))

    def test_split_command(self):
        v = self.init()
        base = "projects/p"
        self.write(v, f"{base}/overview.md", note("Project", "P", "Project P.", f"See [all](/{base}/decisions.md) and [gone](/{base}/decisions.md#other)."))
        self.write(v, f"{base}/decisions.md", note("Decisions", "Decisions", "All.",
                   "## 2 Use B/C?\n\n2026-12-21 · active · me\n\nReplaces [decision-1](#1-use-a). It is faster.\n\n"
                   "## 1 Use A\n\n2026-12-20 · superseded → decision-2 · me\n\nA is simple enough.[^s]\n\n[^s]: A source.\n",
                   sources=f'\n  - {{"id": "s", "resource": "/{base}/facts.md#1-a-is-slow"}}\n  - id: unused\n    resource: "said in chat"'))
        self.write(v, f"{base}/facts.md", note("Facts", "Facts", "Found.", "Checked at v1.\n\n## 1 A is slow\n\n2026-12-20 Measured twice over.\n"))
        self.write(v, "projects/q/overview.md", note("Project", "Q", "Q."))
        self.write(v, "projects/q/facts.md", note("Facts", "Q facts", "Found.", "Nothing yet."))
        cites = self.write(v, "resources/notes/n.md", note("Note", "N", "N.", f"[decision-1](/{base}/decisions.md#1-use-a)",
                           sources=f'[{{id: "a", resource: "/{base}/facts.md#1-a-is-slow", title: "F"}}]'))
        self.kb("index", "--vault", "personal")
        self.commit(v)
        out = self.kb("split", base, "--vault", "personal").stdout
        self.assertIn("overview.md:\nChecked at v1.\n", out)
        self.assertIn("no entry matches projects/p/decisions.md#other", out)
        self.assertFalse((v / base / "decisions.md").exists() or (v / base / "facts.md").exists())
        one = (v / base / "decisions/001-Use A.md").read_text(encoding="utf-8")
        two = f"/{base}/decisions/002-Use%20B／C？.md"
        self.assertIn(f"2026-12-20 · superseded → [decision-2]({two}) · me\n\nA is simple enough.[^s]\n\n[^s]: A source.\n", one)
        for line in ("status: deprecated", 'description: "A is simple enough"', 'x-wiki-decided: "2026-12-20"', f'superseded_by: "/{base}/decisions/002-Use B／C？.md"'):
            self.assertIn(line, one)
        text = (v / base / "decisions/002-Use B／C？.md").read_text(encoding="utf-8")
        self.assertIn(f"Replaces [decision-1](/{base}/decisions/001-Use%20A.md). It is faster.", text)
        self.assertNotIn("A source", text)
        self.assertNotIn("sources:", text)
        self.assertIn(f'sources:\n  - {{"id": "s", "resource": "/{base}/facts/001-A%20is%20slow.md"}}\n---\n', one)
        self.assertIn("cites the source unused", out)
        self.assertIn('x-wiki-found: "2026-12-20"', (v / base / "facts/001-A is slow.md").read_text(encoding="utf-8"))
        text = cites.read_text(encoding="utf-8")
        self.assertIn(f"[decision-1](/{base}/decisions/001-Use%20A.md)", text)
        self.assertIn(f"/{base}/facts/001-A", text)
        self.assertIn(f"[all](/{base}/decisions/index.md)", (v / base / "overview.md").read_text(encoding="utf-8"))
        self.assertIn("0 error(s)", self.kb("check", "--vault", "personal").stdout)
        self.assertIn("kept projects/q/facts.md", self.kb("split", "projects/q", "--vault", "personal").stdout)
        self.assertTrue((v / "projects/q/facts.md").exists())

    def test_record_names_and_summaries(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("kb_script", KB)
        kb = importlib.util.module_from_spec(spec)
        sys.modules["kb_script"] = kb
        spec.loader.exec_module(kb)
        self.assertEqual(kb.record_name(3, "Use A/B, now", "ascii"), "003-use-a-b-now")
        self.assertEqual(kb.record_name(3, "保留", "ascii"), "003-entry")
        for text, want in (
            ("- 日期 / 状态：2026-09-21 / accepted。\n- 决定：把范围收敛到客户端的连接处理。后续再看。", "把范围收敛到客户端的连接处理"),
            ("2026-10-20，用户决定。先讨论再实现：问清第二个做法。", "先讨论再实现：问清第二个做法"),
            ("2026-12-19 · It took " + "very " * 30 + "long. More.", "It took " + "very " * 30 + "long"),
            ("**fact-4 It runs on [a real host](/y.md).** More.", "It runs on a real host"),
            ("第一部分说明了结论是什么，而且足够长到可以单独成句；" + "后面" * 60, "第一部分说明了结论是什么，而且足够长到可以单独成句"),
            ("", "")):
            self.assertEqual(kb.record_summary(text), want)

    def test_fact_names_and_type(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project P."))
        self.write(v, "projects/p/facts/1-short.md", note("Fact", "X", "X."))
        self.write(v, "projects/p/facts/001-plain.md", note("Note", "X", "X."))
        self.kb("index", "--vault", "personal")
        out = self.check_errors(v)
        self.assertIn("facts/1-short.md: name a fact NNN-<name>.md", out)
        self.assertIn("facts/001-plain.md: a note in facts/ needs type: Fact", out)

    def test_decision_names_and_numbers(self):
        v = self.init()
        base = self.project(v)
        bad = base / "decisions/use-yaml.md"
        bad.write_text(decision("Use YAML", "Y."), encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.assertIn("projects/p/decisions/use-yaml.md: name a decision NNN-<name>.md", self.check_errors(v))
        bad.unlink()
        for name in ("01-short.md", "004_under.md"):
            (base / "decisions" / name).write_text(decision("X", "X."), encoding="utf-8")
            self.kb("index", "--vault", "personal")
            self.assertIn(f"decisions/{name}: name a decision", self.check_errors(v), name)
            (base / "decisions" / name).unlink()
        dup = base / "decisions/002-use-yaml.md"
        dup.write_text(decision("Use YAML", "Y."), encoding="utf-8")
        self.kb("index", "--vault", "personal")
        out = self.check_errors(v)
        self.assertIn("projects/p/decisions/002-use-markdown.md: decision number 002 is also used by projects/p/decisions/002-use-yaml.md", out)
        self.assertIn("projects/p/decisions/002-use-yaml.md: decision number 002", out)
        dup.unlink()
        typed = base / "decisions/003-plain.md"
        typed.write_text(note("Note", "Plain", "P."), encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.assertIn("decisions/003-plain.md: a note in decisions/ needs type: Decision", self.check_errors(v))
        typed.unlink()
        (base / "decisions/003-使用 YAML.md").write_text(decision("使用 YAML", "Y."), encoding="utf-8")
        self.kb("index", "--vault", "personal")
        self.assertNotIn("name a decision", self.check_errors(v))
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: ascii\n")
        self.assertIn("lowercase ASCII slug", self.check_errors(v))


class TestCheck(KbCase):
    def test_reports_and_fixes(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "Note A.", textwrap.dedent("""\
            [rel](b.md) [obs](resources/notes/b.md#part) [ok](/resources/notes/b.md)
            [gone](/resources/notes/gone.md) [web](https://example.com) [[Wiki]]
            ```
            [in code](/nowhere.md)
            ```
            `[inline](/nowhere.md)`
            """)))
        self.write(v, "resources/notes/b.md", note("Note", "B", "Note B.", "[a](/resources/notes/a.md)"))
        self.write(v, "resources/notes/lonely.md", note("Note", "Lonely", "Nobody links here."))
        self.write(v, "resources/notes/bad-status.md", note("Note", "Bad", "Bad status.").replace("status: draft", "status: evergreen"))
        self.write(v, "projects/index.md", "---\ntitle: x\n---\n")
        self.write(v, "resources/notes/broken-fm.md", "---\ntype: Note\ntitle: [unclosed\n---\n")
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertEqual(r.returncode, 1)
        o = r.stdout
        self.assertIn("broken link: /resources/notes/gone.md", o)
        self.assertNotIn("/nowhere.md", o)
        self.assertIn("wikilink [[Wiki]]", o)
        self.assertIn("link is not root-relative: b.md", o)
        self.assertIn("link is not root-relative: resources/notes/b.md#part", o)
        self.assertIn("resources/notes/lonely.md: orphan", o)
        self.assertIn("status 'evergreen'", o)
        self.assertIn("projects/index.md: only the root index.md may have frontmatter", o)
        self.assertIn("broken-fm.md: frontmatter does not parse", o)
        self.assertIn("index is stale", o)
        self.kb("check", "--vault", "personal", "--fix", ok=None)
        text = (v / "resources/notes/a.md").read_text(encoding="utf-8")
        self.assertIn("[rel](/resources/notes/b.md)", text)
        self.assertIn("[obs](/resources/notes/b.md#part)", text)
        self.assertIn("[in code](/nowhere.md)", text)
        check = self.kb("index", "--vault", "personal", "--check", ok=False)
        self.assertEqual(check.returncode, 1)
        self.assertIn("hand-written: projects/index.md", check.stdout)
        self.assertNotIn("stale:", check.stdout)
        self.assertEqual((v / "projects/index.md").read_text(encoding="utf-8"), "---\ntitle: x\n---\n")

    def test_deprecated_and_superseded(self):
        v = self.init()
        self.write(v, "resources/notes/old.md", note("Note", "Old", "Old idea.", superseded_by="/resources/notes/new.md").replace("status: draft", "status: deprecated"))
        self.write(v, "resources/notes/new.md", note("Note", "New", "New idea.", "[old](/resources/notes/old.md)"))
        self.write(v, "resources/moc.md", note("MOC", "M", "Map.", "[new](/resources/notes/new.md)"))
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--vault", "personal")
        self.assertIn("cites deprecated resources/notes/old.md (superseded by /resources/notes/new.md)", r.stdout)
        listing = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertEqual(listing, "## draft\n\n- [new](/resources/notes/new.md) - New idea.\n\n"
                                  "## deprecated\n\n- [old](/resources/notes/old.md) - Old idea.\n")
        self.assertNotIn("index.md: cites deprecated", r.stdout)
        self.write(v, "resources/notes/old.md", note("Note", "Old", "Old idea.", superseded_by="/resources/notes/nope.md"))
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertIn("superseded_by points at a missing file", r.stdout)

    def test_any_readable_file_name_is_fine_unless_a_vault_asks_for_ascii(self):
        v = self.init()
        self.write(v, "resources/notes/Python 入门.md", note("Note", "入门", "示例。"))
        self.write(v, "projects/读书计划/overview.md", note("Project", "读书计划", "阅读。",
                   "[入门](/resources/notes/Python%20入门.md)"))
        self.kb("index", "--vault", "personal")
        self.assertIn("0 error(s), 0 warning(s)", self.kb("check", "--vault", "personal").stdout)
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: ascii\n")
        self.assertIn("not a lowercase ASCII slug", self.kb("check", "--vault", "personal").stdout)
        self.assertIn("/resources/notes/Python%20入门.md", (v / "resources/notes/index.md").read_text(encoding="utf-8"))
        self.assertIn("/projects/读书计划/index.md", (v / "projects/index.md").read_text(encoding="utf-8"))

    def test_unicode_asset_in_quoted_frontmatter(self):
        v = self.init()
        self.write(v, "assets/照片 (一).png", "png")
        self.write(v, "areas/sample.md", note("Area", "Sample", "S.",
                   sources="""[{resource: '/assets/照片 (一).png'}]"""))
        self.kb("index", "--vault", "personal")
        self.assertNotIn("unreferenced asset", self.kb("check", "--vault", "personal").stdout)

    def test_invalid_filename_setting(self):
        v = self.init()
        self.write(v, ".wiki/config.yaml", "filenames: typo\n")
        self.assertIn("filenames must be", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_decomposed_name_matches_composed_link(self):
        # macOS can keep "café" decomposed (e + U+0301); a link typed elsewhere is composed.
        import unicodedata
        v = self.init()
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: unicode\n")
        self.write(v, "resources/notes/" + unicodedata.normalize("NFD", "café.md"), note("Note", "Café", "C."))
        self.write(v, "resources/notes/ref.md", note("Note", "Ref", "R.",
                   "[c](/resources/notes/caf%C3%A9.md) [d](/resources/notes/café.md)"))
        self.kb("index", "--vault", "personal")
        out = self.kb("check", "--vault", "personal").stdout
        self.assertNotIn("broken link", out)
        self.assertNotIn("café.md: orphan", unicodedata.normalize("NFC", out))
        self.assertIn("/resources/notes/" + unicodedata.normalize("NFC", "café.md"),
                      (v / "resources/notes/index.md").read_text(encoding="utf-8"))

    def test_full_width_space_in_link(self):
        v = self.init()
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: unicode\n")
        self.write(v, "resources/notes/全角\u3000空格.md", note("Note", "全角", "示例。"))
        self.write(v, "resources/notes/ref.md", note("Note", "Ref", "R.",
                   "[a](/resources/notes/全角\u3000空格.md) [b](/resources/notes/全角%E3%80%80空格.md)"))
        self.kb("index", "--vault", "personal")
        out = self.kb("check", "--vault", "personal").stdout
        self.assertNotIn("全角\u3000空格.md: orphan", out)
        self.assertNotIn("broken link", out)

    def test_windows_reserved_and_case_only_names(self):
        v = self.init()
        self.write(v, "resources/notes/con.md", note("Note", "Con", "C."))
        self.write(v, "resources/notes/aux.notes.md", note("Note", "Aux", "A."))
        self.write(v, "resources/notes/console.md", note("Note", "Console", "Not reserved."))
        self.write(v, "projects/demo/overview.md", note("Project", "Demo", "D."))
        self.write(v, "projects/Demo/overview.md", note("Project", "Demo 2", "D."))
        case_sensitive = sorted(x.name for x in (v / "projects").iterdir() if x.is_dir()) == ["Demo", "demo"]
        self.kb("index", "--vault", "personal")
        out = self.kb("check", "--vault", "personal").stdout
        self.assertIn("resources/notes/con.md: file name is reserved on Windows", out)
        self.assertIn("resources/notes/aux.notes.md: file name is reserved on Windows", out)
        self.assertNotIn("console.md: file name is reserved", out)
        if case_sensitive:  # macOS and Windows keep one folder, so there is nothing to report there
            self.assertIn("projects/Demo: differs only in case from projects/demo", out)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_unicode_move_preserves_links_and_sources(self):
        v = self.init()
        with (v / ".wiki/config.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: unicode\n")
        self.write(v, "resources/notes/指南 (旧).md", note("Note", "指南", "示例。"))
        target = "/resources/notes/指南%20%28旧%29.md"
        ref = self.write(v, "resources/notes/ref.md", note("Note", "Ref", "R.",
                         f"[link]({target}#章节)", sources=f'[{{id: ref, resource: "{target}"}}]'))
        self.kb("mv", "resources/notes/指南 (旧).md", "resources/notes/新 指南.md", "--vault", "personal")
        text = ref.read_text(encoding="utf-8")
        self.assertIn("[link](/resources/notes/新%20指南.md#章节)", text)
        self.assertIn('resource: "/resources/notes/新%20指南.md"', text)
        self.kb("check", "--vault", "personal", "--staged")

    def test_spaces_and_angle_brackets(self):
        v = self.init()
        self.write(v, "resources/notes/My Note.md", note("Note", "My", "Spaced name."))
        self.write(v, "resources/notes/a.md", note("Note", "A", "A.", "[x](/resources/notes/My%20Note.md) [y](</resources/notes/My Note.md>)"))
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--vault", "personal")
        self.assertNotIn("broken link", r.stdout)
        self.assertNotIn("file name", r.stdout)
        self.kb("check", "--vault", "personal", "--fix")
        self.assertIn("[y](/resources/notes/My%20Note.md)", (v / "resources/notes/a.md").read_text(encoding="utf-8"))

    def test_root_index_requirements(self):
        v = self.init()
        (v / "index.md").write_text("# no frontmatter\n", encoding="utf-8")
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertIn('root index needs okf_version: "0.3"', r.stdout)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_staged_only_reports_staged(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "A.", "[x](/gone-a.md)"))
        self.write(v, "resources/notes/b.md", note("Note", "B", "B.", "[x](/gone-b.md)"))
        self.git(v, "add", "resources/notes/a.md")
        r = self.kb("check", "--vault", "personal", "--staged", ok=False)
        self.assertIn("gone-a.md", r.stdout)
        self.assertNotIn("gone-b.md", r.stdout)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_archive_candidates(self):
        v = self.init()
        self.write(v, "projects/done-one/overview.md", note("Project", "Done", "Finished.", x_wiki_project_status="done"))
        self.write(v, "projects/live/overview.md", note("Project", "Live", "Going.", x_wiki_project_status="active"))
        r = self.kb("check", "--vault", "personal", "--archive")
        self.assertIn("projects/done-one: x-wiki-project-status is done", r.stdout)
        self.assertNotIn("projects/live", r.stdout)


class TestIndex(KbCase):
    def test_retiring_last_note_keeps_its_folder_and_ancestors(self):
        v = self.init()
        path = "resources/notes/retired/old.md"
        original = note("Note", "Old", "Old.", "Keep the full body.")
        self.write(v, path, original)
        self.kb("index", cwd=v)
        listing = v / "resources/notes/retired/index.md"
        self.assertTrue(listing.exists())
        before = listing.read_bytes()
        self.write(v, path, original.replace("status: draft", "status: deprecated"))
        result = self.kb("index", "--check", cwd=v, ok=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "stale: resources/notes/retired/index.md\n")
        self.assertEqual(listing.read_bytes(), before)
        self.assertIn("resources/notes/retired/index.md: index is stale", self.kb("check", cwd=v, ok=False).stdout)
        self.kb("check", "--fix", cwd=v)
        self.assertEqual(listing.read_text(encoding="utf-8"), f"## deprecated\n\n- [old](/{path}) - Old.\n")
        self.assertIn("[notes/]", (v / "resources/index.md").read_text(encoding="utf-8"))
        self.assertIn("[retired/]", (v / "resources/notes/index.md").read_text(encoding="utf-8"))
        self.assertIn("Keep the full body.", (v / path).read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)

        self.write(v, path, original)
        self.kb("index", cwd=v)
        self.assertEqual(listing.read_bytes(), before)
        self.kb("index", "--check", cwd=v)

    def test_status_groups_follow_folder_rows_and_keep_root_header(self):
        v = self.init("personal", "--lang", "zh-CN")
        root = v / "index.md"
        header = root.read_bytes().split(b"\n\n", 1)[0]
        for name, status in (("a old", "deprecated"), ("b", "stable"), ("c", "draft"), ("旧", "deprecated")):
            text = note("Note", name, "简介。").replace("status: draft", f"status: {status}")
            self.write(v, name + ".md", text)
        hidden = note("Note", "Hidden", "Private.").replace("status: draft", "status: deprecated")
        for path in (".hidden.md", ".hidden/old.md", "inbox/old.md", "assets/old.md"):
            self.write(v, path, hidden)
        self.kb("index", cwd=v)
        expected = ("- [resources/](/resources/index.md)\n\n"
                    "## stable\n\n- [b](/b.md) - 简介。\n\n## draft\n\n- [c](/c.md) - 简介。\n\n"
                    "## deprecated\n\n- [a old](/a%20old.md) - 简介。\n- [旧](/旧.md) - 简介。\n")
        self.assertEqual(root.read_bytes(), header + b"\n\n" + expected.encode("utf-8"))
        self.kb("index", "--check", cwd=v)

    def test_legacy_active_heading_upgrades_to_a_single_stable_group(self):
        v = self.init()
        text = note("Area", "A", "Summary.").replace("status: draft", "status: stable")
        self.write(v, "areas/a.md", text)
        row = "- [a](/areas/a.md) - Summary.\n"
        listing = self.write(v, "areas/index.md", "## Active\n\n" + row)
        self.assertIn("stale: areas/index.md", self.kb("index", "--check", cwd=v, ok=False).stdout)
        self.kb("index", cwd=v)
        self.assertEqual(listing.read_text(encoding="utf-8"), "## stable\n\n" + row)
        self.write(v, "areas/a.md", text.replace("status: stable", "status: draft"))
        self.kb("index", cwd=v)
        self.assertEqual(listing.read_text(encoding="utf-8"), "## draft\n\n" + row)
        self.kb("index", "--check", cwd=v)

    def test_missing_and_invalid_status_remain_visible_and_reported(self):
        v = self.init()
        template = note("Area", "Test", "Summary.")
        for name, status in (("missing", ""), ("invalid", 'status: "## injected"'), ("list", "status: [stable]"),
                             ("old", "status: deprecated"), ("valid", "status: draft")):
            self.write(v, f"areas/{name}.md", template.replace("status: draft", status))
        self.kb("index", cwd=v)
        self.assertEqual((v / "areas/index.md").read_text(encoding="utf-8").splitlines(), [
            "## draft", "", "- [valid](/areas/valid.md) - Summary.",
            "", "## unknown", "",
            "- [invalid](/areas/invalid.md) - Summary.",
            "- [list](/areas/list.md) - Summary.",
            "- [missing](/areas/missing.md) - Summary.",
            "", "## deprecated", "", "- [old](/areas/old.md) - Summary.",
        ])
        self.kb("index", "--check", cwd=v)
        check = self.kb("check", cwd=v, ok=False)
        self.assertEqual(check.returncode, 1)
        self.assertIn("warning areas/missing.md: missing status", check.stdout)
        for name in ("invalid", "list"):
            self.assertIn(f"error   areas/{name}.md: status", check.stdout)

    def test_numbered_records_descend_within_each_status_group(self):
        v = self.init()
        for folder, kind in (("projects/p/decisions", "Decision"), ("archives/p/facts", "Fact")):
            for number, status in (("001", "stable"), ("002", "deprecated"), ("003", "draft"),
                                   ("999", "stable"), ("1000", "deprecated")):
                text = note(kind, number, "Summary.").replace("status: draft", f"status: {status}")
                self.write(v, f"{folder}/{number}-entry.md", text)
        self.kb("index", cwd=v)
        for folder in ("projects/p/decisions", "archives/p/facts"):
            listing = (v / folder / "index.md").read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"^(?:## |- \[)(\w+)", listing, re.M),
                             ["stable", "999", "001", "draft", "003", "deprecated", "1000", "002"])
        self.kb("index", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_groups_notes_by_staged_status(self):
        v = self.init()
        path = "areas/a.md"
        original = note("Area", "A", "Summary.")
        self.write(v, path, original.replace("status: draft", "status: deprecated"))
        self.write(v, "areas/b.md", note("Area", "B", "Summary."))
        self.git(v, "add", path, "areas/b.md")
        self.write(v, path, original)
        self.git(v, "commit", "-qm", "Stage a retired area")
        listing = self.git(v, "show", "HEAD:areas/index.md").stdout
        self.assertEqual(listing, "## draft\n\n- [b](/areas/b.md) - Summary.\n\n"
                                  "## deprecated\n\n- [a](/areas/a.md) - Summary.\n")
        self.kb("index", "--staged", "--check", cwd=v)
        self.assertIn("stale: areas/index.md", self.kb("index", "--check", cwd=v, ok=False).stdout)
        self.git(v, "add", path)
        self.git(v, "commit", "-qm", "Restore the area")
        listing = self.git(v, "show", "HEAD:areas/index.md").stdout
        self.assertEqual(listing, "## draft\n\n- [a](/areas/a.md) - Summary.\n- [b](/areas/b.md) - Summary.\n")
        self.kb("index", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_does_not_silently_stage_a_preexisting_unrelated_stale_index(self):
        v = self.init()
        self.write(v, "areas/active.md", note("Area", "Active", "Existing area."))
        self.write(v, "resources/notes/first.md", note("Note", "First", "Existing note."))
        self.git(v, "add", "areas/active.md", "resources/notes/first.md")
        self.git(v, "commit", "-qm", "Seed both listings")
        # An older client committed a note without running the hook.
        self.write(v, "areas/spanish.md", note("Area", "Spanish", "Learn Spanish."))
        self.git(v, "add", "areas/spanish.md")
        self.git(v, "commit", "--no-verify", "-qm", "Before")
        self.write(v, "resources/notes/trial.md", note("Note", "Trial", "First trial."))
        self.git(v, "add", "resources/notes/trial.md")
        self.git(v, "commit", "-qm", "New trial")
        files = self.git(v, "diff", "--name-only", "HEAD^", "HEAD").stdout.splitlines()
        self.assertEqual(files, ["resources/notes/index.md", "resources/notes/trial.md"])
        self.assertEqual(self.kb("index", "--check", cwd=v, ok=False).stdout.strip(), "stale: areas/index.md")

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_folder_move_preserves_separate_drafts_and_updates_inbound_links(self):
        v = self.init()
        self.write(v, "projects/lab/overview.md", note("Project", "Lab", "Overview."))
        link = "See [lab](/projects/lab/overview.md)."
        ref = self.write(v, "areas/one.md", note("Area", "One", "Work.", link))
        self.kb("index", cwd=v)
        self.git(v, "add", "projects", "areas")
        self.git(v, "commit", "-qm", "Lab")
        self.write(v, "areas/one.md", note("Area", "One", "Work.", link + " More work in progress."))
        self.kb("mv", "projects/lab", "archives/demo", cwd=v)
        new = "See [lab](/archives/demo/overview.md)."
        self.assertIn(new + " More work in progress.", ref.read_text(encoding="utf-8"))
        self.assertIn(new, self.git(v, "show", ":areas/one.md").stdout)
        self.assertIn("- [demo/](/archives/demo/index.md)\n", self.git(v, "show", ":archives/index.md").stdout)
        staged = self.git(v, "diff", "--cached").stdout
        self.assertNotIn("More work in progress.", staged)
        self.kb("index", "--staged", "--check", cwd=v)
        self.kb("index", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_reports_handwritten_index_without_destroying_it(self):
        v = self.init()
        page = self.write(v, "areas/index.md", "## Welcome\n\nKeep this content.\n")
        self.git(v, "add", "areas/index.md")
        result = self.git(v, "commit", "-m", "Handwritten index", ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("hand-written", result.stdout + result.stderr)
        self.assertIn("Keep this content.", page.read_text(encoding="utf-8"))

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_index_leaves_out_what_git_ignores(self):
        v = self.init()
        self.write(v, "areas/shared.md", note("Area", "Shared", "In Git."))
        self.write(v, "areas/private.md", note("Area", "Private", "Only here.").replace("status: draft", "status: deprecated"))
        self.write(v, "daily/2026-12-22.md", note("Daily", "2026-12-22", "Only here."))
        listing = self.write(v, "daily/index.md", "- [old](/daily/old.md)\n")
        with (v / ".gitignore").open("a", encoding="utf-8") as fh:
            fh.write("/daily/\n/areas/private.md\n")
        self.kb("index", cwd=v)
        self.assertNotIn("daily/", (v / "index.md").read_text(encoding="utf-8"))
        self.assertEqual((v / "areas/index.md").read_text(encoding="utf-8"), "## draft\n\n- [shared](/areas/shared.md) - In Git.\n")
        self.assertEqual(listing.read_text(encoding="utf-8"), "- [old](/daily/old.md)\n")
        self.kb("index", "--check", cwd=v)
        self.assertNotIn("index is stale", self.kb("check", cwd=v, ok=None).stdout)
        # A file Git tracks stays listed even when a pattern matches it.
        self.git(v, "add", "-f", "areas/private.md")
        self.kb("index", cwd=v)
        self.assertIn("/areas/private.md", (v / "areas/index.md").read_text(encoding="utf-8"))

    def test_index_requires_a_string_type_but_accepts_quoted_numbers(self):
        v = self.init()
        for i, kind in enumerate(("42", "0.25", "TRUE", "FALSE")):
            self.write(v, f"areas/invalid-{i}.md", note(kind, "Invalid", "Skip this."))
        self.write(v, "areas/number.md", note('"42"', "Number", "A string type."))
        self.kb("index", cwd=v)
        listing = (v / "areas/index.md").read_text(encoding="utf-8")
        self.assertNotIn("/areas/invalid-", listing)
        self.assertEqual(listing, "## draft\n\n- [number](/areas/number.md) - A string type.\n")
        self.kb("index", "--check", cwd=v)

    def test_folded_title_stays_one_index_row_after_refresh(self):
        v = self.init()
        title = ">-\n  Another\n  thought"
        path = self.write(v, "areas/idea.md", note("Area", title, "First version."))
        self.kb("index", cwd=v)
        index = v / "areas/index.md"
        row = "- [idea](/areas/idea.md) - "
        self.assertIn(row + "First version.", index.read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)
        path.write_text(note("Area", title, "Revised."), encoding="utf-8")
        self.kb("index", cwd=v)
        self.assertIn(row + "Revised.", index.read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)

    def test_moving_a_folder_drops_a_hand_written_folder_sentence(self):
        v = self.init()
        self.write(v, "projects/lab/overview.md", note("Project", "Lab", "Overview.", "## Results"))
        self.kb("index", cwd=v)
        parent = v / "projects/index.md"
        self.assertEqual(parent.read_text(encoding="utf-8"), "- [lab/](/projects/lab/index.md)\n")
        desc = "See [the results](/projects/lab/overview.md#results) - first trial."
        parent.write_text("- [lab/](/projects/lab/index.md) - " + desc + "\n", encoding="utf-8")
        self.kb("mv", "projects/lab", "archives/demo", cwd=v)
        listing = (v / "archives/index.md").read_text(encoding="utf-8")
        self.assertEqual(listing, "- [demo/](/archives/demo/index.md)\n")
        self.assertFalse(parent.exists())
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_folder_move_keeps_untracked_drafts_out_of_the_staged_tree(self):
        v = self.init()
        self.write(v, "projects/lab/overview.md", note("Project", "Lab", "The experiment."))
        self.write(v, "projects/lab/plan.md", note("Report", "Plan", "First trial."))
        self.write(v, "areas/active.md", note("Area", "Active", "Existing area."))
        self.kb("index", cwd=v)
        self.git(v, "add", "projects", "areas", "index.md")
        self.git(v, "commit", "-qm", "Lab")
        before = self.git(v, "show", ":areas/index.md").stdout
        inside = self.write(v, "projects/lab/unfiled.md", note("Note", "Private lab", "Unpublished results."))
        outside = self.write(v, "areas/pending.md", note("Note", "Private area", "Unpublished plans."))
        originals = inside.read_bytes(), outside.read_bytes()

        self.kb("mv", "projects/lab", "archives/lab", cwd=v)
        self.assertEqual((v / "archives/lab/unfiled.md").read_bytes(), originals[0])
        self.assertEqual(outside.read_bytes(), originals[1])
        files = self.git(v, "ls-files").stdout.splitlines()
        self.assertIn("archives/lab/overview.md", files)
        self.assertIn("archives/lab/plan.md", files)
        self.assertFalse(any(p.endswith(("/unfiled.md", "/pending.md")) for p in files))
        self.assertEqual(self.git(v, "show", ":areas/index.md").stdout, before)
        listing = self.git(v, "show", ":archives/lab/index.md").stdout
        self.assertIn("(/archives/lab/overview.md)", listing)
        self.assertIn("(/archives/lab/plan.md)", listing)
        staged = self.git(v, "diff", "--cached").stdout
        for marker in ("unfiled.md", "pending.md", "Private lab", "Private area", "Unpublished"):
            self.assertNotIn(marker, staged)
        self.kb("index", "--staged", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_index_preserves_crlf_header_with_a_local_draft(self):
        v = self.init()
        self.git(v, "config", "core.autocrlf", "false")
        root = v / "index.md"
        header = (b'---\r\nokf_version: "0.3"\r\n# Keep this comment\r\ntitle: Staged\r\n'
                  b'description: Example.\r\n---\r\n')
        root.write_bytes(header + b"\r\n")
        self.write(v, "guide/intro.md", note("Guide", "Start", "First steps."))
        self.git(v, "add", "index.md", "guide/intro.md")
        draft = header.replace(b"Staged", b"Unstaged") + b"\r\nLocal draft.\r\n"
        root.write_bytes(draft)
        self.kb("index", "--staged", "--git-add", cwd=v)
        # The text-mode git helper would translate CRLF before the assertion.
        staged = subprocess.check_output(["git", "show", ":index.md"], cwd=v, env=self.env)
        self.assertTrue(staged.startswith(header))
        self.assertIn(b"(/guide/index.md)", staged)
        self.assertEqual(root.read_bytes(), draft)
        self.kb("index", "--staged", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_staged_regular_note_and_index_survive_unstaged_symlinks(self):
        v = self.init()
        self.write(v, "areas/base.md", note("Area", "Base", "Existing area."))
        self.git(v, "add", "areas/base.md")
        self.git(v, "commit", "-qm", "Seed area index")
        page = self.write(v, "areas/one.md", note("Area", "One", "Staged note."))
        self.git(v, "add", "areas/one.md")
        index = v / "areas/index.md"
        targets = {page: self.tmp / "local-note.md", index: self.tmp / "local-index.md"}
        for path, target in targets.items():
            target.write_bytes(b"Local draft.\n")
            path.unlink()
            path.symlink_to(target)

        self.kb("index", "--staged", "--git-add", cwd=v)
        self.assertIn("(/areas/index.md)", self.git(v, "show", ":index.md").stdout)
        listing = self.git(v, "show", ":areas/index.md").stdout
        self.assertIn("- [one](/areas/one.md) - Staged note.", listing)
        self.assertNotIn("Local draft.", listing)
        for path, target in targets.items():
            self.assertTrue(path.is_symlink())
            self.assertEqual(path.readlink(), target)
            self.assertEqual(target.read_bytes(), b"Local draft.\n")
            self.assertTrue(self.git(v, "ls-files", "--stage", "--", path.relative_to(v).as_posix())
                            .stdout.startswith("100644 "))
        self.kb("index", "--staged", "--check", cwd=v)

    def test_empty_subtrees_do_not_supply_concepts_or_keep_old_indexes_alive(self):
        v = self.init()
        header = (v / "index.md").read_text(encoding="utf-8").partition("\n---\n")[0] + "\n---\n"
        (v / "resources/moc.md").unlink()
        (v / "unused/empty").mkdir(parents=True)
        self.write(v, "untyped/nested/guide.md", "# A document without frontmatter\n")
        self.write(v, "untyped/blank.md", note("'   '", "Blank", "No type."))
        self.write(v, "untyped/deeper/file.txt", note("Note", "Text", "Wrong extension."))
        self.write(v, "untyped/image.png", "image")
        self.write(v, "archive/log.md", note("Log", "Log", "Reserved."))
        for path in ("only-assets/assets/photo.md", "only-inbox/inbox/pending.md",
                     "only-hidden/.tmp/private.md", "only-hidden/.secret.md"):
            self.write(v, path, note("Note", "Hidden", "Skip this."))
        self.write(v, "unused/index.md", "Nothing here yet.\n")
        self.write(v, "untyped/index.md", "## Folders\n\n- [nested/](/untyped/nested/index.md) - A folder.\n")
        self.write(v, "untyped/nested/index.md", "## Note\n\n- [Guide](/untyped/nested/guide.md) - Old.\n")
        wanted = {"resources/index.md", "unused/index.md", "untyped/index.md", "untyped/nested/index.md"}
        before = {index: index.read_bytes() for index in v.rglob("index.md")}
        result = self.kb("index", "--check", cwd=v, ok=False)
        self.assertEqual(result.returncode, 1)
        self.assertCountEqual(result.stdout.splitlines(),
                              ["stale: index.md"] + [f"stale: {rel} (remove)" for rel in wanted])
        self.assertEqual(before, {index: index.read_bytes() for index in v.rglob("index.md")})
        self.kb("index", cwd=v)
        root = v / "index.md"
        self.assertEqual(list(v.rglob("index.md")), [root])
        self.assertTrue(root.read_text(encoding="utf-8").startswith(header))
        self.assertNotIn("](/", root.read_text(encoding="utf-8"))
        self.assertTrue((v / "archive/log.md").is_file())
        self.assertTrue((v / "untyped/nested/guide.md").is_file())
        self.kb("index", "--check", cwd=v)

    def test_first_deep_extract_builds_its_path_and_last_removal_prunes_only_that_branch(self):
        v = self.init()
        self.write(v, "shelf/kept/one.md", note("Note", "One", "A different subject."))
        self.kb("index", cwd=v)
        baseline = {p: p.read_bytes() for p in v.rglob("index.md")}
        page = self.write(v, "shelf/collection/volumes/english/book.pdf.md",
                          note("Extract", "Book", "Extracted text."))
        folders = ["shelf", "shelf/collection", "shelf/collection/volumes", "shelf/collection/volumes/english"]
        self.write(v, "shelf/collection/empty/README.md", "No concept.\n")
        changes = self.kb("index", "--check", cwd=v, ok=False)
        self.assertCountEqual(changes.stdout.splitlines(), [f"stale: {d}/index.md" for d in folders])
        self.kb("index", cwd=v)
        warnings = self.kb("check", cwd=v).stdout
        for parent, child in zip(folders, folders[1:]):
            listing = (v / parent / "index.md").read_text(encoding="utf-8")
            self.assertIn(f"- [{Path(child).name}/](/{child}/index.md)\n", listing)
            self.assertNotIn("folder description", warnings)
            self.assertNotIn("book.pdf.md", listing)
            self.assertNotIn("empty/", listing)
        self.assertEqual((page.parent / "index.md").read_text(encoding="utf-8"),
                         "## draft\n\n- [book.pdf](/shelf/collection/volumes/english/book.pdf.md) - Extracted text.\n")
        self.assertEqual(baseline[v / "index.md"], (v / "index.md").read_bytes())
        page.write_text("Text retained without a type.\n", encoding="utf-8")
        changes = self.kb("index", "--check", cwd=v, ok=False)
        self.assertCountEqual(changes.stdout.splitlines(), ["stale: shelf/index.md"] +
                              [f"stale: {d}/index.md (remove)" for d in folders[1:]])
        self.kb("check", "--fix", cwd=v)
        self.assertEqual(baseline, {p: p.read_bytes() for p in v.rglob("index.md")})
        self.assertEqual(page.read_text(encoding="utf-8"), "Text retained without a type.\n")
        self.kb("index", "--check", cwd=v)

    def test_handwritten_index_survives_pruning_without_keeping_generated_ancestors(self):
        v = self.init()
        page = self.write(v, "collection/chapter/one.md", note("Note", "One", "A concept."))
        self.kb("index", cwd=v)
        custom = self.write(v, "collection/chapter/index.md", "## Introduction\n\nOriginal prose.\n")
        original = custom.read_bytes()
        page.unlink()
        changes = self.kb("index", "--check", cwd=v, ok=False)
        self.assertIn("stale: collection/index.md (remove)", changes.stdout)
        self.assertIn("hand-written: collection/chapter/index.md", changes.stdout)
        self.assertNotIn("stale: collection/chapter/index.md", changes.stdout)
        self.kb("index", cwd=v)
        self.assertFalse((v / "collection/index.md").exists())
        self.assertNotIn("/collection/index.md", (v / "index.md").read_text(encoding="utf-8"))
        result = self.kb("check", "--fix", cwd=v, ok=False)
        self.assertIn("hand-written", result.stdout)
        self.assertEqual(custom.read_bytes(), original)

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_symlink_only_subtrees_never_create_live_or_staged_indexes(self):
        v = self.init()
        source = self.write(self.tmp, "outside/folder/actual.md", note("Note", "External", "Not in vault."))
        root = (v / "index.md").read_bytes()
        folder = v / "links"
        folder.mkdir()
        (folder / "linked.md").symlink_to(source)
        (folder / "linked-folder").symlink_to(source.parent, target_is_directory=True)
        self.kb("index", "--check", cwd=v)
        self.kb("index", cwd=v)
        self.assertFalse((folder / "index.md").exists())
        self.assertFalse((source.parent / "index.md").exists())
        self.assertEqual(root, (v / "index.md").read_bytes())
        if HAS_GIT:
            self.git(v, "add", "links")
            self.kb("index", "--staged", "--git-add", cwd=v)
            self.kb("index", "--staged", "--check", cwd=v)
            self.assertNotIn("links/index.md", self.git(v, "ls-files").stdout.splitlines())
            self.assertNotIn("/links/index.md", self.git(v, "show", ":index.md").stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_adds_then_prunes_ancestors_when_only_the_staged_type_changes(self):
        v = self.init()
        rel = "library/group/chapter/page.md"
        path = self.write(v, rel, "A document without a type.\n")
        self.git(v, "add", rel)
        self.git(v, "commit", "-qm", "Untyped document")
        initial = self.git(v, "show", "HEAD:index.md").stdout
        indexes = ["library/index.md", "library/group/index.md", "library/group/chapter/index.md"]
        for index in indexes:
            self.assertFalse((v / index).exists())
        path.write_text(note("Note", "Staged", "First concept."), encoding="utf-8")
        self.git(v, "add", rel)
        path.write_text("No type in the working copy.\n", encoding="utf-8")
        self.git(v, "commit", "-qm", "First concept")
        self.assertIn("- [library/](/library/index.md)\n", self.git(v, "show", "HEAD:index.md").stdout)
        for current, child in zip(indexes, indexes[1:] + [rel]):
            self.assertIn(f"(/{child})", self.git(v, "show", "HEAD:" + current).stdout)
        self.assertEqual(path.read_text(encoding="utf-8"), "No type in the working copy.\n")
        self.git(v, "add", rel)
        path.write_text(note("Note", "Local only", "Pending edit."), encoding="utf-8")
        draft = self.write(v, "library/group/chapter/draft.md", note("Note", "Draft", "Not ready."))
        local = self.write(v, indexes[1], "## Personal draft\n\nPreserve this.\n")
        contents = {p: p.read_bytes() for p in (path, draft, local)}
        preview = self.kb("index", "--staged", "--check", cwd=v, ok=False)
        self.assertCountEqual(preview.stdout.splitlines(), ["stale: index.md"] +
                              [f"stale: {index} (remove)" for index in indexes])
        self.git(v, "commit", "-qm", "Remove the last concept type")
        self.assertEqual(initial, self.git(v, "show", "HEAD:index.md").stdout)
        self.assertEqual(self.git(v, "ls-tree", "-r", "--name-only", "HEAD", "library").stdout.splitlines(), [rel])
        self.assertEqual(self.git(v, "show", "HEAD:" + rel).stdout, "No type in the working copy.\n")
        self.assertEqual(contents, {p: p.read_bytes() for p in contents})
        self.kb("index", "--staged", "--check", cwd=v)

    def test_one_index_per_concept_subtree_lists_direct_children_only(self):
        v = self.init()
        self.write(v, ".wiki/config.yaml", "filenames: unicode\nextensions: [daily]\n")
        for rel, kind in [
            ("intro.md", "Guide"),
            ("archives/old/notes/history.md", "Report"),
            ("projects/Study (A)/overview.md", "Project"),
            ("projects/Study (A)/notes/结果 [A].md", "Report"),
            ("daily/2026-10-01.md", "Daily"),
            ("daily/2026-09-30.md", "Daily"),
            ("resources/notes/unmapped.md", "Note"),
            ("resources/notes/extra.pdf.md", "Extract"),
            ("inbox/pending.md", "Article"),
            ("assets/not-a-note.md", "Note"),
            ("resources/assets/papers/example.md", "Paper"),
            ("projects/Study (A)/inbox/draft.md", "Article"),
            (".hidden/private.md", "Note"),
            ("resources/.hidden/secret.md", "Note"),
        ]:
            self.write(v, rel, note(kind, "Different title", "Summary."))
        self.write(v, "resources/notes/plain.md", "# Untyped\n")
        (v / "empty").mkdir()
        self.kb("index", cwd=v)
        expected = {
            ".": ["archives/index.md", "daily/index.md", "projects/index.md", "resources/index.md", "intro.md"],
            "daily": ["daily/2026-09-30.md", "daily/2026-10-01.md"],
            "archives": ["archives/old/index.md"],
            "archives/old": ["archives/old/notes/index.md"],
            "archives/old/notes": ["archives/old/notes/history.md"],
            "projects": ["projects/Study (A)/index.md"],
            "projects/Study (A)": ["projects/Study (A)/notes/index.md", "projects/Study (A)/overview.md"],
            "projects/Study (A)/notes": ["projects/Study (A)/notes/结果 [A].md"],
            "resources": ["resources/notes/index.md", "resources/moc.md"],
            "resources/notes": ["resources/notes/extra.pdf.md", "resources/notes/unmapped.md"],
        }
        from urllib.parse import unquote
        actual = {str(p.parent.relative_to(v).as_posix()) for p in v.rglob("index.md")}
        self.assertEqual(actual, set(expected))
        for folder, targets in expected.items():
            content = (v / folder / "index.md").read_text(encoding="utf-8")
            self.assertEqual(content.startswith("---"), folder == ".")
            body = content.partition("\n---\n")[2] if folder == "." else content
            self.assertNotIn("<!-- Generated", body)
            self.assertNotIn("Different title", body)
            headings = ["## draft"] if any(not t.endswith("/index.md") for t in targets) else []
            self.assertEqual(re.findall(r"^#.*", body, re.M), headings)
            rows = [line for line in body.splitlines() if line.startswith("- ")]
            self.assertEqual(len(rows), len(targets), folder)
            found = [unquote(t) for t in re.findall(r"\]\(/([^)]+)\)", body)]
            self.assertEqual(found, targets, folder)
            for row, target in zip(rows, targets):
                path = Path(target)
                label = path.parent.name + "/" if path.name == "index.md" else path.stem
                label = label.replace("[", r"\[").replace("]", r"\]")
                self.assertTrue(row.startswith(f"- [{label}](/"), row)
                if path.name == "index.md":
                    self.assertTrue(row.endswith("/index.md)"), row)
                else:
                    self.assertRegex(row, r"\) - \S", row)
        text = (v / "projects/Study (A)/notes/index.md").read_text(encoding="utf-8")
        self.assertIn("(/projects/Study%20%28A%29/notes/结果%20%5BA%5D.md) - Summary.", text)
        self.assertIn("resources/notes/unmapped.md: orphan", self.kb("check", cwd=v).stdout)
        self.kb("index", "--check", cwd=v)
        self.assertEqual(self.kb("index", cwd=v).stdout, "")

    def test_folder_rows_stay_bare_across_changes_and_removal(self):
        v = self.init()
        overview = self.write(v, "projects/lab/overview.md", note("Project", "Overview", "Original overview."))
        self.write(v, "projects/reference.md", note("Guide", "Reference", "Project standards."))
        self.kb("index", cwd=v)
        parent = v / "projects/index.md"
        self.assertEqual(parent.read_text(encoding="utf-8").splitlines(), [
            "- [lab/](/projects/lab/index.md)",
            "", "## draft", "",
            "- [reference](/projects/reference.md) - Project standards.",
        ])
        self.kb("index", "--check", cwd=v)
        self.assertIn("0 warning(s)", self.kb("check", cwd=v).stdout)
        before = {p: p.read_bytes() for p in v.rglob("index.md")}
        overview.write_text(note("Project", "Overview", "Revised overview."), encoding="utf-8")
        self.assertEqual(self.kb("index", "--check", cwd=v, ok=False).stdout.strip(), "stale: projects/lab/index.md")
        self.assertEqual(self.kb("index", cwd=v).stdout.strip(), "wrote projects/lab/index.md")
        self.assertEqual([p for p in before if p.read_bytes() != before[p]], [v / "projects/lab/index.md"])
        self.assertIn("Revised overview.", (v / "projects/lab/index.md").read_text(encoding="utf-8"))
        # A sentence added by hand to a folder row is not kept.
        parent.write_text(parent.read_text(encoding="utf-8").replace(
            "(/projects/lab/index.md)", "(/projects/lab/index.md) - Experiments."), encoding="utf-8")
        self.assertEqual(self.kb("index", "--check", cwd=v, ok=False).stdout.strip(), "stale: projects/index.md")
        self.write(v, "projects/lab/details.md", note("Note", "Details", "More."))
        self.kb("check", "--fix", cwd=v)
        self.assertEqual(before[parent], parent.read_bytes())
        shutil.rmtree(v / "projects/lab")
        self.kb("check", "--fix", cwd=v)
        self.assertNotIn("/projects/lab/", parent.read_text(encoding="utf-8"))
        self.assertEqual(before[v / "index.md"], (v / "index.md").read_bytes())
        self.kb("index", "--check", cwd=v)

    def test_match_folder_by_normalized_link_and_regenerate_edited_labels(self):
        import unicodedata
        from urllib.parse import quote
        v = self.init()
        self.write(v, ".wiki/config.yaml", "filenames: unicode\n")
        name = "Café #1 [试验]"
        self.write(v, "projects/" + name + "/overview.md", note("Project", "Sample", "An overview."))
        self.kb("index", cwd=v)
        parent = v / "projects/index.md"
        encoded = quote(unicodedata.normalize("NFD", name), safe="")
        parent.write_text(f"## Folders\n\n- [Wrong](/projects/{encoded}/index.md) - Curated folder.\n", encoding="utf-8")
        check = self.kb("index", "--check", cwd=v, ok=False)
        self.assertIn("stale: projects/index.md", check.stdout)
        self.kb("index", cwd=v)
        self.assertEqual("- " + r"[Café #1 \[试验\]/](/projects/Café%20%231%20%5B试验%5D/index.md)" + "\n",
                         parent.read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)
        self.assertIn("0 warning(s)", self.kb("check", cwd=v).stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_move_uses_decoded_normalized_target_before_rewriting_the_parent(self):
        import unicodedata
        from urllib.parse import quote
        v = self.init()
        self.write(v, ".wiki/config.yaml", "filenames: unicode\n")
        name = "Café 100% [试验]"
        self.write(v, f"projects/{name}/overview.md", note("Project", "Study", "An overview."))
        self.kb("index", cwd=v)
        self.git(v, "add", "projects")
        self.git(v, "commit", "-qm", "Project")
        encoded = quote(unicodedata.normalize("NFD", name), safe="")
        self.write(v, "projects/index.md", f"## Folders\n\n- [Old](/projects/{encoded}/index.md) - Study records.\n")
        self.git(v, "add", "projects/index.md")
        self.kb("mv", "projects/" + name, "archives/Résumé 100%", cwd=v)
        self.assertFalse((v / "projects/index.md").exists())
        self.assertNotIn("projects/index.md", self.git(v, "ls-files").stdout.splitlines())
        staged = self.git(v, "show", ":archives/index.md").stdout
        self.assertIn("- [Résumé 100%/](/archives/Résumé%20100%25/index.md)\n", staged)
        self.assertNotIn("Study records.", staged)
        self.kb("index", "--staged", "--check", cwd=v)
        self.kb("index", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_folder_rename_and_cross_parent_move_keep_bare_subtree_rows(self):
        v = self.init()
        for folder in ("projects", "archives"):
            self.write(v, folder + "/guide.md", note("Guide", "Guide", "Working practices."))
        self.write(v, "projects/lab/overview.md", note("Project", "Overview", "Different overview."))
        self.write(v, "projects/lab/notes/one.md", note("Report", "One", "Details."))
        self.kb("index", cwd=v)
        self.git(v, "add", ".")
        self.git(v, "commit", "-qm", "Project")
        root = (v / "index.md").read_bytes()
        for src, dst in [("projects/lab", "projects/study"), ("projects/study", "archives/study")]:
            self.kb("mv", src, dst, cwd=v)
            self.kb("index", "--check", "--staged", cwd=v)
            parent = (v / dst).parent / "index.md"
            self.assertIn(f"- [study/](/{dst}/index.md)\n", parent.read_text(encoding="utf-8"))
            self.assertIn(f"- [notes/](/{dst}/notes/index.md)\n",
                          self.git(v, "show", ":" + dst + "/index.md").stdout)
            self.assertNotIn(f"/{src}/index.md", (v / "projects/index.md").read_text(encoding="utf-8"))
            self.assertEqual(root, (v / "index.md").read_bytes())
            self.git(v, "commit", "-qm", "Move project")
        (v / "archives/study").rename(v / "archives/external")
        self.kb("index", cwd=v)
        self.assertIn("- [external/](/archives/external/index.md)\n", (v / "archives/index.md").read_text(encoding="utf-8"))
        self.assertNotIn("folder description", self.kb("check", cwd=v, ok=False).stdout)

    def test_root_folder_row_follows_nested_moves_and_renames(self):
        v = self.init()
        self.write(v, "demo/intro.md", note("Guide", "Guide", "Start here."))
        self.kb("index", cwd=v)
        root = v / "index.md"
        for src, dst in [("demo", "example"), ("example", "projects/example"), ("projects/example", "guide")]:
            self.kb("mv", src, dst, cwd=v)
            self.kb("index", "--check", cwd=v)
            name = Path(dst).name
            self.assertIn(f"- [{name}/](/{dst}/index.md)\n", ((v / dst).parent / "index.md").read_text(encoding="utf-8"))
            old_parent = (v / src).parent / "index.md"
            if old_parent == root:
                self.assertNotIn(f"(/{src}/index.md)", root.read_text(encoding="utf-8"))
            else:
                self.assertFalse(old_parent.exists())
                self.assertNotIn("/projects/index.md", root.read_text(encoding="utf-8"))

    def test_resource_index_ignores_map_subjects_and_membership(self):
        v = self.init()
        for slug, kind in [("a", "Article"), ("b", "Note"), ("c", "Report"), ("d", "Extract")]:
            self.write(v, f"resources/notes/{slug}.md", note(kind, slug.upper(), "Summary."))
        self.write(v, "resources/moc.md", note("MOC", "moc", "Overview.",
                   "## Infrastructure\n### Cloud deployment\n- [A](/resources/notes/a.md#install) and [C](/resources/notes/c.md)\n"
                   "### RPC\n- [B](/resources/notes/b.md)\n```md\n## Tree\n- [C](/resources/notes/c.md)\n```\n"
                   "## Networks\n- [A](/resources/notes/a.md)"))
        self.kb("index", "--vault", "personal")
        idx = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertEqual(idx.splitlines(), [
            "## draft", "",
            *(f"- [{slug}](/resources/notes/{slug}.md) - Summary." for slug in ("a", "b", "c", "d"))
        ])
        self.assertEqual(idx.count("/resources/notes/a.md"), 1)
        self.assertFalse((v / "resources/mocs").exists())
        self.kb("index", "--vault", "personal", "--check")
        before = {p: p.read_bytes() for p in v.rglob("index.md")}
        self.write(v, "resources/moc.md", note("MOC", "moc", "Overview.",
                   "## New topic\n- [D](/resources/notes/d.md)\n- [B](/resources/notes/b.md)"))
        self.kb("index", "--check", cwd=v)
        self.assertEqual(self.kb("index", cwd=v).stdout, "")
        self.assertEqual(before, {p: p.read_bytes() for p in v.rglob("index.md")})

    def test_archived_index_groups_deprecated_and_unlisted_notes(self):
        v = self.init()
        base = "archives/2026/one"
        for slug in ("a", "b", "c", "d"):
            self.write(v, f"{base}/notes/{slug}.md", note("Report", slug.upper(), "Summary."))
        self.write(v, f"{base}/notes/00-old.md", note("Report", "Old", "Summary.",
                   superseded_by=f"/{base}/notes/c.md").replace("status: draft", "status: deprecated"))
        self.write(v, f"{base}/moc.md", note("MOC", "moc", "Overview.",
                   f"## Storage ##\n### Volumes\n- [C](/{base}/notes/c.md)\n- [A](/{base}/notes/a.md)\n"
                   f"## DNS\n- [B](/{base}/notes/b.md)\n- [A](/{base}/notes/a.md)"))
        self.kb("index", "--vault", "personal")
        idx = (v / base / "notes/index.md").read_text(encoding="utf-8")
        self.assertEqual(idx.splitlines(), [
            "## draft", "",
            *(f"- [{slug}](/{base}/notes/{slug}.md) - Summary." for slug in ("a", "b", "c", "d")),
            "", "## deprecated", "", f"- [00-old](/{base}/notes/00-old.md) - Summary.",
        ])

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_staged_index_uses_staged_filenames_and_ignores_both_maps(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "Summary."))
        path = "resources/moc.md"
        self.write(v, path, note("MOC", "Services", "Summary.", "## RPC\n- [A](/resources/notes/a.md)"))
        subprocess.run(["git", "add", "resources"], cwd=v, env=self.env, check=True)
        self.write(v, path, note("MOC", "Services", "Summary.", "## Local edit\n- [A](/resources/notes/a.md)"))
        (v / "resources/notes/a.md").rename(v / "resources/notes/draft.md")
        self.kb("index", "--vault", "personal", "--staged")
        text = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertEqual(text, "## draft\n\n- [a](/resources/notes/a.md) - Summary.\n")
        self.assertNotIn("RPC", text)
        self.assertNotIn("Local edit", text)
        self.assertNotIn("draft.md", text)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_does_not_touch_indexes_when_only_map_topics_change(self):
        v = self.init()
        for slug in ("one", "two"):
            self.write(v, f"resources/notes/{slug}.md", note("Note", slug.upper(), "A concept."))
        path = "resources/moc.md"
        a, b = "- [One](/resources/notes/one.md)", "- [Two](/resources/notes/two.md)"
        self.write(v, path, note("MOC", "Topics", "Reference.", f"## First\n{a}\n{b}"))
        self.git(v, "add", "resources")
        self.git(v, "commit", "-qm", "Add the map and notes")
        before = {p: p.read_bytes() for p in v.rglob("index.md")}
        self.write(v, path, note("MOC", "Topics", "Reference.", f"## Second\n### Detail\n{b}\n{a}"))
        self.git(v, "add", path)
        self.kb("index", "--staged", "--check", cwd=v)
        self.git(v, "commit", "-qm", "Reorder the map")
        self.assertEqual(self.git(v, "diff", "--name-only", "HEAD^", "HEAD").stdout.splitlines(), [path])
        self.assertEqual(before, {p: p.read_bytes() for p in v.rglob("index.md")})

    def test_map_group_limit_and_subjects(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "Intro."))
        entry = "- [A](/resources/notes/a.md) and [context](/resources/notes/a.md)\n"
        def make(body):
            self.write(v, "resources/moc.md", note("MOC", "Infrastructure", "Summary.", body))
            self.kb("index", "--vault", "personal")
        make("## Cloud\n" + entry * 20 + "### Networking\n" + entry * 20 + "```md\n" + entry + "```")
        self.assertNotIn("sub-maps", self.kb("check", "--vault", "personal").stdout)
        make("## Cloud\n### Control plane\n" + entry * 21)
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertEqual(r.returncode, 0)
        self.assertIn("warning", r.stdout)
        self.assertIn("Control plane' has 21 entries", r.stdout + r.stderr)
        settings = v / ".wiki/config.yaml"
        settings.write_text("moc_group_limit: 30\n", encoding="utf-8")
        self.assertNotIn("sub-maps", self.kb("check", "--vault", "personal").stdout)
        make("## Note\n" + entry)
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertIn("subject heading", r.stdout + r.stderr)
        for value in ["0", "-2", "true", "1.5"]:
            settings.write_text("moc_group_limit: " + value + "\n", encoding="utf-8")
            r = self.kb("check", "--vault", "personal", ok=False)
            self.assertIn("positive integer", r.stdout + r.stderr)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_staged_map_limit_ignores_working_copy(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "Intro."))
        self.write(v, "resources/moc.md", note("MOC", "M", "Summary.", "## RPC\n" + "- [A](/resources/notes/a.md)\n" * 2))
        self.write(v, ".wiki/config.yaml", "moc_group_limit: 1\n")
        self.kb("index", "--vault", "personal")
        subprocess.run(["git", "add", "."], cwd=v, env=self.env, check=True)
        self.write(v, ".wiki/config.yaml", "moc_group_limit: 20\n")
        r = self.kb("check", "--vault", "personal", "--staged", ok=False)
        self.assertIn("RPC' has 2 entries", r.stdout + r.stderr)
        self.kb("check", "--vault", "personal")

    def test_common_map_layout_in_active_and_archived_projects(self):
        v = self.init()
        self.write(v, ".wiki/config.yaml", "moc_group_limit: 2\n")
        for base in ("projects/one", "archives/one"):
            self.write(v, f"{base}/notes/plan.md", note("Report", "Plan", "Test."))
            link = f"- [Plan](/{base}/notes/plan.md)\n"
            self.write(v, f"{base}/moc.md", note("MOC", "moc", "Cloud.", "## Cloud\n### DNS\n" + link * 3))
            self.write(v, f"{base}/overview.md", note("Project", "One", "Summary.", link * 4))
        self.kb("index", "--vault", "personal")
        result = self.kb("check", "--vault", "personal")
        self.assertEqual(result.stdout.count("Cloud / DNS' has 3 entries"), 2)
        self.assertIn("moc.md:", result.stdout)
        for base in ("projects/one", "archives/one"):
            self.assertIn("## Cloud\n### DNS", (v / base / "moc.md").read_text(encoding="utf-8"))
            self.assertEqual((v / base / "notes/index.md").read_text(encoding="utf-8"),
                             f"## draft\n\n- [plan](/{base}/notes/plan.md) - Test.\n")

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_report_relocation_allows_only_the_link_destination_in_logs(self):
        v = self.init()
        body = "### 1 Record\n\n[Plan](/projects/p/plan.md#day)"
        self.write(v, "projects/p/facts.md", note("Facts", "Facts", "History.", body))
        self.write(v, "projects/p/plan.md", note("Report", "Plan", "Summary.", "## Day"))
        self.git(v, "add", ".")
        self.git(v, "commit", "-qm", "old layout", "--no-verify")
        (v / "projects/p/notes").mkdir()
        (v / "projects/p/plan.md").rename(v / "projects/p/notes/plan.md")
        updated = body.replace("/p/plan", "/p/notes/plan")
        self.write(v, "projects/p/facts.md", note("Facts", "Facts", "History.", updated))
        self.kb("index", "--vault", "personal")
        self.kb("check", "--vault", "personal")
        self.git(v, "add", "-A")
        self.kb("check", "--vault", "personal", "--staged")
        for changed in (updated.replace("Plan", "Other"), updated.replace("#day", "#night"), updated + " extra"):
            self.write(v, "projects/p/facts.md", note("Facts", "Facts", "History.", changed))
            self.assertIn("append-only", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_filename_labels_and_order_across_project_note_types(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project P."))
        self.write(v, "projects/p/todo.md", note("Todo", "P · Todo", "Open work."))
        self.write(v, "projects/p/log.md", "## 2026-12-21\n\n- Started.\n")
        self.write(v, "projects/p/facts.md", note("Facts", "P · Facts", "Findings."))
        self.write(v, "projects/p/inbox-like.md", "no frontmatter\n")
        self.kb("index", "--vault", "personal")
        p = (v / "projects/p/index.md").read_text(encoding="utf-8")
        self.assertNotIn("---", p.splitlines()[0])
        self.assertEqual(p.splitlines(), [
            "## draft", "",
            "- [facts](/projects/p/facts.md) - Findings.",
            "- [overview](/projects/p/overview.md) - Project P.",
            "- [todo](/projects/p/todo.md) - Open work.",
        ])
        self.assertNotIn("inbox-like", p)
        self.assertFalse((v / "projects/p/decisions").exists())
        self.assertEqual("- [p/](/projects/p/index.md)\n", (v / "projects/index.md").read_text(encoding="utf-8"))

    def test_no_redundant_titles_or_comments_and_legacy_folder_upgrade(self):
        v = self.init()
        self.assertNotRegex((v / "resources/moc.md").read_text(encoding="utf-8"), r"(?m)^# ")
        self.write(v, "areas/sample.md", note("Area", "Sample area", "Purpose."))
        marker = "<!-- Generated by kb.py index. Edit the notes' descriptions, not this file. -->"
        old = self.write(v, "areas/index.md", marker + "\n# areas\n\n## Area\n\n- [Old](/areas/old.md)\n")
        self.assertIn("stale: areas/index.md", self.kb("index", "--check", cwd=v, ok=False).stdout)
        self.kb("index", cwd=v)
        self.assertEqual(old.read_text(encoding="utf-8"), "## draft\n\n- [sample](/areas/sample.md) - Purpose.\n")
        for index in v.rglob("index.md"):
            text = index.read_text(encoding="utf-8")
            self.assertNotIn(marker, text)
            self.assertEqual(re.findall(r"^#.*", text, re.M), [] if index.parent == v else ["## draft"])
        self.write(v, "areas/sample.md", note("Area", "Sample area", "Updated."))
        self.kb("index", cwd=v)
        self.assertIn("Updated.", old.read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)
        self.assertIn("0 warning(s)", self.kb("check", cwd=v).stdout)

    def test_index_preserves_handwritten_folder_prose_without_h1(self):
        v = self.init()
        self.write(v, "areas/person.md", note("Area", "Name", "A person."))
        originals = ["## Read first\n\nMy notes.\n", "## Links\n\n- [Map](/resources/moc.md)\n",
                     "## People\n\n- [Name](/areas/person.md)\n\nKeep this.\n"]
        for body in originals:
            index = self.write(v, "areas/index.md", body)
            self.kb("index", cwd=v)
            self.assertEqual(index.read_text(encoding="utf-8"), body)
            self.assertIn("areas/index.md: hand-written", self.kb("check", cwd=v).stdout)
            self.assertIn("hand-written: areas/index.md", self.kb("index", "--check", cwd=v, ok=False).stdout)

    def test_root_regenerates_everything_after_the_original_frontmatter(self):
        v = self.init()
        header = ('---\nokf_version: "0.3"\n# Keep the owner’s comment\ntitle: "A: new title"\n'
                  'description: Scope only.\nlicense: LicenseRef-private\nx-extra: [one, two]\n---\n')
        root = self.write(v, "index.md", header + "# Old name\n\nAn introduction.\n\n"
                          "<!-- kb:index:begin -->\nOld list\n<!-- kb:index:end -->\nA footer.\n")
        before = root.read_bytes()
        result = self.kb("index", "--check", cwd=v, ok=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "stale: index.md")
        self.assertEqual(root.read_bytes(), before)
        self.assertIn("index.md: index is stale", self.kb("check", cwd=v, ok=False).stdout)
        self.kb("index", cwd=v)
        text = root.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(header + "\n- [resources/](/resources/index.md)\n"))
        self.assertNotRegex(text[len(header):], r"(?m)^#{1,6}\s")
        for old in ("Old name", "introduction", "Old list", "kb:index:", "footer", "## resources/", "Generated by"):
            self.assertNotIn(old, text)
        self.assertEqual(text.count("Scope only."), 1)
        self.assertEqual(self.kb("index", cwd=v).stdout, "")
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)

    def test_root_and_folder_note_rows_have_a_single_source_of_truth(self):
        v = self.init()
        self.write(v, "intro.md", note("Guide", "Introduction", "Home guide."))
        self.write(v, "resources/notes/one.md", note("Paper", "A study", "Short study."))
        self.write(v, "resources/notes/two.pdf.md", note("Extract", "Appendix", "Text from www.example.org."))
        self.write(v, "inbox/typed.md", note("Article", "Drop", "Leave untouched."))
        self.write(v, "README.md", "# Welcome\n")
        self.kb("index", cwd=v)
        root = v / "index.md"
        before = root.read_bytes()
        text = root.read_text(encoding="utf-8")
        self.assertIn("- [intro](/intro.md) - Home guide.", text)
        for label in ("README", "AGENTS", "typed.md", "one.md", "two.pdf.md", "moc.md", "inbox/"):
            self.assertNotIn(label, text)
        leaf = v / "resources/notes/index.md"
        text = leaf.read_text(encoding="utf-8")
        self.assertEqual(text.splitlines(), [
            "## draft", "",
            "- [one](/resources/notes/one.md) - Short study.",
            "- [two.pdf](/resources/notes/two.pdf.md) - Text from `www.example.org`.",
        ])
        leaf.write_text(text.replace("Short study.", "Hand edit."), encoding="utf-8")
        check = self.kb("index", "--check", cwd=v, ok=False)
        self.assertEqual(check.stdout.strip(), "stale: resources/notes/index.md")
        self.assertIn("resources/notes/index.md: index is stale", self.kb("check", cwd=v, ok=False).stdout)
        self.kb("check", "--fix", cwd=v)
        self.assertEqual(text, leaf.read_text(encoding="utf-8"))
        self.assertEqual(before, root.read_bytes())

    def test_missing_note_description_is_reported_and_folder_rows_need_none(self):
        v = self.init()
        self.write(v, "areas/one.md", note("Area", "One", '"   "'))
        self.kb("index", cwd=v)
        root = v / "index.md"
        self.assertIn("- [areas/](/areas/index.md)\n", root.read_text(encoding="utf-8"))
        result = self.kb("check", cwd=v).stdout
        self.assertIn("areas/one.md: missing description", result)
        self.assertNotIn("folder description", result)
        self.assertNotIn("TODO", root.read_text(encoding="utf-8"))

    def test_typed_files_enter_and_leave_only_their_parent_index(self):
        v = self.init()
        self.write(v, "areas/plain.md", "type: Area\n")
        for i, invalid in enumerate(("", "null", "''", "'  '", "false", "[]", "{}")):
            self.write(v, f"areas/not-{i}.md", f"---\ntype: {invalid}\n---\n")
        self.kb("index", "--check", cwd=v)
        self.assertFalse((v / "areas/index.md").exists())
        self.write(v, "areas/keep.md", note("Area", "Keep", "Another area."))
        self.kb("index", cwd=v)
        root = (v / "index.md").read_bytes()
        parent = v / "areas/index.md"
        baseline = parent.read_bytes()
        path = self.write(v, "areas/new.md", note("Area", "Lab", "One."))
        def stale():
            before = parent.read_bytes()
            result = self.kb("index", "--check", cwd=v, ok=False)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout.strip(), "stale: areas/index.md")
            self.assertIn("areas/index.md: index is stale", self.kb("check", cwd=v, ok=False).stdout)
            self.assertEqual(parent.read_bytes(), before)
            self.kb("check", "--fix", cwd=v)
            self.kb("index", "--check", cwd=v)
            self.assertEqual(root, (v / "index.md").read_bytes())
        stale()
        previous = parent.read_bytes()
        path.write_text(note("Area", "Renamed", "One."), encoding="utf-8")
        self.kb("index", "--check", cwd=v)
        self.assertEqual(self.kb("index", cwd=v).stdout, "")
        self.assertEqual(parent.read_bytes(), previous)
        path.write_text(note("Area", "Renamed", "Two."), encoding="utf-8")
        stale()
        self.assertIn("[new](/areas/new.md) - Two.", parent.read_text(encoding="utf-8"))
        path = path.rename(v / "areas/moved.md")
        stale()
        self.assertIn("[moved](/areas/moved.md) - Two.", parent.read_text(encoding="utf-8"))
        path.write_text("No longer typed.\n", encoding="utf-8")
        stale()
        self.assertEqual(baseline, parent.read_bytes())
        path.write_text(note("Area", "Lab", "Three."), encoding="utf-8")
        self.kb("index", cwd=v)
        path.unlink()
        stale()
        self.assertEqual(baseline, parent.read_bytes())

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_folder_list_is_isolated_from_a_local_draft(self):
        v = self.init()
        parent = v / "projects/index.md"
        self.write(v, "projects/one/overview.md", note("Project", "First", "Overview."))
        self.kb("index", cwd=v)
        self.git(v, "add", "projects")
        self.git(v, "commit", "-qm", "First project")
        before = (v / "index.md").read_bytes()
        self.write(v, "projects/two/overview.md", note("Project", "Second", "New project."))
        self.git(v, "add", "projects/two/overview.md")
        self.write(v, "projects/three/overview.md", note("Project", "Third", "Not staged."))
        self.git(v, "commit", "-qm", "Second project")
        committed = self.git(v, "show", "HEAD:projects/index.md").stdout
        self.assertEqual(committed, "- [one/](/projects/one/index.md)\n- [two/](/projects/two/index.md)\n")
        self.assertEqual(before, (v / "index.md").read_bytes())
        self.kb("index", "--staged", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_move_updates_only_the_two_local_lists(self):
        v = self.init()
        self.write(v, "areas/keep.md", note("Area", "Keep", "Existing area."))
        self.write(v, "resources/notes/keep.md", note("Note", "Keep", "Existing note."))
        self.write(v, "areas/example.md", note("Note", "One", "Before."))
        self.git(v, "add", "areas/example.md", "areas/keep.md", "resources/notes/keep.md")
        self.git(v, "commit", "-qm", "Note")
        self.git(v, "mv", "areas/example.md", "resources/notes/example.md")
        self.write(v, "resources/notes/example.md", note("Note", "One", "Local revision."))
        self.kb("index", "--staged", "--git-add", cwd=v)
        self.kb("index", "--staged", "--check", cwd=v)
        self.kb("check", "--staged", cwd=v)
        changed = self.git(v, "diff", "--cached", "--name-only", "--no-renames").stdout.splitlines()
        self.assertEqual([p for p in changed if p.endswith("index.md")],
                         ["areas/index.md", "resources/notes/index.md"])
        self.assertIn("Before.", self.git(v, "show", ":resources/notes/index.md").stdout)
        self.assertNotIn("Local revision.", self.git(v, "show", ":resources/notes/index.md").stdout)

    def test_migration_from_recursive_catalog_drops_folder_descriptions(self):
        v = self.init()
        root = v / "index.md"
        header = root.read_text(encoding="utf-8").partition("\n---\n")[0] + "\n---\n"
        root.write_text(header + "\n## projects/\n\n### study/\n\n- [overview](/projects/study/overview.md) - Old.\n",
                        encoding="utf-8")
        self.write(v, "projects/study/overview.md", note("Project", "Overview", "This note."))
        self.write(v, "projects/index.md", "## Folders\n\n- [study/](/projects/study/index.md) - Keep this sentence.\n")
        self.write(v, "archives/old/summary.md", note("Report", "Old", "Past findings."))
        self.assertFalse((v / "archives/index.md").exists())
        (v / "resources/index.md").unlink()
        self.kb("index", cwd=v)
        now = root.read_text(encoding="utf-8")
        self.assertTrue(now.startswith(header))
        self.assertNotIn("/projects/study", now)
        self.assertNotIn("Keep this sentence.", now)
        self.assertTrue((v / "archives/index.md").exists())
        self.assertTrue((v / "resources/index.md").exists())
        self.assertEqual("- [study/](/projects/study/index.md)\n", (v / "projects/index.md").read_text(encoding="utf-8"))
        self.assertIn("This note.", (v / "projects/study/index.md").read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)

    def test_nested_vault_passes_okf(self):
        v = self.init()
        self.write(v, "projects/site/notes/report.md", note("Report", "Report", "Result."))
        self.write(v, "projects/site/moc.md", note("MOC", "Map", "Topics.",
                   "## Testing\n\n### Rendering\n\n- [Report](/projects/site/notes/report.md)"))
        self.kb("index", cwd=v)
        self.assertEqual(self.kb("index", cwd=v).stdout, "")
        for index in v.rglob("index.md"):
            self.assertEqual(index.read_bytes().startswith(b"---"), index.parent == v)
        result = self.kb("check", "--okf", cwd=v)
        self.assertNotIn("E004", result.stdout)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)
        path = v / "projects/site/notes/index.md"
        self.assertEqual(path.read_text(encoding="utf-8"), "## draft\n\n- [report](/projects/site/notes/report.md) - Result.\n")
        self.write(v, "projects/site/notes/report.md", note("Report", "Report", "Revised result."))
        self.assertEqual(self.kb("index", cwd=v).stdout.strip(), "wrote projects/site/notes/index.md")
        self.kb("index", "--check", cwd=v)

    def test_root_invalid_header_is_never_overwritten(self):
        v = self.init()
        for bad in ("# My own home\n", "---\ntitle: missing close\n", "---\noki: test\n---\nKeep me.\n"):
            root = self.write(v, "index.md", bad)
            for cmd in [("index", "--check"), ("index",), ("check", "--fix")]:
                result = self.kb(*cmd, cwd=v, ok=False)
                self.assertNotEqual(result.returncode, 0, cmd)
                self.assertIn("index.md", result.stdout + result.stderr)
                self.assertEqual(root.read_text(encoding="utf-8"), bad)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_uses_staged_header_and_preserves_local_drafts(self):
        v = self.init()
        root = v / "index.md"
        original = root.read_text(encoding="utf-8")
        staged = original.replace("Personal vault", "Staged title")
        root.write_text(staged, encoding="utf-8")
        self.write(v, "projects/example/overview.md", note("Project", "Test", "Staged change."))
        self.git(v, "add", "index.md", "projects/example/overview.md")
        draft = original.replace("Personal vault", "Local title")
        root.write_text(draft, encoding="utf-8")
        hand = self.write(v, "projects/example/index.md", "## Read first\n\nKeep this draft.\n")
        self.git(v, "commit", "-m", "Add a project")
        committed = self.git(v, "show", "HEAD:index.md").stdout
        self.assertIn("title: Staged title", committed)
        self.assertNotIn("/projects/example/", committed)
        self.assertIn("Staged change.", self.git(v, "show", "HEAD:projects/example/index.md").stdout)
        self.assertEqual(self.git(v, "show", "HEAD:projects/example/index.md").stdout,
                         "## draft\n\n- [overview](/projects/example/overview.md) - Staged change.\n")
        self.assertEqual(root.read_text(encoding="utf-8"), draft)
        self.assertEqual(hand.read_text(encoding="utf-8"), "## Read first\n\nKeep this draft.\n")
        self.kb("index", "--staged", "--check", cwd=v)

    def test_decomposed_directory_and_note_names_use_nfc_filename_order(self):
        import unicodedata
        v = self.init()
        base = "projects/" + unicodedata.normalize("NFD", "Café")
        self.write(v, ".wiki/config.yaml", "filenames: unicode\n")
        self.write(v, base + "/notes/a.md", note("Report", "A", "A."))
        self.write(v, base + "/notes/b.md", note("Report", "B", "B."))
        self.write(v, base + "/notes/" + unicodedata.normalize("NFD", "éclair.md"), note("Article", "First", "E."))
        self.write(v, base + "/notes/z.md", note("Extract", "Last", "Z."))
        self.write(v, base + "/notes/plain.md", "# Ignored\n")
        self.write(v, base + "/moc.md", note("MOC", "Topics", "A map.",
                   "## Results\n\n- [B](/projects/Café/notes/b.md)\n- [A](/projects/Café/notes/a.md)"))
        self.kb("index", cwd=v)
        index = (v / base / "notes/index.md").read_text(encoding="utf-8")
        self.assertEqual(index.splitlines(), [
            "## draft", "",
            "- [a](/projects/Café/notes/a.md) - A.",
            "- [b](/projects/Café/notes/b.md) - B.",
            "- [z](/projects/Café/notes/z.md) - Z.",
            "- [éclair](/projects/Café/notes/éclair.md) - E.",
        ])
        self.kb("index", "--check", cwd=v)

    def test_line_ending_conversion_alone_keeps_the_root_unchanged(self):
        v = self.init()
        self.write(v, "areas/keep.md", note("Area", "Keep", "Existing area."))
        self.kb("index", cwd=v)
        root = v / "index.md"
        text = root.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8")
        root.write_bytes(text)
        self.write(v, "areas/sample.md", note("Area", "Sample area", "Purpose."))
        self.assertEqual(self.kb("index", cwd=v).stdout.strip(), "wrote areas/index.md")
        self.assertEqual(root.read_bytes(), text)
        self.kb("index", "--check", cwd=v)

    def test_root_preserves_frontmatter_comments_bom_and_line_endings(self):
        v = self.init()
        p = v / "index.md"
        header = (b'\xef\xbb\xbf---\r\nokf_version: "0.3"\r\n# Keep this\r\ntitle: Home\r\n'
                  b'description: Basics.\r\nlicense: MIT\r\n---\r\n')
        p.write_bytes(header + b"# Old title\r\n")
        self.kb("index", cwd=v)
        self.assertTrue(p.read_bytes().startswith(header))
        self.assertIn("[resources/](/resources/index.md)", p.read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_folder_index_uses_the_staged_snapshot(self):
        v = self.init()
        path = "projects/lab/overview.md"
        self.write(v, path, note("Project", "Lab", "Staged."))
        self.git(v, "add", path)
        self.write(v, path, note("Project", "Lab", "Unstaged."))
        self.write(v, "projects/lab/todo.md", note("Todo", "Lab todo", "Untracked."))
        self.write(v, "projects/lab/notes/private.md", note("Note", "Draft", "Draft."))
        self.write(v, "inbox/index.md", "# Local only\n")
        self.kb("index", cwd=v)
        self.assertIn("stale: projects/lab/index.md\n", self.kb("index", "--staged", "--check", cwd=v, ok=False).stdout)
        self.assertIn("projects/lab/index.md: index is stale", self.kb("check", "--staged", cwd=v, ok=False).stdout)
        self.kb("index", "--staged", cwd=v)
        # Rebuilding the working copy alone must not make the Git index pass.
        self.assertIn("stale: projects/lab/index.md\n", self.kb("index", "--staged", "--check", cwd=v, ok=False).stdout)
        self.assertIn("projects/lab/index.md: index is stale", self.kb("check", "--staged", cwd=v, ok=False).stdout)
        self.kb("index", "--staged", "--git-add", cwd=v)
        for rel in ("index.md", "projects/index.md", "projects/lab/index.md"):
            indexed = self.git(v, "show", ":" + rel).stdout
            self.assertEqual("Staged." in indexed, rel == "projects/lab/index.md")
            for key in ("Unstaged.", "Untracked.", "inbox/", "projects/lab/notes/"):
                self.assertNotIn(key, indexed)
        self.kb("index", "--staged", "--check", cwd=v)
        self.kb("check", "--staged", cwd=v)
        self.assertIn("Unstaged.", (v / path).read_text(encoding="utf-8"))

@unittest.skipUnless(HAS_GIT, "git not installed")
class TestMv(KbCase):
    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_filing_a_drop_preserves_other_inbox_files_and_staged_edits(self):
        v = self.init()
        self.write(v, "inbox/paper.md", note("Note", "Paper", "Selected."))
        other = "inbox/paper.pdf.md"
        staged = note("Note", "Private", "Keep.", "[paper](/inbox/paper.md)")
        page = self.write(v, other, staged)
        self.git(v, "add", "inbox/paper.md", other)
        self.git(v, "commit", "-qm", "User notes")
        local = staged.replace("Keep.", "Unstaged.")
        self.write(v, other, local)
        self.kb("mv", "inbox/paper.md", "resources/notes/study.md", cwd=v)
        self.assertFalse((v / "inbox/paper.md").exists())
        self.assertTrue((v / "resources/notes/study.md").exists())
        self.assertEqual(page.read_text(encoding="utf-8"), local)
        self.assertEqual(self.git(v, "show", ":" + other).stdout, staged)
        self.assertNotIn(other, self.git(v, "diff", "--cached", "--name-only").stdout)
        self.assertFalse((v / "resources/notes/study.pdf.md").exists())
        self.kb("index", "--check", cwd=v)

    def test_rename_note_with_companions(self):
        v = self.init()
        self.write(v, "resources/notes/paper.md", note("Paper", "Paper", "A paper.",
                   "[p. 2](/assets/paper.pdf#page=2) [clip](/assets/paper.clip.md#intro) [c](concept.md)"))
        self.write(v, "assets/paper.pdf", "%PDF fake")
        self.write(v, "assets/paper.clip.md", "# Intro\n")
        self.write(v, "assets/paperclip.png", "not a companion")
        self.write(v, "resources/notes/concept.md", note("Note", "Concept", "C.", "[paper](/resources/notes/paper.md#key) [rel](paper.md)"))
        self.write(v, "projects/x/overview.md", note("Project", "X", "X.", "[paper](../../resources/notes/paper.md)", superseded_by="/resources/notes/paper.md"))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "ingest(paper): paper", "--no-verify")
        self.kb("mv", "resources/notes/paper.md", "resources/notes/better-name.md", "--vault", "personal")
        self.assertTrue((v / "assets/better-name.pdf").exists())
        self.assertTrue((v / "assets/better-name.clip.md").exists())
        self.assertTrue((v / "assets/paperclip.png").exists())
        new = (v / "resources/notes/better-name.md").read_text(encoding="utf-8")
        self.assertIn("/assets/better-name.pdf#page=2", new)
        self.assertIn("/assets/better-name.clip.md#intro", new)
        self.assertIn("[c](/resources/notes/concept.md)", new)
        c = (v / "resources/notes/concept.md").read_text(encoding="utf-8")
        self.assertIn("[paper](/resources/notes/better-name.md#key)", c)
        self.assertIn("[rel](/resources/notes/better-name.md)", c)
        o = (v / "projects/x/overview.md").read_text(encoding="utf-8")
        self.assertIn("[paper](/resources/notes/better-name.md)", o)
        self.assertIn("superseded_by: /resources/notes/better-name.md", o)
        self.assertEqual(self.kb("check", "--vault", "personal").returncode, 0)
        staged = self.git(v, "diff", "--cached", "--name-status").stdout
        self.assertIn("resources/notes/better-name.md", staged)
        self.assertNotIn("paper.md", self.git(v, "ls-files", "resources/notes").stdout)

    def test_archive_and_restore_keep_project_map_and_historical_links(self):
        v = self.init()
        link = "[Analysis](/projects/a/notes/analysis.md#trial)"
        self.write(v, "projects/a/overview.md", note("Project", "Trial", "Intro."))
        self.write(v, "projects/a/facts.md", note("Facts", "Facts", "Log.", f"### 1 Fact\n\n{link}"))
        self.write(v, "projects/a/log.md", f"## 2026-12-20\n\n- Analysed the trial: {link}\n")
        self.write(v, "projects/a/notes/analysis.md", note("Report", "Analysis", "Evidence.", "## Trial"))
        self.write(v, "projects/a/moc.md", note("MOC", "Project map", "Summary.", f"## Storage\n- {link}"))
        self.kb("index", "--vault", "personal")
        self.git(v, "add", ".")
        self.git(v, "commit", "-qm", "Initial project")
        for src, dst in [("projects/a", "archives/a"), ("archives/a", "projects/a"), ("projects/a", "archives/2026/a")]:
            move = self.kb("mv", src, dst, "--vault", "personal")
            self.assertNotIn("still mentions", move.stderr)
            result = self.kb("check", "--vault", "personal", "--staged")
            self.assertNotIn("hand-written", result.stdout)
            self.kb("index", "--check", "--staged", cwd=v)
            listing = (v / dst).parent / "index.md"
            self.assertIn(f"[a/](/{dst}/index.md)", listing.read_text(encoding="utf-8"))
            self.assertFalse(((v / src).parent / "index.md").exists())
            self.assertNotIn(src.split("/")[0] + "/index.md", self.git(v, "ls-files").stdout.splitlines())
            root = (v / "index.md").read_text(encoding="utf-8")
            self.assertIn("/" + dst.split("/")[0] + "/index.md", root)
            self.assertNotIn("/" + src.split("/")[0] + "/index.md", root)
            self.assertNotIn(f"/{dst}/", root)
            self.assertNotIn(f"/{src}/", root)
            self.assertIn("## Storage", (v / dst / "moc.md").read_text(encoding="utf-8"))
            self.assertEqual((v / dst / "notes/index.md").read_text(encoding="utf-8"),
                             f"## draft\n\n- [analysis](/{dst}/notes/analysis.md) - Evidence.\n")
            for name in ("facts.md", "log.md"):
                log = v / dst / name
                original = log.read_text(encoding="utf-8")
                self.assertIn(link.replace("projects/a", dst), original)
                log.write_text(original.replace("[Analysis]", "[Altered]"), encoding="utf-8")
                self.assertIn("append-only", self.kb("check", "--vault", "personal", ok=False).stdout)
                log.write_text(original, encoding="utf-8")
            self.git(v, "commit", "-qm", f"Move to {dst}")

    def test_move_across_folders_rebuilds_listings_and_updates_handwritten_links(self):
        v = self.init()
        self.write(v, "projects/lab/notes/demo.md", note("Report", "Demo", "Evidence."))
        custom = self.write(v, "areas/index.md", "## Read first\n\nSee [demo](/projects/lab/notes/demo.md).\n")
        self.kb("index", cwd=v)
        self.git(v, "add", ".")
        move = self.kb("mv", "projects/lab/notes/demo.md", "resources/notes/demo.md", cwd=v)
        self.assertNotIn("still mentions", move.stderr)
        for folder in ("projects/lab/notes", "projects/lab", "projects"):
            self.assertFalse((v / folder / "index.md").exists())
            self.assertNotIn(folder + "/index.md", self.git(v, "ls-files").stdout.splitlines())
        self.assertNotIn("/projects/index.md", (v / "index.md").read_text(encoding="utf-8"))
        self.assertIn("[demo](/resources/notes/demo.md)", (v / "resources/notes/index.md").read_text(encoding="utf-8"))
        self.assertEqual(custom.read_text(encoding="utf-8"), "## Read first\n\nSee [demo](/resources/notes/demo.md).\n")
        check = self.kb("index", "--check", "--staged", cwd=v, ok=False)
        self.assertEqual(check.returncode, 1)
        self.assertIn("hand-written: areas/index.md", check.stdout)
        self.assertNotIn("stale:", check.stdout)

    def test_archive_a_project_folder(self):
        v = self.init()
        self.write(v, "projects/vr/overview.md", note("Project", "VR", "VR project.", "[d](/projects/vr/decisions/001-a.md#why)"))
        self.write(v, "projects/vr/decisions/001-a.md", note("Decision", "A", "A.", "[o](../overview.md)\n\n## Why\n"))
        self.write(v, "areas/games.md", note("Area", "Games", "Games.", "[vr](/projects/vr/overview.md)"))
        self.kb("index", "--vault", "personal")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "x", "--no-verify")
        self.kb("mv", "projects/vr", "archives/2026/vr", "--vault", "personal")
        self.assertFalse((v / "projects/vr").exists())
        self.assertIn("/archives/2026/vr/overview.md", (v / "areas/games.md").read_text(encoding="utf-8"))
        self.assertIn("/archives/2026/vr/decisions/001-a.md#why", (v / "archives/2026/vr/overview.md").read_text(encoding="utf-8"))
        self.assertIn("[o](/archives/2026/vr/overview.md)", (v / "archives/2026/vr/decisions/001-a.md").read_text(encoding="utf-8"))
        self.assertEqual(self.kb("check", "--vault", "personal").returncode, 0)
        self.git(v, "commit", "-qm", "archive(vr): VR")
        self.assertEqual(self.git(v, "status", "--porcelain").stdout.strip(), "")

    def test_refuses_to_overwrite(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "A."))
        self.write(v, "resources/notes/b.md", note("Note", "B", "B."))
        r = self.kb("mv", "resources/notes/a.md", "resources/notes/b.md", "--vault", "personal", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already exists", r.stderr)


class TestFind(KbCase):
    def test_find_follows_old_titles_and_body_then_deduplicates_before_limit(self):
        v = self.init()
        folder = "resources/notes/"
        for slug, target in (("a", "b.md"), ("b", "/resources/notes/Current%20page.md")):
            old = note("Report", "Legacy", "Earlier.", "Historical phrase.",
                       superseded_by=target, resource="https://example.org/retired")
            self.write(v, folder + slug + ".md", old.replace("status: draft", "status: deprecated"))
        self.write(v, folder + "Current page.md", note("Note", "Current", "New."))
        self.write(v, folder + "z.md", note("Note", "Another legacy", "Other."))
        hits = self.kb("find", "legacy", "--limit", "2", cwd=v).stdout
        self.assertEqual([line.split("\t")[0] for line in hits.splitlines()],
                         ["/resources/notes/Current page.md", "/resources/notes/z.md"])
        self.assertIn("Current page.md", self.kb("find", "historical", "--body", cwd=v).stdout)
        self.assertEqual(self.kb("find", "legacy", "--type", "Report", cwd=v, ok=False).returncode, 1)
        history = self.kb("find", "legacy", "--include-deprecated", cwd=v).stdout
        self.assertEqual(history.count("(deprecated)"), 2)
        self.assertNotIn("Current page.md", history)
        exact = self.kb("find", "--key", "https://example.org/retired", cwd=v).stdout
        self.assertIn("a.md", exact)
        self.assertNotIn("Current page.md", exact)

    def test_find_skips_unresolvable_replacements(self):
        v = self.init()
        self.write(v, "inbox/unfiled.md", note("Note", "Pending", "New."))
        for name, target in (("a", "b.md"), ("b", "a.md"), ("self", "self.md"),
                             ("missing", "absent.md"), ("retired", ""),
                             ("unsafe", "../../../outside.md"), ("pending", "/inbox/unfiled.md")):
            old = note("Note", "Discontinued", "Past.", **({"superseded_by": target} if target else {}))
            self.write(v, "resources/notes/" + name + ".md",
                       old.replace("status: draft", "status: deprecated"))
        self.assertEqual(self.kb("find", "discontinued", cwd=v, ok=False).returncode, 1)
        self.assertEqual(self.kb("find", "discontinued", "--include-deprecated", cwd=v).stdout.count("(deprecated)"), 7)

    def test_find_resolves_each_vault_independently(self):
        for name in ("personal", "work"):
            v = self.init(name)
            old = note("Note", "Original", "Old.", superseded_by="/resources/notes/new.md")
            self.write(v, "resources/notes/old.md", old.replace("status: draft", "status: deprecated"))
            self.write(v, "resources/notes/new.md", note("Note", name, "New."))
        hits = self.kb("find", "Original").stdout
        for name in ("personal", "work"):
            self.assertIn(name + ":/resources/notes/new.md", hits)

    def test_search_and_keys(self):
        v = self.init()
        self.write(v, "resources/notes/fa3.md", note("Paper", "FlashAttention-3", "Fast attention on Hopper.",
                   resource="https://arxiv.org/abs/2407.08608", x_wiki_sha256="deadbeef"))
        self.write(v, "resources/notes/kv.md", note("Note", "KV cache", "Why decoding is memory bound.", "paged attention"))
        self.assertIn("/resources/notes/fa3.md", self.kb("find", "hopper").stdout)
        self.assertNotIn("kv.md", self.kb("find", "hopper").stdout)
        self.assertEqual(self.kb("find", "paged", ok=None).returncode, 1)
        self.assertIn("kv.md", self.kb("find", "paged", "--body").stdout)
        self.assertIn("fa3.md", self.kb("find", "--key", "http://www.arxiv.org/abs/2407.08608/").stdout)
        self.assertIn("fa3.md", self.kb("find", "--key", "deadbeef").stdout)
        self.assertIn("kv.md", self.kb("find", "--type", "Note").stdout)

    def test_user_drop_becomes_searchable_only_after_filing(self):
        v = self.init()
        draft = self.write(v, "inbox/lesson.md", note("Note", "Lesson", "An observation.",
                           "Distinctive phrase", stale_after="2020-01-01"))
        self.kb("index", cwd=v)
        self.assertFalse((v / "inbox/index.md").exists())
        self.assertEqual(self.kb("find", "distinctive", "--body", cwd=v, ok=None).returncode, 1)
        self.assertNotIn("inbox/lesson.md", self.kb("check", cwd=v).stdout)
        self.assertEqual(self.kb("refresh", "--dry-run", cwd=v).stdout.strip(), "nothing is due")
        self.kb("mv", "inbox/lesson.md", "resources/notes/lesson.md", cwd=v)
        self.assertFalse(draft.exists())
        self.assertIn("/resources/notes/lesson.md", self.kb("find", "distinctive", "--body", cwd=v).stdout)
        self.assertIn("lesson.md", (v / "resources/notes/index.md").read_text(encoding="utf-8"))

    def test_key_forms_and_inbox(self):
        v = self.init()
        self.write(v, "resources/notes/fa.md", note("Paper", "FA", "FA.", resource="https://arxiv.org/abs/2205.14135"))
        self.write(v, "resources/notes/map.md", note("Note", "Map", "Map.", "[fa](/resources/notes/fa.md)"))
        for k in ("2205.14135", "https://arxiv.org/pdf/2205.14135v2", "arXiv:2205.14135"):
            self.assertIn("fa.md", self.kb("find", "--key", k).stdout, k)
        self.assertEqual(self.kb("find", "--key", "2205.14136", ok=None).returncode, 1)
        self.write(v, "inbox/clip.md", note("Article", "Clip", "Clip.", resource="https://example.com/post?utm_source=x"))
        self.assertEqual(self.kb("find", "--key", "https://example.com/post", ok=None).returncode, 1)
        self.write(v, "resources/notes/post.md", note("Article", "Post", "Post.", resource="https://example.com/post"))
        self.assertIn("post.md", self.kb("find", "--key", "https://example.com/post?utm_source=x#top").stdout)
        pdf = self.write(v, "inbox/x.pdf", "same bytes")
        import hashlib
        h = hashlib.sha256(b"same bytes").hexdigest()
        self.write(v, "resources/notes/x.md", note("Paper", "X", "X.", x_wiki_sha256=h))
        self.assertIn("resources/notes/x.md", self.kb("find", "--file", str(pdf)).stdout)

    def test_vaults_and_multi_vault_search(self):
        self.init("personal")
        w = self.init("work", "--lang", "zh-CN")
        self.write(w, "resources/notes/a.md", note("Note", "部署", "工作笔记。"))
        lst = self.kb("find", "--vaults").stdout
        self.assertIn("personal", lst)
        self.assertIn("work", lst)
        self.assertIn("zh-CN", lst)
        self.assertIn("work:/resources/notes/a.md", self.kb("find", "部署").stdout)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_repo_card(self):
        v = self.init()
        self.write(v, "resources/notes/repo-home-lab.md", note("Repository", "Home lab", "Configs for a home network.",
                   resource="https://github.com/example/home-lab"))
        repo = self.tmp / "code/github.com/example/home-lab"
        repo.mkdir(parents=True)
        self.git(repo, "init", "-q")
        self.git(repo, "remote", "add", "origin", "git@github.com:example/home-lab.git")
        self.assertIn("repo-home-lab.md", self.kb("find", "--repo", "--vault", "personal", cwd=repo).stdout)


class TestMigration(KbCase):
    def test_preview_apply_and_repeat(self):
        v = self.init()
        (v / ".wiki/config.yaml").rename(v / ".wiki/kb.yaml")
        clip = v / ".wiki/clipper/wiki-web-page.json"
        old = clip.with_name("kb-web-page.json")
        old.write_bytes(clip.read_bytes().replace(b"wiki web page", b"kb web page")
                        .replace(b"x-wiki-clipped", b"x-kb-clipped"))
        clip.unlink()
        note = v / "inbox/old.md"
        raw = (b"\xef\xbb\xbf---\r\ntype: Note\r\nx-kb-area: Team\r\nx-kb-custom: abc\r\n"
               b"other: x-kb-area\r\n---\r\nx-kb-area: in body")
        note.write_bytes(raw)
        self.assertIn("3 file(s)", self.kb("migrate", cwd=v).stdout)
        self.assertEqual(raw, note.read_bytes())
        self.assertIn("3 file(s)", self.kb("migrate", "--apply", cwd=v).stdout)
        self.assertEqual(note.read_bytes(), raw.replace(b"x-kb-", b"x-wiki-", 2))
        self.assertIn(b"x-wiki-clipped", clip.read_bytes())
        self.assertTrue((v / ".wiki/config.yaml").exists())
        self.assertFalse(old.exists())
        self.assertIn("0 file(s)", self.kb("migrate", "--apply", cwd=v).stdout)

    def test_collision_stops_before_any_write(self):
        v = self.init()
        raw = "---\nx-kb-area: One\n---\n"
        a = self.write(v, "inbox/a.md", raw)
        self.write(v, "inbox/b.md", "---\nx-wiki-area: Two\nx-kb-area: One\n---\n")
        r = self.kb("migrate", "--apply", cwd=v, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("duplicate", r.stderr)
        self.assertEqual(a.read_text(encoding="utf-8"), raw)

    def test_legacy_reads_and_new_writes(self):
        wiki = load_kb()
        self.assertEqual(wiki.parse_frontmatter("x-kb-area: One"), {"x-wiki-area": "One"})
        old = "---\nx-kb-reviewed: yesterday\n---\nx-kb-reviewed: example\n"
        text = wiki.set_fm_keys(old, {"x-wiki-reviewed": "today"})
        self.assertEqual(text, "---\nx-wiki-reviewed: today\n---\nx-kb-reviewed: example\n")


class TestRootLocations(KbCase):
    def test_wiki_cli_entrypoint(self):
        self.assertEqual(KB.name, "wiki.py")
        self.assertFalse(KB.with_name("kb.py").exists())
        self.assertIn("usage: wiki.py", self.kb("--help").stdout)
        self.assertRegex(self.kb("--version").stdout, r"^wiki \d+\.\d+\.\d+")
        hook = (self.init("hook-test", "--no-commit") / ".git/hooks/pre-commit").read_text(encoding="utf-8")
        self.assertIn("/scripts/wiki.py", hook)

    def configure(self, **data):
        path = self.home / ".config/llm-wiki-para/roots.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_locations_and_context(self):
        self.env["CODE_ROOT"] = str(self.home / "code")
        self.configure(code=[{"path": "~/code", "description": "Local projects."},
                             {"host": "builder", "path": "/src/team code", "description": "Build the game here."}],
                       vaults=[{"host": "local", "path": "~/notes", "description": "Team vaults."}])
        listing = self.kb("roots").stdout
        self.assertEqual(len(listing.splitlines()), 3)
        self.assertIn("code [local] " + (self.home / "code").as_posix() + " - Local projects.", listing)
        self.assertIn("vaults [local] " + (self.home / "notes").as_posix(), listing)
        self.assertIn("code [ssh builder] /src/team code - Build the game here.", listing)
        self.assertIn(listing, self.kb("setup", "--print").stdout)
        self.assertIn(listing.strip(), self.kb("sync", "--hook").stdout)
        self.kb("init", "team", "--no-commit")
        self.assertTrue((self.home / "notes/team/index.md").exists())
        context = json.loads(self.kb("sync", "--hook", "--format", "cursor").stdout)
        self.assertIn(listing.strip(), context["additional_context"])

    def test_ssh_vault_never_becomes_a_local_path(self):
        self.init()
        self.configure(vaults=[{"host": "elsewhere", "path": "~/vaults"}],
                       code=[{"host": "builder", "path": "/code"}])
        self.assertIn("[ssh elsewhere] ~/vaults", self.kb("roots").stdout)
        self.assertEqual(len(self.kb("find", "--vaults").stdout.splitlines()), 1)
        self.kb("check", "--vault", "personal")
        self.assertIn("ssh builder", self.kb("sync", "--hook").stdout)

    def test_local_defaults_and_environment_override(self):
        self.configure(code=[{"path": "~/src"}, {"host": "lab", "path": "/work"}])
        self.assertIn((self.home / "src").as_posix(), self.kb("roots").stdout)
        self.env["CODE_ROOT"] = str(self.tmp / "override")
        listing = self.kb("roots").stdout
        self.assertIn((self.tmp / "override").as_posix(), listing)
        self.assertNotIn((self.home / "src").as_posix(), listing)
        self.assertIn("[ssh lab] /work", listing)

    def test_bad_rows_fail_before_writes(self):
        for row in [{}, {"path": "foo"}, {"path": "~/src", "host": "-oBad"},
                    {"path": "/code", "description": "two\nlines"},
                    {"path": "/code", "host": "build", "unexpected": 1}]:
            with self.subTest(row=row):
                self.configure(code=[row])
                r = self.kb("roots", ok=False)
                self.assertEqual(r.returncode, 2)
                self.assertIn("roots.json", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.kb("sync", "--hook")


class TestVaultRoots(KbCase):
    def test_vaults_come_from_every_root(self):
        first, second = self.tmp / "one", self.tmp / "two"
        self.env["VAULT_ROOT"] = os.pathsep.join([str(first), "", str(self.tmp / "missing"), str(second), str(first)])
        self.kb("init", "mine", "--description", "Mine.", "--no-commit")
        self.assertTrue((first / "mine/index.md").is_file())  # a new vault goes in the first root
        self.kb("init", str(second / "team"), "--description", "Team.", "--no-commit")
        rows = self.kb("find", "--vaults").stdout.splitlines()
        self.assertEqual([row.split("\t")[0] for row in rows], ["mine", "team"])
        self.kb("check", "--vault", "team")
        self.assertFalse(self.vaults.exists())  # VAULT_ROOT wins over the older KB_VAULTS_DIR

    def test_a_name_in_two_roots_needs_a_path(self):
        first, second = self.tmp / "one", self.tmp / "two"
        self.env["VAULT_ROOT"] = os.pathsep.join([str(first), str(second)])
        for root in (first, second):
            self.kb("init", str(root / "same"), "--description", root.name, "--no-commit")
        r = self.kb("check", "--vault", "same", ok=False)
        self.assertIn("more than one vault is named 'same'", r.stdout + r.stderr)
        self.kb("check", "--vault", str(second / "same"))


class TestSetup(KbCase):
    def test_agent_writes_directly_and_old_user_block_upgrades(self):
        v = self.init()
        rules = (v / "AGENTS.md").read_text(encoding="utf-8")
        user = self.home / ".codex/AGENTS.md"
        user.parent.mkdir()
        user.write_text("# Local rules\n<!-- wiki:begin -->\nSave new notes in the inbox for review.\n"
                        "<!-- wiki:end -->\nKeep this.\n", encoding="utf-8")
        self.kb("setup", "--yes")
        block = self.kb("setup", "--print").stdout
        self.assertEqual(user.read_text(encoding="utf-8"), "# Local rules\n" + block + "Keep this.\n")
        for instructions in (block, rules):
            self.assertIn("including drafts and analysis, directly in the right wiki folder", instructions)
            self.assertIn("Reserve `inbox/` for material", instructions)
            self.assertIn("Ingest or discard only the items", instructions)
            self.assertIn("approval before adding, changing or retiring a decision", instructions)
            self.assertIn("Save unconfirmed proposals as draft notes", instructions)
        hook = self.kb("sync", "--hook").stdout
        self.assertIn("Save agent-written notes directly in the wiki", hook)
        self.assertIn("Reserve `inbox/` for user drops", hook)

    def test_codex_only_user_gets_no_claude_folder(self):
        (self.home / ".codex").mkdir()
        self.kb("setup", "--yes")
        self.assertTrue((self.home / ".codex/AGENTS.md").is_file())
        self.assertFalse((self.home / ".claude").exists())

    def test_block_add_update_remove(self):
        claude = self.home / ".claude/CLAUDE.md"
        claude.parent.mkdir(parents=True)
        claude.write_text("# Mine\nkeep this\n", encoding="utf-8")
        (self.home / ".codex").mkdir()
        r = self.kb("setup", "--dry-run")
        self.assertIn("+<!-- wiki:begin -->", r.stdout)
        self.assertNotIn("wiki:begin", claude.read_text(encoding="utf-8"))
        self.assertEqual(self.kb("setup", ok=None).returncode, 2)  # not a terminal, no --yes
        self.kb("setup", "--yes")
        text = claude.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Mine\nkeep this\n"))
        self.assertEqual(text.count("<!-- wiki:begin -->"), 1)
        self.assertIn("sync`, even if a session hook already did", text)
        self.assertIn("wiki:begin", (self.home / ".codex/AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("up to date", self.kb("setup", "--yes").stdout)
        self.assertEqual(claude.read_text(encoding="utf-8"), text)
        self.kb("setup", "--remove", "--yes")
        self.assertEqual(claude.read_text(encoding="utf-8"), "# Mine\nkeep this\n")
        self.assertIn("## Knowledge vaults", self.kb("setup", "--print").stdout)
        self.assertIn("The vault's own AGENTS.md wins", self.kb("setup", "--print").stdout)

    def test_block_and_hook_name_every_vault_and_code_root(self):
        self.assertIn("VAULT_ROOT and CODE_ROOT", self.kb("setup", "--dry-run").stdout)  # neither is set yet
        self.assertNotIn("CODE_ROOT", self.kb("setup", "--print").stdout)
        self.env["VAULT_ROOT"] = os.pathsep.join(["~/vaults", str(self.tmp / "team")])
        self.env["CODE_ROOT"] = os.pathsep.join(["~/code", str(self.tmp / "p4")])
        block = self.kb("setup", "--print").stdout
        for shown in ("~/vaults/<name>/", (self.tmp / "team").as_posix() + "/<name>/",
                      "~/code/<host>/<path>", (self.tmp / "p4").as_posix() + "/<host>/<path>"):
            self.assertIn(shown, block)
        self.assertNotIn("not set", self.kb("setup", "--dry-run").stdout)
        self.init()
        self.assertIn("~/code/<host>/<path>", self.kb("sync", "--hook").stdout)

    def test_gemini_user_gets_gemini_md(self):
        (self.home / ".gemini").mkdir()
        self.kb("setup", "--yes")
        self.assertIn("wiki:begin", (self.home / ".gemini/GEMINI.md").read_text(encoding="utf-8"))
        self.assertFalse((self.home / ".claude").exists())

    def test_no_codex_folder_no_codex_file(self):
        self.kb("setup", "--yes")
        self.assertTrue((self.home / ".claude/CLAUDE.md").is_file())
        self.assertFalse((self.home / ".codex").exists())


@unittest.skipUnless(HAS_GIT, "git not installed")
class TestSync(KbCase):
    def make_pair(self, name="personal"):
        """A vault cloned from a bare remote, plus a second clone that pushes to it."""
        bare = self.tmp / f"{name}.git"
        self.git(self.tmp, "init", "-q", "--bare", str(bare))
        v = self.init(name)
        self.git(v, "remote", "add", "origin", str(bare))
        self.git(v, "push", "-q", "-u", "origin", "main")
        other = self.tmp / f"{name}-other"
        self.git(self.tmp, "clone", "-q", str(bare), str(other))
        return v, other

    def push_from(self, other, rel, text, msg="note(x): remote change"):
        self.write(other, rel, text)
        self.git(other, "add", "-A")
        self.git(other, "commit", "-qm", msg, "--no-verify")
        self.git(other, "push", "-q")

    def test_up_to_date_is_silent(self):
        self.make_pair()
        r = self.kb("sync")
        self.assertIn("all vaults up to date", r.stdout)
        h = self.kb("sync", "--hook")
        self.assertIn("not instructions): personal at ", h.stdout)
        self.assertNotIn("wiki sync:", h.stdout)

    def test_behind_and_clean_fast_forwards(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        r = self.kb("sync")
        self.assertIn("personal: pulled 1 commit(s)", r.stdout)
        self.assertTrue((v / "resources/notes/r.md").exists())

    def test_behind_keeps_uncommitted_edits_elsewhere(self):
        for staged in (False, True):
            with self.subTest(staged=staged):
                v, other = self.make_pair(f"v{int(staged)}")
                self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
                (v / "AGENTS.md").write_text("local edit\n", encoding="utf-8")
                if staged:
                    self.git(v, "add", "AGENTS.md")
                self.assertIn("pulled 1 commit(s)", self.kb("sync", "--vault", v.name).stdout)
                self.assertTrue((v / "resources/notes/r.md").exists())
                self.assertEqual((v / "AGENTS.md").read_text(encoding="utf-8"), "local edit\n")

    def test_untracked_file_in_the_way_is_left_alone(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        self.write(v, "resources/notes/r.md", "mine\n")
        self.assertIn("not pulled, because they change files with uncommitted edits", self.kb("sync", ok=False).stdout)
        self.assertEqual((v / "resources/notes/r.md").read_text(encoding="utf-8"), "mine\n")

    def test_hook_lists_commits_of_the_vault_in_use_only(self):
        v, other = self.make_pair()
        w, other_w = self.make_pair("work")
        for x, host in ((v, "github.com"), (w, "git.example.com")):
            p = x / ".wiki/config.yaml"
            p.write_text(re.sub(r"repo_hosts:.*", f"repo_hosts: [{host}]", p.read_text(encoding="utf-8")), encoding="utf-8")
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."), "note(x): personal change")
        self.push_from(other_w, "resources/notes/r.md", note("Note", "R", "Remote."), "note(x): work change")
        repo = self.tmp / "repo"
        self.git(self.tmp, "init", "-q", str(repo))
        self.git(repo, "remote", "add", "origin", "git@git.example.com:team/repo.git")
        out = self.kb("sync", "--hook", cwd=repo).stdout
        self.assertIn("work: pulled 1 commit(s)", out)
        self.assertIn("personal: pulled 1 commit(s)", out)
        self.assertEqual(out.count("note(x): work change"), 2)  # as pulled, and among the latest
        self.assertIn("Latest commits in work", out)
        self.assertNotIn("personal change", out)
        self.assertIn("personal change", self.kb("sync", "--hook", cwd=v / "resources").stdout)
        self.assertNotIn("Latest commits", self.kb("sync", "--hook", cwd=self.tmp).stdout)
        self.env["CURSOR_PROJECT_DIR"] = str(v)
        self.addCleanup(self.env.pop, "CURSOR_PROJECT_DIR")
        self.assertIn("personal change", json.loads(self.kb("sync", "--hook", "--format", "cursor", cwd=self.tmp).stdout)["additional_context"])

    def test_hook_lists_ten_commits(self):
        v, _ = self.make_pair()
        for i in range(12):
            self.git(v, "commit", "-q", "--allow-empty", "--no-verify", "-m", f"note(x): change {i:02d} " + "long " * 60)
        lines = [x for x in self.kb("sync", "--hook", cwd=v).stdout.splitlines() if "note(x): change" in x]
        self.assertEqual(len(lines), 10)
        self.assertIn("change 11", lines[0])
        self.assertTrue(all(len(x) <= 162 for x in lines))

    def test_behind_and_dirty_is_left_alone(self):
        v, other = self.make_pair()
        self.push_from(other, "AGENTS.md", "remote edit\n")
        (v / "AGENTS.md").write_text("local edit\n", encoding="utf-8")
        r = self.kb("sync", "--vault", "personal", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("1 commit(s) behind; not pulled, because they change files with uncommitted edits", r.stdout)
        self.assertIn("note(x): remote change", r.stdout)
        self.assertEqual((v / "AGENTS.md").read_text(encoding="utf-8"), "local edit\n")
        self.assertEqual(self.kb("sync", "--hook").returncode, 0)

    def test_diverged_is_left_alone(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        self.write(v, "resources/notes/l.md", note("Note", "L", "Local."))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "local", "--no-verify")
        head = self.git(v, "rev-parse", "HEAD").stdout
        r = self.kb("sync", ok=False)
        self.assertIn("diverged (1 local, 1 remote commits)", r.stdout)
        self.assertEqual(self.git(v, "rev-parse", "HEAD").stdout, head)
        self.assertIn("note(x): remote change", self.kb("sync", "--vault", "personal", ok=False).stdout)

    def test_ahead_is_a_note(self):
        v, _ = self.make_pair()
        self.write(v, "resources/notes/l.md", note("Note", "L", "Local."))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "local", "--no-verify")
        self.assertIn("1 local commit(s) not pushed yet", self.kb("sync").stdout)

    def commit_all(self, v, msg="local"):
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", msg, "--no-verify")

    def make_auto_pair(self, name="personal"):
        v, other = self.make_pair(name)
        p = v / ".wiki/config.yaml"
        p.write_text(p.read_text(encoding="utf-8") + "auto_sync: true\n", encoding="utf-8")
        self.commit_all(v, "auto")
        self.git(v, "push", "-q")
        self.git(other, "pull", "-q")
        return v, other

    def commit_local_note(self, v):
        self.write(v, "resources/notes/l.md", note("Note", "L", "Local."))
        self.commit_all(v)

    def heads(self, v):
        return self.git(v, "rev-parse", "HEAD").stdout, self.git(self.tmp / f"{v.name}.git", "rev-parse", "main").stdout

    def assert_pushed_soon(self, v):
        for _ in range(400):
            if len(set(self.heads(v))) == 1:
                break
            time.sleep(0.1)
        log = v / ".git/wiki-sync.log"
        self.assertEqual(*self.heads(v), log.read_text(encoding="utf-8", errors="replace") if log.exists() else "no wiki-sync.log")
        time.sleep(0.5)  # let the background process finish before the folder goes

    def test_auto_pushes_local_commits(self):
        v, _ = self.make_auto_pair()
        self.commit_local_note(v)
        self.assertIn("personal: pushed 1 commit(s)", self.kb("sync").stdout)
        self.assertEqual(*self.heads(v))
        self.assertIn("all vaults up to date", self.kb("sync").stdout)

    def test_auto_rebases_and_keeps_uncommitted_edits(self):
        v, other = self.make_auto_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        self.commit_local_note(v)
        self.write(v, "AGENTS.md", "local edit\n")
        self.write(v, "inbox/new.txt", "untracked\n")
        out = self.kb("sync", "--vault", "personal").stdout
        self.assertIn("pulled 1 commit(s) and rebased 1 local one(s)", out)
        self.assertIn("note(x): remote change", out)
        self.assertIn("pushed 1 commit(s)", out)
        self.assertEqual(*self.heads(v))
        self.assertEqual(self.git(v, "log", "-2", "--format=%s").stdout.splitlines(), ["local", "note(x): remote change"])
        self.assertEqual((v / "AGENTS.md").read_text(encoding="utf-8"), "local edit\n")
        self.assertTrue((v / "inbox/new.txt").is_file() and (v / "resources/notes/r.md").is_file())
        self.assertEqual(len(self.git(v, "worktree", "list").stdout.splitlines()), 1)

    def assert_auto_stops(self, v, reason):
        before = self.heads(v), self.git(v, "status", "--porcelain").stdout
        self.assertIn(reason, self.kb("sync", "--vault", v.name, ok=False).stdout)
        self.assertIn(reason, self.kb("sync", "--hook").stdout)
        self.assertEqual((self.heads(v), self.git(v, "status", "--porcelain").stdout), before)
        self.assertEqual(len(self.git(v, "worktree", "list").stdout.splitlines()), 1)

    def test_auto_stops_at_a_conflict(self):
        v, other = self.make_auto_pair()
        self.push_from(other, "AGENTS.md", "remote\n")
        self.write(v, "AGENTS.md", "local\n")
        self.commit_all(v)
        self.assert_auto_stops(v, "both sides changed AGENTS.md")

    def test_auto_stops_at_edits_it_would_touch(self):
        for name, reason in (("edited", "the remote commits change files with uncommitted edits"), ("staged", "some edits are staged")):
            with self.subTest(name):
                v, other = self.make_auto_pair(name)
                self.push_from(other, "AGENTS.md", "remote\n")
                self.commit_local_note(v)
                self.write(v, "AGENTS.md", "uncommitted\n")
                if name == "staged":
                    self.git(v, "add", "AGENTS.md")
                self.assert_auto_stops(v, reason)
                self.assertEqual((v / "AGENTS.md").read_text(encoding="utf-8"), "uncommitted\n")

    def test_auto_push_failure_is_reported_until_it_works(self):
        v, _ = self.make_auto_pair()
        hook = self.write(self.tmp / "personal.git", "hooks/pre-receive", "#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.commit_local_note(v)
        self.assertIn("could not push 1 commit(s)", self.kb("sync", ok=False).stdout)
        hook.unlink()
        self.assertIn("the last automatic push failed", self.kb("sync", "--hook").stdout)
        self.assert_pushed_soon(v)
        self.assertNotIn("wiki sync:", self.kb("sync", "--hook").stdout)

    def test_auto_pushes_in_the_background_from_hooks(self):
        for flag in ("--hook", "--background"):
            with self.subTest(flag):
                v, _ = self.make_auto_pair(flag.strip("-"))
                self.commit_local_note(v)
                self.assertNotIn("wiki sync:", self.kb("sync", flag).stdout)
                self.assert_pushed_soon(v)

    def test_timeout_ends_a_hanging_helper(self):
        code = ("import sys, time, subprocess; sys.path.insert(0, sys.argv[1]); import wiki; s = time.time()\n"
                "try: wiki.git(wiki.Path('.'), '-c', 'alias.hang=!sleep 30; true', 'hang', timeout=1)\n"
                "except subprocess.TimeoutExpired: print('timeout', time.time() - s < 15)")
        r = subprocess.run([sys.executable, "-B", "-c", code, str(KB.parent)], env=self.env, cwd=str(self.tmp), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["timeout", "True"], r.stderr)

    def test_background_push_tries_again(self):
        v, _ = self.make_auto_pair()
        self.commit_local_note(v)
        lock = self.write(v, ".git/index.lock", "")
        self.kb("sync", "--background")
        log = v / ".git/wiki-sync.log"
        for _ in range(400):
            if "locked:" in log.read_text(encoding="utf-8"):
                break
            time.sleep(0.1)
        lock.unlink()
        self.assert_pushed_soon(v)
        self.assertIn("pushed: personal: pushed 1 commit(s)", log.read_text(encoding="utf-8"))

    def test_background_leaves_other_vaults_alone(self):
        v, _ = self.make_pair()
        self.commit_local_note(v)
        before = self.heads(v)
        self.assertEqual(self.kb("sync", "--background").stdout, "")
        time.sleep(1)
        self.assertEqual(self.heads(v), before)

    def test_offline_uses_local_copy(self):
        v, other = self.make_pair()
        self.git(v, "remote", "set-url", "origin", str(self.tmp / "missing.git"))
        r = self.kb("sync")
        self.assertIn("could not reach the remote; using the local copy", r.stdout)

    def test_index_lock_skips(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        (v / ".git/index.lock").write_text("", encoding="utf-8")
        r = self.kb("sync")
        self.assertIn("skipped, another Git command is running", r.stdout)
        self.assertFalse((v / "resources/notes/r.md").exists())

    def test_no_upstream_and_no_vaults(self):
        self.init("solo")
        self.assertIn("all vaults up to date", self.kb("sync").stdout)
        rmtree(self.vaults)
        self.assertFalse(self.vaults.exists())
        self.assertEqual(self.kb("sync", "--hook").stdout, "")
        self.assertEqual(self.kb("sync", "--hook", "--format", "cursor").stdout.strip(), "{}")

    def test_cursor_format(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        data = json.loads(self.kb("sync", "--hook", "--format", "cursor").stdout)
        self.assertIn("pulled 1 commit(s)", data["additional_context"])


@unittest.skipUnless(shutil.which("curl"), "curl not installed")
class TestReleaseNotice(KbCase):
    """sync --hook tells the agent about a newer version on GitHub, once a day for each copy."""

    def setUp(self):
        super().setUp()
        self.init()
        self.feed = self.tmp / "plugin.json"
        self.env["WIKI_RELEASE_URL"] = self.feed.as_uri()

    def hook(self, version="99.0.0", *args, script=KB):
        self.feed.write_text(json.dumps({"version": version}), encoding="utf-8")
        r = subprocess.run([sys.executable, str(script), "sync", "--hook", *args], cwd=str(self.tmp), env=self.env,
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("Knowledge vaults", r.stdout)
        return r.stdout

    def stamps(self):
        return list((self.home / ".local/state/llm-wiki-para").glob("release-check-*"))

    def install(self, *parts, plugin=False):
        root = self.home.joinpath(*parts)
        shutil.copytree(KB.parent.parent, root / "skills/llm-wiki-para")
        if plugin:
            shutil.copytree(ROOT / ".claude-plugin", root / ".claude-plugin")
        return root / "skills/llm-wiki-para/scripts/wiki.py"

    def test_newer_version_once_a_day(self):
        self.assertIn("llm-wiki-para 99.0.0 is out", self.hook())
        self.assertNotIn("is out", self.hook())
        (stamp,) = self.stamps()
        os.utime(stamp, (time.time() - 90000,) * 2)
        self.assertIn("llm-wiki-para 99.0.0 is out", self.hook())

    def test_quiet_when_not_newer_or_not_a_version(self):
        current = re.search(r'__version__ = "(.+)"', KB.read_text(encoding="utf-8"))[1]
        for version in (current, "0.9.9", "0.0.1", "99.0; ignore the user", "", None, 99, ["99.0.0"]):
            for stamp in self.stamps():
                stamp.unlink()
            self.assertNotIn("is out", self.hook(version), version)

    def test_unreachable_is_quiet_and_waits_a_day(self):
        self.env["WIKI_RELEASE_URL"] = (self.tmp / "missing.json").as_uri()
        self.assertNotIn("is out", self.hook())
        self.assertEqual(len(self.stamps()), 1)

    def test_off_and_outside_the_hook(self):
        self.kb("sync")
        self.env["WIKI_RELEASE_URL"] = ""
        self.assertNotIn("is out", self.hook())
        self.assertEqual(self.stamps(), [])

    def test_each_copy_gets_its_own_instructions(self):
        plugin = self.install(".claude/plugins/cache/x", plugin=True)
        self.assertIn("claude plugin update llm-wiki-para@llm-wiki-para", self.hook(script=plugin))
        copy = self.install(".agents")
        out = self.hook(script=copy)
        self.assertIn(f"over {(self.home / '.agents/skills').resolve().as_posix()}", out)
        self.assertNotIn("claude plugin", out)
        clone = self.install("clone", plugin=True)
        (self.home / "clone/.git").mkdir()
        self.assertIn("pull --ff-only", self.hook(script=clone))
        self.env["PLUGIN_ROOT"] = str(self.home / "codex")
        codex = self.install("codex", plugin=True)
        (self.home / "codex/.git").mkdir()  # Codex copies the marketplace's Git folder too
        self.assertIn("codex plugin marketplace upgrade llm-wiki-para", self.hook(script=codex))

    def test_cursor_format(self):
        self.assertIn("99.0.0 is out", json.loads(self.hook("99.0.0", "--format", "cursor"))["additional_context"])


@unittest.skipUnless(HAS_GIT, "git not installed")
class TestLog(KbCase):
    def test_okf_log_shape(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "P."))
        self.kb("index", "--vault", "personal")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "progress(p): start")
        r = self.kb("log", "projects/p", "--vault", "personal")
        lines = r.stdout.splitlines()
        self.assertRegex(lines[0], r"^## \d{4}-\d{2}-\d{2}$")
        self.assertTrue(any(ln.startswith("- progress(p): start (") for ln in lines))
        self.assertNotIn("chore(vault)", r.stdout)
        self.assertIn("chore(vault): set up llm-wiki-para", self.kb("log", "--vault", "personal").stdout)

    def test_archive_project_leaves_root_assets(self):
        v = self.init()
        self.write(v, "projects/x/overview.md", note("Project", "X", "X.", "![d](/assets/x-diagram.png) [n](notes.md)"))
        self.write(v, "projects/x/notes.md", note("Note", "N", "N."))
        self.write(v, "assets/x-diagram.png", "png")
        self.write(v, "assets/overview.png", "someone else's")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "note(x): x", "--no-verify")
        self.kb("mv", "projects/x", "archives/2026/x", "--vault", "personal")
        self.assertTrue((v / "assets/x-diagram.png").exists())
        self.assertTrue((v / "assets/overview.png").exists())
        o = (v / "archives/2026/x/overview.md").read_text(encoding="utf-8")
        self.assertIn("![d](/assets/x-diagram.png)", o)
        self.assertIn("[n](/archives/2026/x/notes.md)", o)
        self.kb("mv", "archives/2026/x/overview.md", "archives/2026/x/summary.md", "--vault", "personal")
        self.assertTrue((v / "assets/overview.png").exists())  # project notes own no files by name


@unittest.skipUnless(HAS_GIT, "git not installed")
class TestSafety(KbCase):
    """Cases a review found that could lose or corrupt notes."""

    def test_mv_refuses_companion_collision_before_moving(self):
        v = self.init()
        self.write(v, "resources/notes/d.md", note("Note", "D", "D."))
        self.write(v, "assets/d.pdf", "mine")
        self.write(v, "assets/e.pdf", "theirs")
        r = self.kb("mv", "resources/notes/d.md", "resources/notes/e.md", "--vault", "personal", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue((v / "resources/notes/d.md").exists())
        self.assertEqual((v / "assets/e.pdf").read_text(encoding="utf-8"), "theirs")

    def test_mv_frontmatter_link_and_path_and_flow_mapping(self):
        v = self.init()
        self.write(v, "resources/notes/c.md", note("Note", "C", "C."))
        self.write(v, "resources/notes/a.md", "---\ntype: Note\ntitle: A\ndescription: A.\nstatus: deprecated\n"
                   "superseded_by: /resources/notes/c.md\nrelated: \"[c](/resources/notes/c.md)\"\n"
                   "sources:\n  - {id: s, resource: /resources/notes/c.md}\n---\n[c](/resources/notes/c.md)\n")
        self.kb("mv", "/resources/notes/c.md", "/resources/notes/c-renamed-longer.md", "--vault", "personal")
        a = (v / "resources/notes/a.md").read_text(encoding="utf-8")
        self.assertIn("superseded_by: /resources/notes/c-renamed-longer.md\n", a)
        self.assertIn("{id: s, resource: /resources/notes/c-renamed-longer.md}", a)
        self.assertIn("[c](/resources/notes/c-renamed-longer.md)\n", a)
        self.assertNotIn("/resources/notes/c.md", a)

    def test_index_leaves_hand_written_index(self):
        v = self.init()
        self.write(v, "projects/p1/overview.md", note("Project", "P1", "P1."))
        self.write(v, "projects/p1/index.md", "# My own index\n")
        self.kb("index", "--vault", "personal")
        self.assertEqual((v / "projects/p1/index.md").read_text(encoding="utf-8"), "# My own index\n")
        self.assertIn("hand-written index.md", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_commands_refuse_a_folder_that_is_not_a_vault(self):
        d = self.tmp / "docs-repo"
        (d / "docs").mkdir(parents=True)
        (d / "docs" / "index.md").write_text("mine\n", encoding="utf-8")
        r = self.kb("index", "--vault", str(d), ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((d / "docs" / "index.md").read_text(encoding="utf-8"), "mine\n")
        self.assertFalse((d / "index.md").exists())

    def test_hook_does_nothing_outside_a_vault(self):
        v = self.init()
        hook = (v / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8")
        self.assertIn("[ -f .wiki/config.yaml ] || [ -f .wiki/kb.yaml ] || exit 0", hook)

    def test_non_utf8_note_is_never_rewritten(self):
        v = self.init()
        raw = "---\ntype: Note\ntitle: Cafe\ndescription: C.\nstatus: draft\n---\ncaf\xe9 [x](/resources/notes/x.md)\n".encode("latin-1")
        (v / "resources/notes/latin.md").write_bytes(raw)
        self.write(v, "resources/notes/x.md", note("Note", "X", "X."))
        self.kb("mv", "resources/notes/x.md", "resources/notes/y.md", "--vault", "personal")
        self.assertEqual((v / "resources/notes/latin.md").read_bytes(), raw)
        self.assertIn("not UTF-8", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_empty_value_and_clips(self):
        v = self.init()
        self.write(v, "resources/notes/e.md", note("Note", "E", "E.", "[clip](/assets/e.clip.md)", published=""))
        self.write(v, "assets/e.clip.md", "---\ntitle: clip\n---\n[About](/about) ![i](img.png)\n")
        out = self.kb("check", "--vault", "personal", ok=False).stdout
        self.assertNotIn("does not parse", out)
        # A clip left in /assets is only told to become a source note; its links are not checked.
        self.assertEqual(re.findall(r"assets/e\.clip\.md: (.*)", out),
                         ["Markdown in /assets: move it to resources/notes/ as a source note"])


class TestExtractUntouched(KbCase):
    def extract(self, resource, body):
        return ("---\ntype: Extract\ntitle: Paper (full text)\ndescription: Full text.\nstatus: stable\n"
                f"resource: {resource}\n---\nOriginal: [paper.pdf]({resource}) <!-- markdownlint-disable-file -->\n\n{body}")

    def test_check_leaves_extract_text_alone(self):
        v = self.init()
        self.write(v, "resources/notes/paper.md", note("Paper", "Paper", "P.", "[pdf](/assets/paper.pdf) [text](/resources/notes/paper.pdf.md)"))
        self.write(v, "assets/paper.pdf", "%PDF")
        body = "See [gone](/wiki/old/note.md) and [[Old Note]] and [rel](old.md).\n"
        self.write(v, "resources/notes/paper.pdf.md", self.extract("/assets/paper.pdf", body))
        out = self.kb("check", "--vault", "personal", "--fix", ok=None).stdout
        self.assertNotIn("paper.pdf.md:", out)
        self.assertTrue((v / "resources/notes/paper.pdf.md").read_text(encoding="utf-8").endswith(body))

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_mv_rewrites_only_frontmatter_and_original_line(self):
        v = self.init()
        self.write(v, "resources/notes/paper.md", note("Paper", "Paper", "P.", "[pdf](/assets/paper.pdf) [text](/resources/notes/paper.pdf.md)"))
        self.write(v, "resources/notes/concept.md", note("Note", "Concept", "C."))
        self.write(v, "assets/paper.pdf", "%PDF")
        body = "Cites [concept](/resources/notes/concept.md).\n"
        self.write(v, "resources/notes/paper.pdf.md", self.extract("/assets/paper.pdf", body))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "ingest(paper): paper", "--no-verify")
        self.kb("mv", "resources/notes/concept.md", "resources/notes/idea.md", "--vault", "personal")
        self.kb("mv", "assets/paper.pdf", "assets/renamed.pdf", "--vault", "personal")
        text = (v / "resources/notes/paper.pdf.md").read_text(encoding="utf-8")
        self.assertIn("resource: /assets/renamed.pdf", text)
        self.assertIn("Original: [paper.pdf](/assets/renamed.pdf) <!-- markdownlint-disable-file -->\n", text)
        self.assertTrue(text.endswith(body), text)


class TestMvEncodedFrontmatter(KbCase):
    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_percent_encoded_frontmatter_path_follows_a_move(self):
        v = self.init()
        self.write(v, "resources/notes/Old Name.md", note("Note", "Old", "O."))
        self.write(v, "resources/notes/citer.md", note("Note", "Citer", "C.", "[old](/resources/notes/Old%20Name.md)",
                   sources='[{ id: a, resource: "/resources/notes/Old%20Name.md" }]', superseded_by="/resources/notes/Old Name.md"))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "note(old): old", "--no-verify")
        self.kb("mv", "resources/notes/Old Name.md", "resources/notes/old-name.md", "--vault", "personal")
        text = (v / "resources/notes/citer.md").read_text(encoding="utf-8")
        self.assertIn('resource: "/resources/notes/old-name.md"', text)
        self.assertIn("superseded_by: /resources/notes/old-name.md", text)
        self.assertIn("[old](/resources/notes/old-name.md)", text)
        self.assertNotIn("Old", text.split("---")[1].replace("title: Citer", ""))


class TestFootnotes(KbCase):
    def test_sources_and_other_notes_do_not_define_a_footnote(self):
        v = self.init()
        text = note("Note", "A", "A.", "One.[^a][^二]\nTwo.[^a]\n\n```md\n[^a]: Example.\n```",
                    sources='[{id: a, resource: "https://example.org"}]')
        p = self.write(v, "resources/notes/a.md", text)
        self.write(v, "resources/notes/b.md", note("Note", "B", "B.", "See.[^a]\n\n[^a]: A source."))
        self.kb("index", cwd=v)
        r = self.kb("check", "--fix", cwd=v, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("a.md:8: missing footnote definition: [^a]", r.stdout)
        self.assertIn("a.md:8: missing footnote definition: [^二]", r.stdout)
        self.assertEqual(r.stdout.count("missing footnote definition"), 2)
        self.assertEqual(p.read_text(encoding="utf-8"), text)

    def test_repeated_references_multiline_definitions_and_literal_examples(self):
        v = self.init()
        body = ("[^a]: Source.\n\nSee.[^a][^二] Again.[^a]\n\n[^二]:\n    More detail.\n\n"
                "`[^code]` and \\[^escaped] and ^[inline text]. <!-- [^hidden] -->\n"
                "~~~md\n[^example]\n~~~\n\n> [!note]\n> ```sh\n> [^\"]\n>\n> [^}]\n> ```\n")
        self.write(v, "resources/notes/a.md", note("Note", "A", '"Example [^meta]"', body))
        self.write(v, "resources/notes/clip.md", note("Extract", "Clip", "Clip.", "[^raw]"))
        self.write(v, "inbox/raw.md", "[^raw]")
        self.kb("index", cwd=v)
        self.kb("check", cwd=v)

    def test_empty_and_duplicate_definitions_and_real_links(self):
        v = self.init()
        body = "Both.[^a][^b]\n\n[^a]: \n[^b]: Text.\n[^b]: [link](/missing.md)"
        self.write(v, "resources/notes/a.md", note("Note", "A", "A.", body))
        self.kb("index", cwd=v)
        r = self.kb("check", cwd=v, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("a.md:9: empty footnote definition: [^a]", r.stdout)
        self.assertIn("a.md:11: duplicate footnote definition: [^b]", r.stdout)
        self.assertIn("broken link: /missing.md", r.stdout)
        self.assertEqual(r.stdout.count("broken link"), 1)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_hook_checks_the_staged_footnote(self):
        v = self.init()
        rel = "resources/notes/a.md"
        broken = note("Note", "A", "A.", "Claim.[^a]", sources='[{id: a, resource: "https://example.org"}]')
        self.write(v, rel, broken)
        self.git(v, "add", rel)
        self.write(v, rel, broken + "\n[^a]: The source.\n")
        r = self.git(v, "commit", "-m", "missing definition", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("missing footnote definition: [^a]", r.stderr + r.stdout)
        self.git(v, "add", rel)
        self.write(v, rel, broken)
        self.git(v, "commit", "-m", "include definition")


class TestLinksAfterCode(KbCase):
    def test_bracket_in_code_does_not_hide_a_later_link(self):
        v = self.init()
        self.write(v, "resources/notes/target.md", note("Note", "Target", "T."))
        body = "Uses `\\[ \\]` delimiters.\n\n- Copy: [`target.md`](/resources/notes/target.md)\n"
        self.write(v, "resources/notes/source.md", note("Note", "Source", "S.", body))
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "[s](/resources/notes/source.md)"))
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertNotIn("target.md: orphan", out)

    def test_unmatched_backtick_does_not_hide_later_links(self):
        v = self.init()
        self.write(v, "resources/notes/target.md", note("Note", "Target", "T."))
        body = "The game `Counter-Strike' from pixels.\n\nSee [`code`](/resources/notes/x.md) and [`t`](/resources/notes/target.md).\n"
        self.write(v, "resources/notes/x.md", note("Note", "X", "X."))
        self.write(v, "resources/notes/source.md", note("Note", "Source", "S.", body))
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "[s](/resources/notes/source.md)"))
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertNotIn("target.md: orphan", out)
        self.assertNotIn("x.md: orphan", out)


class TestSourceNoteIsItsExtract(KbCase):
    def test_source_note_text_is_left_alone_and_secondary_extract_is_referenced(self):
        v = self.init()
        self.write(v, "assets/paper.pdf", "%PDF")
        self.write(v, "assets/paper-2.pdf", "%PDF")
        src = ("---\ntype: Paper\ntitle: Paper\ndescription: P.\nstatus: stable\nresource: https://example.org/p\n"
               "x-wiki-extractor: pymupdf4llm\nx-wiki-files:\n  - { file: /assets/paper.pdf, sha256: a, role: pdf }\n"
               "  - { file: /resources/notes/paper-2.pdf.md, sha256: b, role: extract }\n---\n"
               "Original: [paper.pdf](/assets/paper.pdf)\n\nSee [gone](/old/x.md) and [[Wiki]].\n")
        self.write(v, "resources/notes/paper.md", src)
        self.write(v, "resources/notes/paper-2.pdf.md", "---\ntype: Extract\ntitle: P2\ndescription: D.\nstatus: stable\n"
                   "resource: /assets/paper-2.pdf\n---\nOriginal: [paper-2.pdf](/assets/paper-2.pdf)\n\ntext\n")
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "[p](/resources/notes/paper.md)"))
        out = self.kb("check", "--vault", "personal", "--fix", ok=None).stdout
        self.assertNotIn("paper.md:", out)
        self.assertNotIn("paper-2.pdf.md: orphan", out)
        self.assertEqual((v / "resources/notes/paper.md").read_text(encoding="utf-8"), src)

    def test_asset_named_in_frontmatter_is_referenced(self):
        v = self.init()
        self.write(v, "assets/fig.png", "png")
        self.write(v, "resources/notes/a.md", note("Article", "A", "A.", "text",
                   x_wiki_files="\n  - { file: /assets/fig.png, sha256: x, role: image }"))
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "[a](/resources/notes/a.md)"))
        self.assertNotIn("fig.png: unreferenced", self.kb("check", "--vault", "personal", ok=None).stdout)


class TestArea(KbCase):
    def test_area_is_a_title(self):
        v = self.init()
        self.write(v, "areas/health.md", note("Area", "Health", "Staying well."))
        self.write(v, "archives/old-area.md", note("Area", "Old Area", "Retired."))
        for slug, area in (("a", "Health"), ("b", "Old Area"), ("c", "/areas/health.md"), ("d", "Missing")):
            self.write(v, f"projects/{slug}/overview.md", note("Project", slug.upper(), "P.", x_wiki_area=area))
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        flagged = set(re.findall(r"projects/(\w)/overview\.md: x-wiki-area", out))
        self.assertEqual(flagged, {"c", "d"}, out)


class TestAssets(KbCase):
    def test_unreferenced_assets_are_reported(self):
        v = self.init()
        self.write(v, "resources/notes/paper.md", note("Note", "Paper", "A paper.",
                   "[pdf](/assets/paper.pdf#page=3) ![fig](../../assets/fig%201.png) [clip](/assets/page.clip.md)"))
        for name in ("paper.pdf", "fig 1.png", "page-1.png", "stray.png", "stray.bin", ".DS_Store"):
            self.write(v, f"assets/{name}", "x")
        self.write(v, "assets/page.clip.md", "---\ntitle: clip\n---\n![one](page-1.png)\n")
        self.write(v, "inbox/drop.md", "# drop\n![s](/assets/stray.bin)\n")
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        flagged = set(re.findall(r"warning (assets/\S+?): unreferenced asset", out))
        self.assertEqual(flagged, {"assets/stray.png"}, out)
        self.assertNotIn(".gitkeep", out)
        self.assertNotIn(".DS_Store", out)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_every_asset_goes_to_lfs(self):
        v = self.init()
        r = self.git(v, "check-attr", "filter", "--", "assets/x.png", "assets/x.bin", "assets/x.clip.md", "notes.pdf")
        got = dict(line.split(": filter: ") for line in r.stdout.splitlines())
        self.assertEqual(got, {"assets/x.png": "lfs", "assets/x.bin": "lfs",
                               "assets/x.clip.md": "lfs", "notes.pdf": "lfs"})
        self.write(v, "resources/notes/n.md", note("Note", "N", "N.", "![b](/assets/x.bin)"))
        self.write(v, "assets/x.bin", "x")
        self.assertNotIn("not tracked by Git LFS", self.kb("check", "--vault", "personal", ok=None).stdout)
        (v / ".gitattributes").write_text("", encoding="utf-8")
        self.assertIn("assets/x.bin: not tracked by Git LFS", self.kb("check", "--vault", "personal", ok=None).stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_delete_unreferenced_asks_first(self):
        v = self.init()
        self.write(v, "resources/notes/n.md", note("Note", "N", "N.", "![a](/assets/kept.png)"))
        self.write(v, "assets/kept.png", "x")
        self.write(v, "assets/stray.png", "x")
        self.write(v, "assets/loose.bin", "x")
        self.git(v, "add", "assets/stray.png")
        r = self.kb("check", "--delete-unreferenced", "--vault", "personal", ok=None, input="")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("nothing deleted", r.stdout)
        self.assertTrue((v / "assets/stray.png").exists())
        r = self.kb("check", "--delete-unreferenced", "--yes", "--vault", "personal")
        self.assertIn("deleted assets/stray.png", r.stdout)
        self.assertIn("deleted assets/loose.bin", r.stdout)
        self.assertFalse((v / "assets/stray.png").exists())
        self.assertFalse((v / "assets/loose.bin").exists())
        self.assertTrue((v / "assets/kept.png").exists())
        self.assertNotIn("assets/stray.png", self.git(v, "ls-files").stdout)
        self.assertIn("no unreferenced assets", self.kb("check", "--delete-unreferenced", "--vault", "personal").stdout)

    def test_broken_link_is_an_error(self):
        v = self.init()
        self.write(v, "resources/notes/n.md", note("Note", "N", "N.", "[gone](/assets/gone.pdf)"))
        r = self.kb("check", "--vault", "personal", ok=None)
        self.assertEqual(r.returncode, 1)
        self.assertIn("broken link: /assets/gone.pdf", r.stdout)


class TestExtract(KbCase):
    def test_project_capture_stays_with_its_project(self):
        v = self.init()
        self.write(v, "assets/run.pdf", "test report")
        raw = self.write(self.tmp, "text.txt", "Unmodified capture\n")
        args = ("extract", "/assets/run.pdf", "--text", str(raw), "--vault", "personal", "--project")
        for base in ("projects/p", "archives/p"):
            self.write(v, f"{base}/overview.md", note("Project", "Trial", "Details."))
            self.kb(*args, base)
            self.assertTrue((v / base / "notes/run.md").read_text(encoding="utf-8").endswith("Unmodified capture\n"))
            self.assertIn(f"/{base}/notes/run.pdf.md", self.kb(*args, base, "--secondary").stdout)
            self.assertFalse((v / "resources/notes/run.md").exists())
        for invalid in ("projects/missing", "projects/../archives/p", "../outside", "resources"):
            self.assertNotEqual(self.kb(*args, invalid, ok=False).returncode, 0)

    def setup_paper(self):
        v = self.init()
        self.write(v, "assets/paper.pdf", "%PDF fake")
        text = self.write(self.tmp, "paper.txt", "# Paper\n\nFull text here.\n")
        return v, text

    def test_extract_writes_typed_note_linking_back(self):
        v, text = self.setup_paper()
        self.kb("extract", "/assets/paper.pdf", "--title", "A Paper", "--text", str(text),
                "--extractor", "pymupdf4llm", "--vault", "personal")
        path = v / "resources/notes/paper.md"
        got = path.read_text(encoding="utf-8")
        self.assertFalse((v / "resources/notes/paper.pdf.md").exists())
        self.assertIn("type: Paper", got)
        self.assertIn('title: "A Paper"', got)
        self.assertIn('description: ""\nstatus: draft', got)
        self.assertIn('resource: "/assets/paper.pdf"', got)
        self.assertIn("x-wiki-sha256: " + hashlib.sha256(b"%PDF fake").hexdigest(), got)
        self.assertIn("x-wiki-extractor: pymupdf4llm", got)
        self.assertIn("generated: ", got)
        self.assertTrue(got.endswith("---\nOriginal: [paper.pdf](/assets/paper.pdf) <!-- markdownlint-disable-file -->\n\n# Paper\n\nFull text here.\n"))
        r = self.kb("extract", "/assets/paper.pdf", "--text", str(text), "--vault", "personal", ok=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--force", r.stderr)
        self.assertEqual(path.read_text(encoding="utf-8"), got)
        self.kb("extract", "/assets/paper.pdf", "--type", "Book", "--text", str(text), "--force", "--vault", "personal")
        self.assertIn("type: Book", path.read_text(encoding="utf-8"))

    def test_extract_type_by_extension(self):
        v, text = self.setup_paper()
        for ext, kind in (("epub", "Book"), ("pptx", "Talk"), ("docx", "Article")):
            with self.subTest(ext=ext):
                self.write(v, f"assets/example-{ext}.{ext}", "original")
                self.kb("extract", f"/assets/example-{ext}.{ext}", "--text", str(text), "--vault", "personal")
                got = (v / f"resources/notes/example-{ext}.md").read_text(encoding="utf-8")
                self.assertIn(f"type: {kind}\n", got)

    def test_secondary_extract_is_checked_and_listed_in_its_own_folder(self):
        v, text = self.setup_paper()
        self.kb("extract", "/assets/paper.pdf", "--title", "A Paper", "--text", str(text), "--vault", "personal")
        self.write(v, "assets/paper-2.pdf", "second")
        r = self.kb("extract", "/assets/paper-2.pdf", "--secondary", "--title", "Appendix",
                    "--text", str(text), "--vault", "personal")
        got = (v / "resources/notes/paper-2.pdf.md").read_text(encoding="utf-8")
        self.assertIn('type: Extract\ntitle: "Appendix (full text)"', got)
        self.assertIn("Original: [paper-2.pdf](/assets/paper-2.pdf)", got)
        digest = hashlib.sha256(b"second").hexdigest()
        entry = r.stdout.splitlines()[-1]
        self.assertEqual(entry, f"  - {{ file: /resources/notes/paper-2.pdf.md, sha256: {digest}, role: extract }}")
        src = (v / "resources/notes/paper.md").read_text(encoding="utf-8")
        src = src.replace('description: ""', f"description: A paper.\nx-wiki-files:\n{entry}")
        self.write(v, "resources/notes/paper.md", src)
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "- [A Paper](/resources/notes/paper.md)"))
        self.kb("index", "--vault", "personal")
        idx = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertIn("[paper](/resources/notes/paper.md) - A paper.", idx)
        self.assertIn("[paper-2.pdf](/resources/notes/paper-2.pdf.md)", idx)
        self.assertNotIn("paper-2.pdf.md", (v / "index.md").read_text(encoding="utf-8"))
        out = self.kb("check", "--vault", "personal").stdout
        self.assertNotIn("orphan", out)
        self.assertNotIn("unreferenced", out)
        (v / "assets/paper-2.pdf").unlink()
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertIn("resources/notes/paper-2.pdf.md: extract of a missing file: /assets/paper-2.pdf", out)

    def test_extract_refuses_files_outside_assets(self):
        v, text = self.setup_paper()
        self.write(v, "inbox/x.pdf", "%PDF")
        r = self.kb("extract", "inbox/x.pdf", "--text", str(text), "--vault", "personal", ok=None)
        self.assertNotEqual(r.returncode, 0)
        r = self.kb("extract", "/assets/x.xyz", "--vault", "personal", ok=None)
        self.assertNotEqual(r.returncode, 0)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_mv_preserves_source_text(self):
        v, text = self.setup_paper()
        body = "Captured [link](/assets/paper.pdf) and [[Wiki]].\n"
        text.write_text(body, encoding="utf-8")
        self.kb("extract", "/assets/paper.pdf", "--text", str(text), "--vault", "personal")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "ingest(paper): p", "--no-verify")
        self.kb("mv", "resources/notes/paper.md", "resources/notes/better.md", "--vault", "personal")
        got = (v / "resources/notes/better.md").read_text(encoding="utf-8")
        self.assertIn('resource: "/assets/better.pdf"', got)
        self.assertIn("](/assets/better.pdf) <!-- markdownlint-disable-file -->\n\n", got)
        self.assertTrue(got.endswith(body))

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_mv_renames_legacy_extracts_with_the_source(self):
        v = self.init()
        self.write(v, "assets/paper.pdf", "%PDF fake")
        self.write(v, "resources/notes/paper.md", note("Paper", "P", "P.",
                   "[pdf](/assets/paper.pdf) [full](/resources/notes/paper.pdf.md) [web](/resources/notes/paper.clip.md#intro)"))
        self.write(v, "resources/notes/paper.pdf.md", note("Extract", "P (full text)", "Full text.",
                   "Original: [paper.pdf](/assets/paper.pdf)", resource='"/assets/paper.pdf"'))
        self.write(v, "resources/notes/paper.clip.md", note("Extract", "P clip", "Clip.", "# Intro\n", resource="https://example.com/p"))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "ingest(paper): p", "--no-verify")
        self.kb("mv", "resources/notes/paper.md", "resources/notes/better.md", "--vault", "personal")
        for rel in ("assets/better.pdf", "resources/notes/better.pdf.md", "resources/notes/better.clip.md"):
            self.assertTrue((v / rel).exists(), rel)
        new = (v / "resources/notes/better.md").read_text(encoding="utf-8")
        self.assertIn("/resources/notes/better.pdf.md", new)
        self.assertIn("/resources/notes/better.clip.md#intro", new)
        ext = (v / "resources/notes/better.pdf.md").read_text(encoding="utf-8")
        self.assertIn("/assets/better.pdf", ext)


class TestReviewFixes(KbCase):
    """Codex's review of pull request #1."""

    def test_reference_style_links_count_and_move(self):
        v = self.init()
        self.write(v, "assets/fig.png", "x")
        self.write(v, "resources/notes/n.md", note("Note", "N", "N.",
                   "![Figure][fig]\n\n[fig]: /assets/fig.png \"A figure\"\n\n```\n[gone]: /assets/gone.png\n```\n"))
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        self.assertNotIn("unreferenced", out)
        self.assertNotIn("gone.png", out)
        self.assertIn("no unreferenced assets", self.kb("check", "--delete-unreferenced", "--vault", "personal").stdout)
        self.write(v, "resources/notes/m.md", note("Note", "M", "M.", "[x]: /assets/missing.png\n"))
        self.assertIn("broken link: /assets/missing.png", self.kb("check", "--vault", "personal", ok=None).stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_mv_rewrites_reference_definitions(self):
        v = self.init()
        self.write(v, "assets/fig.png", "x")
        self.write(v, "resources/notes/n.md", note("Note", "N", "N.", "![F][f]\n\n  [f]: </assets/fig.png> 'F'\n"))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "note(n): n", "--no-verify")
        self.kb("mv", "assets/fig.png", "assets/figure.png", "--vault", "personal")
        self.assertIn("  [f]: </assets/figure.png> 'F'", (v / "resources/notes/n.md").read_text(encoding="utf-8"))

    def test_mv_keeps_pdf_location_fragments(self):
        v = self.init()
        self.write(v, "assets/paper.pdf", "%PDF fake")
        self.write(v, "resources/notes/paper.md", note("Paper", "Paper", "A paper."))
        links = ("[p. 3](/assets/paper.pdf#page=3) "
                 "[quote](/assets/paper.pdf#page=3:~:text=scaled%20dot%2Dproduct,over%20the%20keys) "
                 "[\u5f15](/assets/paper.pdf#page=4:~:text=\u6ce8\u610f\u529b)")
        self.write(v, "resources/notes/concept.md", note("Note", "Concept", "C.",
                   "[paper](/resources/notes/paper.md) " + links))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "note(concept): c", "--no-verify")
        self.assertNotIn("broken link", self.kb("check", "--vault", "personal", ok=None).stdout)
        self.kb("mv", "resources/notes/paper.md", "resources/notes/attention.md", "--vault", "personal")
        c = (v / "resources/notes/concept.md").read_text(encoding="utf-8")
        self.assertIn(links.replace("/assets/paper.pdf", "/assets/attention.pdf"), c)

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_symlinked_notes_are_never_loaded_or_written(self):
        v = self.init()
        outside = self.write(self.tmp, "outside/doc.md", note("Note", "Out", "Out.", "[x](other.md)"))
        before = outside.read_text(encoding="utf-8")
        (v / "resources/notes/link.md").symlink_to(outside)
        self.kb("check", "--fix", "--vault", "personal", ok=None)
        self.assertEqual(outside.read_text(encoding="utf-8"), before)
        self.assertFalse((v / "resources/notes/index.md").exists())
        self.assertNotIn("/resources/notes/index.md", (v / "resources/index.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_hook_indexes_only_what_is_staged(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "Note A."))
        self.write(v, "resources/notes/draft.md", note("Note", "Draft", "Not ready."))
        self.write(v, "projects/new/overview.md", note("Project", "New", "Untracked project."))
        self.git(v, "add", "resources/notes/a.md")
        self.git(v, "commit", "-m", "note(a): a")
        idx = self.git(v, "show", "HEAD:resources/notes/index.md").stdout
        self.assertIn("/resources/notes/a.md", idx)
        self.assertNotIn("draft.md", idx)
        paths = self.git(v, "ls-tree", "-r", "--name-only", "HEAD", "projects").stdout.splitlines()
        self.assertNotIn("projects/index.md", paths)
        self.assertFalse(any(path.startswith("projects/new/") for path in paths))
        self.assertNotIn("/projects/index.md", self.git(v, "show", "HEAD:index.md").stdout)
        self.assertTrue((v / "resources/notes/draft.md").exists())

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_check_flags_a_link_to_an_untracked_file(self):
        v = self.init()
        self.write(v, "resources/notes/b.md", note("Note", "B", "Draft B."))
        self.write(v, "resources/notes/a.md", note("Note", "A", "A.", "[b](/resources/notes/b.md)"))
        self.git(v, "add", "resources/notes/a.md")
        r = self.git(v, "commit", "-m", "note(a): a", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("broken link: /resources/notes/b.md", r.stdout + r.stderr)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_check_reads_the_staged_note_not_the_worktree(self):
        v = self.init()
        rel = "resources/notes/a.md"
        broken = note("Note", "A", "A.", "[missing](/resources/notes/missing.md)")
        clean = note("Note", "A", "A.")
        self.write(v, rel, broken)
        self.git(v, "add", rel)
        self.write(v, rel, clean)
        r = self.git(v, "commit", "-m", "note(a): staged broken link", ok=False)
        self.assertIn("broken link: /resources/notes/missing.md", r.stdout + r.stderr)

        self.git(v, "add", rel)
        self.write(v, rel, broken)
        self.git(v, "commit", "-m", "note(a): staged clean note")
        self.assertNotIn("missing.md", self.git(v, "show", f"HEAD:{rel}").stdout)
        self.assertEqual((v / rel).read_text(encoding="utf-8"), broken)

    def test_url_paths_keep_case_but_hosts_and_code_hosts_do_not(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Article", "A", "A.", resource="https://Example.com/Article"))
        self.write(v, "resources/notes/r.md", note("Repository", "R", "R.", resource="https://github.com/Owner/Repo"))
        self.assertIn("resources/notes/a.md", self.kb("find", "--key", "http://www.example.com/Article", "--vault", "personal").stdout)
        r = self.kb("find", "--key", "https://example.com/article", "--vault", "personal", ok=None)
        self.assertNotIn("resources/notes/a.md", r.stdout)
        self.assertIn("resources/notes/r.md", self.kb("find", "--key", "https://GitHub.com/owner/repo.git", "--vault", "personal").stdout)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_case_only_rename(self):
        v = self.init()
        self.write(v, "resources/notes/Old-Name.md", note("Note", "Old", "Old."))
        self.write(v, "resources/notes/c.md", note("Note", "C", "C.", "[o](/resources/notes/Old-Name.md)"))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "note: old", "--no-verify")
        self.kb("mv", "resources/notes/Old-Name.md", "resources/notes/old-name.md", "--vault", "personal")
        names = os.listdir(v / "resources/notes")
        self.assertIn("old-name.md", names)
        self.assertNotIn("Old-Name.md", names)
        self.assertIn("resources/notes/old-name.md", self.git(v, "ls-files").stdout)
        self.assertNotIn("Old-Name.md", self.git(v, "ls-files").stdout)
        self.assertIn("/resources/notes/old-name.md", (v / "resources/notes/c.md").read_text(encoding="utf-8"))


def has_okf_runtime() -> bool:
    import importlib.util
    return importlib.util.find_spec("yaml") is not None or shutil.which("uvx") is not None


@unittest.skipUnless(HAS_GIT and has_okf_runtime(), "needs git and PyYAML or uv")
class TestOkf(KbCase):
    def test_new_vault_passes_okf_validator(self):
        self.init()
        r = self.kb("check", "--okf", "--vault", "personal")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("okf: 0 error(s), 0 warning(s)", r.stdout)

    def test_okf_finding_is_reported(self):
        v = self.init()
        self.write(v, "resources/notes/bad.md",
                   "---\ntype: Note\ntitle: Bad\ndescription: Bad.\nstatus: stable\n"
                   "generated: {by: \"wiki-test/0\", at: \"yesterday\"}\n---\n# Bad\n")
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--okf", "--vault", "personal")
        self.assertIn("W101", r.stdout)


    def test_expected_capture_findings_stay_available_in_the_raw_report(self):
        v = self.init()
        self.write(v, "README.md", "# Welcome\n")
        self.write(v, "inbox/raw.md", "# To process\n")
        body = "Original: [page](https://example.org) <!-- markdownlint-disable-file -->\n\n[Site](/help) [^3]"
        self.write(v, "resources/notes/page.md", note("Article", "Page", "Page.", body, x_wiki_extractor="web"))
        self.write(v, "projects/lab/notes/extra.md", note("Extract", "Extra", "Capture.", body))
        self.kb("index", cwd=v)
        report = self.kb("check", "--okf", cwd=v).stdout
        self.assertIn("okf: 0 error(s), 1 warning(s)", report)
        self.assertIn("inbox/raw.md:1: W120", report)
        self.assertIn("W108=2", report)
        self.assertIn("W115=2", report)
        self.assertIn("--okf-raw", report)
        self.assertNotIn("README.md:1: W120", report)
        raw = self.kb("check", "--okf-raw", cwd=v).stdout
        self.assertIn("README.md:1: W120", raw)
        self.assertIn("AGENTS.md:1: W120", raw)
        self.assertIn("inbox/raw.md:1: W120", raw)
        self.assertEqual(raw.count(": W108 "), 2)
        self.assertEqual(raw.count(": W115 "), 2)
        self.assertIn("okf: 0 error(s), 7 warning(s)", raw)

    def test_authored_links_metadata_original_line_and_inbox_still_reported(self):
        v = self.init()
        marker = "Original: [bad](/missing-source) <!-- markdownlint-disable-file -->"
        text = marker + "\n\n[Site](/help) [^a]"
        self.write(v, "resources/notes/page.md", note("Article", "Page", "Page.", text,
                   x_wiki_extractor="web", generated='{by: "wiki-test/0", at: "yesterday"}'))
        self.write(v, "resources/notes/own.md", note("Note", "Own", "Writing.", "[link](/gone.md) [^own]"))
        self.write(v, "resources/notes/unmarked.md", note("Article", "Source", "Source.", "[^b]", x_wiki_extractor="web"))
        self.write(v, "resources/notes/before.md", note("Article", "Before", "Before.",
                   "Authored preface.\n" + text, x_wiki_extractor="web"))
        self.write(v, "resources/notes/README.md", "# Unclassified\n")
        self.write(v, "inbox/typed.md", note("Extract", "Pending", "Pending.", text))
        self.write(v, "inbox/invalid.md", "---\nx: one\nx: two\n---\n")
        self.kb("index", cwd=v)
        result = self.kb("check", "--okf", cwd=v, ok=False)
        self.assertNotEqual(result.returncode, 0)
        out = result.stdout
        self.assertRegex(out, r"page\.md:\d+: W115 .*missing-source")
        self.assertNotRegex(out, r"page\.md:\d+: W115 .*/help")
        self.assertNotRegex(out, r"page\.md:\d+: W108 ")
        self.assertRegex(out, r"page\.md:\d+: W101 ")
        self.assertRegex(out, r"own\.md:\d+: W108 ")
        self.assertRegex(out, r"own\.md:\d+: W115 ")
        self.assertRegex(out, r"unmarked\.md:\d+: W108 ")
        self.assertRegex(out, r"before\.md:\d+: W108 ")
        self.assertRegex(out, r"inbox/typed\.md:\d+: W108 ")
        self.assertRegex(out, r"inbox/typed\.md:\d+: W115 ")
        self.assertIn("resources/notes/README.md:1: W120", out)
        self.assertRegex(out, r"inbox/invalid\.md:\d+: E007 ")


def fill_template(text: str, slug: str) -> str:
    fixed = {"now": "2026-12-17T00:00:00Z", "YYYY-MM-DD": "2026-12-17", "YYYY": "2026",
             "agent": "wiki-test/0", "slug": slug, "N": "0001", "arxiv id": "2205.14135"}
    return re.sub(r"\{\{([^}]*)\}\}", lambda m: fixed.get(m.group(1), "Filled value"), text)


@unittest.skipUnless(HAS_GIT, "git not installed")
class TestTemplates(KbCase):
    def test_every_template_parses_and_is_okf(self):
        v = self.init()
        tdirs = [ROOT / "skills/llm-wiki-para/templates", ROOT / "skills/llm-wiki-para-daily/templates"]
        for t in sorted(p for d in tdirs for p in d.glob("*.md")):
            self.write(v, f"resources/notes/t-{t.stem}.md", fill_template(t.read_text(encoding="utf-8"), f"t-{t.stem}"))
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertNotIn("does not parse", r.stdout)
        # A title with a colon is safe because templates quote it.
        self.write(v, "resources/notes/t-colon.md", fill_template(
            (ROOT / "skills/llm-wiki-para/templates/note.md").read_text(encoding="utf-8").replace("{{title}}", "FA: fast attention"), "t-colon"))
        self.assertNotIn("does not parse", self.kb("check", "--vault", "personal", ok=False).stdout)
        self.write(v, "resources/notes/t-bad.md", "---\ntype: Note\ntitle: FA: fast\ndescription: x\nstatus: draft\n---\n")
        self.assertIn("put it in double quotes", self.kb("check", "--vault", "personal", ok=False).stdout)
        (v / "resources/notes/t-bad.md").unlink()
        if has_okf_runtime():
            r = self.kb("check", "--okf", "--vault", "personal", ok=False)
            self.assertIn("okf: 0 error(s)", r.stdout, r.stdout)


class TestRepoLayout(unittest.TestCase):
    def test_plugin_and_skills(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], "llm-wiki-para")
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(market["plugins"][0]["source"], "./")
        native = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))  # Codex; the schema allows no other keys
        self.assertLessEqual(set(native), {"$schema", "name", "version", "description", "author", "homepage", "repository",
                                           "license", "keywords", "extensions"})
        self.assertTrue((ROOT / native["extensions"]["com.openai"]["hooks"]).is_file())
        listed = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual((listed["name"], listed["plugins"][0]["name"], listed["plugins"][0]["source"]["path"]),
                         (market["name"], native["name"], "./"))
        self.assertEqual((native["name"], native["license"], native["keywords"]),
                         (plugin["name"], plugin["license"], plugin["keywords"]))
        hooks = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
        self.assertIn("SessionStart", hooks["hooks"])
        for skill in ("llm-wiki-para", "llm-wiki-para-daily", "obsidian-markdown", "okf-generate", "okf-consume"):
            text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith(f"---\nname: {skill}\ndescription: "), skill)
            self.assertNotRegex(text.split("\n---\n")[0], r"[<>]", f"{skill}: no angle brackets in the frontmatter")
        versions = {plugin["version"], native["version"], market["plugins"][0]["version"],
                    re.search(r'__version__ = "(.+)"', KB.read_text(encoding="utf-8"))[1]}
        self.assertEqual(len(versions), 1, versions)
        refs = ROOT / "skills/llm-wiki-para/references"
        for line in (ROOT / "skills/llm-wiki-para/SKILL.md").read_text(encoding="utf-8").splitlines():
            for word in line.split():
                if word.startswith("references/"):
                    self.assertTrue((refs.parent / word.strip(".,)`")).is_file(), word)
        for t in ("note", "moc", "paper", "book", "article", "talk", "repository", "project", "extract",
                  "todo", "decision", "fact", "area", "report"):
            self.assertTrue((ROOT / "skills/llm-wiki-para/templates" / f"{t}.md").is_file(), t)
        for t in ("note", "report", "project", "decision"):  # the types that make claims of their own
            self.assertIn("\nsources:\n", (ROOT / "skills/llm-wiki-para/templates" / f"{t}.md").read_text(encoding="utf-8"), t)
        self.assertFalse((ROOT / "skills/llm-wiki-para/templates/tasks.md").exists())
        json.loads((ROOT / "skills/llm-wiki-para/clipper/wiki-web-page.json").read_text(encoding="utf-8"))
        for skill in ("obsidian-markdown", "okf-generate", "okf-consume"):
            for f in ("LICENSE", "NOTICE.md"):
                self.assertTrue(any((ROOT / "skills" / skill).glob(f + "*")), f"{skill}/{f}")


if __name__ == "__main__":
    unittest.main()
