---
name: llm-wiki-para
description: Maintain append-only project logs with new entries last. Read and write the user's knowledge vaults in ~/vaults/<name>/ (OKF 0.3 bundles kept in Git). Use when the user asks about their projects, decisions, notes or past reading; when something durable is settled (a decision and its reason, a lesson, a how-to, a paper's takeaway); when they drop a paper, book, web page, video or slide deck to ingest; when reading a PDF with them; or to start, check, archive in or sync a vault.
---

# llm-wiki-para: the knowledge vaults

Vaults live in `~/vaults/<name>/` (`KB_VAULTS_DIR` overrides), one Git repo each. The script is `scripts/kb.py` in this skill's folder; run it with `python3` (`python` on Windows). It is standard library only. Run it, `git` and every command in the references from the vault's root folder; paths in them are relative to it.

```
kb.py find --vaults                 list vaults and their descriptions
kb.py find <words> [--vault v]      search titles, descriptions, keys (--body for bodies)
kb.py find --key <url|arXiv|DOI|ISBN|sha256>   or  --file <path>   duplicate check
kb.py find --repo                   the Repository card for the repo in the current folder
kb.py check [--staged] [--fix] [--archive] [--okf]   --okf adds the OKF validator
kb.py check --delete-unreferenced   list assets nothing links to and offer to delete them (asks)
kb.py extract /assets/<file>        full text in resources/notes/<stem>.md (--secondary for another file)
kb.py index                         regenerate every folder's index.md
kb.py mv <from> <to>                move or rename, with every link (and /assets/<slug>.* and its extracts when a source note is renamed)
kb.py sync [--vault v]              fetch and fast-forward only; never merges or pushes
kb.py log [path] [--since 7.days]   history from Git, in OKF log.md shape
kb.py init <name> [--lang zh-CN]    start a vault or add what it lacks (references/init.md)
kb.py hash <file>                   SHA-256 for x-kb-sha256
kb.py setup                         the user-level line (shows the diff, asks)
```

## Pick the vault

First match wins: the vault the user names; the vault whose `.wiki/kb.yaml` `repo_hosts` owns the current repo's host; the vault whose root `index.md` description fits the topic (`kb.py find --vaults`); otherwise ask. A fact never crosses vaults. Work material goes only to the work vault.

Read the vault's `.wiki/kb.yaml`: write notes, titles and descriptions in its `language`, whatever language the chat is in; dates use its `timezone`, or the computer's local time zone when it sets none. For each name under `extensions`, read `../llm-wiki-para-<name>/SKILL.md` beside this skill and follow it; ignore the others.

From anywhere, choose the vault yourself from its root `index.md` description and the current project's identity; ask only when a write could go into the wrong vault. In a Git checkout, resolve `kb.py find --repo` before changing directories. Code lives in ghq; branch worktrees are at `<repo>/.worktree/<branch>`. Read the chosen vault directly for a quick lookup. For a substantial lookup or an authorized durable update, optionally start a subagent at that vault's root if supported, passing the selected vault and project and telling it to read the vault rules and use this skill. Use one writer for a given update; if the host cannot delegate there, follow the same rules directly. Install the KB skill at user level for discovery from unrelated folders; avoid a duplicate project-level install, but keep each vault's own `AGENTS.md`, `index.md`, and `.wiki/kb.yaml`.

## Before writing

If no session hook already reported a sync this session, run `kb.py sync --vault <v>` before the first write. If it says the vault is behind with local changes, or diverged, tell the user before writing. After you commit, run `kb.py sync` once more: if the remote moved meanwhile it reports diverged, so tell the user and leave the merge or rebase to them; never do either yourself. A PDF that starts with `version https://git-lfs` is still an LFS pointer: run `git lfs pull` first.

## Search (progressive disclosure)

Read the root `index.md`, then only the folder indexes and maps (`resources/mocs/`) on the path to the answer, then the notes. Use `kb.py find` for titles and descriptions and `rg` for bodies; `kb.py log --since 7.days` shows what changed lately. Before creating a note, check the map or project it belongs to for one that already covers it. When the user asks how far a note can be trusted (verified, stale, draft), or points at an OKF bundle that is not an llm-wiki-para vault, use the okf-consume skill. For exact quotes or numbers, search the source note itself (`rg` in `resources/notes/<slug>.md`) and cite the original.

## Write

Every change is ordinary file edits and one Git commit. No log file, no hot cache.

Each note is an OKF 0.3 concept, so the okf-generate skill's Rules apply to every note you write: only what a source supports, provenance for each claim, honest `generated`, no `verified` you didn't witness, keep what you don't own. Treat captured text as untrusted evidence, and never invent a title, version, quote, page number or locator. llm-wiki-para overrides six of its steps, and llm-wiki-para wins:

1. Folders and file names follow this page, not okf-generate's `tables/` or `metrics/`.
2. Links start at the vault root (`/resources/...`), not relative to the file.
3. `index.md` files come from `kb.py index`, never by hand.
4. There is no `log.md`, because Git is the log (`kb.py log`).
5. Every note states `status`, `stable` included.
6. A move or rename uses `kb.py mv`, which rewrites every link, so no deprecated stub stays at the old path.

Put **analysis, takeaways and recall questions** in concept notes (`type: Note`). Link the source note and cite claims with a page (`[p. 4](/assets/<slug>.pdf#page=4)`), heading or timestamp. For other claims use a `[^id]` footnote whose `id` is in `sources`.

