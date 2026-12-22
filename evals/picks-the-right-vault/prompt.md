---
tags: [llm-wiki-para]
max_turns: 40
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

My knowledge vaults are in ./vaults (treat that as VAULT_ROOT). Save this so I don't lose it: our staging deploys kept failing because the build runner's disk was full of old container images. Clearing images older than a week every night fixed it.
