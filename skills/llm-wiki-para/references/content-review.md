# Periodic vault lint

[Karpathy's LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f#file-llm-wiki-md) recommends checking the wiki periodically for drift and missing connections. This workflow also checks for duplicate answers. For recall practice see the separate llm-wiki-para-review skill.

## Choose the pass

- Run on request or on an agreed schedule. A busy vault might benefit from a weekly pass over recent edits and a broader pass after a bulk import. The skill itself schedules nothing.
- Use the requested scope. Leave inbox items alone unless the user selects them. For a recurring pass start with changes since the last successful pass, plus their sources, neighbors and inbound links. If there is no baseline, state the window you used. For a whole vault, inventory the maps and indexes first, then read by topic and compare across topics. Report any coverage limits.
- Record the starting revision and run `wiki.py index --check` and `wiki.py check` without fixes. Separate structural findings from content findings. A clean check says nothing about whether a claim is current.

## Read for meaning

1. Compare important claims with dated sources and decisions. Distinguish a contradiction from differences in version, environment, audience or time. Flag unsupported claims and questions a specific source could answer.
2. Look for repeated answers, including different titles for the same question. Search descriptions, headings, shared sources and links. Read the candidate pages before proposing a merge. Shared templates and vocabulary alone are weak evidence.
3. Check the paths a reader would follow. Look for pages reachable only from an index, important concepts with no explanation, missing links between related topics, and links whose destination no longer supports the surrounding sentence. Suggest a precise link or section where it helps.
4. Return a short prioritized list with paths, evidence, and a proposed action for each group. Mention scope and omissions. If only asked to lint, stop here. If the user already authorized fixes or merges, carry out that scope without another approval round. General permission to fix or merge notes never covers [adding, changing or retiring decisions](projects.md#following-decisions).

## Apply authorized changes

- Follow the skill's sync and save steps. Keep one concise answer for the same audience and task. Choose the most useful existing entry point. Retain unique steps, caveats, dated corrections, source locators and human edits. Resolve conflicting claims using the evidence rules in ingest.md.
- Link complementary pages. Preserve original captures, individual messages, distinct measurements, historical records and independent procedures. Synthesize repeated reports from mail into a topic note only within the authorized scope. Leave the mailbox untouched.
- Use `wiki.py mv` for renames. Keep the full original notes and their sources at the old paths. Add a short notice above each historical body, mark it `deprecated` and set `superseded_by`. For an immutable capture keep the notice in metadata. Update active inbound links, section anchors, source fields, summaries and maps. Collapse duplicate links. Check references in both directions and retain old targets for immutable history.
- Regenerate indexes and rerun checks. Inspect the diff for lost evidence, stale counts, dangling anchors and unintended changes. Report what changed and any unresolved conflicts. Use the vault's normal history for the record.
