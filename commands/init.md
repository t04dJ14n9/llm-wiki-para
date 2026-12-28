---
description: Start an llm-wiki-para vault in the first VAULT_ROOT folder (default ~/vaults), or add what an existing vault lacks. Never overwrites.
argument-hint: <name> [--lang zh-CN] [--description "..."] [--templates]
---

Load the llm-wiki-para skill, then follow its `references/init.md` with these arguments: $ARGUMENTS

Run the script as `python3 <llm-wiki-para skill folder>/scripts/wiki.py init ...` (`python` on Windows). Show the user what it added and what it left alone. If `VAULT_ROOT` or `CODE_ROOT` is unset, set them up first as that file says. Ask before running `wiki.py setup --yes`.
