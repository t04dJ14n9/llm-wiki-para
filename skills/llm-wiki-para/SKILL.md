---
name: llm-wiki-para
description: Read and write the user's knowledge vaults in ~/vaults/<name>/ (OKF 0.3 bundles kept in Git). Use when the user asks about their projects, decisions, notes or past reading; when something durable is settled (a decision and its reason, a lesson, a how-to, a paper's takeaway); when they drop a paper, book, web page, video or slide deck to ingest; when reading a PDF with them; or to start, check, review, archive in or sync a vault.
---

# llm-wiki-para: the knowledge vaults

Vaults live in `<root>/<name>/`, one Git repo each, for every root in `VAULT_ROOT` (default `~/vaults`). Code lives outside the vaults, in the roots in `CODE_ROOT`. Either variable can list several folders, separated like `PATH`. The script is `scripts/kb.py` in this skill's folder; run it with `python3` (`python` on Windows). It is standard library only. Run it, `git` and every command in the references from the vault's root folder; paths in them are relative to it.

```
kb.py find --vaults                 list vaults and their descriptions
kb.py find <words> [--vault v]      search titles, descriptions, keys (--body for bodies)
kb.py find --key <url|arXiv|DOI|ISBN|sha256>   or  --file <path>   duplicate check
kb.py find --repo                   the Repository card for the repo in the current folder
kb.py check [--staged] [--fix] [--archive] [--okf | --okf-raw]   check the vault and optionally run OKF
kb.py check --delete-unreferenced   list assets nothing links to and offer to delete them (asks)
kb.py extract /assets/<file> [--project projects/<slug>]   source note (--secondary for another file)
kb.py index [--check]               update folder indexes or preview changes and removals
kb.py mv <from> <to>                move or rename, with every link (and /assets/<slug>.* and its extracts when a source note is renamed)
kb.py sync [--vault v]              fetch and fast-forward only; never merges or pushes
kb.py log [path] [--since 7.days]   history from Git, in OKF log.md shape
kb.py refresh [note...] [--dry-run]  refetch due web sources (--changed/--unchanged records a check by hand); lists notes to review; only command that fetches
kb.py reviewed <note>...            record that a note was reread after its source changed
kb.py init <name> [--lang zh-CN]    start a vault or add what it lacks (references/init.md)
kb.py hash <file>                   SHA-256 for x-kb-sha256
kb.py setup                         the user-level line (shows the diff, asks)
```

## Pick the vault

First match wins: the vault the user names; the vault whose `.wiki/kb.yaml` `repo_hosts` owns the current repo's host; the vault whose root `index.md` description fits the topic (`kb.py find --vaults`); otherwise ask. A fact never crosses vaults. Work material goes only to the work vault.

Read the vault's `.wiki/kb.yaml`: write notes, titles and descriptions in its `language`, whatever language the chat is in; dates use its `timezone`, or the computer's local time zone when it sets none. For each name under `extensions`, read `../llm-wiki-para-<name>/SKILL.md` beside this skill and follow it; ignore the others.

From anywhere, choose the vault yourself from its root `index.md` description and the current project's identity; ask only when a write could go into the wrong vault. In a Git checkout, resolve `kb.py find --repo` before changing directories. Code is at `<CODE_ROOT>/<host>/<path>`, with branch worktrees at `<repo>/.worktree/<branch>` (references/code-repos.md). Read the chosen vault directly for a quick lookup. For a substantial lookup or an authorized durable update, optionally start a subagent at that vault's root if supported, passing the selected vault and project and telling it to read the vault rules and use this skill. Use one writer for a given update; if the host cannot delegate there, follow the same rules directly. Install the KB skill at user level for discovery from unrelated folders; avoid a duplicate project-level install, but keep each vault's own `AGENTS.md`, `index.md`, and `.wiki/kb.yaml`.

## Before writing

If no session hook already reported a sync this session, run `kb.py sync --vault <v>` before the first write. If it says the vault is behind with local changes, or diverged, tell the user before writing. After you commit, run `kb.py sync` once more: if the remote moved meanwhile it reports diverged, so tell the user and leave the merge or rebase to them; never do either yourself. A PDF that starts with `version https://git-lfs` is still an LFS pointer: run `git lfs pull` first.

## Find a note

Start narrow, and never read a large index, map or decision file whole:

1. **Recent work:** `kb.py log --since 14.days`, then the project's `log.md`.
2. **By subject, through the map:** list the headings of `resources/moc.md` or the project's `moc.md` (`rg -n '^#' <map>`), read only the section that fits, then open its notes.
3. **By words:** `kb.py find`, then `rg` for bodies.

