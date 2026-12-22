# Projects

```text
projects/<slug>/
  index.md        generated
  overview.md     type: Project. Goal, scope, definition of done, then background, plan, Related and Records
  todo.md         type: Todo. Every item, open or done, as a checkbox under a topic heading
  log.md          OKF log: no frontmatter, ## YYYY-MM-DD headings, newest first, append-only
  decisions.md    type: Decisions. Every decision, numbered, newest first
  facts.md        type: Facts. What the project found out, numbered and append-only
  moc.md          type: MOC. Topics and subtopics
  notes/          project-specific reports, sources and notes
    index.md      direct notes and typed extracts in filename order
```

Run `kb.py index` after creating a project. Folder rows are bare links, so a new project folder or `notes/` folder needs nothing filled in; its notes' descriptions show in its index. Editing the overview’s description updates only its own row.

Link the project map from `overview.md`. Put reusable knowledge in `resources/notes/` and link it from the project. Put project-specific plans, test results and evidence in `notes/` and list them under subject headings in `moc.md`. Apply the same heading and size rules as the shared map (conventions.md, Maps). A new project can start with links to its overview and records under a descriptive subject and add `notes/` with its first supporting note. Keep the layout when archiving.

## overview.md

- Goal, scope and definition of done, then background and plan as needed.
- **Status** lives in `x-kb-project-status`: active, on-hold, done or canceled. `x-kb-area` is the title of the area the project belongs to, as plain text, such as `x-kb-area: Health`; `## Related` links the area note. Read that note before working on the project: it lists the tools to use (conventions.md, Areas).
- `## Related` links only maps: the project's own `moc.md`, sections of `resources/moc.md`, and its area. A single note, a repository card included, belongs in a map, not in Related.
- `## Records` links `todo.md`, `log.md`, `decisions.md` and `facts.md`.

## todo.md

One `##` heading per topic, such as an area of the work, so that an editor's outline shows the structure. In a long file, a topic can have a `###` heading per milestone, after any items that belong to no milestone. Under a heading, items are checkboxes at any depth: `- [ ] Question or task`, substeps indented under it. The tick is the only mark of what is finished: open and done items stay together under their topic, with no `Open` or `Done` headings. No introduction. A question is an item too, phrased as a question. Something an item waits for is a nested `- Blocked on: ...` line with no checkbox.

Tick an item when it's done, keep it, and add a line to `log.md` the same day with the details. Leave it under its topic. A finished milestone with no items of its own is one ticked item, not an empty heading. todo.md is not append-only: items can be reworded and moved.

## log.md

OKF's reserved log (section 9): no frontmatter, so no index lists it. Only `## YYYY-MM-DD` headings, newest date first, one heading per date. Under each date, one bullet per thing done, found or changed, with links to notes, commits and PRs.

Add today's entries at the top, or a bullet under today's heading. Never edit or delete an existing line. `kb.py check` errors on any other heading, on dates out of order and on a repeated date. It compares the log with HEAD (`--staged`: the staged version) and requires every committed line to still be there, in order; blank lines don't count. Links that `kb.py mv` rewrites on archive and restore are allowed.

## decisions.md

One file per project, **newest first**. The file holds only the decisions, one section each, right after the frontmatter: no introduction, count, `## Entries` heading or hand-written index, which all go out of date. Add a new decision at the top as `## N Title`, numbered with the highest number plus one and never reused. Cite one as decision-N, linking its heading: `[decision-4](/projects/<slug>/decisions.md#4-use-markdown)`. Don't retitle an entry once something links to it.

- **Date line**, right under the heading: `YYYY-MM-DD · status · decided by`. Status is active, proposed, paused, withdrawn or `superseded → decision-N`, in the vault's language.
- **Body:** what was decided, what was done (with permalinks) and why. When the user decided, quote their own words as the decision's source.
- **Replacing a decision:** the new entry says which one it replaces, and in full or in part. Change the old entry's status and leave the rest of it as it was.

