# Projects

```text
projects/<slug>/
  index.md        generated
  overview.md     type: Project. Goal, scope, definition of done, then background, plan, Related and Records
  todo.md         type: Todo. Every item, open or done, as a checkbox under a topic heading
  log.md          OKF log: no frontmatter, ## YYYY-MM-DD headings, newest first, append-only
  decisions/      NNN-<title>.md, type: Decision. One note per decision, with a generated index.md
  facts/          NNN-<title>.md, type: Fact. One note per thing the project found out, with a generated index.md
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
- `## Records` links `todo.md`, `log.md`, `decisions/index.md` and `facts/index.md`, the last two once they have a note.

## todo.md

One `##` heading per topic, such as an area of the work, so that an editor's outline shows the structure. In a long file, a topic can have a `###` heading per milestone, after any items that belong to no milestone. Under a heading, items are checkboxes at any depth: `- [ ] Question or task`, substeps indented under it. The tick is the only mark of what is finished: open and done items stay together under their topic, with no `Open` or `Done` headings. No introduction. A question is an item too, phrased as a question. Something an item waits for is a nested `- Blocked on: ...` line with no checkbox.

Tick an item when it's done, keep it, and add a line to `log.md` the same day with the details. Leave it under its topic. A finished milestone with no items of its own is one ticked item, not an empty heading. todo.md is not append-only: items can be reworded and moved.

## log.md

OKF's reserved log (section 9): no frontmatter, so no index lists it. Only `## YYYY-MM-DD` headings, newest date first, one heading per date. Under each date, one bullet per thing done, found or changed, with links to notes, commits and PRs.

Add today's entries at the top, or a bullet under today's heading. Never edit or delete an existing line. `kb.py check` errors on any other heading, on dates out of order and on a repeated date. It compares the log with HEAD (`--staged`: the staged version) and requires every committed line to still be there, in order; blank lines don't count. Links that `kb.py mv` rewrites on archive and restore are allowed.

## decisions/ and facts/

One note per decision and one per fact, so that opening a note shows in its backlinks exactly what cites it. Name the file `NNN-<title>.md`: three digits, the folder's highest number plus one, never reused. The two folders count separately. Use templates/decision.md and templates/fact.md. Don't rename a note once something links to it.

`kb.py index` writes each folder's `index.md`: newest first, with the date, a decision's status, and the description. Never edit it by hand. The description is all a reader sees there, so state the outcome in it. With many records, read the index, then open the ones you need.

Cite a record by its number, linking the note: `[decision-4](/projects/<slug>/decisions/004-use-markdown.md)`, `[fact-4](/projects/<slug>/facts/004-sync-was-off.md)`.

**A decision** opens with a status line, then a blank line and the text:

- **Status line:** `YYYY-MM-DD · status · decided by`. Status is one of these, in the vault's language. It is in the body because Obsidian doesn't show links in properties. The `status` property follows it.

  | Status line | Chinese vault | `status` |
  | --- | --- | --- |
  | active | 有效 | stable |
  | partly active (say which part changed) | 部分有效 | stable |
  | paused | 暂停 | stable |
  | proposed | 提议中 | draft |
  | `superseded → [decision-N](<link>)` | 已取代 | deprecated |
  | withdrawn | 已撤销 | deprecated |

- **Text:** what was decided, what was done (with permalinks) and why. When the user decided, quote their own words as the decision's source.
- **Replacing a decision:** the new note says which one it replaces, and in full or in part. In the old one change only the status line, `status` and `superseded_by`.

**A fact** says what happened, what it changes, and the evidence, with the date in `x-kb-found`. To correct one, write a new fact that links it. A fact that matters beyond the project becomes a note in `resources/notes/`.

The text of a record stays as it was written. `kb.py check` compares it with HEAD (`--staged`: the staged version) and errors when a record is missing or its text changed; a decision's status line, link targets, footnote definitions and descriptions may change. It also errors on another file name, a wrong `type` and a duplicate number. A record can cite a deprecated note or record without a warning. A live note that still links to a replaced record is warned, so point it at the new one.

### Single files

Archived projects that have `decisions.md` and `facts.md` keep them. Older active projects also keep all records in `decisions.md` (newest first) and `facts.md` (newest last), each entry a `## N Title` section. Keep adding to those files in that order, never beside a folder, until the user asks to split them:

1. `kb.py split projects/<slug>` writes one note per entry, rewrites every link to the entries across the vault, removes the two files and updates the indexes.
2. Move any introduction it prints to `overview.md`.
3. Improve the drafted descriptions, then run `kb.py check`. It checks that no entry was lost or changed.

## Working on projects

- **Active load:** keep about 10 to 15 projects active. Put one on hold, or cancel it, when it hasn't moved for a month.
- **Commits:** `decide(<slug>): ...` for a decision, `fact(<slug>): ...` for facts, `task(<slug>): ...` for todo.md and log.md.

Templates include project.md, todo.md, decision.md, fact.md, moc.md and report.md.

## Migrating a project folder

`kb.py split` also reads files with `### N Title` entries under a `## Entries` heading, which still pass the check.

A `todo.md` split into `## Open` and `## Done` still passes the check. To convert one, remove those two headings and group the milestones under `##` topics; in a short file, raise each milestone to `##` instead. Give a finished milestone with nothing under it a ticked item.

A `task-N` in older text is an entry number from a removed `tasks.md`. Leave it as written, and don't add new ones.

Migrate only when the user asks. Until then a project with `tasks.md` keeps it: open work and dated steps go there, with no `todo.md` or `log.md` beside it.

From the older layout with `tasks.md`, an oldest-first `decisions.md` and a "What's left" table:

1. Split `tasks.md`. Each ticked, dated step goes to `log.md` under its date, newest first, as `- <milestone title> (task-N): <step>`. Every step also goes to `todo.md`, ticked or not as it was, under a heading for its topic or milestone. Read a milestone without checkboxes to see whether it is finished, and give it one item, ticked if it is.
2. Each row of "What's left" becomes a todo item under a fitting heading, with its "Blocked on" text as a nested line.
3. In `decisions.md`, reverse the entries so the highest number comes first. Move each entry whole and keep footnote definitions at the end. Heading links keep working.
4. Rewrite links to `tasks.md#N-...` across the vault: to `log.md#<date>` (the latest date of that milestone's done steps), or to `todo.md` when it has none. Keep link labels such as `task-70` as written. This includes links in `facts.md`: the append-only check allows a link that pointed at a removed `tasks.md` to point at the project's `log.md` or `todo.md`, and nothing else in an entry may change.
5. In overview.md, keep only map and area links in Related. Add any note link removed from it to the project's `moc.md` if the map doesn't already link it.
6. Delete `tasks.md`, then run `kb.py index`, `kb.py check` and `kb.py check --okf`.
