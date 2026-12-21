# llm-wiki-para

llm-wiki-para is a lightweight knowledge base construction skill for coding agents. It builds and keeps a personal knowledge vault, in `~/vaults/<name>/`, out of plain Markdown and Git, so the agent you already work with can capture papers, books, web pages and videos, connect them, and find them again.

- **PARA plus maps of content:** projects, areas, resources and archives, with every concept and source as one flat note in `resources/notes/` reached through maps.
- **Git is the history:** each change is ordinary file edits and one commit. `kb.py log` shows a project's or note's history, and vaults sync on session start by fast-forward only.
- **Full-text source notes:** `kb.py extract` turns a PDF, EPUB, Word document or slide deck into one note that holds the unedited full text, with the original kept in `/assets/` under Git LFS. One ingestion guide covers every format.
- **Links into PDFs:** notes cite a passage as `/assets/<slug>.pdf#page=7:~:text=start,end`, and the notes that link a PDF are its backlinks.
- **Generated indexes:** every folder gets an `index.md` built from the notes' one-line descriptions, rebuilt by a pre-commit hook and checked by `kb.py check`.
- **Plain, portable Markdown:** root-relative links that GitHub, Obsidian, VS Code and OKF all follow, diagrams as inline Mermaid, a markdownlint config, and OKF 0.3 compatibility for any OKF reader.
- **Compatible with Obsidian:** open the vault folder as an Obsidian vault. Notes use Markdown links Obsidian follows, and the bundled obsidian-markdown skill teaches the agent Obsidian's callouts, embeds and properties.
- **Ready to open:** `kb.py init` sets up Git LFS, the pre-commit hook, Obsidian's link, attachment and new-note settings, VS Code's search exclusions and file nesting, and Lumière's folder links (a link to a folder opens its `index.md`).
- **One skill, four agents:** llm-wiki-para is a thin skill plus one standard-library script. It runs in **Claude Code** (as a plugin), **Codex**, **Cursor** and **Gemini CLI** (installed with `npx skills`).

llm-wiki-para is best used together with [Lumière](https://github.com/t04dJ14n9/Lumiere), a VS Code extension (`t04dJ14n9.lumiere`) for reading and editing Markdown and PDFs side by side: it follows llm-wiki-para's root-relative links, opens passage links at the quoted words, and shows each PDF's backlinks while you read. llm-wiki-para doesn't need it: any editor that opens Markdown, including Obsidian and plain VS Code, works with the same vault.

## What's in the repo

```text
.claude-plugin/                   plugin.json and marketplace.json (Claude Code)
commands/init.md                  /llm-wiki-para:init (Claude Code)
hooks/hooks.json                  SessionStart: sync every vault (Claude Code)
skills/llm-wiki-para/             the core skill: SKILL.md, references/, templates/, clipper/, scripts/kb.py
skills/llm-wiki-para-daily/       daily notes extension
skills/llm-wiki-para-review/      recall and look-back extension (scripts/review.py)
skills/obsidian-markdown/         vendored from kepano/obsidian-skills (MIT)
skills/okf-generate/              vendored from open-knowledge-format (Apache-2.0): OKF writing rules and validator
skills/okf-consume/               vendored from open-knowledge-format (Apache-2.0): reading OKF bundles with trust checks
docs/codex/hooks.json             optional SessionStart hook for Codex
docs/cursor/hooks.json            optional sessionStart hook for Cursor
tests/test_kb.py                  python tests/test_kb.py -v
```

`skills/` is the single source of truth: Claude Code loads it through the plugin, and `npx skills` copies the same folders for Codex, Cursor and Gemini CLI. `scripts/kb.py` lives inside the llm-wiki-para skill so every install carries it.

The script and the files it writes into a vault keep the short name `kb`: `kb.py`, `.wiki/kb.yaml`, the `x-kb-*` frontmatter keys and the `kb:` markers in generated files. Vaults made before the rename keep working unchanged.

## Install

Install from a local clone:

```sh
ghq get git@github.com:t04dJ14n9/llm-wiki-para.git
cd "$(ghq root)/github.com/t04dJ14n9/llm-wiki-para"
```

Requirements: Python 3.9+ (CI tests 3.11 to 3.14), Git, and git-lfs for PDFs and images. `uv` (for `uvx`) is used by the ingest flows to read PDFs without installing anything globally.

### Claude Code

```text
/plugin marketplace add <path to the clone>
/plugin install llm-wiki-para@llm-wiki-para
```

You get the skills, `/llm-wiki-para:init`, and the SessionStart hook that syncs every vault and tells the agent where they are.

### Codex, Cursor and Gemini CLI

```sh
npx skills add <path to the clone> -g --agent codex cursor gemini-cli --skill '*'
```

This copies the six skills to `~/.agents/skills/`, which Codex, Cursor and Gemini CLI all read. Run it again after `git pull` to update. Then add the user-level block, which tells the agent the vaults exist and when to use them:

```sh
python3 ~/.agents/skills/llm-wiki-para/scripts/kb.py setup          # shows the diff, asks; writes ~/.claude/CLAUDE.md, ~/.codex/AGENTS.md, ~/.gemini/GEMINI.md
python3 ~/.agents/skills/llm-wiki-para/scripts/kb.py setup --print  # for Cursor: paste into Settings > Rules > User Rules
```

Optional start-of-session sync:

- **Codex:** merge `docs/codex/hooks.json` into `~/.codex/hooks.json`, then trust it once with `/hooks`.
- **Cursor:** merge `docs/cursor/hooks.json` into `~/.cursor/hooks.json`. Cursor's sessionStart context doesn't always reach the model, so the user-level block also tells the agent to run `kb.py sync` before its first write.
- **Gemini CLI:** no hook yet; the user-level block in `~/.gemini/GEMINI.md` tells the agent to run `kb.py sync` before its first write.

### What differs between the tools

| | Claude Code | Codex | Cursor | Gemini CLI |
| --- | --- | --- | --- | --- |
| Skills | plugin, auto-loaded | `~/.agents/skills/` via npx skills | `~/.agents/skills/` via npx skills | `~/.agents/skills/` via npx skills |
| `/llm-wiki-para:init` | slash command | ask "set up an llm-wiki-para vault"; the skill's references/init.md has the steps | same as Codex | same as Codex |
| Sync on start | plugin hook | optional `hooks.json`, trusted once | optional `hooks.json`; the user-level line is the backstop | the user-level line |
| User-level line | `kb.py setup` writes `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` | paste `setup --print` into User Rules | `~/.gemini/GEMINI.md` |
| PDF viewer tools (optional) | when a viewer's MCP server is configured | same | same | same |

## First vault

```sh
python3 <llm-wiki-para skill>/scripts/kb.py init personal --description "Generic knowledge, papers and side projects."
python3 <llm-wiki-para skill>/scripts/kb.py init work --lang zh-CN --repo-hosts git.example.com --description "..."
```

or `/llm-wiki-para:init personal` in Claude Code. Init never overwrites: on an existing folder it only adds what is missing, and running it twice changes nothing. It creates the folders, the OKF root `index.md`, `AGENTS.md`, `.wiki/kb.yaml`, LFS rules (every file in `/assets/`), llm-wiki-para's keys in `.obsidian/app.json` and `.vscode/settings.json` (fold each folder's notes under its `index.md`, keep `/assets/`, `archives/` and tool folders out of search), the Web Clipper template in `.wiki/clipper/`, a `.markdownlint-cli2.jsonc` for markdownlint-cli2, folder indexes, a pre-commit hook and one commit.

