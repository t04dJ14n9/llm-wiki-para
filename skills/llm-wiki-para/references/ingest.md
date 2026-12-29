# Ingest a source

Apply these steps only to material the user chose to ingest. Leave unselected inbox items untouched. Write your own notes and analysis directly in their final wiki folders.

The examples below use shared resources. For project-specific evidence, use `projects/<slug>/notes/` or `archives/<slug>/notes/` throughout. Pass `--project projects/<slug>` or `--project archives/<slug>` to each `extract` call, including secondary files.

Keep the original in `/assets/` (web pages and videos can stay online) and put the full text, unedited, after the `Original:` line in `resources/notes/<slug>.md`. What you take from it goes in concept notes.

| Source | Note type | Original | Full text from |
| --- | --- | --- | --- |
| Paper (PDF) | Paper | `/assets/<slug>.pdf` | `wiki.py extract` (pymupdf4llm) |
| Book (PDF or EPUB) | Book | `/assets/<slug>.pdf` or `.epub` | `wiki.py extract --type Book` (pymupdf4llm or pandoc) |
| Slide deck (PPTX or PDF) | Talk | `/assets/<slug>.pptx` or `.pdf` | `wiki.py extract` (python-pptx), or `--type Talk` for a PDF |
| Word document (DOCX) | Article | `/assets/<slug>.docx` | `wiki.py extract` (pandoc) |
| Web page | Article | the URL; `/assets/<slug>.html` only on request | the Web Clipper drop, or a fetch |
| YouTube or Bilibili video | Talk | the URL | subtitles (yt-dlp) or Whisper |
| Image | none | `/assets/<name>.png` | none: embedded from a note |
| Note written in Obsidian | its own type | none | none: the note is the content |
| Code repository | Repository | stays under `CODE_ROOT` | none: a card (code-repos.md) |

## The steps

1. **Duplicate check.** `wiki.py find --file <file>` for a file (it compares SHA-256), `wiki.py find --key <key>` for an arXiv id, DOI, ISBN or URL (any URL form of the same YouTube or Bilibili id matches). If either finds a note, open that note instead. Another edition of a book is its own source.
2. **File name.** Use a short readable title in the source's language, and the same stem for the note and its attachments. With `filenames: ascii`, use lowercase ASCII with hyphens (`flashattention-3`). With `titles: filename`, use the destination filename without the final `.md` as the title and omit `--title` when extracting. Otherwise use a readable title. A video id goes in `x-wiki-video-id`, never in the file name, because case matters there.
3. **Metadata from the source of record**, not from the extracted text: the arXiv API (`http://export.arxiv.org/api/query?id_list=<id>`) or Crossref (`https://api.crossref.org/works/<doi>`) for papers; the publisher or ISBN record for books; the page or the clip for web pages; the video page for talks.
4. **Place the original.** Move it from `inbox/` to `/assets/<slug>.<ext>` (moved, never copied): `git mv` if it was committed, plain `mv` if not. Nothing links to an inbox drop yet, so this is the one move that doesn't need `wiki.py mv`. A fetched file is written straight there. Git LFS takes every file in `/assets/`; `wiki.py hash <file>` prints its SHA-256.
5. **Write the source note.** `wiki.py extract /assets/<slug>.<ext> --title "<title>"` writes `resources/notes/<slug>.md` with the hash, the extractor, an `Original:` line ending in `<!-- markdownlint-disable-file -->`, a blank line and the extractor's output. Its type comes from the extension (`--type` overrides). Never edit that text. For a second file of the same source (a supplement, a recording's transcript), run `wiki.py extract /assets/<slug>-2.pdf --secondary` and add the printed entry under `x-wiki-files` (conventions.md). Web pages and videos are written by hand, below.
6. **Complete the frontmatter** from `templates/<type>.md`: `resource` (the canonical URL), `authors`, `published`, and the type's keys when known (`x-wiki-pages`, `x-wiki-isbn`, edition, `x-wiki-page-offset`, speakers, channel). Summarize the source in one sentence in `description`. Keep the generated hash, extractor and generation record.
7. **Link it** from a subject in the sibling `moc.md`. A project may link a reusable source directly in `resources/notes/`.
8. **Update related notes.** Find what the vault already says on the subject: its section in `moc.md`, then `wiki.py find <words>`. Read those notes against the source.
   - Where the source adds something, add it to the note with a citation. Create new concept notes directly in the appropriate `notes/` folder and link them from its map.
   - Where the source **contradicts** a note, never overwrite the old claim silently. If the source settles it, correct the note, cite the source and say what changed. If it doesn't, keep both claims in the note, each with its source and date, under a `> [!warning] Conflicting sources` callout.
   - Leave earlier entries in a project's log, decisions and facts alone. Add a new log entry or a new fact with its evidence in the project’s existing register. If a source contradicts a decision, show the user the conflict and follow [revisiting a decision](projects.md#revisiting-a-decision).
   - Skip this step when nothing related exists.
9. **Analysis.** Search the source note with `rg` for exact quotes and numbers. Put analysis, takeaways and recall questions in concept notes (`type: Note`) that link the source note and cite each claim: a passage link `[p. 4](/assets/<slug>.pdf#page=4:~:text=start,end)` or a page link for a PDF, a heading link `[section](/resources/notes/<slug>.md#<heading-slug>)` for a web page, EPUB or deck, a timestamp for a video.
10. **Save.** Update the map and any relevant project records. Follow the skill’s Save steps for indexing, checks and the `ingest(<slug>): <title>` commit. Tell the user which notes you updated and every contradiction you found.

