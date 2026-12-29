# Conventions

## Layout

```text
<VAULT_ROOT>/<name>/
  index.md            OKF frontmatter and links to top-level folders and typed notes.
  AGENTS.md           vault rules, read by every agent (Claude Code 2.1.277+ reads it when there is no CLAUDE.md)
  inbox/              notes, clips and files the user put here (no type needed)
  assets/             every attachment, flat: pasted images, each source's original named after its note (Git LFS)
  daily/              YYYY-MM-DD.md (llm-wiki-para-daily extension)
  projects/<slug>/    overview.md, todo.md, log.md, moc.md, decisions/, facts/
    notes/            project-specific reports, sources and supporting notes
  areas/<slug>.md     one note per responsibility
  resources/moc.md    shared map of content (type: MOC)
  resources/notes/    concepts and full-text source notes (<slug>.md), flat
                      secondary extracts only for additional files (<asset file>.md)
  archives/<slug>/    finished projects and retired areas
  .wiki/              config.yaml, pdf-annotations/ (a PDF viewer's highlights, keyed by hash), templates/ overrides, clipper/, cache/ (gitignored downloads)
  .obsidian/app.json  link and attachment settings that Obsidian and other editors read
```

## Folder indexes

Run `wiki.py index` at the vault root. A folder gets an `index.md` and a row in its parent when at least one Markdown file in that folder or any descendant has a nonempty string `type` and is eligible for listing. Maps (`MOC`) and extracts (`Extract`) count. Skip untyped files, `index.md`, `log.md`, dot paths, symlinks, `assets/`, `inbox/` and anything Git ignores.

Include deprecated notes in every folder index, even when all its notes are deprecated. A retired note still participates in link checks. Keep the original body and source metadata in place and link its replacement from the top. Do not change a captured original or a historical record.

`wiki.py find` matches the old name, description and optionally body, follows `superseded_by` within that vault, and returns each replacement once before applying the limit. It skips retired notes without a usable replacement, including cycles. The type filter applies to the result. Use `--include-deprecated` for original hits. Exact `--key` and `--file` duplicate checks always show the matching source. Retired hits carry a label. To filter a search in Obsidian, add `-[status:deprecated]`.

Each index lists only **direct children**. The root index always keeps the bundle’s OKF header, including `okf_version`, `title`, `description`, `license` and any other fields. Lower indexes have no frontmatter (OKF §8.1, E004).

List subfolders first in name order as bare links. Group direct notes by frontmatter `status` under `## stable`, `## draft` and `## deprecated`, in that order. Keep the heading even for a single group and omit empty groups. A folder with only subfolders has no headings. This rule applies in archives and to numbered records too.

Notes with a missing or invalid status remain visible under `## unknown` just before deprecated notes. The heading is a display fallback. Never set a note’s `status` to `unknown`. Run `wiki.py check` to locate the affected notes and correct their frontmatter.

Within each group, sort by ascending filename after Unicode NFC normalization. Sort numbered decisions and facts by descending number instead. Use the filename without its final `.md` as the link label and follow it with the note’s one-sentence `description`. Daily notes, maps and extracts follow the same rules.

For example, `projects/study/index.md` might list a retired task tracker after its current project notes.

```markdown
- [notes/](/projects/study/notes/index.md)

## stable

- [overview](/projects/study/overview.md) - Goals and current progress.

## draft

- [moc](/projects/study/moc.md) - Questions and evidence grouped by subject.

## deprecated

- [tasks](/projects/study/tasks.md) - Original task tracker.
```

The report `projects/study/notes/trial.md` appears only in `projects/study/notes/index.md`. An extract named `trial.pdf.md` has the link label `trial.pdf`.

### Folder rows

A folder row is only the folder’s name and link, with no description. A lower index has no frontmatter, so a folder has no description of its own to show. To say what a folder holds, write it in a note in that folder, such as its `overview.md` or `moc.md`.

- Regeneration rebuilds every row from the folder tree, so a sentence typed after a folder link is dropped.
- Use `wiki.py mv` to rename or move a folder, so that links into it are rewritten.
- Changing a note’s description updates only its own folder’s index, even deep in the tree. When the last eligible note leaves a branch, the generator removes its obsolete indexes and parent rows. It stops at the first ancestor with listed content or at the root. The pre-commit hook reads the staged snapshot.

`wiki.py index --check` previews changes and removals without writing. `wiki.py index` and `wiki.py check --fix` rebuild listings and prune obsolete generated indexes. They preserve handwritten prose in lower indexes. Both `wiki.py index --check` and `wiki.py check` flag those pages for review. A page made entirely of headings and local link rows can look generated. Keep custom prose in a note and use maps for curated navigation. Only authored links count toward the orphan check.