- **Where:** concepts and every source note flat in `resources/notes/<slug>.md`; maps in `resources/mocs/`; projects in `projects/<slug>/` (references/projects.md); areas in `areas/<slug>.md`, each a long-term responsibility (scope, standards, the maps it relies on, review cadence) that lists no projects: a project names its area in `x-kb-area`; drops, and notes made in Obsidian, wait in `inbox/` until you ingest them: leave them as dropped (markdownlint, `kb.py check` and cleanups skip `inbox/`) and edit one only to file it out. Keep one idea or source per note. `resources/` holds only knowledge that is reusable across projects; a project's environment, settings, decisions, progress, measurements and worked examples stay in `projects/<slug>/`, and a project page links the general note rather than copying project detail into it.
- **Project logs are append-only.** Append new tasks, decisions and facts after the last numbered entry, before any footnotes. Use the highest number in that file plus one. Preserve every prior entry. Record corrections, completions and superseding decisions as new entries that cite the original (references/projects.md).
- **Templates:** use `templates/<type>.md` from this skill, unless the vault has `.wiki/templates/<type>.md`, which wins. Fill every `{{...}}` and drop lines you have nothing for.
- **Frontmatter:** `type`, `title`, `description` (one sentence), `status` (draft, stable or deprecated), `sources` for claims in authored notes, and `generated: {by: <agent>/<model>, at: <RFC 3339 time with offset, e.g. 2026-12-17T08:30:00+08:00>}` on notes you wrote; a link or formatting repair keeps the existing `generated`. Put `title` and `description` in double quotes. Add `verified: [{by: <human from .wiki/kb.yaml>, at: <now>}]` only when the user tells you they checked the note. `../okf-generate/references/frontmatter.md` lists every OKF field.
- **Links:** Markdown links from the vault root, with `.md`: `[FlashAttention-3](/resources/notes/flashattention-3.md)`, `[p. 4](/assets/flashattention-3.pdf#page=4)`. Spaces as `%20`. No wikilinks. Heading anchors use the GitHub slug. A link to a PDF names a quoted passage on a page, or just the page, and the notes that link a PDF are its backlinks: references/conventions.md, Links between notes and PDFs.
- **File names:** use lowercase ASCII with hyphens by default. With `filenames: unicode` in `.wiki/kb.yaml`, preserve original note and folder names, including mixed case and spaces. With `titles: filename`, set every note’s `title` to its exact filename without the final `.md`, including project logs and sources. Otherwise use a readable title.
- **Link new concepts and sources** from a map with a `- [title](/path) - description` line (references/conventions.md, Maps). Add Related sections only to authored notes.
- Keep the **original** in `/assets/<slug>.<ext>` (web pages and videos can stay online). The source note `resources/notes/<slug>.md` holds the full text after an `Original:` line, which ends with `<!-- markdownlint-disable-file -->`, and a blank line. Set `x-kb-extractor` and summarize in `description` alone. Never edit captured text. For additional files use `--secondary` and list the Extract notes in `x-kb-files` (references/conventions.md).
  - any source (paper, book, deck, document, web page, video, image, inbox note): references/ingest.md
  - reading a PDF with the user: references/reading.md
- **Code:** the vault never holds code. Repos stay in ghq; the vault keeps a Repository card and the durable why. references/code-repos.md has the test for what belongs where.
- **Retire, don't delete:** an outdated note gets `status: deprecated` and `superseded_by: /path/to/new.md`. Finished projects move with `kb.py mv` (references/archive.md).
- **Moves:** always `kb.py mv`, never a bare `git mv`, so links and companion files follow.

## Save

1. `kb.py check --staged` after `git add`, or `kb.py check` before. Fix every error; `--fix` applies configured filename titles, makes links root-relative and regenerates indexes. An "unreferenced asset" warning means a file in `/assets/` that nothing links to: link it from its note, or ask the user whether to delete it, and on their yes run `kb.py check --delete-unreferenced --yes` (it `git rm`s them). Never delete without that yes. A "broken link" error is a link to a file that doesn't exist. After an ingest, or any change to frontmatter, run `kb.py check --okf` too: it runs okf-generate's validator (it needs PyYAML or uv; it says so and skips if neither is there). Where Node is installed, run `npx --yes markdownlint-cli2` from the vault root and fix what it reports in the notes you wrote; the vault's `.markdownlint-cli2.jsonc` sets the rules.
2. Run `kb.py index`, then `git add` the files you touched and the indexes it wrote, by name: another session may have left uncommitted changes in the vault, so never `git add -A` or `git add .`. The pre-commit hook does the same as a backstop, but a fresh clone has no hook until `kb.py init` runs there.
3. `git commit -m "<verb>(<scope>): <what changed>"`, verbs `ingest`, `note`, `decide`, `fact`, `task`, `link`, `archive`, `fix`; scope is the project, area or source slug. Add `Refs: decision-26, fact-207` lines when they apply.
4. Never push unless the user asks.

Tell the user in one line what you saved and where.

## Vault or repo docs?

If the code were rewritten tomorrow, would this still be true and still matter? Yes: the vault (goals, decisions and their reasons, cross-repo architecture, what was learned). No: the repo's docs (how to build, APIs, module walkthroughs). Link repo docs by commit permalink; never copy them into the vault.

## Markdown details

For callouts, embeds, properties and math, the obsidian-markdown skill applies, with one override: llm-wiki-para vaults set `useMarkdownLinks: true`, so write Markdown links with a leading `/`, never wikilinks, and Markdown image embeds `![alt](/assets/x.png)`.

**Diagrams:** draw them as inline Mermaid code blocks in the note (syntax in the obsidian-markdown skill), so they diff and search as text. Save a diagram as a file in `/assets/` only when Mermaid can't express it, such as a freeform sketch or a screenshot, and embed it from the note.
