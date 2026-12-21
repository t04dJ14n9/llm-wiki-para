"""Tests for skills/llm-wiki-para/scripts/kb.py. Standard library only: python tests/test_kb.py -v"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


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
KB = ROOT / "skills" / "llm-wiki-para" / "scripts" / "kb.py"
HAS_GIT = shutil.which("git") is not None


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
            "PYTHONUTF8": "1",
        })
        self.env.pop("CODEX_HOME", None)
        (self.home / ".gitconfig").write_text("[init]\n\tdefaultBranch = main\n[protocol \"file\"]\n\tallow = always\n", encoding="utf-8")

    def tearDown(self):
        rmtree(self.tmp)

    def kb(self, *args, cwd=None, ok=True, input=None):
        r = subprocess.run([sys.executable, str(KB), *args], cwd=str(cwd or self.tmp), env=self.env,
                           capture_output=True, text=True, encoding="utf-8", input=input)
        if ok is True and r.returncode != 0:
            self.fail(f"kb {' '.join(args)} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
        return r

    def git(self, cwd, *args, ok=True):
        r = subprocess.run(["git", *args], cwd=str(cwd), env=self.env, capture_output=True, text=True, encoding="utf-8")
        if ok and r.returncode != 0:
            self.fail(f"git {' '.join(args)} failed:\n{r.stdout}\n{r.stderr}")
        return r

    def init(self, name="personal", *extra):
        self.kb("init", name, "--description", "Test knowledge.", *extra)
        return self.vaults / name

    def write(self, vault, rel, text):
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p


class TestInit(KbCase):
    def test_creates_layout(self):
        v = self.init()
        for rel in ("index.md", "AGENTS.md", ".wiki/kb.yaml", ".gitattributes", ".gitignore",
                    ".obsidian/app.json", ".markdownlint-cli2.jsonc", ".wiki/clipper/kb-web-page.json", "projects/index.md",
                    "resources/moc.md", "areas/.gitkeep", "daily/.gitkeep", "archives/.gitkeep", "resources/notes/.gitkeep"):
            self.assertTrue((v / rel).exists(), rel)
        self.assertTrue((v / "assets").is_dir())
        self.assertFalse((v / "resources/notes/assets").exists())
        self.assertNotIn("assets/", (v / "index.md").read_text(encoding="utf-8"))
        for rel in ("assets", "areas", "daily", "archives", "resources", "resources/notes"):
            self.assertFalse((v / rel / "index.md").exists(), rel)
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
        self.assertEqual(vs["lumiere.markdown.links.folderNote"], "index.md")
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
        clip = json.loads((v / ".wiki/clipper/kb-web-page.json").read_text(encoding="utf-8"))
        self.assertEqual(clip["name"], "kb web page (personal)")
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
        self.assertIn("language: zh-CN", (v / ".wiki/kb.yaml").read_text(encoding="utf-8"))
        self.assertIn("Simplified Chinese", (v / "AGENTS.md").read_text(encoding="utf-8"))
        app = json.loads((v / ".obsidian/app.json").read_text(encoding="utf-8"))
        self.assertEqual(app["theme"], "moonstone")
        self.assertTrue(app["useMarkdownLinks"])
        self.assertIn("An old project.", (v / "projects/index.md").read_text(encoding="utf-8"))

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
            "lumiere.markdown.links.folderNote": "overview.md",
        }))
        self.kb("init", "work", "--description", "Work.")
        vs = json.loads((v / ".vscode/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(vs["editor.wordWrap"], "on")
        self.assertEqual(vs["explorer.fileNesting.patterns"], {"index.md": "log.md"})  # theirs stays
        self.assertNotIn("files.exclude", vs)
        self.assertEqual(vs["lumiere.markdown.links.folderNote"], "overview.md")  # theirs stays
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
        self.assertTrue((v / ".wiki/templates/decisions.md").is_file())

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_git_commit_and_hook(self):
        v = self.init()
        log = self.git(v, "log", "--format=%s").stdout.strip().splitlines()
        self.assertEqual(log, ["chore(vault): set up kb"])
        self.assertEqual(self.git(v, "status", "--porcelain").stdout.strip(), "")
        hook = v / ".git/hooks/pre-commit"
        self.assertIn("kb pre-commit hook", hook.read_text(encoding="utf-8"))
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
        with (v / ".wiki/kb.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: unicode\ntitles: filename\n")
        return v

    def test_title_rule_is_opt_in_and_exact(self):
        v = self.init()
        self.write(v, "areas/alpha.md", note("Area", "Alpha", "A."))
        self.kb("index", "--vault", "personal")
        self.kb("check", "--vault", "personal")
        self.write(v, ".wiki/kb.yaml", "titles: filename\n")
        self.assertIn("title must match", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_fix_preserves_body_and_ignores_inbox_and_tooling(self):
        v = self.configured()
        p = self.write(v, "resources/notes/中文 资料.v2.md", "")
        raw = b"Original: sample\r\n\r\ntitle: untouched\r\n---\r\n"
        p.write_bytes(b"---\r\ntype: Article\r\ntitle: Old\r\ndescription: A.\r\n"
                      b"status: draft\r\nx-kb-extractor: clip\r\n---\r\n" + raw)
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
                       note("Project", "Example", "P.", x_kb_area="Old").replace("title: Example\n", ""))
        self.kb("check", "--fix", "--vault", "personal")
        self.assertIn('title: "overview"', p.read_text(encoding="utf-8"))
        self.assertIn('x-kb-area: "主题"', p.read_text(encoding="utf-8"))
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
        project = self.write(v, "projects/a/tasks.md", note("Tasks", "tasks", "T.", x_kb_area="主题"))
        self.kb("mv", "areas/主题.md", "areas/新主题.md", "--vault", "personal")
        self.assertIn('title: "新主题"', (v / "areas/新主题.md").read_text(encoding="utf-8"))
        self.assertIn('x-kb-area: "新主题"', project.read_text(encoding="utf-8"))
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
        self.assertEqual(self.kb("check", "--vault", "personal", ok=False).stdout.count("ascending number"), 3)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_staged_migration_append_and_insert(self):
        v = self.init()
        path = "projects/p/tasks.md"

        def stage(entries):
            self.write(v, path, note("Tasks", "Tasks", "Log.", entries))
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
        self.assertEqual(self.kb("index", "--vault", "personal", "--check").returncode, 0)

    def test_deprecated_and_superseded(self):
        v = self.init()
        self.write(v, "resources/notes/old.md", note("Note", "Old", "Old idea.", superseded_by="/resources/notes/new.md").replace("status: draft", "status: deprecated"))
        self.write(v, "resources/notes/new.md", note("Note", "New", "New idea.", "[old](/resources/notes/old.md)"))
        self.write(v, "resources/moc.md", note("MOC", "M", "Map.", "[new](/resources/notes/new.md)"))
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--vault", "personal")
        self.assertIn("cites deprecated resources/notes/old.md (superseded by /resources/notes/new.md)", r.stdout)
        self.assertIn("(deprecated)", (v / "resources/notes/index.md").read_text(encoding="utf-8"))
        self.write(v, "resources/notes/old.md", note("Note", "Old", "Old idea.", superseded_by="/resources/notes/nope.md"))
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--vault", "personal", ok=False)
        self.assertIn("superseded_by points at a missing file", r.stdout)

    def test_unicode_filenames_are_per_vault(self):
        v = self.init()
        self.write(v, "resources/notes/Python 入门.md", note("Note", "入门", "示例。"))
        self.write(v, "projects/读书计划/overview.md", note("Project", "读书计划", "阅读。",
                   "[入门](/resources/notes/Python%20入门.md)"))
        self.kb("index", "--vault", "personal")
        self.assertIn("not a lowercase ASCII slug", self.kb("check", "--vault", "personal").stdout)
        with (v / ".wiki/kb.yaml").open("a", encoding="utf-8") as f:
            f.write("filenames: unicode\n")
        self.assertIn("0 error(s), 0 warning(s)", self.kb("check", "--vault", "personal").stdout)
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
        self.write(v, ".wiki/kb.yaml", "filenames: typo\n")
        self.assertIn("filenames must be", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_decomposed_name_matches_composed_link(self):
        # macOS can keep "café" decomposed (e + U+0301); a link typed elsewhere is composed.
        import unicodedata
        v = self.init()
        with (v / ".wiki/kb.yaml").open("a", encoding="utf-8") as f:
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
        with (v / ".wiki/kb.yaml").open("a", encoding="utf-8") as f:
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
        with (v / ".wiki/kb.yaml").open("a", encoding="utf-8") as f:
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
        self.assertIn("not a lowercase ASCII slug", r.stdout)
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
        self.write(v, "projects/done-one/overview.md", note("Project", "Done", "Finished.", x_kb_project_status="done"))
        self.write(v, "projects/live/overview.md", note("Project", "Live", "Going.", x_kb_project_status="active"))
        r = self.kb("check", "--vault", "personal", "--archive")
        self.assertIn("projects/done-one: x-kb-project-status is done", r.stdout)
        self.assertNotIn("projects/live", r.stdout)


class TestIndex(KbCase):
    def test_keep_small_note_lists_and_drop_navigation_only_indexes(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project."))
        self.write(v, "projects/p/notes/a.md", note("Report", "A", "One report."))
        self.write(v, "archives/done/overview.md", note("Project", "Done", "Archived."))
        self.write(v, "resources/notes/one.md", note("Note", "One", "One note."))
        self.write(v, "topics/nested/one.md", note("Note", "Another", "Deep note."))
        self.write(v, "topics/nested/inner/moc.md", note("MOC", "Map", "Subject list."))
        self.write(v, "areas/a.md", note("Area", "A", "One area."))
        self.write(v, "daily/2026-01-01.md", note("Daily", "Today", "One day."))
        self.kb("index", cwd=v)
        for rel in ("", "projects", "projects/p", "projects/p/notes", "archives/done",
                    "resources/notes", "topics/nested", "areas", "daily"):
            self.assertTrue((v / rel / "index.md").is_file(), rel)
        for rel in ("resources", "archives", "topics", "topics/nested/inner"):
            self.assertFalse((v / rel / "index.md").exists(), rel)
        self.assertNotIn("inner/index.md", (v / "topics/nested/index.md").read_text(encoding="utf-8"))
        catalog = (v / "index.md").read_text(encoding="utf-8")
        self.assertIn("[moc](/resources/moc.md)", catalog)
        self.assertIn("[one](/topics/nested/one.md)", catalog)
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)

    def test_retain_linked_folder_index_then_retire_it_without_touching_the_map(self):
        v = self.init()
        page = self.write(v, "areas/a.md", note("Area", "A", "Intro.", "[Browse](/resources/index.md)"))
        m = v / "resources/moc.md"
        before = m.read_bytes()
        self.kb("index", cwd=v)
        listing = v / "resources/index.md"
        self.assertTrue(listing.exists())
        page.write_text(note("Area", "A", "Intro.", "[Browse](/resources/moc.md)"), encoding="utf-8")
        check = self.kb("index", "--check", cwd=v, ok=False)
        self.assertIn("stale: resources/index.md (remove)", check.stdout)
        self.assertTrue(listing.exists())
        self.assertIn("resources/index.md: index is stale", self.kb("check", cwd=v, ok=False).stdout)
        self.kb("check", "--fix", cwd=v)
        self.assertFalse(listing.exists())
        self.assertEqual(m.read_bytes(), before)
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)
        hand = self.write(v, "resources/index.md", "## A guide\n\nCurated material goes here.\n")
        expected = hand.read_bytes()
        self.kb("index", cwd=v)
        self.assertEqual(hand.read_bytes(), expected)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_retiring_a_folder_listing_preserves_unstaged_edits(self):
        v = self.init()
        self.write(v, "resources/extra.md", note("Guide", "Guide", "Welcome."))
        self.git(v, "add", "resources/extra.md")
        self.git(v, "commit", "-qm", "Add a guide")
        listing = v / "resources/index.md"
        self.assertTrue(listing.exists())
        self.git(v, "rm", "-q", "resources/extra.md")
        draft = "## My draft\n\nI am still writing this.\n"
        listing.write_text(draft, encoding="utf-8")
        result = self.kb("index", "--staged", "--check", cwd=v, ok=False)
        self.assertIn("resources/index.md (remove)", result.stdout)
        self.git(v, "commit", "-qm", "Remove the last direct note")
        self.assertEqual(listing.read_text(encoding="utf-8"), draft)
        self.assertEqual(self.git(v, "ls-files", "resources/index.md").stdout, "")
        self.kb("index", "--staged", "--check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_last_note_removal_stages_deletion_and_preserves_new_unstaged_note(self):
        v = self.init()
        self.write(v, "areas/only.md", note("Area", "Only", "Scope."))
        self.git(v, "add", "areas/only.md")
        self.git(v, "commit", "-qm", "Add an area")
        self.git(v, "rm", "-q", "areas/only.md")
        draft = self.write(v, "areas/draft.md", note("Area", "Draft", "Local."))
        self.kb("index", "--staged", "--git-add", cwd=v)
        self.assertFalse((v / "areas/index.md").exists())
        self.assertIn("areas/index.md", self.git(v, "diff", "--cached", "--name-only", "--diff-filter=D").stdout)
        self.assertTrue(draft.exists())
        self.kb("check", "--staged", cwd=v)
        self.kb("index", cwd=v)
        self.assertTrue((v / "areas/index.md").is_file())

    def test_map_subjects_group_formats_and_ignore_incidental_links(self):
        v = self.init()
        for slug, kind in [("a", "Article"), ("b", "Note"), ("c", "Report"), ("d", "Extract")]:
            self.write(v, f"resources/notes/{slug}.md", note(kind, slug.upper(), "Summary."))
        self.write(v, "resources/moc.md", note("MOC", "moc", "Overview.",
                   "## Infrastructure\n### Cloud deployment\n- [A](/resources/notes/a.md#install) and [C](/resources/notes/c.md)\n"
                   "### RPC\n- [B](/resources/notes/b.md)\n```md\n## Tree\n- [C](/resources/notes/c.md)\n```\n"
                   "## Networks\n- [A](/resources/notes/a.md)"))
        self.kb("index", "--vault", "personal")
        idx = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertIn("## Infrastructure\n\n### Cloud deployment\n\n- [A]", idx)
        self.assertIn("### RPC\n\n- [B]", idx)
        self.assertIn("## Unmapped\n\n- [C]", idx)
        self.assertNotIn("## Note", idx)
        self.assertNotIn("[D]", idx)
        self.assertEqual(idx.count("/resources/notes/a.md"), 1)
        self.assertFalse((v / "resources/mocs").exists())
        self.kb("index", "--vault", "personal", "--check")

    def test_index_keeps_subject_and_note_order_including_unlisted_notes(self):
        v = self.init()
        base = "archives/2026/one"
        for slug in ("a", "b", "c", "d"):
            self.write(v, f"{base}/notes/{slug}.md", note("Report", slug.upper(), "Summary."))
        self.write(v, f"{base}/notes/old.md", note("Report", "Old", "Summary.",
                   superseded_by=f"/{base}/notes/c.md").replace("status: draft", "status: deprecated"))
        self.write(v, f"{base}/moc.md", note("MOC", "moc", "Overview.",
                   f"## Storage ##\n### Volumes\n- [C](/{base}/notes/c.md)\n- [A](/{base}/notes/a.md)\n"
                   f"## DNS\n- [B](/{base}/notes/b.md)\n- [A](/{base}/notes/a.md)"))
        self.kb("index", "--vault", "personal")
        idx = (v / base / "notes/index.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^##+ .+", idx, re.M), ["## Storage", "### Volumes", "## DNS", "## Unmapped"])
        self.assertEqual(re.findall(r"^- \[(\w+)\]", idx, re.M), ["C", "A", "Old", "B", "D"])

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_staged_topics_follow_the_staged_map(self):
        v = self.init()
        self.write(v, "resources/notes/a.md", note("Note", "A", "Summary."))
        path = "resources/moc.md"
        self.write(v, path, note("MOC", "Services", "Summary.", "## RPC\n- [A](/resources/notes/a.md)"))
        subprocess.run(["git", "add", "resources"], cwd=v, env=self.env, check=True)
        self.write(v, path, note("MOC", "Services", "Summary.", "## Local edit\n- [A](/resources/notes/a.md)"))
        (v / "resources/notes/a.md").rename(v / "resources/notes/draft.md")
        self.kb("index", "--vault", "personal", "--staged")
        text = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertIn("## RPC", text)
        self.assertNotIn("Local edit", text)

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
        settings = v / ".wiki/kb.yaml"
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
        self.write(v, ".wiki/kb.yaml", "moc_group_limit: 1\n")
        self.kb("index", "--vault", "personal")
        subprocess.run(["git", "add", "."], cwd=v, env=self.env, check=True)
        self.write(v, ".wiki/kb.yaml", "moc_group_limit: 20\n")
        r = self.kb("check", "--vault", "personal", "--staged", ok=False)
        self.assertIn("RPC' has 2 entries", r.stdout + r.stderr)
        self.kb("check", "--vault", "personal")

    def test_common_map_layout_in_active_and_archived_projects(self):
        v = self.init()
        self.write(v, ".wiki/kb.yaml", "moc_group_limit: 2\n")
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
            self.assertIn("## Cloud\n\n### DNS", (v / base / "notes/index.md").read_text(encoding="utf-8"))

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_report_relocation_allows_only_the_link_destination_in_logs(self):
        v = self.init()
        body = "### 1 Record\n\n[Plan](/projects/p/plan.md#day)"
        self.write(v, "projects/p/tasks.md", note("Tasks", "Tasks", "History.", body))
        self.write(v, "projects/p/plan.md", note("Report", "Plan", "Summary.", "## Day"))
        self.git(v, "add", ".")
        self.git(v, "commit", "-qm", "old layout", "--no-verify")
        (v / "projects/p/notes").mkdir()
        (v / "projects/p/plan.md").rename(v / "projects/p/notes/plan.md")
        updated = body.replace("/p/plan", "/p/notes/plan")
        self.write(v, "projects/p/tasks.md", note("Tasks", "Tasks", "History.", updated))
        self.kb("index", "--vault", "personal")
        self.kb("check", "--vault", "personal")
        self.git(v, "add", "-A")
        self.kb("check", "--vault", "personal", "--staged")
        for changed in (updated.replace("Plan", "Other"), updated.replace("#day", "#night"), updated + " extra"):
            self.write(v, "projects/p/tasks.md", note("Tasks", "Tasks", "History.", changed))
            self.assertIn("append-only", self.kb("check", "--vault", "personal", ok=False).stdout)

    def test_groups_and_order(self):
        v = self.init()
        self.write(v, "projects/p/overview.md", note("Project", "P", "Project P."))
        self.write(v, "projects/p/tasks.md", note("Tasks", "P · Tasks", "Task log."))
        self.write(v, "projects/p/decisions.md", note("Decisions", "P · Decisions", "Decision log."))
        self.write(v, "projects/p/facts.md", note("Facts", "P · Facts", "Findings."))
        self.write(v, "projects/p/inbox-like.md", "no frontmatter\n")
        self.kb("index", "--vault", "personal")
        p = (v / "projects/p/index.md").read_text(encoding="utf-8")
        self.assertNotIn("---", p.splitlines()[0])
        for line in ("- [P](/projects/p/overview.md) - Project P.", "- [P · Tasks](/projects/p/tasks.md) - Task log.",
                     "- [P · Decisions](/projects/p/decisions.md) - Decision log.", "- [P · Facts](/projects/p/facts.md) - Findings."):
            self.assertIn(line, p)
        self.assertNotIn("inbox-like", p)
        self.assertFalse((v / "projects/p/decisions").exists())
        self.assertIn("- [p/](/projects/p/index.md) - Project P.", (v / "projects/index.md").read_text(encoding="utf-8"))

    def test_no_redundant_titles_or_comments_and_legacy_folder_upgrade(self):
        v = self.init()
        self.assertNotRegex((v / "resources/moc.md").read_text(encoding="utf-8"), r"(?m)^# ")
        self.write(v, "areas/sample.md", note("Area", "Sample area", "Purpose."))
        marker = "<!-- Generated by kb.py index. Edit the notes' descriptions, not this file. -->"
        old = self.write(v, "areas/index.md", marker + "\n# areas\n\n## Area\n\n- [Old](/areas/old.md)\n")
        self.assertIn("stale: areas/index.md", self.kb("index", "--check", cwd=v, ok=False).stdout)
        self.kb("index", cwd=v)
        self.assertEqual(old.read_text(encoding="utf-8"), "## Area\n\n- [Sample area](/areas/sample.md) - Purpose.\n")
        for index in v.rglob("index.md"):
            text = index.read_text(encoding="utf-8")
            self.assertNotIn(marker, text)
            self.assertNotRegex(text, r"(?m)^# ")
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
        self.assertTrue(text.startswith(header + "\n## resources/\n"))
        for old in ("Old name", "introduction", "Old list", "kb:index:", "footer", "## Folders", "Generated by"):
            self.assertNotIn(old, text)
        self.assertEqual(text.count("Scope only."), 1)
        self.assertEqual(self.kb("index", cwd=v).stdout, "")
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)

    def test_root_lists_all_typed_markdown_by_path_regardless_of_folder_or_kind(self):
        v = self.init()
        self.write(v, ".wiki/kb.yaml", "filenames: unicode\nextensions: [daily]\n")
        for path, kind, desc in [
            ("z/nested/even/deeper/last.md", "CustomKind", "Custom subject."),
            ("resources/notes/unmapped.md", "Note", "No map entry."),
            ("resources/notes/secondary.pdf.md", "Extract", "Second file."),
            ("resources/notes/first.md", "Paper", "A study."),
            ("projects/Study (A)/overview.md", "Project", "Goal."),
            ("projects/Study (A)/notes/result.md", "Report", "Result."),
            ("projects/Study (A)/moc.md", "MOC", "Topics."),
            ("inbox/typed.md", "Article", "Pending review."),
            ("daily/2026-10-01.md", "Daily", "Journal."),
            ("areas/系统 [S].md", "Area", "Systems."),
            ("archives/old/notes/proof.md", "Report", "Archived."),
            ("intro.md", "Guide", "Introduction."),
        ]:
            self.write(v, path, note(kind, "A different display title", desc, "## Not a catalog heading"))
        self.write(v, "inbox/drop.md", "Unfiled.")
        self.write(v, "examples/without.md", "---\ntitle: None\n---\n# Untyped\n")
        self.write(v, ".private/hidden.md", note("Note", "Hidden", "Hidden."))
        self.write(v, "resources/.hidden.md", note("Note", "Hidden", "Hidden."))
        moc = self.write(v, "resources/moc.md", note("MOC", "Subject map", "Shared subjects.",
                         "## Network\n\n- [Example](/resources/notes/first.md)"))
        original = moc.read_bytes()
        self.kb("index", cwd=v)
        text = (v / "index.md").read_text(encoding="utf-8")
        self.assertEqual(text.split("\n---\n\n", 1)[1], """\
