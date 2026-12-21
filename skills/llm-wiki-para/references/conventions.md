# Conventions

## Layout

```text
~/vaults/<name>/
  index.md            OKF frontmatter and the generated catalog of all typed Markdown files.
  AGENTS.md           vault rules, read by every agent (Claude Code 2.1.277+ reads it when there is no CLAUDE.md)
  inbox/              drops waiting to be ingested (no type needed)
  assets/             every attachment, flat: pasted images, each source's original named after its note (Git LFS)
  daily/              YYYY-MM-DD.md (llm-wiki-para-daily extension)
  projects/<slug>/    overview.md, tasks.md, decisions.md, facts.md, moc.md
    notes/            project-specific reports, sources and supporting notes
  areas/<slug>.md     one note per responsibility
  resources/moc.md    shared map of content (type: MOC)
  resources/notes/    concepts and full-text source notes (<slug>.md), flat
                      secondary extracts only for additional files (<asset file>.md)
  archives/<slug>/    finished projects and retired areas
  .wiki/              kb.yaml, pdf-annotations/ (a PDF viewer's highlights, keyed by hash), templates/ overrides, clipper/, cache/ (gitignored downloads)
  .obsidian/app.json  link and attachment settings that Obsidian and other editors read
```

## Catalog and folder indexes

Run `kb.py index` from the vault root. It keeps the root `index.md` frontmatter, including `okf_version`, `title`, `description` and `license`, and replaces the entire body. Before the first run on an older vault, move any introduction or setup instructions you want to keep to `README.md`.

Every Markdown file in the bundle with a nonempty string `type` gets one row, including secondary extracts, project notes, daily notes, archived files and typed inbox entries. The scanner skips dot paths, symlinks and files without a type. Sort siblings by Unicode name. Each folder gets a heading with its own name and a trailing slash. Start at `##` and nest one level per subfolder, even when a parent has no typed files. For paths deeper than five folders, combine the remaining names at Markdown’s heading limit of `######`. `## ./` groups files directly at the root. The link label drops only the final `.md`. The description comes from the file’s frontmatter.

```markdown
## projects/

### study/

- [moc](/projects/study/moc.md) - Study topics and evidence.
- [overview](/projects/study/overview.md) - Goals and current progress.

#### notes/

- [trial](/projects/study/notes/trial.md) - Results of the first trial.
```

### Which folders get an index?

A list of notes earns its place by showing descriptions in one view. A page that only repeats the folders visible in the file explorer adds another step. The rule depends on what the folder contains, so a collection keeps its index as it grows from one note to ten.

| Folder or page | Behavior |
| --- | --- |
| Vault root | Always keep the complete OKF catalog, including the contents of folders without indexes. |
| `projects/` | Keep the project directory. Each project links to its own index and gets its description from `overview.md`. |
| Active and archived project roots | Keep the local entry point for the overview, map, logs and any indexed subfolders. |
| `notes/`, `areas/`, `daily/` and other collections | List direct typed notes, even a single one. Secondary extracts appear separately only in the root catalog. |
| `resources/` with only `moc.md` and subfolders | Open the map directly. Use `resources/notes/index.md` for the generated list. |
| Empty folders or containers such as `archives/` holding only project folders | Omit the intermediate listing. The nested headings in the root catalog still lead to every project. |
| `inbox/` and `assets/` | Leave the folder without a generated listing. |

An explicit link from an authored page keeps a folder index available. The generator drops an obsolete listing only when it recognizes the generated format. A list consisting entirely of headings and local link rows can look generated. Put custom introductions in a separate page and keep topic order in the map.

Folder indexes use display titles. They group entries by map topic in `notes/` and by type elsewhere. Maps and indexes start with their first section, without an H1 or a generated comment. The root catalog and maps keep their title in frontmatter.

`kb.py index --check` reports stale indexes and marks obsolete generated listings with `(remove)` without changing files. Running `kb.py index` applies both updates and removals. `kb.py check` also flags them, and `kb.py check --fix` regenerates them. The pre-commit hook builds from staged files and preserves unstaged edits to indexes. Only authored links count toward the orphan check, since a generated catalog includes every note automatically.

## Frontmatter