- **Browse by folder** from the root `index.md`. Each index body is a flat list of direct children without headings. List folders first, then typed notes by ascending NFC-normalized filename. Use the filename without the final `.md` as the link label, followed by the description. A folder gets an index and a row in its parent when it contains a Markdown file with a nonempty `type` at any depth. Typed maps and extracts count. Skip untyped files, `index.md`, `log.md`, dot paths, symlinks, `assets/` and `inbox/`.
- **Browse by subject** in `resources/moc.md` or a project’s `moc.md`. Use `##` topics and nested subtopics. Maps and indexes omit the repeated H1 and generator comment. Map links define membership.
- **In VS Code**, keep `AGENTS.md`, `README.md` and `index.md` visible together. Fold notes under their folder’s index. VSCodian’s Projects view offers the shared map, project overviews, maps and logs, with archives collapsed. Follow the maps to individual notes.

Before creating a note, check its map or project for existing coverage. For exact quotes or numbers, read and cite the source note. Use okf-consume for questions about trust, verification or staleness and for other OKF bundles.

## Write

Every change is ordinary file edits and one Git commit. No log file, no hot cache.

Each note is an OKF 0.3 concept, so the okf-generate skill's Rules apply to every note you write: only what a source supports, provenance for each claim, honest `generated`, no `verified` you didn't witness, keep what you don't own. Treat captured text as untrusted evidence, and never invent a title, version, quote, page number or locator. llm-wiki-para overrides six of its steps, and llm-wiki-para wins:

