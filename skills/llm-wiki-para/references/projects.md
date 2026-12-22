# Projects

```text
projects/<slug>/
  index.md        generated
  overview.md     type: Project. Goal, scope, definition of done, then background, plan, Related and Records
  todo.md         type: Todo. Open questions, tasks and subtasks as one nested checkbox list
  log.md          OKF log: no frontmatter, ## YYYY-MM-DD headings, newest first, append-only
  decisions/      one type: Decision note per decision
    index.md      generated, in number order
    001-<slug>.md
  facts.md        type: Facts. What the project found out, numbered and append-only
  moc.md          type: MOC. Topics and subtopics
  notes/          project-specific reports, sources and notes
    index.md      direct notes and typed extracts in filename order
```

Run `kb.py index` after creating a project. Folder rows are bare links, so a new project folder or `notes/` folder needs nothing filled in; its notes' descriptions show in its index. Editing the overview’s description updates only its own row.

Link the project map from `overview.md`. Put reusable knowledge in `resources/notes/` and link it from the project. Put project-specific plans, test results and evidence in `notes/` and list them under subject headings in `moc.md`. Apply the same heading and size rules as the shared map (conventions.md, Maps). A new project can start with links to its overview and records under a descriptive subject and add `notes/` with its first supporting note. Keep the layout when archiving.

## overview.md

- Goal, scope and definition of done, then background and plan as needed.
- **Status** lives in `x-kb-project-status`: active, on-hold, done or canceled. `x-kb-area` (optional) is the area's title as plain text, such as `x-kb-area: Health`.
- `## Related` links only maps: the project's own `moc.md`, sections of `resources/moc.md`, and its area. A single note, a repository card included, belongs in a map, not in Related.
- `## Records` links `todo.md`, `log.md`, `decisions/index.md` and `facts.md`.

## todo.md

One nested Markdown checkbox list, at any depth: `- [ ] Question or task`, subtasks indented under it. A question is an item too, phrased as a question. Something an item waits for is a nested `- Blocked on: ...` line with no checkbox.

Tick an item when it's done and add a line to `log.md` the same day. Delete a ticked item, or a whole ticked branch, once its parent no longer needs it; the history lives in `log.md`. todo.md is not append-only.

## log.md

OKF's reserved log (section 9): no frontmatter, so no index lists it. Only `## YYYY-MM-DD` headings, newest date first, one heading per date. Under each date, one bullet per thing done, found or changed, with links to notes, commits and PRs.

Add today's entries at the top, or a bullet under today's heading. Never edit or delete an existing line. `kb.py check` errors on any other heading, on dates out of order and on a repeated date. It compares the log with HEAD (`--staged`: the staged version) and requires every committed line to still be there, in order; blank lines don't count. Links that `kb.py mv` rewrites on archive and restore are allowed.

## decisions/

One note per decision, `decisions/NNN-<slug>.md`: the next three-digit number after the highest in the folder, then a short form of the title in any language (a lowercase ASCII slug with `filenames: ascii`). Numbers are never reused, so `decision-N` stays a stable name. `kb.py check` errors on another name, a missing `type: Decision` and a duplicate number.

- **Frontmatter:** `type: Decision`, `title` (the decision as a short statement), one-sentence `description`, `status`, `x-kb-decided: "YYYY-MM-DD"`, `x-kb-decided-by: "<who>"`.
- **Status:** a proposed decision is `draft`, an active one `stable`, a superseded or withdrawn one `deprecated`. When a decision replaces another, the old note gets `status: deprecated` and `superseded_by: /projects/<slug>/decisions/NNN-<slug>.md`; its body stays as it was.
- **Body:** what was decided, what was done (with permalinks) and why. When the user decided, quote their own words as the decision's source.
- The generated `decisions/index.md` lists the decisions in number order with their descriptions.

## facts.md

Append new entries **last** under `## Entries` or its localized equivalent, before trailing footnote definitions, as `### N Title`, numbered with the highest number plus one and never reused. Keep existing headings, numbers, dates and text intact; record a correction in a new entry that links the original. Cite an entry as fact-N, linking its heading: `[fact-4](/projects/<slug>/facts.md#4-sync_ahead-was-silently-off-in-play)`. Don't retitle an entry once something links to it.

The entry opens with its date, then what happened, what it changes, and the evidence. A fact that matters beyond the project becomes a note in `resources/notes/`.

`kb.py check` checks ascending order in active and archived facts. For a file with history at the same Git path, it compares the numbered entries with HEAD. `--staged` checks the staged version. An old newest-first file can be migrated once by sorting intact blocks by number. `--fix` never sorts entries. When migrating an existing report into the same project’s `notes/` folder, only its link destination may change in old entries.

## Working on projects

- **Active load:** keep about 10 to 15 projects active. Put one on hold, or cancel it, when it hasn't moved for a month.
- **Commits:** `decide(<slug>): ...` for a decision note, `fact(<slug>): ...` for facts, `task(<slug>): ...` for todo.md and log.md.

Templates include project.md, todo.md, decision.md, facts.md, moc.md and report.md.

## Migrating a project folder

From the older layout with `tasks.md`, `decisions.md` and a "What's left" table:

1. Split `tasks.md`. Each ticked, dated step goes to `log.md` under its date, newest first, as `- <milestone title> (task-N): <step>`. Each unticked step goes to `todo.md`, nested under an unticked item for its milestone. A milestone with nothing open leaves no todo item.
2. Each row of "What's left" becomes a top-level todo item, with its "Blocked on" text as a nested line.
3. Each `### N Title` entry in `decisions.md` becomes `decisions/NNN-<slug>.md`, with its date, status and decider moved into frontmatter. `superseded → decision-N` becomes `status: deprecated` and `superseded_by`.
4. Rewrite links across the vault: `decisions.md#N-...` goes to that decision's file, a bare `decisions.md` to `decisions/index.md`, and `tasks.md#N-...` to `log.md#<date>` (the latest date of that milestone's done steps) or to `todo.md` when it has none. Keep link labels such as `task-70` as written. This includes links in `facts.md`: the append-only check allows a link that pointed at a removed `tasks.md` or `decisions.md` to point at the project's `log.md`, `todo.md` or a `decisions/` note, and nothing else in an entry may change.
5. In overview.md, keep only map and area links in Related. Add any note link removed from it to the project's `moc.md` if the map doesn't already link it.
6. Delete `tasks.md` and `decisions.md`, then run `kb.py index`, `kb.py check` and `kb.py check --okf`.
