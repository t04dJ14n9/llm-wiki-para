# Archive

Only actionable things move; knowledge never moves.

1. **Find candidates:** `wiki.py check --archive` lists projects whose `x-wiki-project-status` is done or canceled, and projects with no commit for 60 days (`--days N`).
2. **Ask** the user before moving a project they didn't name.
3. **Move:** `wiki.py mv projects/<slug> archives/<slug>`. It moves the folder with its notes (files in `/assets/` stay put, so image links never change), rewrites every inbound link and frontmatter path, regenerates indexes and stages it all.
   The folder's row moves from `projects/index.md` to `archives/index.md`; folder rows are bare links, so there is nothing to fill in. If the last typed note leaves `projects/`, its generated index and root row disappear. The history checks on decisions, facts and `log.md` recognize Git renames between matching project and archive paths and the links `wiki.py mv` rewrote. Preserve the text, labels and fragments of earlier entries. A project with `decisions.md` and `facts.md` is archived as it is.
   If `archives/<slug>` already holds material from the project (below), `mv` stops. Move those notes back into the project's `notes/` with `wiki.py mv` and merge the two maps first.
4. **Commit:** `archive(<slug>): <title>`.
5. **Retire knowledge in place:** an outdated note in `resources/` gets `status: deprecated` and, when a newer note exists, `superseded_by: /resources/notes/<new>.md`. Keep its original path, body and sources. Add a notice linking the replacement above the original text when possible. Omit the old page from current topic maps. Use `wiki.py find --include-deprecated` for history.
6. **Bring back:** `wiki.py mv archives/<slug> projects/<slug>` and set `x-wiki-project-status: active`.

## Clearing out an active project

A long project collects reports that were replaced and progress sections that are finished. When they get in the way of the current state, move them to `archives/<slug>/notes/` with `wiki.py mv` (cut a section out into a note of its own first), and list them in `archives/<slug>/moc.md`. Give that folder a short `overview.md` that links the active project. Todos, the log, decisions and facts stay in the project.
