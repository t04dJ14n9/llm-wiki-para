# Starting a vault (`/llm-wiki-para:init` in Claude Code; ask for it in Codex or Cursor)

`kb.py init <name>` (or a path) sets up `~/vaults/<name>/`, or adds what an existing vault lacks. It never overwrites a file and ends by listing what it added and what it left alone. Running it twice changes nothing.

Options: `--lang zh-CN`, `--description "<one sentence an agent uses to pick this vault>"`, `--title`, `--timezone Europe/Berlin` (left out of `kb.yaml` when not given: the computer's local time zone is used), `--human human:<you>`, `--repo-hosts github.com,git.example.com`, `--extensions daily`, `--templates` (copy the default templates to `.wiki/templates/` to edit them), `--no-commit`, `--no-hook`.

Steps for the agent:

1. Ask for the vault name if the user gave none, and for a one-sentence description if the vault is new (it is how agents pick a vault later). Ask the language only if they mentioned one.
2. Run `kb.py init <name> [options]` and show the user its list.
3. If it printed `next: run ... setup`, run `kb.py setup --dry-run`, show the diff, and run `kb.py setup --yes` only after the user says yes. It adds the llm-wiki-para block to `~/.claude/CLAUDE.md` if `~/.claude` exists, to `~/.codex/AGENTS.md` if `~/.codex` exists, and to `~/.gemini/GEMINI.md` if `~/.gemini` exists. Cursor has no such file: run `kb.py setup --print` and ask the user to paste the block into Cursor Settings > Rules > User Rules.
4. Tell the user two things they do once by hand, if they use them: import `.wiki/clipper/kb-web-page.json` in Obsidian Web Clipper's settings (and pick this vault there), and open the vault folder in their editor (Obsidian, VS Code or another).

What init creates: folders (inbox, assets, projects, areas, resources/notes, archives, daily when the daily extension is on), a shared `resources/moc.md` map, the root `index.md` with OKF keys, `AGENTS.md` (no `CLAUDE.md`: Claude Code reads `AGENTS.md` itself), `.wiki/kb.yaml`, LFS lines in `.gitattributes` (every file in `/assets/`, plus PDFs and images anywhere), `.wiki/cache/` (gitignored, for downloads before they are placed), llm-wiki-para's keys merged into `.obsidian/app.json` (Markdown links with absolute paths, attachments in `assets`, new notes in `inbox`), and `.obsidian/daily-notes.json` putting daily notes in `daily/` as `YYYY-MM-DD.md` when the daily extension is on and `.vscode/settings.json`, the Web Clipper template, `.markdownlint-cli2.jsonc` (markdownlint's defaults with llm-wiki-para's few changes), folder indexes, `git init`, `git lfs install --local`, a pre-commit hook, and one commit `chore(vault): set up llm-wiki-para`.

## Root catalog

`init` creates the OKF root frontmatter and the first catalog. When updating an existing vault, preserve any useful introductory text in `README.md` before running `kb.py index`. That command replaces the full body of `index.md` with a directory-by-directory list of every typed Markdown file. Maps and indexes start at level two, without a repeated title or a generated comment. See [catalog and folder indexes](conventions.md#catalog-and-folder-indexes).

## Map size

The default `moc_group_limit: 20` in `.wiki/kb.yaml` sets the threshold for a warning. It applies separately to each section in the shared and project maps. Use a positive integer to change it. See conventions.md for grouping and migration.

## File names

Set `filenames: unicode` in `.wiki/kb.yaml` to keep native names such as `projects/读书计划/overview.md` and `resources/notes/Python 入门.md`. This is independent of the writing language. The default is `ascii`. Changing the setting leaves existing files in place. Use `kb.py mv` for renames. `kb.py check` warns about characters and names Windows forbids (`CON`, `NUL`, `COM1` and the like, with any extension) and about names that differ only in case. It compares names in Unicode NFC, so a file that macOS stored decomposed still matches a link typed elsewhere, and generated links use NFC. A full-width space can stay raw in a link; write an ASCII space as `%20`. Keep reserved names such as `index.md` and project logs in their standard form.

Set `titles: filename` independently to require exact, case-sensitive matches between a note’s frontmatter title and its filename without the final `.md`. For example, `Python 入门.md` has `title: "Python 入门"`, `overview.md` has `title: "overview"` and `guide.pdf.md` has `title: "guide.pdf"`. The default is `free`.

Run `kb.py check` to preview mismatches. `kb.py check --fix` updates titles, area references and indexes. It leaves the bundle title, tooling, inbox, assets and captured bodies alone. `kb.py mv` keeps titles in sync on rename. Omit `--title` during extraction so the script derives it from the destination.

## VS Code settings

Init merges these keys into `.vscode/settings.json` and leaves any value already there alone. A file with comments is not touched at all; add the keys by hand.

```json
{
  "explorer.fileNesting.enabled": true,
  "explorer.fileNesting.expand": false,
  "explorer.fileNesting.patterns": { "index.md": "*.md", "AGENTS.md": "index.md" },
  "files.exclude": { "index.md": { "when": "AGENTS.md" } },
  "lumiere.markdown.links.folderNote": "index.md",
  "search.exclude": { "assets/**": true, "archives/**": true, ".obsidian/**": true,
                      ".wiki/**": true, ".vscode/**": true, ".git/**": true }
}
```

- In VS Code Explorer, `AGENTS.md`, `README.md` and other root Markdown files stay visible. The reverse nesting rule keeps these files outside the collapsed group. The conditional exclusion hides the root `index.md` in Explorer while keeping it on disk for OKF. Open it with a direct link.
- Inside a notes folder, expand `index.md` to see the other Markdown files. PDFs, images and folders remain separate. The nesting exception matches a sibling `AGENTS.md` by name, so keep that rules file at the root.
- If nesting is disabled or a custom rule conflicts with either part of the root layout, `init` leaves the pair out and preserves your values.
- **Folder links:** with the Lumière extension, a link to a folder (`/projects/reading/`) opens that folder's `index.md`. Other editors ignore the key.
- **Search:** search and quick open cover live notes only. Originals in `/assets/`, archived projects and areas, and tool folders stay out. `search.exclude` only lists folders to skip, so `inbox/` stays searchable for drops waiting to be ingested. To find an archived note or an original, turn off "Use Exclude Settings and Ignore Files" (the gear icon) in the search panel.
- **Optional:** `"explorer.sortOrder": "filesFirst"` lists `index.md` above a folder's subfolders. llm-wiki-para doesn't set it, since it changes every folder's order. `files.watcherExclude` is not set either, so the explorer still shows new attachments as they land.
