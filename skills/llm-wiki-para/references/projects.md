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
    index.md      direct notes and typed extracts in filename order within each status group
```

Run `wiki.py index` after creating a project. Folder rows are bare links, so a new project folder or `notes/` folder needs nothing filled in; its notes' descriptions show in its index. Editing the overview’s description updates only its own row.

Link the project map from `overview.md`. Put reusable knowledge in `resources/notes/` and link it from the project. Put project-specific plans, test results and evidence in `notes/` and list them under subject headings in `moc.md`. Apply the same heading and size rules as the shared map (conventions.md, Maps). A new project can start with links to its overview and records under a descriptive subject and add `notes/` with its first supporting note. Keep the layout when archiving.

## overview.md

- Goal, scope and definition of done, then background and plan as needed.
- **Status** lives in `x-wiki-project-status`: active, on-hold, done or canceled. `x-wiki-area` is the title of the area the project belongs to, as plain text, such as `x-wiki-area: Health`; `## Related` links the area note. Read that note before working on the project: it lists the tools to use (conventions.md, Areas).
- `## Related` links only maps: the project's own `moc.md`, sections of `resources/moc.md`, and its area. A single note, a repository card included, belongs in a map, not in Related.
- `## Records` links `todo.md`, `log.md`, `decisions/index.md` and `facts/index.md`, the last two once they have a note.

## todo.md

One `##` heading per topic, such as an area of the work, so that an editor's outline shows the structure. In a long file, a topic can have a `###` heading per milestone, after any items that belong to no milestone. Under a heading, items are checkboxes at any depth: `- [ ] Question or task`, substeps indented under it. The tick is the only mark of what is finished: open and done items stay together under their topic, with no `Open` or `Done` headings. No introduction. A question is an item too, phrased as a question. Something an item waits for is a nested `- Blocked on: ...` line with no checkbox.

Tick an item when it's done, keep it, and add a line to `log.md` the same day with the details. Leave it under its topic. A finished milestone with no items of its own is one ticked item, not an empty heading. todo.md is not append-only: items can be reworded and moved.

## log.md

OKF's reserved log (section 9): no frontmatter, so no index lists it. Only `## YYYY-MM-DD` headings, newest date first, one heading per date. Under each date, one bullet per thing done, found or changed, with links to notes, commits and PRs.

Add today's entries at the top, or a bullet under today's heading. Never edit or delete an existing line. `wiki.py check` errors on any other heading, on dates out of order and on a repeated date. It compares the log with HEAD (`--staged`: the staged version) and requires every committed line to still be there, in order; blank lines don't count. Links that `wiki.py mv` rewrites on archive and restore are allowed.

## decisions/ and facts/

One note per decision and one per fact, so that opening a note shows in its backlinks exactly what cites it. Name the file `NNN-<title>.md`: three digits, the folder's highest number plus one, never reused. The two folders count separately. Use templates/decision.md and templates/fact.md. Don't rename a note once something links to it.

