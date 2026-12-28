---
name: llm-wiki-para-review
description: Spaced recall and look-back in an llm-wiki-para vault (scripts/review.py over the daily notes). Use when the vault's .wiki/config.yaml lists review under extensions and the user asks for today's recall, to review, or for look-back (what the vault recorded a few days, weeks or months ago).
---

# llm-wiki-para-review

Recall is scheduled by FSRS-6 and replayed from the daily notes, so nothing is stored beside them. An item's next due date comes from its ratings under `## Review`; editing a daily note by hand changes the schedule.

Run the script from inside the vault, or pass `--vault <root>`. `<skill>` is this skill's folder.

```
python3 <skill>/scripts/review.py queue    [--date YYYY-MM-DD] [--limit N]
python3 <skill>/scripts/review.py write    [--date YYYY-MM-DD] [--limit N] [--dry-run]
python3 <skill>/scripts/review.py lookback [--date YYYY-MM-DD]
```

`--limit` is 5 by default; 0 means all. Today is in the vault's `timezone` (`.wiki/config.yaml`; the computer's local time zone when it sets none).

## Items

A note is recalled when its frontmatter has `x-wiki-learned: YYYY-MM-DD` and it has a `## Recall` section of questions. The learned day counts as its first review, rated good.

## Recall

1. Run `queue` and tell the user what is due.
2. Run `write --dry-run`, then `write`. It adds up to five due items to `daily/<today>.md` under `## Review`. Each item is a `### [Title](/path.md)` heading, the note's `## Recall` questions, then an empty `**Answer:**` line and an empty `**Rating:**` line. This is v0.1's block format, so daily notes look the same. A note with no questions gets the line `Answer the Recall questions in the linked note.` instead. `write` creates the daily note only when it is missing, changes nothing else, and never lists an item twice.
3. The learner answers from memory, on the item's `**Answer:**` line or in their own words under it. Ask the questions; do not supply the answers. Keep the learner's text intact, and never put it outside this vault.
4. Rate only when the learner gives a rating: write `again`, `hard`, `good` or `easy` on that item's `**Rating:**` line. Never invent or suggest a rating, and leave unrated items blank.

## Look-back

1. Run `lookback`. It is read-only and lists what was recorded 1, 3, 7, 14, 30, 60 and 90 days ago: notes created that day, project records, daily-note bullets, and the vault's Git commits.
   - Commits are the record of what was done. The day is the commit's author date in the vault's `timezone` (the computer's local time zone when it sets none, the same day as today). Merge commits and housekeeping (`chore:` and `index:` subjects, any scope) are skipped. A commit whose scope names a note or project (`projects/<slug>`, `resources/notes/<slug>.md`, `areas/<slug>`) is listed under that note and linked. Other commits go under a `Commits` group. Outside a Git repository there are no commit entries. `log.md` is not read.
2. Pick up to five entries that matter now: a decision, a follow-up, open work or a lesson. Skip routine upkeep and anything already in today's recall items.
3. Put them above the recall items, at the top of `## Review`, one per line:
   `- **N days ago** · [Title](/path.md) — one sentence on why it matters now.`
4. If none qualifies, write `Nothing worth a second look.` as the only look-back line.

## Save

Commit the daily note as `note(daily): <date>`, as llm-wiki-para-daily does. Never push unless the user asks or the vault has `auto_sync: true`.
