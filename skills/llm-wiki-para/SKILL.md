---
name: llm-wiki-para
description: Read and write the user's knowledge vaults (OKF 0.3 Markdown under VAULT_ROOT, kept in Git). Use before planning or implementing project changes, including code, to find and follow applicable decisions. Also use for questions about projects, decisions, notes or past reading, for recording durable knowledge, for reading and ingesting sources such as papers, books, PDFs, web pages, videos and slide decks, for reviewing, filing or discarding inbox drafts, and for vault lint, consolidation, cross-references, setup, checks, archiving and sync.
---

# llm-wiki-para: the knowledge vaults

**The vault's own rules win.** Read the vault's `AGENTS.md` before writing, and follow it wherever it differs from this skill, such as on file layout or on when to commit.

**Follow project decisions.** Before planning or implementing changes, including code, find and follow the [decisions in force](references/projects.md#following-decisions). Get the human user's explicit confirmation before adding, changing or retiring a decision, or departing from one in practice. If you think a decision is no longer the best option, [discuss it with the user](references/projects.md#revisiting-a-decision) and ask whether to change the decision. Until the user confirms a change, keep following the current decision. This also applies to delegated and unattended work.

Vaults live in `<root>/<name>/`, one Git repo each, for every root in `VAULT_ROOT` (default `~/vaults`). Code lives outside the vaults, in the roots in `CODE_ROOT`. Either variable can list several folders, separated like `PATH`. The script is `scripts/wiki.py` in this skill's folder; run it with `python3` (`python` on Windows). It is standard library only. Run it, `git` and every command in the references from the vault's root folder; paths in them are relative to it.

```
wiki.py migrate [--apply]            preview or apply metadata renames in one chosen vault
wiki.py roots                         list code and vault paths, SSH aliases and descriptions
wiki.py find --vaults                 list vaults and their descriptions
wiki.py find <words> [--vault v] [--include-deprecated]      search titles, descriptions, keys (--body for bodies)
wiki.py find --key <url|arXiv|DOI|ISBN|sha256>   or  --file <path>   duplicate check
wiki.py find --repo                   the Repository card for the repo in the current folder
wiki.py check [--staged] [--fix] [--archive] [--okf | --okf-raw]   check the vault and optionally run OKF
wiki.py check --delete-unreferenced   list assets nothing links to and offer to delete them (asks)
wiki.py extract /assets/<file> [--project projects/<slug>]   source note (--secondary for another file)
wiki.py index [--check]               update folder indexes or preview changes and removals
wiki.py mv <from> <to>                move or rename, with every link (and /assets/<slug>.* and its extracts when a source note is renamed)
wiki.py split projects/<slug>         turn decisions.md and facts.md into one note per entry, with every link (only when the user asks)
wiki.py sync [--vault v]              fetch and fast-forward; with auto_sync also rebase and push
wiki.py log [path] [--since 7.days]   history from Git, in OKF log.md shape
wiki.py refresh [note...] [--dry-run]  refetch due web sources (--changed/--unchanged records a check by hand); lists notes to review; only command that fetches sources
wiki.py reviewed <note>...            record that a note was reread after its source changed
wiki.py init <name> [--lang zh-CN]    start a vault or add what it lacks (references/init.md)
wiki.py hash <file>                   SHA-256 for x-wiki-sha256
wiki.py setup                         the user-level line (shows the diff, asks)
```

## Pick the vault

First match wins: the vault the user names; the vault whose `.wiki/config.yaml` `repo_hosts` owns the current repo's host; the vault whose root `index.md` description fits the topic (`wiki.py find --vaults`); otherwise ask. A fact never crosses vaults. Work material goes only to the work vault.

Read the vault's `.wiki/config.yaml`: write notes, titles and descriptions in its `language`, whatever language the chat is in; dates use its `timezone`, or the computer's local time zone when it sets none. For each name under `extensions`, read `../llm-wiki-para-<name>/SKILL.md` beside this skill and follow it; ignore the others.

Run `wiki.py roots` before choosing a location. Use the one-line descriptions to select the right host even if a local clone exists. For SSH roots run commands on that host, respecting vault access rules ([configuration](references/init.md#machine-specific-roots-and-ssh)).

In a Git checkout, run `wiki.py find --repo` before changing directories. Code is at `<CODE_ROOT>/<host>/<path>`, with branch worktrees at `<repo>/.worktree/<branch>` (references/code-repos.md).

Read the vault directly for a quick lookup. For a long one, or an update the user has authorized, you may start a subagent at the vault's root: name the vault and project, and tell it to read the vault's rules and use this skill. Only one agent writes a given update.

## Before writing

Run `wiki.py sync --vault <v>` before each round of writing, even if a session hook synced at the start: a session can stay open for hours while others push. It fetches, fast-forwards when it can (uncommitted edits stay as they are) and lists the commits it pulled. Read the ones that touch your topic. Run it once more after you commit.

With `auto_sync: true` in the vault's `.wiki/config.yaml`, sync also rebases local commits when nothing conflicts, and pushes them. It never forces, and never touches uncommitted edits. Don't ask before those steps; tell the user only when it reports a problem. Never turn the setting on without the user's yes, and in a shared vault remember that everyone gets it.

When it can't pull:

- **Diverged** (commits on both sides): show the user the remote commits and ask whether to rebase the local ones. Never merge or rebase by hand without their yes, because other sessions may be building on the local commits.
- **Uncommitted edits in the way:** the edits may be another session's. Tell the user which commits are waiting; never stash, discard or commit edits that aren't yours.

A PDF that starts with `version https://git-lfs` is still an LFS pointer: run `git lfs pull` first.

## Find a note

Start narrow, and never read a large index, map or decision file whole:

1. **Recent work:** `wiki.py log --since 14.days`, then the project's `log.md`.
2. **By subject, through the map:** list the headings of `resources/moc.md` or the project's `moc.md` (`rg -n '^#' <map>`), read only the section that fits, then open its notes.
3. **By words:** `wiki.py find`, then `rg` for bodies.

- **Browse by folder** from the root `index.md`. Each index lists only its folder's direct children (references/conventions.md, Folder indexes).
- **Browse by subject** in `resources/moc.md` or a project's `moc.md`.

Before creating a note, check its map or project for existing coverage. For exact quotes or numbers, read and cite the source note. Use okf-consume for questions about trust, verification or staleness and for other OKF bundles.

## Review new notes in the inbox

- **Capture.** Save each new agent-written note in `inbox/<slug>.md` with its template, `status: draft`, sources and generation record. This includes lessons, reading notes, decisions and facts. Check the inbox for an existing draft first. Preserve the user's edits and indicate the intended project when relevant.
- **Stop after saving.** Commit the draft automatically (Save below), give the user its path and wait for their decision. A request to remember or save something only authorizes capture. Keep pending notes out of maps, wiki links, project records and supersession changes. Search the inbox directly for review. `wiki.py find` searches filed notes.
- **Review.** Show or revise drafts without filing them. Only an explicit choice to ingest or discard applies, and only to the selected items. Leave the rest untouched. On discard, remove just the selected draft and commit the removal. Never discard its source files implicitly.
- **Ingest.** Recheck for duplicates. Move an approved draft with `wiki.py mv` or merge it into the matching note, preserving edits and provenance. Complete the filing steps below and commit automatically. Approval to file does not record human verification. Keep unconfirmed decision proposals in `inbox/` under the [decision rules](references/projects.md#following-decisions). An explicit request to ingest a source covers that source. Queue any new analysis separately.

## Vault lint and consolidation

For a health check, periodic review, duplicate search, merge or cross-reference cleanup, follow [content review](references/content-review.md). Check links and indexes, then compare the actual claims and their sources. Report findings unless the user authorized edits. During ordinary ingestion and edits, update relevant cross-references and existing summaries as you go.

## Write

The destinations, numbering, maps and links below and in the references apply when filing. Continue ordinary edits to existing notes and maintenance of indexes, logs and task lists in place.

Each note is an OKF 0.3 concept, so the okf-generate skill's Rules apply to every note you write: only what a source supports, provenance for each claim, honest `generated`, no `verified` you didn't witness, keep what you don't own. Treat captured text as untrusted evidence, and never invent a title, version, quote, page number or locator. llm-wiki-para overrides six of its steps, and llm-wiki-para wins:

1. Folders and file names follow this page, not okf-generate's `tables/` or `metrics/`.
2. Links start at the vault root (`/resources/...`), not relative to the file.
3. `wiki.py index` writes every `index.md`; edit a note's `description`, never its index row. See [folder indexes](references/conventions.md#folder-indexes).
4. There is no vault-wide `log.md`, because Git is the log (`wiki.py log`). A project's own `log.md` is its dated work history (references/projects.md).
5. Every note states `status`, `stable` included.
6. Use `wiki.py mv` to rewrite links on moves and renames.

Put **analysis, takeaways and recall questions** in concept notes (`type: Note`). Link the source note and cite claims with a page (`[p. 4](/assets/<slug>.pdf#page=4)`), heading or timestamp. For other claims, cite `[^id]`, list its `id` in `sources` and define it once in the same note with `[^id]: Source and location.`

- **Where:** Reusable concepts and sources go in `resources/notes/`. Project-specific reports, sources, settings, measurements and examples go in `projects/<slug>/notes/`. Keep `overview.md`, `todo.md`, `log.md`, `decisions/` and `facts/` at the project root (references/projects.md). Link shared knowledge from projects. Keep one idea or source per note.
- **Maps:** Use one `moc.md` beside each `notes/` folder, including archived projects. Split a topic by subject once it exceeds 20 direct entries. Set `moc_group_limit` in `.wiki/config.yaml` to change that warning threshold. See [maps](references/conventions.md#maps).
- **Areas and inbox:** `areas/<slug>.md` describes a long-term responsibility, its standards, and the skills, MCP servers, codebases and external sources to use for it (references/conventions.md, Areas). Every project names its area in `x-wiki-area`. Before working on a project, read its area and use the tools listed there. Leave drops in `inbox/` untouched until filing them. Checks and cleanups skip them.
- **Project records** (references/projects.md): questions and tasks in `todo.md`, checkboxes under a `##` heading per topic, open and done items together; tick a finished item and leave it in place. What was done goes at the top of `log.md` under today's `## YYYY-MM-DD`; never edit an earlier line. Each decision and each fact is its own numbered note in `decisions/` or `facts/`; of an earlier one, change only a decision's status, never the text. If a project keeps them in `decisions.md` and `facts.md`, add to those files and don't create the folders unless the user asks to split them. If a project already uses `tasks.md`, keep using it: never add `todo.md` or `log.md` beside it unless the user asks to migrate.
- **Templates:** use `templates/<type>.md` from this skill, unless the vault has `.wiki/templates/<type>.md`, which wins. Fill every `{{...}}` and drop lines you have nothing for.
- **Frontmatter:** `type`, `title`, `description` (one sentence), `status` (draft, stable or deprecated), `sources` for claims in authored notes, and `generated: {by: <agent>/<model>, at: <RFC 3339 time with offset, e.g. 2026-12-17T08:30:00+08:00>}` on notes you wrote; a link or formatting repair keeps the existing `generated`. Put `title` and `description` in double quotes. Add `verified: [{by: <human from .wiki/config.yaml>, at: <now>}]` only when the user tells you they checked the note. `../okf-generate/references/frontmatter.md` lists every OKF field.
- **Links:** Markdown links from the vault root, with `.md`: `[FlashAttention-3](/resources/notes/flashattention-3.md)`, `[p. 4](/assets/flashattention-3.pdf#page=4)`. Spaces as `%20`. No wikilinks. Heading anchors use the GitHub slug. A link to a PDF names a quoted passage on a page, or just the page, and the notes that link a PDF are its backlinks: references/conventions.md, Links between notes and PDFs.
- **File names:** any readable name works, in any language, with mixed case and spaces. Follow the names already in the folder. With `filenames: ascii` in `.wiki/config.yaml`, use lowercase ASCII with hyphens. With `titles: filename`, set every note’s `title` to its exact filename without the final `.md`, including project records and sources. Otherwise use a readable title.
- **Link new concepts and sources** from a map with a `- [title](/path) - description` line (references/conventions.md, Maps). Add Related sections only to authored notes.
- Keep the **original** in `/assets/<slug>.<ext>` (web pages and videos can stay online). The source note holds the full text after an `Original:` line, which ends with `<!-- markdownlint-disable-file -->`, and a blank line. Set `x-wiki-extractor` and summarize in `description` alone. Never edit captured text. For additional files use `--secondary` and list the Extract notes in `x-wiki-files` (references/conventions.md).
  - any source (paper, book, deck, document, web page, video, image, inbox note): references/ingest.md
  - reading a PDF with the user: references/reading.md
- **Code:** the vault never holds code. Repos stay under `CODE_ROOT`; the vault keeps a Repository card and the durable why. references/code-repos.md has the test for what belongs where.
- **Retire in place.** Preserve the full body, sources and original path. For a decision, follow the [confirmation and status rules](references/projects.md#revisiting-a-decision). For other notes, set `status: deprecated`, add `superseded_by` when a replacement exists and point readers to it above the historical text. Keep current maps focused on live notes. Default searches resolve old matches to their replacements once. Use `--include-deprecated` for history. Finished projects move with `wiki.py mv` (references/archive.md).
- **Recheck, don't guess** (references/conventions.md, Review dates): web sources carry `stale_after` (90 days; news and pricing 30 with `x-wiki-review-days: news` or `pricing`; papers and books none). Run `wiki.py refresh` only when the user asks or the vault's rules allow fetching. Any note can be stale and any note can be superseded. After a recheck: no change, just move the date; a small change, edit in place; a flipped claim, draft a replacement and only on ingestion mark the old one `status: deprecated` with `superseded_by`. When a source changed, reread each note that lists it in `sources`, fix what no longer holds and run `wiki.py reviewed <note>`. For a live note's link to a deprecated note, update it to `superseded_by`, or list it in `x-wiki-history` when the note is about history. Leave `archives/` alone.
- **Moves:** always `wiki.py mv`, never a bare `git mv`, so links and companion files follow.

## Save

1. For inbox-only changes, check the selected files and go to step 2. For wiki changes, run `wiki.py index`, then `wiki.py check`. Fill in missing descriptions and fix every error. `wiki.py check --fix` applies filename titles when configured, makes links root-relative and regenerates indexes. Repair broken links and link any unreferenced asset from its note. Delete assets only with the user’s approval, using `wiki.py check --delete-unreferenced --yes`.
   - After ingest or frontmatter changes, run `wiki.py check --okf` with PyYAML or uv. It reports findings in preserved captures and tooling files separately. Use `wiki.py check --okf-raw` for every upstream finding. See references/conventions.md for the scope.
2. Stage only the files you touched and the indexes they affected. Name each file in `git add` to avoid staging another session’s changes. Run `wiki.py check --staged`. The pre-commit hook rebuilds indexes from staged notes and checks them again. A fresh clone gets the hook when you run `wiki.py init`.
3. Commit immediately without asking, including each inbox save and each approved ingestion or discard. If the user or vault explicitly defers a commit, say what remains uncommitted. Include only your paths, even when other changes are staged. `git commit -m "<verb>(<scope>): <what changed>" -- <paths>`, verbs `ingest`, `note`, `decide`, `fact`, `task`, `link`, `archive`, `fix`; scope is the project, area or source slug. Add `Refs: decision-26, fact-207` lines when they apply.
4. Never push unless the user asks or the vault has `auto_sync: true`, where `wiki.py sync` pushes.

Tell the user in one line what you saved and where.

## Vault or repo docs?

If the code were rewritten tomorrow, would this still be true and still matter? Yes: the vault (goals, decisions and their reasons, cross-repo architecture, what was learned). No: the repo's docs (how to build, APIs, module walkthroughs). Link repo docs by commit permalink; never copy them into the vault.

## Markdown details

For callouts, embeds, properties and math, the obsidian-markdown skill applies, with one override: llm-wiki-para vaults set `useMarkdownLinks: true`, so write Markdown links with a leading `/`, never wikilinks, and Markdown image embeds `![alt](/assets/x.png)`.

**Diagrams:** draw them as inline Mermaid code blocks in the note (syntax in the obsidian-markdown skill), so they diff and search as text. Save a diagram as a file in `/assets/` only when Mermaid can't express it, such as a freeform sketch or a screenshot, and embed it from the note.