`wiki.py index` groups records by frontmatter `status` under `## stable`, `## draft` and `## deprecated` in each folder’s `index.md`. Read a decision’s status line to see whether it is in force. Within each group, records appear in descending number order with the date, a decision's status, and the description. Never edit it by hand. The description is all a reader sees there, so state the outcome in it. With many records, read the index, then open the ones you need.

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
- **Adding or retiring a decision** requires explicit human confirmation. See [following decisions](#following-decisions) and [revisiting a decision](#revisiting-a-decision).

**A fact** says what happened, what it changes, and the evidence, with the date in `x-wiki-found`. To correct one, write a new fact that links it. A fact that matters beyond the project becomes a note in `resources/notes/`.

The text of a record stays as it was written. `wiki.py check` compares it with HEAD (`--staged`: the staged version) and errors when a record is missing or its text changed; a decision's status line, link targets, footnote definitions and descriptions may change. It also errors on another file name, a wrong `type` and a duplicate number. A record can cite a deprecated note or record without a warning. A live note that still links to a replaced record is warned, so point it at the new one.

### Following decisions

This section and the next apply to decisions in individual notes and in `decisions.md`, including during reviews, maintenance and unattended work.

- **Find them first.** From a code checkout, start with `wiki.py find --repo`. Scan the project's `decisions/index.md` or the headings of `decisions.md`, then read the relevant records before planning or implementing changes. Give delegated agents the same decisions and constraints. If no vault has a matching project, carry on without this step.
- **What binds.** Follow active decisions and the parts of partly active decisions still in force. Check the status line for scope. Draft notes, inbox material and proposed, paused, superseded or withdrawn decisions do not bind. If active decisions conflict, ask which applies before doing work that depends on the answer.
- **What needs confirmation.** Only the human user can approve adding a decision or retiring one, including withdrawal without a replacement. Get explicit confirmation of each affected decision and scope before a change, pause, resumption, exception or override, even in part. This covers both records and actions, including changes to code. A replacement needs approval for both the new decision and the parts it displaces.
- **What counts.** A clear instruction already covering the exact action counts. Don't ask twice. General autonomy, silence, unrelated approvals, successful tests and other agents' recommendations do not count. If a request might conflict with an existing decision, explain the conflict and clarify any unapproved change first.
- **Proposals.** Save an unconfirmed proposal directly in `projects/<slug>/notes/` as `type: Note`, `status: draft`. Label it as a proposal in the description, cite the evidence and link it from the project map. Until the user confirms the specific decision, do not number the proposal, add it to `decisions/` or `decisions.md`, or act on it. A single explicit instruction can approve both the decision and its filing. Proposed records already in the register keep their place and number.
- **On filing a new decision.** Record the approved scope, rationale and the user's words. If there is a proposal note, link it to the decision and make the outcome clear there. Use the confirmation date and the approved status. Add `verified` only if the user says they checked the note.

Work within current decisions needs no extra decision approval. Routine choices do not each need a decision record.

### Revisiting a decision

When you think a current decision is no longer the best option, discuss it with the user before changing course.

1. Name the decision and the part at issue. Explain the original rationale, the evidence for reconsidering it, and the trade-offs of keeping it versus an alternative. Ask the user whether to change it.
2. You may draft a proposal and run authorized, isolated comparisons that leave the decision in force.
3. Until the user confirms, follow the decision and keep its status intact. Continue independent work. If no human is available, leave the question for the user and defer the conflicting change.
4. Act only within the confirmed scope. For a replacement, draft the new decision with the reason, the user's quoted confirmation, a link to the old decision and the parts that still apply. When filing, preserve the original decision text.
   - For full replacement, update only the old status line, `status` and `superseded_by` where supported.
   - For partial replacement, mark the original partly active and name the changed part in its status line. Leave the rest in force.
   - Keep a one-time exception limited to the approved case. The standing decision still applies elsewhere.
   - When withdrawing, pausing or resuming without a replacement, update just the status line and `status` where supported. Record the reason and the user's quoted confirmation in `log.md` or the project's existing `tasks.md`.

### Single files

Archived projects that have `decisions.md` and `facts.md` keep them. Older active projects also keep all records in `decisions.md` (newest first) and `facts.md` (newest last), each entry a `## N Title` section. Keep adding to those files in that order, never beside a folder, until the user asks to split them:

1. `wiki.py split projects/<slug>` writes one note per entry, rewrites every link to the entries across the vault, removes the two files and updates the indexes.
2. Move any introduction it prints to `overview.md`.
3. Improve the drafted descriptions, then run `wiki.py check`. It checks that no entry was lost or changed.

## Working on projects

- **Active load:** keep about 10 to 15 projects active. Put one on hold, or cancel it, when it hasn't moved for a month.
- **Commits:** `decide(<slug>): ...` for a decision, `fact(<slug>): ...` for facts, `task(<slug>): ...` for todo.md and log.md.

Templates include project.md, todo.md, decision.md, fact.md, moc.md and report.md.

## Migrating a project folder

`wiki.py split` also reads files with `### N Title` entries under a `## Entries` heading, which still pass the check.

A `todo.md` split into `## Open` and `## Done` still passes the check. To convert one, remove those two headings and group the milestones under `##` topics; in a short file, raise each milestone to `##` instead. Give a finished milestone with nothing under it a ticked item.

A `task-N` in older text is an entry number from a removed `tasks.md`. Leave it as written, and don't add new ones.

Migrate only when the user asks. Until then a project with `tasks.md` keeps it: open work and dated steps go there, with no `todo.md` or `log.md` beside it.

From the older layout with `tasks.md`, an oldest-first `decisions.md` and a "What's left" table:

1. Split `tasks.md`. Each ticked, dated step goes to `log.md` under its date, newest first, as `- <milestone title> (task-N): <step>`. Every step also goes to `todo.md`, ticked or not as it was, under a heading for its topic or milestone. Read a milestone without checkboxes to see whether it is finished, and give it one item, ticked if it is.
2. Each row of "What's left" becomes a todo item under a fitting heading, with its "Blocked on" text as a nested line.
3. In `decisions.md`, reverse the entries so the highest number comes first. Move each entry whole and keep footnote definitions at the end. Heading links keep working.
4. Rewrite links to `tasks.md#N-...` across the vault: to `log.md#<date>` (the latest date of that milestone's done steps), or to `todo.md` when it has none. Keep link labels such as `task-70` as written. This includes links in `facts.md`: the append-only check allows a link that pointed at a removed `tasks.md` to point at the project's `log.md` or `todo.md`, and nothing else in an entry may change.
5. In overview.md, keep only map and area links in Related. Add any note link removed from it to the project's `moc.md` if the map doesn't already link it.
6. Delete `tasks.md`, then run `wiki.py index`, `wiki.py check` and `wiki.py check --okf`.