## Note names

Two independent options in `.wiki/kb.yaml` let a vault preserve native filenames and use them as titles.

```yaml
filenames: unicode
titles: filename
```

For example, `Python 入门.md` gets `title: "Python 入门"`. Run `kb.py check` to see mismatches and `kb.py check --fix` to update titles and indexes. The [naming rules](skills/llm-wiki-para/references/init.md#file-names) also cover renaming and extraction. Existing vaults default to ASCII slugs and independent display titles.

## Project history

Task, decision and fact logs are append-only. Add each new entry last and cite the earlier entry for a correction or completion. `kb.py check` checks their order and compares existing entries with Git history. The pre-commit hook checks the staged version. See [project logs](skills/llm-wiki-para/references/projects.md#append-only-logs).

## The script

```text
kb.py find --vaults | <words> | --key <url|id|sha256> | --file <path> | --repo
kb.py check [--staged] [--fix] [--archive] [--okf]
kb.py index [--check]
kb.py mv <from> <to>
kb.py sync [--vault v] [--hook] [--format cursor]
kb.py log [path] [--since 7.days]
kb.py init <name> [...]
kb.py hash <file>
kb.py extract /assets/<file> [--type TYPE | --secondary] [--title TITLE]
kb.py setup [--remove] [--yes] [--dry-run] [--print]
```

`sync` fetches every vault in parallel (3 s each, no prompts) and only ever fast-forwards a clean vault that is behind. It warns about a vault that is behind with local changes, diverged, or mid-merge, notes unpushed commits, says when it is offline, skips a vault with `index.lock`, and starts `git lfs pull` in the background after a fast-forward. It never merges, rebases, stashes, resets or pushes.

## Sources

Keep the original in `/assets/<slug>.<ext>` under Git LFS. Run `kb.py extract /assets/<slug>.pdf --title "<title>"` to create `resources/notes/<slug>.md`. The note holds the full text after an `Original:` link. Complete the frontmatter with the canonical URL, authors, publication date, page count when known and a one-sentence summary in `description`. Web clips and video transcripts become the source notes directly. Their originals can stay online.

Search the source note for exact quotes. Keep its text unchanged. Put analysis, takeaways and recall questions in concept notes (`type: Note`) that link the source and cite pages such as `[p. 4](/assets/<slug>.pdf#page=4)`.

For another file of the same source, use `kb.py extract /assets/<slug>-2.pdf --secondary` and add the printed entry to the source note's `x-kb-files`. Maps and indexes list the source once.

## OKF

llm-wiki-para notes are OKF 0.3 concepts, and llm-wiki-para ships the official okf-generate and okf-consume skills unchanged, pinned to one upstream commit. The llm-wiki-para skill sends every write through okf-generate's rules (sources and footnotes for claims, honest `generated`, no invented `verified`) and overrides six of its steps: llm-wiki-para's folders, links from the vault root, indexes from `kb.py index`, no `log.md`, an explicit `status` on every note, and moves with `kb.py mv` instead of deprecated stubs. `kb.py check --okf` runs okf-generate's validator on a vault; it needs PyYAML or uv. If you also install the upstream OKF plugin, you will have two copies of these skills, so install only one.

## Not in 0.2 yet

- `kb.py migrate --from claude-obsidian` for the existing vaults.
- Extensions beyond llm-wiki-para-daily and llm-wiki-para-review (PDF highlights, claims).

## License

llm-wiki-para is released under the MIT License (see `LICENSE`). The vendored `skills/obsidian-markdown/` keeps its own MIT License, and `skills/okf-generate/` and `skills/okf-consume/` keep the Apache License 2.0, each with its own license file and a NOTICE.md naming the upstream commit.
