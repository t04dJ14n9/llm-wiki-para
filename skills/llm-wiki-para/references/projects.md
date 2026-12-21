# Projects

```text
projects/<slug>/
  index.md        generated
  overview.md     type: Project. Goal and "What's left", then background, plan, validation, records
  tasks.md        type: Tasks. The task and milestone log, with checkbox subtasks
  decisions.md    type: Decisions. The decision log
  facts.md        type: Facts. What the project found out
  <report>.md     type: Report, beside them
```

Each log is one file. New entries go at the top, under `## Entries`, and are never split into files of their own.

- **Entries:** `### N Title`, numbered across the project and never reused. Cite one as decision-N, task-N or fact-N, linking its heading: `[fact-4](/projects/<slug>/facts.md#4-sync_ahead-was-silently-off-in-play)`. Don't retitle an entry once something links to it.
- **Tasks:** under each `### N` milestone, one checkbox per step: `- [ ] (YYYY-MM-DD) what was done, the result, the source`. Tick it when done; keep the line.
- **Decisions:** the line under the title is `YYYY-MM-DD · status · decided by`, then what was decided, what was done (with permalinks) and why. When the user decided, quote their own words as the decision's source. Status is active, proposed, withdrawn, or `superseded → decision-N`. Never rewrite a decision: add a new one and mark the old one superseded.
- **Facts:** the entry opens with its date, then what happened, what it changes, and the evidence. A fact that matters beyond the project becomes a note in `resources/notes/`.
- **What's left** in overview.md is the progress view: one row per open item, each linking the task, decision or fact behind it. Remove a row when it's done.
- **Status** lives in `x-kb-project-status`: active, on-hold, done or canceled. `x-kb-area` (optional) is the area's title as plain text, such as `x-kb-area: Health`; the overview also links the area and its repository cards in its body.
- **Active load:** keep about 10 to 15 projects active. Put one on hold, or cancel it, when it hasn't moved for a month.
- **Commits:** `decide(<slug>): ...`, `fact(<slug>): ...`, `task(<slug>): ...`.

Templates: project.md, tasks.md, decisions.md, facts.md, report.md.
