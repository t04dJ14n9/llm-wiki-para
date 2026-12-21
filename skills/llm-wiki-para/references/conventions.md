# Conventions

## Layout

```text
~/vaults/<name>/
  index.md            OKF root: okf_version "0.3", title, description, license. Generated list between kb:index markers.
  AGENTS.md           vault rules, read by every agent (Claude Code 2.1.277+ reads it when there is no CLAUDE.md)
  inbox/              drops waiting to be ingested (no type needed)
  assets/        every attachment, flat: pasted images, each source's original named after its note (Git LFS)
  daily/              YYYY-MM-DD.md (llm-wiki-para-daily extension)
  projects/<slug>/    overview.md, tasks.md, decisions.md, facts.md, reports
  areas/<slug>.md     one note per responsibility
  resources/mocs/     maps of content (type: MOC)
  resources/notes/    concepts and full-text source notes (<slug>.md), flat
                      secondary extracts only for additional files (<asset file>.md)
  archives/<slug>/    finished projects and retired areas
  .wiki/              kb.yaml, pdf-annotations/ (a PDF viewer's highlights, keyed by hash), templates/ overrides, clipper/, cache/ (gitignored downloads)
  .obsidian/app.json  link and attachment settings that Obsidian and other editors read
```

Every folder except `assets/` and `inbox/` has a generated `index.md`. Maps and indexes list the source note once and omit secondary extracts. Dot folders are outside the OKF bundle.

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

## Maps

A map (`type: MOC`) is `resources/mocs/<topic>-moc.md`. It links its notes with `- [title](/path) - description` lines; notes don't list their maps. Every note in `resources/notes/` is linked from at least one map. Group a map's core notes under H3 headings, link the maps next to it, and split it when its headings no longer fit on one screen. Link a new map from the root `index.md` text or from a related map.

## Links

- `[text](/path/from/vault/root.md)`: leading `/`, `.md` extension, spaces as `%20`. GitHub, Obsidian, VS Code and OKF all resolve it the same way.
- Headings: `/path.md#github-slug` (lowercase, punctuation dropped, spaces to hyphens).
- PDF locations: `/assets/<slug>.pdf#page=N`, with the quoted passage when you have one (Links between notes and PDFs).
- Images: `![alt](/assets/<slug>-fig2.png)`. Obsidian (and editors that read its settings) save a pasted image straight to `/assets/` (`attachmentFolderPath: assets`). A source's files are named after its note's slug; a project's files start with the project slug (`/assets/home-lab-network.png`), because `/assets/` is shared by the whole vault. Git LFS stores every file in `/assets/`; clips, transcripts and other full text live in source notes in `resources/notes/`, plain Git. `kb.py check` warns about a file there that nothing links to: link it from its note or delete it.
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