| Key | Value |
| --- | --- |
| `type` | Note, MOC, Project, Area, Paper, Book, Article, Talk, Repository, Daily, Report, Tasks, Decisions, Facts, Extract |
| `title` | readable name by default, exact filename without the final `.md` when `titles: filename` is set |
| `description` | one sentence; index lines, maps and `kb.py find` show it |
| `status` | draft, stable or deprecated (old seed-to-evergreen scales go in `x-kb-maturity`) |
| `superseded_by` | `/path/to/newer.md` when deprecated |
| `generated` | `{by: <agent>/<model>, at: <RFC 3339 time with offset>}` on agent-written notes, e.g. `codex/<model>` |
| `resource` | canonical URL of the source or repo. Replace the generated `/assets/<file>` placeholder when a URL is available. On a secondary Extract use its asset path or URL. |
| `authors`, `published` | author list and publication date |
| `x-kb-sha256`, `x-kb-pages` | hash of the original file and page count when known |
| `x-kb-extractor` | tool that captured the text, on every source and secondary extract |
| `x-kb-files` | additional files, each with its Extract note path, original file SHA-256 and role |

Keys of llm-wiki-para's own start with `x-kb-`. Keep every key you didn't add; change only the ones you mean to.

## Sources

A Paper, Book, Article or Talk is its own full-text extract. Its `description` is the one-sentence summary. After frontmatter, write `Original: [<file or site>](/assets/<file> or URL) <!-- markdownlint-disable-file -->`, a blank line and the unedited output. The comment keeps markdownlint off the captured text, which nobody may fix. `check --fix` leaves captured text alone. `mv` can update frontmatter and the original link. `extract --force` replaces the entire note, so preserve any completed metadata before rebuilding.

For a second file run `kb.py extract /assets/<slug>-2.pdf --secondary`. This writes `resources/notes/<slug>-2.pdf.md` (`type: Extract`, templates/extract.md). Add the printed line to the source note's frontmatter, for example

```yaml
x-kb-files:
  - { file: /resources/notes/example-2.pdf.md, sha256: <hash of example-2.pdf>, role: extract }
```

## Reading the OKF report

`kb.py check --okf` runs the bundled validator unchanged. It reports the following expected findings separately by code.

- W120 on root tooling files such as `README.md` and `AGENTS.md`, and Markdown assets.
- W108 for footnotes and W115 for links in preserved source text. This exception begins **after** the opening `Original:` line ending in `<!-- markdownlint-disable-file -->` on an Extract or a note with `x-kb-extractor`.

Errors, inbox findings, source metadata and the original link itself stay in the report. Use `kb.py check --okf-raw` to inspect the complete upstream report.

## Maps

Keep one `moc.md` (`type: MOC`) in `resources/` and in each project, active or archived. A map and its `notes/` folder are siblings. Open the map in Outline to browse the collection. Keep the name in frontmatter. Start with `##` for each subject and use deeper headings for subtopics. Link to a subject with a heading anchor such as `/resources/moc.md#rpc`.

```markdown
## Kubernetes

### Networking

- [Service discovery](/resources/notes/service-discovery.md) - How services get DNS names.

### Control plane

- [Scheduling](/resources/notes/scheduling.md) - How the scheduler chooses a node.
```

Link each supporting note from its map. Start a list item with the note link and follow it with a short description. Group notes by what they explain, even when their file types differ. A project map may also link the overview, logs and relevant shared knowledge. Notes need no list of maps in their frontmatter.

`kb.py check` warns when a section exceeds **20 direct entries**. Set `moc_group_limit: 30` in `.wiki/kb.yaml` to allow 30. Only a list item starting with a link into the sibling `notes/` counts. Links in descriptions, fenced examples and child sections do not count toward the parent. Each child has its own limit. Split an oversized section into named subtopics and keep each entry with the subject it explains. The checker reports a heading and count and leaves the editorial choice to you.

`kb.py index` builds `notes/index.md` from the map’s subject and entry order. When a note appears more than once, its first subject wins. Unlisted notes are still discoverable under `Unmapped`. A deprecated note follows its named replacement if mapped and otherwise appears under `Deprecated`. Keep every note’s OKF type intact.

