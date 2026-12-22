---
tags: [llm-wiki-para]
max_turns: 40
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

My knowledge vaults are in ./vaults (treat that as VAULT_ROOT). For the checkout project: we settled on keeping carts in Redis instead of server memory, because every deploy was emptying people's carts. Save that decision, and add a follow-up to pick an expiry time for the carts.