## Per format

**Paper.** For a scan with no text layer, offer `ocrmypdf` first, as a separate commit: it changes the PDF's hash, which a viewer's highlights are keyed by. If you then re-extract with `--force`, restore any completed metadata.

**Book.** Capture the whole book once and read it one chapter at a time.

- At ingest, read only the outline. PDF bookmarks: `uvx --from pymupdf python -c "import pymupdf,sys;[print(l,'|',t,'|',p) for l,t,p in pymupdf.open(sys.argv[1]).get_toc()]" <pdf>`. With no outline, use the printed table of contents; failing that, 30-page parts.
- Page offset: find the PDF page that shows printed page 1; `x-wiki-page-offset` is that minus 1. Links use the PDF page and the text shows the printed page: `[p. 145](/assets/<slug>.pdf#page=167)` with offset 22.
- When asked to read chapter N, use the outline to read just those pages in the source note or PDF. Page separators mark the boundaries; `get_toc()` and `#page=` count from 1. Commit `note(<slug>): chapter N`.
- For an EPUB, cite a heading in the book note (`[Chapter 5](/resources/notes/<slug>.md#<heading-slug>)`).

**Slide deck.** For PPTX the note holds each slide's text and speaker notes under a `## Slide N` heading; cite `[slide 4](/resources/notes/<slug>.md#slide-4)`, or `[p. 4](/assets/<slug>.pdf#page=4)` for PDF slides. A recording of the talk is its own Talk note (Video, below); group both in the map.

**Web page.** The clip itself becomes the Article note; the page stays online with no HTML snapshot by default.

- From Obsidian Web Clipper (template `.wiki/clipper/wiki-web-page.json`, or the clipper's own default template), the clip lands in `inbox/` with `title`, `resource` or `source` (the URL), `authors`, `published`, the page as Markdown and the user's highlights at the end. Move it to `resources/notes/<slug>.md` (`git mv` if tracked, `mv` if not), set `type: Article`, `status: draft`, `resource` to the canonical URL and `x-wiki-extractor: obsidian-web-clipper`, and write a one-sentence `description` (templates/article.md).
- For a URL pasted in chat, fetch readable Markdown (for example `uvx trafilatura -u <url> --markdown`) and make the same note, naming the actual tool in `x-wiki-extractor`.
- Start the body with `Original: [<site>](<URL>) <!-- markdownlint-disable-file -->` and a blank line, then the whole clip, highlights included, exactly as captured.
- Keep remote image links as captured. If the user wants offline images, save them in `/assets/` during capture, before finishing the clip.
- If the user asks to keep the original, save a single-file HTML copy (SingleFile or monolith) as `/assets/<slug>.html`, put its hash in `x-wiki-sha256`, link it from `Original:`, and keep the canonical URL in `resource`.
- Run `wiki.py refresh <note>` once the note is saved, when the vault's rules allow fetching. It records the page's text hash and sets `stale_after` (`review_days` later, 90 by default; for news or pricing, add `x-wiki-review-days: news` or `pricing` first for 30). When a later `refresh` reports the page changed and its claims still stand, capture it again the same way and replace everything after the `Original:` line with the new capture. That is a new capture, not an edit, so keep the frontmatter and update `x-wiki-extractor` if the tool changed. When the page now says the opposite, capture it as a new note and retire the old one with `status: deprecated` and `superseded_by`. Then reread the notes it lists and run `wiki.py reviewed` on each (conventions.md, Review dates).

**Video.** The video stays online and its transcript is the Talk note.

- Transcript: `uvx yt-dlp --skip-download --write-subs --write-auto-subs --sub-langs "en.*,zh.*" --convert-subs srt -o ".wiki/cache/<slug>" <url>`. Bilibili subtitles often need the user's browser cookies (`--cookies-from-browser chrome`; ask first). With no subtitles, fetch the audio only (`-x`) into the cache and transcribe it locally with Whisper, asking first since it takes a while.
- Make `resources/notes/<slug>.md` from templates/talk.md: `type: Talk`, the canonical URL, channel or speakers, publication date, `x-wiki-video-id` and `x-wiki-extractor` (`yt-dlp subtitles` or `whisper`). Start the body with `Original: [video](<URL>) <!-- markdownlint-disable-file -->` and a blank line, then one paragraph per line with a `[mm:ss]` stamp and the uploader's chapters as headings. Leave the transcript unchanged; the cache files can go.
- Cite timestamps as `https://youtu.be/<id>?t=754` or `https://www.bilibili.com/video/<BV>?t=754`. For a series or course, group the Talk notes in a map, one source note per episode watched.

**Image.** An image is not a source note. Obsidian saves a pasted image straight to `/assets/`. For one dropped in `inbox/`, move it to `/assets/`, named after the note that uses it (a source's files after its slug, a project's after the project slug, as in `/assets/home-lab-network.png`), and embed it from that note: `![alt](/assets/<name>.png)`. `wiki.py check` warns about a file in `/assets/` that nothing links to.

**Selected inbox note.** Preserve the user's edits and provenance. Merge into a matching note or move the selected note with `wiki.py mv` to the right folder. Choose the template, complete the frontmatter and link the note from a map or project. Moving one item leaves the other inbox files untouched. Check cross-links when filing related items together. If it proposes a decision, follow [decision approval](projects.md#following-decisions). Save unconfirmed proposals as draft project notes. A clip or pasted transcript follows the source steps above.

**Code repository.** The code stays under `CODE_ROOT`; the vault gets a Repository card. See code-repos.md.