When consolidating older maps, preserve descriptions, related links, open questions and source citations. Redirect incoming links to the appropriate heading. Confirm every destination before retiring the old files. `init` adds missing files and leaves existing maps alone.

## Links

- `[text](/path/from/vault/root.md)`: leading `/`, `.md` extension, spaces as `%20`. GitHub, Obsidian, VS Code and OKF all resolve it the same way.
- Headings: `/path.md#github-slug` (lowercase, punctuation dropped, spaces to hyphens).
- PDF locations: `/assets/<slug>.pdf#page=N`, with the quoted passage when you have one (Links between notes and PDFs).
- Images: `![alt](/assets/<slug>-fig2.png)`. Obsidian (and editors that read its settings) save a pasted image straight to `/assets/` (`attachmentFolderPath: assets`). A source's files are named after its note's slug; a project's files start with the project slug (`/assets/home-lab-network.png`), because `/assets/` is shared by the whole vault. Git LFS stores every file in `/assets/`; clips, transcripts and other full text live in source notes in the relevant `notes/` folder, plain Git. `kb.py check` warns about a file there that nothing links to: link it from its note or delete it.
- No wikilinks, not even in frontmatter. Properties hold values and links go in the body: `x-kb-area` is the area's title (`x-kb-area: Health`). Only file references stay paths (`resource`, `superseded_by`, `sources[].resource`, `x-kb-files[].file`).
- `kb.py check --fix` turns a link without the leading `/` (as Obsidian writes it) into the root-relative form.

## Links between notes and PDFs

A note links to a place in a PDF with an ordinary Markdown link whose fragment names the place. The notes are the only record: no file stores the links in the other direction.

**Forward links** (note to PDF). The fragment uses the `page` parameter of RFC 8118, the `application/pdf` media type, and the text directive of the WICG Text Fragments spec. Link the passage whenever you quote or point at specific words, and fall back to the page alone when there is nothing to quote, such as a figure:

- A passage, the main form: `#page=7:~:text=<start>,<end>`, which matches from the first words of the passage to its last, or `#page=7:~:text=<quote>` for a quote of a few words. `<prefix>-,` before and `,-<suffix>` after pick one of several matches. The directive follows the fragment directly, with no second `#`.
- A page, the fallback: `[p. 7](/assets/<slug>.pdf#page=7)`. `page` is the 1-based index of the page in the file, not the printed page number (books: `x-kb-page-offset`).
- In a passage, percent-encode `%`, `-`, `,`, `&` and `~` (the directive's own markers), whitespace (one space between words, as `%20`), and `#`, `(`, `)`, `<`, `>`, `|`, `\` and the backtick (Markdown link syntax). Leave other characters as they are, so Chinese text stays readable: `#page=4:~:text=多头注意力`.

To read a link, split its fragment at the first `:~:`: the part before is the PDF location, the rest is the passage. A reader that skips this step takes the passage as part of the page number.

**Backlinks** (PDF to notes). A backlink is any forward link read from the other end, so every viewer or agent finds the same ones:

- Notes that cite a PDF: `rg -n -F '/assets/<slug>.pdf' --glob '*.md' .` from the vault root. Notes that cite page 7: `rg -n '/assets/<slug>\.pdf#page=7([^0-9]|$)' --glob '*.md' .`.
- To make a highlight reachable from its notes, link its passage from a concept note. A highlight that only a viewer keeps in `.wiki/pdf-annotations/` has no link to a note, and llm-wiki-para never reads that folder.
- `kb.py mv` rewrites the path of every such link and keeps the fragment, so a renamed PDF keeps its backlinks. `kb.py check` reports a link to a PDF that doesn't exist; it doesn't check that a page or passage exists.

## Commits

`<verb>(<scope>): <what changed, in plain words>`, optional `Refs:` lines.

| Verb | For |
| --- | --- |
| ingest | a new source note and its original |
| note | a new or changed concept note or map |
| decide | a decision record |
| fact | a project's findings |
| task | tasks added or ticked |
| link | maps, Related sections, link fixes |
| archive | moving a project or area to archives/ |
| fix | check errors, typos, metadata |

`kb.py log projects/<slug>` and `git log --grep '(<slug>)'` then show a project's history. Never push unless asked.
