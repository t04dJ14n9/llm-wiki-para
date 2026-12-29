---
name: llm-wiki-para-daily
description: Daily notes in an llm-wiki-para vault (daily/YYYY-MM-DD.md). Use when the vault's .wiki/config.yaml lists daily under extensions and the user asks for today's note, to plan the day, log something, or review the day.
---

# llm-wiki-para-daily

- **File:** `daily/YYYY-MM-DD.md`, the date in the vault's `timezone` (`.wiki/config.yaml`; the computer's local time zone when it sets none). Create it from `templates/daily.md` in this skill's folder (or `.wiki/templates/daily.md` if the vault has one) only when asked; the user writes in it directly.
- **Sections:** Plan, Log, Captures, Review, Reflection. Append to a section; never rewrite what the user wrote.
- **Exempt from the orphan check.** A daily note needs no map.
- **Lasting knowledge.** Save notes and analysis directly in the wiki and link them from the daily note. Update the relevant map or project records and follow the main skill’s Save steps. Keep unconfirmed proposals as draft notes. Apply the [decision rules](../llm-wiki-para/references/projects.md#following-decisions) before recording any decision.
- **Commit:** `note(daily): <date>`.
- **Local only:** in a shared vault, `/daily/` in `.gitignore` keeps each person's notes on their own machine. Then don't commit them, and don't link to them from shared notes.
