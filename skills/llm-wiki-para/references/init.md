# Starting a vault (`/llm-wiki-para:init` in Claude Code; ask for it in Codex or Cursor)

`wiki.py init <name>` (or a path) sets up `<name>/` in the first `VAULT_ROOT` folder (default `~/vaults`), or adds what an existing vault lacks. It never overwrites a file and ends by listing what it added and what it left alone. Running it twice changes nothing.

Options: `--lang zh-CN`, `--description "<one sentence an agent uses to pick this vault>"`, `--title`, `--timezone Europe/Berlin` (left out of `config.yaml` when not given: the computer's local time zone is used), `--human human:<you>`, `--repo-hosts github.com,git.example.com`, `--extensions daily`, `--templates` (copy the default templates to `.wiki/templates/` to edit them), `--no-commit`, `--no-hook`.

Steps for the agent:

0. On a new machine, set the roots first (next section). Ask about local and SSH locations and what each is for.
1. Ask for the vault name if the user gave none, and for a one-sentence description if the vault is new (it is how agents pick a vault later). Ask the language only if they mentioned one.
2. Run `wiki.py init <name> [options]` and show the user its list.
3. If it printed `next: run ... setup`, run `wiki.py setup --dry-run`, show the diff, and run `wiki.py setup --yes` only after the user says yes. It adds the llm-wiki-para block to `~/.claude/CLAUDE.md` if `~/.claude` exists, to `~/.codex/AGENTS.md` if `~/.codex` exists, and to `~/.gemini/GEMINI.md` if `~/.gemini` exists. Cursor has no such file: run `wiki.py setup --print` and ask the user to paste the block into Cursor Settings > Rules > User Rules.
4. Tell the user two things they do once by hand, if they use them: import `.wiki/clipper/wiki-web-page.json` in Obsidian Web Clipper's settings (and pick this vault there), and open the vault folder in their editor (Obsidian, VS Code or another).

What init creates: folders (inbox, assets, projects, areas, resources/notes, archives, daily when the daily extension is on), a shared `resources/moc.md` map, the root `index.md` with OKF keys, `AGENTS.md` (no `CLAUDE.md`: Claude Code reads `AGENTS.md` itself), `.wiki/config.yaml`, LFS lines in `.gitattributes` (every file in `/assets/`, plus PDFs and images anywhere), `.wiki/cache/` (gitignored, for downloads before they are placed), llm-wiki-para's keys merged into `.obsidian/app.json` (Markdown links with absolute paths, attachments in `assets`, notes created manually in Obsidian in `inbox/`), and `.obsidian/daily-notes.json` putting daily notes in `daily/` as `YYYY-MM-DD.md` when the daily extension is on and `.vscode/settings.json`, the Web Clipper template, `.markdownlint-cli2.jsonc` (markdownlint's defaults with llm-wiki-para's few changes, for an optional style lint in the editor or with `npx --yes markdownlint-cli2`; no step here needs it), folder indexes, `git init`, `git lfs install --local`, a pre-commit hook, and one commit `chore(vault): set up llm-wiki-para`.

### Upgrading earlier inbox rules

Run `wiki.py setup --dry-run` to review changes to existing user-level blocks, then apply the approved update as in step 3. Check the vault’s own `AGENTS.md` for older instructions to queue agent drafts. The vault’s rules still win and `init` preserves them. Update those instructions only with the user's authorization. When asked to file older agent drafts, preserve sources and edits, check for duplicates and follow the normal Save steps. Leave human drops and items of uncertain origin alone unless selected.

## Vault and code roots

Two environment variables tell every agent where to look. Each can list several folders, separated by `:` (`;` on Windows). The first one gets new vaults and checkouts.

| Variable | Holds | When unset |
| --- | --- | --- |
| `VAULT_ROOT` | vaults, at `<root>/<name>/` | `~/vaults` |
| `CODE_ROOT` | code checkouts, at `<root>/<host>/<path>` (code-repos.md) | not configured |

1. Ask the user for both, suggesting folders that already hold their vaults and checkouts.
2. Show the lines, and add them only after the user agrees. Use absolute paths in JSON, where `~` and `$HOME` are not expanded.
   - Shell profile, for Codex, Cursor and Gemini CLI: `export VAULT_ROOT="$HOME/vaults"` and `export CODE_ROOT="$HOME/code:/data/p4"`. On Windows, `setx VAULT_ROOT "%USERPROFILE%\vaults"`.
   - Claude Code: the same two names under `env` in `~/.claude/settings.json`, which also reaches its hooks.
3. In a shell that has them, run `wiki.py setup --dry-run`, then `--yes` once the user agrees. The user-level block then names every root, so an agent that doesn't inherit the variables still finds them. Run it again after changing a root.

`KB_VAULTS_DIR`, the older name for a single vaults folder, still works when `VAULT_ROOT` is unset. Two vaults with the same name in different roots need a path instead of a name.

### Machine-specific roots and SSH

Optionally create `~/.config/llm-wiki-para/roots.json` on each machine. Run `wiki.py roots` to check the effective list. Each entry has a path, an optional host (defaults to `local`) and an optional short, one-line description. Say which work belongs there. For an SSH host, choose the alias from that machine's SSH config. Keep connection settings and keys in SSH.

```json
{
  "vaults": [
    {"path": "~/vaults", "description": "Work and personal notes on this machine."}
  ],
  "code": [
    {"path": "~/Code", "description": "Local Git and Perforce checkouts."},
    {"host": "builder", "path": "/srv/code", "description": "Develop and build the game server here."}
  ]
}
```

- Local paths are absolute or start with `~/`. For Windows use `D:/Code`. SSH paths are absolute POSIX paths or start with `~/` on the remote host. They are never expanded on the client.
- `CODE_ROOT` and `VAULT_ROOT` override the corresponding local list when set. Matching paths keep their descriptions. SSH entries stay visible. If there is no local vault entry, the existing vault fallback still applies.
- Check the descriptions before selecting a checkout, even when a local clone exists. If two destinations fit and the choice matters, ask. Use the usual layout on the chosen host. For example, run `ssh builder 'cd /srv/code/git.example.org/team/server && git status'`. On an SSH vault host, run that host's installed helper in the selected vault only if the user's vault policy permits it.
- `roots`, setup and session hooks report locations without connecting to the listed SSH hosts. Local commands such as `find --vaults`, `init` and `sync` operate on local folders. A remote entry never triggers an automatic SSH sync. Descriptions help agents choose where to work and do not enforce access or execute commands.

## Folder indexes

A fresh vault starts with `resources/moc.md`, a typed map. This creates just two indexes. The root `index.md` keeps the OKF header and links to `resources/index.md`, which lists the map as a single bullet labeled `moc` under `## draft`. Empty folders such as `resources/notes/` and `archives/` have no index yet.

After adding the first typed note in a branch, run `wiki.py index`. Folder rows are bare links, so there is nothing to fill in. `wiki.py check` flags notes with no description. `wiki.py mv` rewrites links across moves. `init` preserves existing indexes. Follow the [migration steps](conventions.md#migrating-the-recursive-catalog-from-pr-5) to upgrade an older vault.

## Map size

The default `moc_group_limit: 20` in `.wiki/config.yaml` sets the threshold for a warning. It applies separately to each section in the shared and project maps. Use a positive integer to change it. See conventions.md for grouping and migration.

## File names

File and folder names can use any language, mixed case and spaces, such as `projects/读书计划/overview.md` and `resources/notes/Python 入门.md`. To have `wiki.py check` warn about anything but lowercase ASCII slugs, set `filenames: ascii` in `.wiki/config.yaml` (the default is `unicode`). Changing the setting leaves existing files in place. Use `wiki.py mv` for renames. `wiki.py check` warns about characters and names Windows forbids (`CON`, `NUL`, `COM1` and the like, with any extension) and about names that differ only in case. It compares names in Unicode NFC, so a file that macOS stored decomposed still matches a link typed elsewhere, and generated links use NFC. A full-width space can stay raw in a link; write an ASCII space as `%20`. Keep reserved names such as `index.md`, `log.md` and the project records (`overview.md`, `todo.md`, `moc.md`) in their standard form.

Set `titles: filename` independently to require exact, case-sensitive matches between a note’s frontmatter title and its filename without the final `.md`. For example, `Python 入门.md` has `title: "Python 入门"`, `overview.md` has `title: "overview"` and `guide.pdf.md` has `title: "guide.pdf"`. The default is `free`.

Run `wiki.py check` to preview mismatches. `wiki.py check --fix` updates titles, area references and indexes. It leaves the bundle title, tooling, inbox, assets and captured bodies alone. `wiki.py mv` keeps titles in sync on rename. Omit `--title` during extraction so the script derives it from the destination.

## VS Code settings

Init merges these keys into `.vscode/settings.json` and leaves any value already there alone. A file with comments is not touched at all; add the keys by hand.

```json
{
  "explorer.fileNesting.enabled": true,
  "explorer.fileNesting.expand": false,
  "explorer.fileNesting.patterns": { "index.md": "*.md", "AGENTS.md": "index.md" },
  "search.exclude": { "assets/**": true, "archives/**": true, ".obsidian/**": true,
                      ".wiki/**": true, ".vscode/**": true, ".git/**": true }
}
```

- In VS Code Explorer, the reverse nesting rule keeps `AGENTS.md`, `index.md` and `README.md` visible together at the root. If an existing workspace hides the root index with the conditional `files.exclude` rule for `index.md` next to `AGENTS.md`, remove that one exclusion.
- Inside a notes folder, expand `index.md` to see the other Markdown files. PDFs, images and folders remain separate. The nesting exception matches a sibling `AGENTS.md` by name, so keep that rules file at the root.
- If nesting is disabled or a custom nesting rule conflicts with the root layout, `init` keeps your values.
- In Lumière, a link to a project folder such as `/projects/reading/` opens its index with no setting (Lumière opens a folder's `index.md` by default). Generated links point directly to `/projects/reading/index.md` so other editors can follow them. To open a specific map, link to it directly, for example `/resources/moc.md`.
- **Search:** search and quick open cover live notes only. Originals in `/assets/`, archived projects and areas, and tool folders stay out. `search.exclude` only lists folders to skip, so `inbox/` stays searchable for drops waiting to be ingested. To find an archived note or an original, turn off "Use Exclude Settings and Ignore Files" (the gear icon) in the search panel.
- **Optional:** `"explorer.sortOrder": "filesFirst"` lists `index.md` above a folder's subfolders. llm-wiki-para doesn't set it, since it changes every folder's order. `files.watcherExclude` is not set either, so the explorer still shows new attachments as they land.