`kb.py check` compares the file with HEAD (`--staged`: the staged version). It errors when an earlier entry is missing or edited beyond its status and link targets, or when a number is reused, and warns when entries aren't newest first.

**In a long file**, don't read it whole: list the `##` headings, then read the entries you need and check their status.

**One note per decision** is an option for a project whose decisions each need their own sources and status, instead of `decisions.md`, never beside it: `decisions/NNN-<slug>.md` from templates/decision.md, with `x-kb-decided` and `x-kb-decided-by` in frontmatter. The number has three digits. A proposed decision is `draft`, an active one `stable`, a superseded or withdrawn one `deprecated` with `superseded_by`. `kb.py check` errors on another name, a missing `type: Decision` and a duplicate number. An existing `decisions/` folder can stay.

## facts.md

Append new entries **last**, before trailing footnote definitions, as `## N Title`, numbered with the highest number plus one and never reused. There is no `## Entries` heading; a short note before the first entry may say which code version the facts were checked against. Keep existing headings, numbers, dates and text intact; record a correction in a new entry that links the original. Cite an entry as fact-N, linking its heading: `[fact-4](/projects/<slug>/facts.md#4-sync_ahead-was-silently-off-in-play)`. Don't retitle an entry once something links to it.

The entry opens with its date, then what happened, what it changes, and the evidence. A fact that matters beyond the project becomes a note in `resources/notes/`.

`kb.py check` checks ascending order in active and archived facts. For a file with history at the same Git path, it compares the numbered entries with HEAD. `--staged` checks the staged version. An old newest-first file can be migrated once by sorting intact blocks by number. `--fix` never sorts entries. When migrating an existing report into the same project’s `notes/` folder, only its link destination may change in old entries.

## Working on projects

- **Active load:** keep about 10 to 15 projects active. Put one on hold, or cancel it, when it hasn't moved for a month.
- **Commits:** `decide(<slug>): ...` for a decision, `fact(<slug>): ...` for facts, `task(<slug>): ...` for todo.md and log.md.

Templates include project.md, todo.md, decisions.md, facts.md, moc.md and report.md.

## Migrating a project folder

Files with `### N Title` entries under a `## Entries` heading still pass the check. To convert one, remove that heading and raise every heading in the entries by one level; the check doesn't count that as an edit. Don't mix the two levels in one file.

A `todo.md` split into `## Open` and `## Done` still passes the check. To convert one, remove those two headings and group the milestones under `##` topics; in a short file, raise each milestone to `##` instead. Give a finished milestone with nothing under it a ticked item.

Migrate only when the user asks. Until then a project with `tasks.md` keeps it: open work and dated steps go there, with no `todo.md` or `log.md` beside it.

From the older layout with `tasks.md`, an oldest-first `decisions.md` and a "What's left" table:

1. Split `tasks.md`. Each ticked, dated step goes to `log.md` under its date, newest first, as `- <milestone title> (task-N): <step>`. Every step also goes to `todo.md`, ticked or not as it was, under a heading for its topic or milestone. Read a milestone without checkboxes to see whether it is finished, and give it one item, ticked if it is.
2. Each row of "What's left" becomes a todo item under a fitting heading, with its "Blocked on" text as a nested line.
3. In `decisions.md`, reverse the entries so the highest number comes first. Move each entry whole and keep footnote definitions at the end. Heading links keep working.
4. Rewrite links to `tasks.md#N-...` across the vault: to `log.md#<date>` (the latest date of that milestone's done steps), or to `todo.md` when it has none. Keep link labels such as `task-70` as written. This includes links in `facts.md`: the append-only check allows a link that pointed at a removed `tasks.md` to point at the project's `log.md` or `todo.md`, and nothing else in an entry may change.
5. In overview.md, keep only map and area links in Related. Add any note link removed from it to the project's `moc.md` if the map doesn't already link it.
6. Delete `tasks.md`, then run `kb.py index`, `kb.py check` and `kb.py check --okf`.
