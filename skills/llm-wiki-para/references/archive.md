# Archive

Only actionable things move; knowledge never moves.

1. **Find candidates:** `kb.py check --archive` lists projects whose `x-kb-project-status` is done or canceled, and projects with no commit for 60 days (`--days N`).
2. **Ask** the user before moving a project they didn't name.
3. **Move:** `kb.py mv projects/<slug> archives/<slug>`. It moves the folder with its notes (files in `/assets/` stay put, so image links never change), rewrites every inbound link and frontmatter path, regenerates indexes and stages it all.
   The project description follows the folder from `projects/index.md` to `archives/index.md`. If `archives/` appears for the first time, fill in its description in the root index. If the last typed note leaves `projects/`, its generated index and root row disappear. The append-only check recognizes Git renames between matching project and archive paths. Preserve the text, labels and fragments of earlier entries.
4. **Commit:** `archive(<slug>): <title>`.
5. **Retire knowledge in place:** an outdated note in `resources/` gets `status: deprecated` and, when a newer note exists, `superseded_by: /resources/notes/<new>.md`. It is never moved or deleted, so links keep working.
6. **Bring back:** `kb.py mv archives/<slug> projects/<slug>` and set `x-kb-project-status: active`.