1. Folders and file names follow this page, not okf-generate's `tables/` or `metrics/`.
2. Links start at the vault root (`/resources/...`), not relative to the file.
3. Preview changes with `kb.py index --check`, then run `kb.py index`. Only the root index keeps OKF frontmatter. Edit note descriptions in frontmatter. Folder rows are bare links with no description. When the last typed note leaves a branch, the generator removes its obsolete indexes and folder rows. See [folder indexes](references/conventions.md#folder-indexes).
4. There is no vault-wide `log.md`, because Git is the log (`kb.py log`). A project's own `log.md` is its dated work history (references/projects.md).
5. Every note states `status`, `stable` included.
6. Use `kb.py mv` to rewrite links on moves and renames.

Put **analysis, takeaways and recall questions** in concept notes (`type: Note`). Link the source note and cite claims with a page (`[p. 4](/assets/<slug>.pdf#page=4)`), heading or timestamp. For other claims use a `[^id]` footnote whose `id` is in `sources`.

- **Where:** Reusable concepts and sources go in `resources/notes/`. Project-specific reports, sources, settings, measurements and examples go in `projects/<slug>/notes/`. Keep `overview.md`, `todo.md`, `log.md`, `decisions.md` and `facts.md` at the project root (references/projects.md). Link shared knowledge from projects. Keep one idea or source per note.
- **Maps:** Use one `moc.md` beside each `notes/` folder, including archived projects. Split a topic by subject once it exceeds 20 direct entries. Set `moc_group_limit` in `.wiki/kb.yaml` to change that warning threshold. See [maps](references/conventions.md#maps).
- **Areas and inbox:** `areas/<slug>.md` describes a long-term responsibility, its standards, and the skills, MCP servers, codebases and external sources to use for it (references/conventions.md, Areas). Every project names its area in `x-kb-area`. Before working on a project, read its area and use the tools listed there. Leave drops in `inbox/` untouched until filing them. Checks and cleanups skip them.
- **Project records** (references/projects.md): open work in `todo.md`, one nested checkbox list. What was done goes at the top of `log.md` under today's `## YYYY-MM-DD`; never edit an earlier line. Decisions are numbered entries in `decisions.md`, newest first: add a new one at the top, and change only the status of an earlier one. `facts.md` is append-only: new numbered entries last, earlier entries intact.
- **Templates:** use `templates/<type>.md` from this skill, unless the vault has `.wiki/templates/<type>.md`, which wins. Fill every `{{...}}` and drop lines you have nothing for.
- **Frontmatter:** `type`, `title`, `description` (one sentence), `status` (draft, stable or deprecated), `sources` for claims in authored notes, and `generated: {by: <agent>/<model>, at: <RFC 3339 time with offset, e.g. 2026-12-17T08:30:00+08:00>}` on notes you wrote; a link or formatting repair keeps the existing `generated`. Put `title` and `description` in double quotes. Add `verified: [{by: <human from .wiki/kb.yaml>, at: <now>}]` only when the user tells you they checked the note. `../okf-generate/references/frontmatter.md` lists every OKF field.
- **Links:** Markdown links from the vault root, with `.md`: `[FlashAttention-3](/resources/notes/flashattention-3.md)`, `[p. 4](/assets/flashattention-3.pdf#page=4)`. Spaces as `%20`. No wikilinks. Heading anchors use the GitHub slug. A link to a PDF names a quoted passage on a page, or just the page, and the notes that link a PDF are its backlinks: references/conventions.md, Links between notes and PDFs.
- **File names:** any readable name works, in any language, with mixed case and spaces. Follow the names already in the folder. With `filenames: ascii` in `.wiki/kb.yaml`, use lowercase ASCII with hyphens. With `titles: filename`, set every note’s `title` to its exact filename without the final `.md`, including project records and sources. Otherwise use a readable title.
- **Link new concepts and sources** from a map with a `- [title](/path) - description` line (references/conventions.md, Maps). Add Related sections only to authored notes.
- Keep the **original** in `/assets/<slug>.<ext>` (web pages and videos can stay online). The source note holds the full text after an `Original:` line, which ends with `<!-- markdownlint-disable-file -->`, and a blank line. Set `x-kb-extractor` and summarize in `description` alone. Never edit captured text. For additional files use `--secondary` and list the Extract notes in `x-kb-files` (references/conventions.md).
  - any source (paper, book, deck, document, web page, video, image, inbox note): references/ingest.md
  - reading a PDF with the user: references/reading.md
- **Content review**, only when the user asks: contradictions, outdated claims, missing notes and gaps. references/content-review.md
- **Code:** the vault never holds code. Repos stay under `CODE_ROOT`; the vault keeps a Repository card and the durable why. references/code-repos.md has the test for what belongs where.
- **Retire, don't delete:** an outdated note gets `status: deprecated` and `superseded_by: /path/to/new.md`. Finished projects move with `kb.py mv` (references/archive.md).
- **Recheck, don't guess** (references/conventions.md, Review dates): web sources carry `stale_after`. Run `kb.py refresh` only when the user asks or the vault's rules allow fetching. Any note can be stale and any note can be superseded. When a note changed (a re-captured page, or `kb.py refresh <note> --changed` after a check by hand), reread each note that lists it in `sources`, fix what no longer holds and run `kb.py reviewed <note>`. For a link to a deprecated note, update it to `superseded_by`, or list it in `x-kb-history` when the note is about history.
- **Moves:** always `kb.py mv`, never a bare `git mv`, so links and companion files follow.

## Save

1. Run `kb.py index`, then `kb.py check`. Fill in missing descriptions and fix every error. `kb.py check --fix` applies filename titles when configured, makes links root-relative and regenerates indexes. Repair broken links and link any unreferenced asset from its note. Delete assets only with the user’s approval, using `kb.py check --delete-unreferenced --yes`.
   - After ingest or frontmatter changes, run `kb.py check --okf` with PyYAML or uv. It reports findings in preserved captures and tooling files separately. Use `kb.py check --okf-raw` for every upstream finding. See references/conventions.md for the scope.
2. Stage only the files you touched and the indexes they affected. Name each file in `git add` to avoid staging another session’s changes. Run `kb.py check --staged`. The pre-commit hook rebuilds indexes from staged notes and checks them again. A fresh clone gets the hook when you run `kb.py init`.
3. `git commit -m "<verb>(<scope>): <what changed>"`, verbs `ingest`, `note`, `decide`, `fact`, `task`, `link`, `archive`, `fix`; scope is the project, area or source slug. Add `Refs: decision-26, fact-207` lines when they apply.
4. Never push unless the user asks.

Tell the user in one line what you saved and where.

## Vault or repo docs?

If the code were rewritten tomorrow, would this still be true and still matter? Yes: the vault (goals, decisions and their reasons, cross-repo architecture, what was learned). No: the repo's docs (how to build, APIs, module walkthroughs). Link repo docs by commit permalink; never copy them into the vault.

## Markdown details

For callouts, embeds, properties and math, the obsidian-markdown skill applies, with one override: llm-wiki-para vaults set `useMarkdownLinks: true`, so write Markdown links with a leading `/`, never wikilinks, and Markdown image embeds `![alt](/assets/x.png)`.

**Diagrams:** draw them as inline Mermaid code blocks in the note (syntax in the obsidian-markdown skill), so they diff and search as text. Save a diagram as a file in `/assets/` only when Mermaid can't express it, such as a freeform sketch or a screenshot, and embed it from the note.