### Migrating the recursive catalog from PR #5

The [folder rule in issue #6](https://github.com/t04dJ14n9/llm-wiki-para/issues/6) also applies when upgrading from [PR #5](https://github.com/t04dJ14n9/llm-wiki-para/pull/5) or an earlier layout with indexes in empty folders.

1. Keep any root introduction in `README.md`. Move handwritten material out of lower indexes and keep a copy until reviewed. Redirect links to former index headings or retiring indexes to the relevant file or map topic.
2. Run `wiki.py index --check` and review the planned additions, changes and removals. Then run `wiki.py index`. It rebuilds the root listing, restores intermediate indexes leading to typed notes and drops any sentence after a folder link. Move a folder sentence you want to keep into a note in that folder first.
3. Run `wiki.py check` and review the changes. Then run `wiki.py index --check` and `wiki.py check --okf`. Search across folders with `wiki.py find <words>` for filenames, titles and descriptions or `rg` for text.

## Frontmatter

| Key | Value |
| --- | --- |
| `type` | Note, MOC, Project, Area, Paper, Book, Article, Talk, Repository, Daily, Report, Todo, Decisions, Decision, Facts, Extract |
| `title` | readable name by default, exact filename without the final `.md` when `titles: filename` is set |
| `description` | one sentence; index lines, maps and `wiki.py find` show it |
| `status` | draft, stable or deprecated (old seed-to-evergreen scales go in `x-wiki-maturity`) |
| `superseded_by` | `/path/to/newer.md` when deprecated |
| `generated` | `{by: <agent>/<model>, at: <RFC 3339 time with offset>}` on agent-written notes, e.g. `codex/<model>` |
| `resource` | canonical URL of the source or repo (`p4://<server host>/<depot path>` for Perforce). Replace the generated `/assets/<file>` placeholder when a URL is available. On a secondary Extract use its asset path or URL. |
| `authors`, `published` | author list and publication date |
| `x-wiki-sha256`, `x-wiki-pages` | hash of the original file and page count when known |
| `x-wiki-extractor` | tool that captured the text, on every source and secondary extract |
| `x-wiki-files` | additional files, each with its Extract note path, original file SHA-256 and role |
| `stale_after` | date after which the note should be checked again (OKF 5.5), on any note. `wiki.py refresh` sets it on web sources; set it to today to recheck one early |
| `x-wiki-review-days` | days between checks of this note, `news` or `pricing` (uses `review_days_short`, default 30), or `never`; overrides the default for the kind of source |
| `x-wiki-text-sha256`, `x-wiki-checked`, `x-wiki-changed` | written by `wiki.py refresh`: hash of the page's text, date of the last check, time the note last changed |
| `x-wiki-reviewed` | time the note was last reread against its sources (`wiki.py reviewed`) |
| `x-wiki-history` | deprecated notes this note links to on purpose, as history, so `wiki.py check` doesn't warn: `[/path/old.md]` |

Keys of llm-wiki-para's own start with `x-wiki-`. Keep every key you didn't add; change only the ones you mean to.

## Sources

A Paper, Book, Article or Talk is its own full-text extract. Its `description` is the one-sentence summary. After frontmatter, write `Original: [<file or site>](/assets/<file> or URL) <!-- markdownlint-disable-file -->`, a blank line and the unedited output. The comment keeps markdownlint off the captured text, which nobody may fix. `check --fix` leaves captured text alone. `mv` can update frontmatter and the original link. `extract --force` replaces the entire note, so preserve any completed metadata before rebuilding.

For a second file run `wiki.py extract /assets/<slug>-2.pdf --secondary`. This writes `resources/notes/<slug>-2.pdf.md` (`type: Extract`, templates/extract.md). Add the printed line to the source note's frontmatter, for example

```yaml
x-wiki-files:
  - { file: /resources/notes/example-2.pdf.md, sha256: <hash of example-2.pdf>, role: extract }
```

## Areas

`areas/<name>.md` describes one lasting responsibility and what an agent needs to work on it. Template: area.md.

- **Scope:** what the area is responsible for, and what belongs to another area.
- **Standards:** what good looks like, with a way to check it.
- **Tools and sources:** the skills, MCP servers, codebases and external sources to use, each with what it is for. Link a codebase's Repository card and a tool's how-to note instead of copying them. Say how to get access, and never write a password, token or key. List what really is available: check a skill or server name before adding it.
- **Projects** name their area in `x-wiki-area` and link it in Related, so an area doesn't list its projects by hand. `wiki.py check` warns when a project in a vault with areas names none.

## Review dates

Any note can say when it should be checked again in `stale_after` (OKF 5.5). Stale means check again, not wrong. Nothing here depends on a note's type, only on how notes are related. The default interval depends on the kind of source:

- Papers and books: no date.
- Web pages, documents and video pages (an Article or Talk with an `http(s)` `resource`): `review_days` after the capture or last check. `review_days` is in `.wiki/config.yaml` and defaults to 90.
- News and pricing pages: add `x-wiki-review-days: news` or `x-wiki-review-days: pricing`, which uses `review_days_short` (default 30).
- Any note: `x-wiki-review-days` as a number of days, or `never`, overrides the default.

What `wiki.py check` reports:

- Stale notes are listed apart, as `due` lines after the warnings, like a review queue. They are not errors and never block a commit.
- A "needs review" warning on any note whose `sources` names a note that changed after the note's last review. The last review is the latest of `x-wiki-reviewed`, `generated.at` and `verified`. The warning is computed each time, never stored as a status. Reread the note against the source, fix it if needed, then run `wiki.py reviewed <note>`. A plain body link is not a dependency, so it never triggers this warning.
- A warning on a live note that links to a deprecated note, or names it in `sources`, with the old note's `superseded_by`. This covers links to superseded decision and fact records too. Update the link, or keep it and list the old note in `x-wiki-history` when the note is about history.
- A link to a stale note gives no warning, since stale isn't wrong.
- Notes under `archives/` are not kept up to date, so they are never due and never warned. Decision and fact records may cite deprecated notes, since their text stays as written. A project's `log.md` has no frontmatter and isn't a note, so it is never warned.

How to recheck:

- `wiki.py refresh` fetches each due source, compares the page's text (not its HTML) with the hash recorded last time and moves `stale_after` forward. It never rewrites captured text. When the text changed, it sets `x-wiki-changed` and lists the notes that name the source in `sources`. A fetch that fails changes nothing, so the source stays stale. `refresh` is the only command that uses the network; `check` and the pre-commit hook stay offline.
- A note without a URL, of any type, is checked by hand: reread it, then run `wiki.py refresh <note> --changed` or `--unchanged` to record the outcome. `--changed` sets `x-wiki-changed` like a changed page does.
- To recheck a note early, set its `stale_after` to today.

If a source calls a project decision into question, [discuss it with the user](projects.md#revisiting-a-decision). Keep the decision in force until the user explicitly confirms the change.

For other notes, choose the appropriate action after a recheck.

1. **Nothing changed:** `refresh` (or `refresh --unchanged`) has already moved `stale_after`. Nothing else to do.
2. **A small change** that leaves the note's claims standing, such as a new version number: edit the note in place. Git keeps the old text. For a captured page or transcript, re-capture it in place (references/ingest.md), never edit captured text by hand.
3. **The claim flipped:** write a new note, then retire the old one with `status: deprecated` and `superseded_by` set to the new note. Live notes that still link to the old one get the warning above; update each. For a captured source, the new note is a new capture. For a fact, write a new fact that links to the original without changing its text (references/projects.md).

After 2 or 3, when the note is a source, reread the notes that list it in `sources` and run `wiki.py reviewed` on each.

## Reading the OKF report

`wiki.py check --okf` runs the bundled validator unchanged. It reports the following expected findings separately by code.

- W120 on root tooling files such as `README.md` and `AGENTS.md`, and Markdown assets.
- W108 for footnotes and W115 for links in preserved source text. This exception begins **after** the opening `Original:` line ending in `<!-- markdownlint-disable-file -->` on an Extract or a note with `x-wiki-extractor`.

Errors, inbox findings, source metadata and the original link itself stay in the report. Use `wiki.py check --okf-raw` to inspect the complete upstream report.

## Maps

Keep one `moc.md` (`type: MOC`) in `resources/` and in each project, active or archived. A map and its `notes/` folder are siblings. Open the map in Outline to browse the collection. Keep the name in frontmatter. Start with `##` for each subject and use deeper headings for subtopics. Link to a subject with a heading anchor such as `/resources/moc.md#rpc`.

```markdown
## Kubernetes

### Networking

- [Service discovery](/resources/notes/service-discovery.md) - How services get DNS names.

### Control plane

- [Scheduling](/resources/notes/scheduling.md) - How the scheduler chooses a node.
```

Link each supporting note from its map. Start a list item with the note link and follow it with a short description. Group notes by what they explain, even when their file types differ. A project map may also link the overview, its records and relevant shared knowledge. Notes need no list of maps in their frontmatter.

`wiki.py check` warns when a section exceeds **20 direct entries**. Set `moc_group_limit: 30` in `.wiki/config.yaml` to allow 30. Only a list item starting with a link into the sibling `notes/` counts. Links in descriptions, fenced examples and child sections do not count toward the parent. Each child has its own limit. Split an oversized section into named subtopics and keep each entry with the subject it explains. The checker reports a heading and count and leaves the editorial choice to you.

Keep topic headings and reading order in `moc.md`. A note may appear under several topics. Its folder index lists it once in its status group, even if it has no map entry.

When consolidating older maps, preserve descriptions, related links, open questions and source citations. Redirect incoming links to the appropriate heading. Confirm every destination before retiring the old files. `init` adds missing files and leaves existing maps alone.

## Links

- `[text](/path/from/vault/root.md)`: leading `/`, `.md` extension, spaces as `%20`. GitHub, Obsidian, VS Code and OKF all resolve it the same way.
- Headings: `/path.md#github-slug` (lowercase, punctuation dropped, spaces to hyphens).
- PDF locations: `/assets/<slug>.pdf#page=N`, with the quoted passage when you have one (Links between notes and PDFs).
- Images: `![alt](/assets/<slug>-fig2.png)`. Obsidian (and editors that read its settings) save a pasted image straight to `/assets/` (`attachmentFolderPath: assets`). A source's files are named after its note's slug; a project's files start with the project slug (`/assets/home-lab-network.png`), because `/assets/` is shared by the whole vault. Git LFS stores every file in `/assets/`; clips, transcripts and other full text live in source notes in the relevant `notes/` folder, plain Git. `wiki.py check` warns about a file there that nothing links to: link it from its note or delete it.
- No wikilinks, not even in frontmatter. Properties hold values and links go in the body: `x-wiki-area` is the area's title (`x-wiki-area: Health`). Only file references stay paths (`resource`, `superseded_by`, `sources[].resource`, `x-wiki-files[].file`).
- `wiki.py check --fix` turns a link without the leading `/` (as Obsidian writes it) into the root-relative form.

## Links between notes and PDFs

A note links to a place in a PDF with an ordinary Markdown link whose fragment names the place. The notes are the only record: no file stores the links in the other direction.

**Forward links** (note to PDF). The fragment uses the `page` parameter of RFC 8118, the `application/pdf` media type, and the text directive of the WICG Text Fragments spec. Link the passage whenever you quote or point at specific words, and fall back to the page alone when there is nothing to quote, such as a figure:

- A passage, the main form: `#page=7:~:text=<start>,<end>`, which matches from the first words of the passage to its last, or `#page=7:~:text=<quote>` for a quote of a few words. `<prefix>-,` before and `,-<suffix>` after pick one of several matches. The directive follows the fragment directly, with no second `#`.
- A page, the fallback: `[p. 7](/assets/<slug>.pdf#page=7)`. `page` is the 1-based index of the page in the file, not the printed page number (books: `x-wiki-page-offset`).
- In a passage, percent-encode `%`, `-`, `,`, `&` and `~` (the directive's own markers), whitespace (one space between words, as `%20`), and `#`, `(`, `)`, `<`, `>`, `|`, `\` and the backtick (Markdown link syntax). Leave other characters as they are, so Chinese text stays readable: `#page=4:~:text=多头注意力`.

To read a link, split its fragment at the first `:~:`: the part before is the PDF location, the rest is the passage. A reader that skips this step takes the passage as part of the page number.

**Backlinks** (PDF to notes). A backlink is any forward link read from the other end, so every viewer or agent finds the same ones:

- Notes that cite a PDF: `rg -n -F '/assets/<slug>.pdf' --glob '*.md' .` from the vault root. Notes that cite page 7: `rg -n '/assets/<slug>\.pdf#page=7([^0-9]|$)' --glob '*.md' .`.
- To make a highlight reachable from its notes, link its passage from a concept note. A highlight that only a viewer keeps in `.wiki/pdf-annotations/` has no link to a note, and llm-wiki-para never reads that folder.
- `wiki.py mv` rewrites the path of every such link and keeps the fragment, so a renamed PDF keeps its backlinks. `wiki.py check` reports a link to a PDF that doesn't exist; it doesn't check that a page or passage exists.

## Commits

`<verb>(<scope>): <what changed, in plain words>`, optional `Refs:` lines.

| Verb | For |
| --- | --- |
| ingest | a new source note and its original |
| note | a new or changed concept note or map |
| decide | a note in a project's decisions/ |
| fact | a project's findings |
| task | todo items added or ticked, log entries |
| link | maps, Related sections, link fixes |
| archive | moving a project or area to archives/ |
| fix | check errors, typos, metadata |

`wiki.py log projects/<slug>` and `git log --grep '(<slug>)'` then show a project's history. Never push unless asked, except through `wiki.py sync` in a vault with `auto_sync: true`.