## ./

- [intro](/intro.md) - Introduction.

## archives/

### old/

#### notes/

- [proof](/archives/old/notes/proof.md) - Archived.

## areas/

- [系统 \\[S\\]](/areas/系统%20%5BS%5D.md) - Systems.

## daily/

- [2026-10-01](/daily/2026-10-01.md) - Journal.

## inbox/

- [typed](/inbox/typed.md) - Pending review.

## projects/

### Study (A)/

- [moc](/projects/Study%20%28A%29/moc.md) - Topics.
- [overview](/projects/Study%20%28A%29/overview.md) - Goal.

#### notes/

- [result](/projects/Study%20%28A%29/notes/result.md) - Result.

## resources/

- [moc](/resources/moc.md) - Shared subjects.

### notes/

- [first](/resources/notes/first.md) - A study.
- [secondary.pdf](/resources/notes/secondary.pdf.md) - Second file.
- [unmapped](/resources/notes/unmapped.md) - No map entry.

## z/

### nested/

#### even/

##### deeper/

- [last](/z/nested/even/deeper/last.md) - Custom subject.
""")
        self.assertEqual(moc.read_bytes(), original)
        idx = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertIn("## Network\n\n- [A different display title]", idx)
        self.assertNotIn("secondary.pdf", idx)
        self.assertIn("## Unmapped", idx)
        self.kb("index", "--check", cwd=v)
        # The generated catalog must not make a note look linked by a person.
        self.assertIn("resources/notes/unmapped.md: orphan", self.kb("check", cwd=v).stdout)

    def test_catalog_nests_siblings_and_keeps_deep_paths_in_the_outline(self):
        v = self.init()
        paths = [
            "archives/experiment-2/notes/b.md",
            "archives/experiment/notes/a.md",
            "archives/experiment/overview.md",
            "archives/experiment/notes/old/review/session/data.md",
            "archives/experiment/notes/old/review/entry.md",
            "archives/experiment/notes/old/trial/data.md",
        ]
        for path in paths:
            self.write(v, path, note("Report", "Display", "Summary."))
        self.kb("index", cwd=v)
        text = (v / "index.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^#+ .+", text, re.M), [
            "## archives/", "### experiment/", "#### notes/", "##### old/",
            "###### review/", "###### review/session/", "###### trial/",
            "### experiment-2/", "#### notes/", "## resources/",
        ])
        for path in paths:
            self.assertEqual(text.count(f"](/{path})"), 1)
        self.assertLess(text.index("[overview]"), text.index("#### notes/"))
        self.kb("index", "--check", cwd=v)

    def test_root_requires_a_nonempty_type_and_uses_the_filename_for_each_label(self):
        v = self.init()
        for i, value in enumerate(("", "null", "''", "'  '", "false", "[]", "{}")):
            self.write(v, f"inbox/{i}.md", f"---\ntype: {value}\n---\n")
        self.write(v, "inbox/plain.md", "type: Paper\n")
        self.write(v, "inbox/special #1.md", "---\ntype: Custom\n---\n")
        self.write(v, "inbox/part.2.md", "---\ntype: Article\ndescription: >-\n  First line\n  and last.\n---\n")
        self.write(v, "elsewhere/only-untyped.md", "# No type\n")
        self.kb("index", cwd=v)
        text = (v / "index.md").read_text(encoding="utf-8")
        self.assertEqual(text.split("## inbox/\n\n")[1].split("\n\n")[0],
                         "- [part.2](/inbox/part.2.md) - First line and last.\n"
                         "- [special #1](/inbox/special%20%231.md)")
        self.assertNotIn("elsewhere", text)
        self.assertNotIn("/index.md", text)
        self.kb("index", "--check", cwd=v)

    def test_catalog_quotes_bare_domains_but_preserves_existing_code(self):
        v = self.init()
        self.write(v, "inbox/web.clip.md", note("Extract", "Web", "Full text of www.example.org and `www.other.org`."))
        self.kb("index", cwd=v)
        self.assertIn("Full text of `www.example.org` and `www.other.org`.", (v / "index.md").read_text(encoding="utf-8"))

    def test_root_stale_checks_add_edit_rename_delete_and_remove_type(self):
        v = self.init()
        root = v / "index.md"
        original = root.read_bytes()
        path = self.write(v, "inbox/new.md", note("Paper", "Lab", "One."))
        def stale():
            before = root.read_bytes()
            result = self.kb("index", "--check", cwd=v, ok=False)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout.strip(), "stale: index.md")
            self.assertIn("index.md: index is stale", self.kb("check", cwd=v, ok=False).stdout)
            self.assertEqual(root.read_bytes(), before)
            self.kb("check", "--fix", cwd=v)
            self.kb("index", "--check", cwd=v)
        stale()
        path.write_text(note("Paper", "Renamed display title", "One.", "More text."), encoding="utf-8")
        self.kb("index", "--check", cwd=v)
        path.write_text(note("Paper", "Lab", "Two."), encoding="utf-8")
        stale()
        self.assertIn("- [new](/inbox/new.md) - Two.", root.read_text(encoding="utf-8"))
        path = path.rename(v / "inbox/moved.md")
        stale()
        self.assertIn("- [moved](/inbox/moved.md) - Two.", root.read_text(encoding="utf-8"))
        path.write_text("No longer typed.\n", encoding="utf-8")
        stale()
        self.assertEqual(root.read_bytes(), original)
        path.write_text(note("Paper", "Lab", "Three."), encoding="utf-8")
        self.kb("index", cwd=v)
        path.unlink()
        stale()
        self.assertEqual(root.read_bytes(), original)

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
        self.assertIn("- [overview](/projects/example/overview.md) - Staged change.", committed)
        self.assertIn("## Project", self.git(v, "show", "HEAD:projects/example/index.md").stdout)
        self.assertEqual(root.read_text(encoding="utf-8"), draft)
        self.assertEqual(hand.read_text(encoding="utf-8"), "## Read first\n\nKeep this draft.\n")
        self.kb("index", "--staged", "--check", cwd=v)

    def test_root_preserves_frontmatter_comments_bom_and_line_endings(self):
        v = self.init()
        p = v / "index.md"
        header = (b'\xef\xbb\xbf---\r\nokf_version: "0.3"\r\n# Keep this\r\ntitle: Home\r\n'
                  b'description: Basics.\r\nlicense: MIT\r\n---\r\n')
        p.write_bytes(header + b"# Old title\r\n")
        self.kb("index", cwd=v)
        self.assertTrue(p.read_bytes().startswith(header))
        self.assertIn("## resources/", p.read_text(encoding="utf-8"))
        self.kb("index", "--check", cwd=v)
        self.kb("check", cwd=v)

    @unittest.skipUnless(HAS_GIT, "needs git")
    def test_root_index_uses_the_staged_snapshot(self):
        v = self.init()
        path = "projects/lab/overview.md"
        self.write(v, path, note("Project", "Lab", "Staged."))
        self.git(v, "add", path)
        self.write(v, path, note("Project", "Lab", "Unstaged."))
        self.write(v, "projects/lab/tasks.md", note("Tasks", "Lab tasks", "Untracked."))
        self.write(v, "projects/lab/notes/private.md", note("Note", "Draft", "Draft."))
        self.write(v, "inbox/index.md", "# Local only\n")
        self.kb("index", cwd=v)
        self.assertIn("stale: index.md\n", self.kb("index", "--staged", "--check", cwd=v, ok=False).stdout)
        self.assertIn("index.md: index is stale", self.kb("check", "--staged", cwd=v, ok=False).stdout)
        self.kb("index", "--staged", cwd=v)
        # Rebuilding the working copy alone must not make the Git index pass.
        self.assertIn("stale: index.md\n", self.kb("index", "--staged", "--check", cwd=v, ok=False).stdout)
        self.assertIn("index.md: index is stale", self.kb("check", "--staged", cwd=v, ok=False).stdout)
        self.kb("index", "--staged", "--git-add", cwd=v)
        for rel in ("index.md", "projects/index.md"):
            indexed = self.git(v, "show", ":" + rel).stdout
            self.assertIn("Staged.", indexed)
            for key in ("Unstaged.", "Untracked.", "inbox/", "projects/lab/notes/"):
                self.assertNotIn(key, indexed)
        self.kb("index", "--staged", "--check", cwd=v)
        self.kb("check", "--staged", cwd=v)
        self.assertIn("Unstaged.", (v / path).read_text(encoding="utf-8"))

@unittest.skipUnless(HAS_GIT, "git not installed")
class TestMv(KbCase):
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
        self.write(v, "projects/a/tasks.md", note("Tasks", "Tasks", "Log.", f"### 1 Task\n\n{link}"))
        self.write(v, "projects/a/notes/analysis.md", note("Report", "Analysis", "Evidence.", "## Trial"))
        self.write(v, "projects/a/moc.md", note("MOC", "Project map", "Summary.", f"## Storage\n- {link}"))
        self.kb("index", "--vault", "personal")
        self.git(v, "add", ".")
        self.git(v, "commit", "-qm", "Initial project")
        for src, dst in [("projects/a", "archives/a"), ("archives/a", "projects/a")]:
            move = self.kb("mv", src, dst, "--vault", "personal")
            self.assertNotIn("still mentions", move.stderr)
            result = self.kb("check", "--vault", "personal", "--staged")
            self.assertNotIn("hand-written", result.stdout)
            self.kb("index", "--check", "--staged", cwd=v)
            project_list = (v / "projects/index.md").read_text(encoding="utf-8")
            self.assertFalse((v / "archives/index.md").exists())
            if dst.startswith("projects/"):
                self.assertIn(f"[a/](/{dst}/index.md)", project_list)
            else:
                self.assertEqual(project_list, "Nothing here yet.\n")
            root = (v / "index.md").read_text(encoding="utf-8")
            self.assertIn(f"## {Path(dst).parent}/\n\n### a/", root)
            self.assertIn("#### notes/", root)
            self.assertNotIn(f"## {Path(src).parent}/\n", root)
            self.assertNotIn(f"/{src}/", root)
            self.assertIn("## Storage", (v / dst / "notes/index.md").read_text(encoding="utf-8"))
            log = v / dst / "tasks.md"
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
        self.assertFalse((v / "projects/lab/notes/index.md").exists())
        self.assertIn("[Demo](/resources/notes/demo.md)", (v / "resources/notes/index.md").read_text(encoding="utf-8"))
        self.assertEqual(custom.read_text(encoding="utf-8"), "## Read first\n\nSee [demo](/resources/notes/demo.md).\n")
        self.kb("index", "--check", "--staged", cwd=v)

    def test_archive_a_project_folder(self):
        v = self.init()
        self.write(v, "projects/vr/overview.md", note("Project", "VR", "VR project.", "[d](/projects/vr/decisions.md#1-a)"))
        self.write(v, "projects/vr/decisions.md", note("Decisions", "VR · Decisions", "A.", "[o](overview.md)\n\n### 1 A\n"))
        self.write(v, "areas/games.md", note("Area", "Games", "Games.", "[vr](/projects/vr/overview.md)"))
        self.kb("index", "--vault", "personal")
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "x", "--no-verify")
        self.kb("mv", "projects/vr", "archives/2026/vr", "--vault", "personal")
        self.assertFalse((v / "projects/vr").exists())
        self.assertIn("/archives/2026/vr/overview.md", (v / "areas/games.md").read_text(encoding="utf-8"))
        self.assertIn("/archives/2026/vr/decisions.md#1-a", (v / "archives/2026/vr/overview.md").read_text(encoding="utf-8"))
        self.assertIn("[o](/archives/2026/vr/overview.md)", (v / "archives/2026/vr/decisions.md").read_text(encoding="utf-8"))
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
    def test_search_and_keys(self):
        v = self.init()
        self.write(v, "resources/notes/fa3.md", note("Paper", "FlashAttention-3", "Fast attention on Hopper.",
                   resource="https://arxiv.org/abs/2407.08608", x_kb_sha256="deadbeef"))
        self.write(v, "resources/notes/kv.md", note("Note", "KV cache", "Why decoding is memory bound.", "paged attention"))
        self.assertIn("/resources/notes/fa3.md", self.kb("find", "hopper").stdout)
        self.assertNotIn("kv.md", self.kb("find", "hopper").stdout)
        self.assertEqual(self.kb("find", "paged", ok=None).returncode, 1)
        self.assertIn("kv.md", self.kb("find", "paged", "--body").stdout)
        self.assertIn("fa3.md", self.kb("find", "--key", "http://www.arxiv.org/abs/2407.08608/").stdout)
        self.assertIn("fa3.md", self.kb("find", "--key", "deadbeef").stdout)
        self.assertIn("kv.md", self.kb("find", "--type", "Note").stdout)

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
        self.write(v, "resources/notes/x.md", note("Paper", "X", "X.", x_kb_sha256=h))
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
                   resource="https://github.com/example/home-lab", x_kb_ghq="github.com/example/home-lab"))
        repo = self.tmp / "ghq/github.com/example/home-lab"
        repo.mkdir(parents=True)
        self.git(repo, "init", "-q")
        self.git(repo, "remote", "add", "origin", "git@github.com:example/home-lab.git")
        self.assertIn("repo-home-lab.md", self.kb("find", "--repo", "--vault", "personal", cwd=repo).stdout)


class TestSetup(KbCase):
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
        self.assertIn("+<!-- kb:begin -->", r.stdout)
        self.assertNotIn("kb:begin", claude.read_text(encoding="utf-8"))
        self.assertEqual(self.kb("setup", ok=None).returncode, 2)  # not a terminal, no --yes
        self.kb("setup", "--yes")
        text = claude.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Mine\nkeep this\n"))
        self.assertEqual(text.count("<!-- kb:begin -->"), 1)
        self.assertIn("sync` before the first write", text)
        self.assertIn("kb:begin", (self.home / ".codex/AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("up to date", self.kb("setup", "--yes").stdout)
        self.assertEqual(claude.read_text(encoding="utf-8"), text)
        self.kb("setup", "--remove", "--yes")
        self.assertEqual(claude.read_text(encoding="utf-8"), "# Mine\nkeep this\n")
        self.assertIn("## Knowledge vaults", self.kb("setup", "--print").stdout)

    def test_gemini_user_gets_gemini_md(self):
        (self.home / ".gemini").mkdir()
        self.kb("setup", "--yes")
        self.assertIn("kb:begin", (self.home / ".gemini/GEMINI.md").read_text(encoding="utf-8"))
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
        self.assertNotIn("kb sync:", h.stdout)

    def test_behind_and_clean_fast_forwards(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        r = self.kb("sync")
        self.assertIn("personal: pulled 1 commit(s)", r.stdout)
        self.assertTrue((v / "resources/notes/r.md").exists())

    def test_behind_and_dirty_is_left_alone(self):
        v, other = self.make_pair()
        self.push_from(other, "resources/notes/r.md", note("Note", "R", "Remote."))
        (v / "AGENTS.md").write_text("local edit\n", encoding="utf-8")
        r = self.kb("sync", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("1 commit(s) behind with uncommitted changes; not touched", r.stdout)
        self.assertFalse((v / "resources/notes/r.md").exists())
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

    def test_ahead_is_a_note(self):
        v, _ = self.make_pair()
        self.write(v, "resources/notes/l.md", note("Note", "L", "Local."))
        self.git(v, "add", "-A")
        self.git(v, "commit", "-qm", "local", "--no-verify")
        self.assertIn("1 local commit(s) not pushed yet", self.kb("sync").stdout)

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
        self.assertIn("chore(vault): set up kb", self.kb("log", "--vault", "personal").stdout)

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
        self.assertIn("[ -f .wiki/kb.yaml ] || exit 0", hook)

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
               "x-kb-extractor: pymupdf4llm\nx-kb-files:\n  - { file: /assets/paper.pdf, sha256: a, role: pdf }\n"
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
                   x_kb_files="\n  - { file: /assets/fig.png, sha256: x, role: image }"))
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "[a](/resources/notes/a.md)"))
        self.assertNotIn("fig.png: unreferenced", self.kb("check", "--vault", "personal", ok=None).stdout)


class TestArea(KbCase):
    def test_area_is_a_title(self):
        v = self.init()
        self.write(v, "areas/health.md", note("Area", "Health", "Staying well."))
        self.write(v, "archives/old-area.md", note("Area", "Old Area", "Retired."))
        for slug, area in (("a", "Health"), ("b", "Old Area"), ("c", "/areas/health.md"), ("d", "Missing")):
            self.write(v, f"projects/{slug}/overview.md", note("Project", slug.upper(), "P.", x_kb_area=area))
        out = self.kb("check", "--vault", "personal", ok=None).stdout
        flagged = set(re.findall(r"projects/(\w)/overview\.md: x-kb-area", out))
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
        self.assertIn("x-kb-sha256: " + hashlib.sha256(b"%PDF fake").hexdigest(), got)
        self.assertIn("x-kb-extractor: pymupdf4llm", got)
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

    def test_secondary_extract_is_checked_and_kept_out_of_indexes(self):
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
        src = src.replace('description: ""', f"description: A paper.\nx-kb-files:\n{entry}")
        self.write(v, "resources/notes/paper.md", src)
        self.write(v, "resources/moc.md", note("MOC", "M", "M.", "- [A Paper](/resources/notes/paper.md)"))
        self.kb("index", "--vault", "personal")
        idx = (v / "resources/notes/index.md").read_text(encoding="utf-8")
        self.assertIn("paper.md)", idx)
        self.assertNotIn("paper-2.pdf.md", idx)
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
        self.assertNotIn("projects/new", self.git(v, "show", "HEAD:projects/index.md").stdout)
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
                   "generated: {by: \"kb-test/0\", at: \"yesterday\"}\n---\n# Bad\n")
        self.kb("index", "--vault", "personal")
        r = self.kb("check", "--okf", "--vault", "personal")
        self.assertIn("W101", r.stdout)


    def test_expected_capture_findings_stay_available_in_the_raw_report(self):
        v = self.init()
        self.write(v, "README.md", "# Welcome\n")
        self.write(v, "inbox/raw.md", "# To process\n")
        body = "Original: [page](https://example.org) <!-- markdownlint-disable-file -->\n\n[Site](/help) [^3]"
        self.write(v, "resources/notes/page.md", note("Article", "Page", "Page.", body, x_kb_extractor="web"))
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
                   x_kb_extractor="web", generated='{by: "kb-test/0", at: "yesterday"}'))
        self.write(v, "resources/notes/own.md", note("Note", "Own", "Writing.", "[link](/gone.md) [^own]"))
        self.write(v, "resources/notes/unmarked.md", note("Article", "Source", "Source.", "[^b]", x_kb_extractor="web"))
        self.write(v, "resources/notes/before.md", note("Article", "Before", "Before.",
                   "Authored preface.\n" + text, x_kb_extractor="web"))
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
             "agent": "kb-test/0", "slug": slug, "N": "0001", "arxiv id": "2205.14135"}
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
        hooks = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))
        self.assertIn("SessionStart", hooks["hooks"])
        for skill in ("llm-wiki-para", "llm-wiki-para-daily", "obsidian-markdown", "okf-generate", "okf-consume"):
            text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith(f"---\nname: {skill}\ndescription: "), skill)
        refs = ROOT / "skills/llm-wiki-para/references"
        for line in (ROOT / "skills/llm-wiki-para/SKILL.md").read_text(encoding="utf-8").splitlines():
            for word in line.split():
                if word.startswith("references/"):
                    self.assertTrue((refs.parent / word.strip(".,)`")).is_file(), word)
        for t in ("note", "moc", "paper", "book", "article", "talk", "repository", "project", "extract",
                  "tasks", "decisions", "facts", "area", "report"):
            self.assertTrue((ROOT / "skills/llm-wiki-para/templates" / f"{t}.md").is_file(), t)
        json.loads((ROOT / "skills/llm-wiki-para/clipper/kb-web-page.json").read_text(encoding="utf-8"))
        for skill in ("obsidian-markdown", "okf-generate", "okf-consume"):
            for f in ("LICENSE", "NOTICE.md"):
                self.assertTrue(any((ROOT / "skills" / skill).glob(f + "*")), f"{skill}/{f}")


if __name__ == "__main__":
    unittest.main()
