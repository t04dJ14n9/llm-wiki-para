# Projects

```text
projects/<slug>/
  index.md        generated
  overview.md     type: Project. Goal and "What's left", then background, plan, validation, records
  tasks.md        type: Tasks. The task and milestone log, with checkbox subtasks
  decisions.md    type: Decisions. The decision log
  facts.md        type: Facts. What the project found out
  moc.md          type: MOC. Topics and subtopics
  notes/          project-specific reports, sources and notes
    index.md      direct notes in map order, including typed extracts
```

Run `kb.py index` after creating a project. Describe `projects/` in the root index if it has just appeared and describe the project in `projects/index.md`. The first typed supporting note adds a `notes/` row to `projects/<slug>/index.md`. Fill in its description there. Editing the overview’s description updates only its own row.

Link the project map from `overview.md`. Put reusable knowledge in `resources/notes/` and link it from the project. Put project-specific plans, test results and evidence in `notes/` and list them under subject headings in `moc.md`. Apply the same heading and size rules as the shared map (conventions.md, Maps). A new project can start with links to its overview and logs under a descriptive subject and add `notes/` with its first supporting note. Keep the layout when archiving.

## Append-only logs

Append new entries **last** under `## Entries` or its localized equivalent, before trailing footnote definitions. Use the highest number in that log plus one. Keep existing headings, numbers, dates and text intact. Record corrections, completions and superseding decisions in a new entry that links to the original. Show the current state in `overview.md`.

`kb.py check` checks ascending order in active and archived logs. For a log with history at the same Git path, it compares the numbered entries with HEAD. `--staged` checks the staged version. An old newest-first log can be migrated once by sorting intact blocks by number. Keep gaps and preserve links. `--fix` never sorts entries. When migrating an existing report into the same project’s `notes/` folder, only its link destination may change in old entries. Preserve labels, fragments, text and examples.

- **Entries:** `### N Title`, numbered within that log and never reused. Cite one as decision-N, task-N or fact-N, linking its heading: `[fact-4](/projects/<slug>/facts.md#4-sync_ahead-was-silently-off-in-play)`. Don't retitle an entry once something links to it.
- **Tasks:** under each `### N` milestone, one checkbox per step: `- [ ] (YYYY-MM-DD) what was done, the result, the source`. Report completion in a new entry with a checked box and a link to the earlier task.
- **Decisions:** the line under the title is `YYYY-MM-DD · status · decided by`, then what was decided, what was done (with permalinks) and why. When the user decided, quote their own words as the decision's source. Status is active, proposed, withdrawn, or `superseded → decision-N`. State which earlier decision the new one supersedes. Leave the original unchanged.
- **Facts:** the entry opens with its date, then what happened, what it changes, and the evidence. A fact that matters beyond the project becomes a note in `resources/notes/`.
- **What's left** in overview.md is the progress view: one row per open item, each linking the task, decision or fact behind it. Remove a row when it's done.
- **Status** lives in `x-kb-project-status`: active, on-hold, done or canceled. `x-kb-area` (optional) is the area's title as plain text, such as `x-kb-area: Health`; the overview also links the area and its repository cards in its body.
- **Active load:** keep about 10 to 15 projects active. Put one on hold, or cancel it, when it hasn't moved for a month.
- **Commits:** `decide(<slug>): ...`, `fact(<slug>): ...`, `task(<slug>): ...`.

Templates include project.md, tasks.md, decisions.md, facts.md, moc.md and report.md.
