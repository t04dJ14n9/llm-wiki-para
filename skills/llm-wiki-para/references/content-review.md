# Review what the vault says

Run this only when the user asks to review a vault's content. `kb.py check` finds broken links, orphans and stale notes; this looks at whether the notes are right and complete. It is unrelated to the llm-wiki-para-review extension, which schedules recall questions.

1. **Pick a scope** the user agrees to: one map topic, project or area, or what changed lately (`kb.py log --since 30.days`). Don't read a large vault whole.
2. **Read the notes in scope** and look for:
   - **Contradictions:** two notes, or a note and its source, that disagree.
   - **Outdated claims:** something a newer source, decision or fact has replaced, still stated as current.
   - **Missing notes:** an idea several notes mention and none explains.
   - **Missing links:** notes on one subject that don't link each other or share a map section.
   - **Gaps:** a question the notes raise and don't answer, with a source that could.
3. **Report before changing anything:** a short list, most important first, each with links to the notes and the lines that disagree. Say which scope you read. Don't pad the list; "nothing found" is a result.
4. **Fix what the user picks**, following the usual writing rules. Handle a contradiction as in ingest.md, step 8. Open questions go in the project's `todo.md`.
