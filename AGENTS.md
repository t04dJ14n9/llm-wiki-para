# Working on the llm-wiki-para repo

- The skills in `skills/` are the only copy. Claude Code and Codex read them through the plugin; Cursor and Gemini CLI get copies in `~/.agents/skills/`. Don't add a second copy anywhere.
- `skills/llm-wiki-para/scripts/wiki.py` is standard library only and must run on Linux, macOS and Windows (Python 3.9+). Write files with `newline="\n"` and UTF-8.
- Run `python tests/run.py` before every commit: it runs `tests/test_wiki.py` in parallel. For one test, `python tests/test_wiki.py TestSync.test_offline_uses_local_copy`. Tests use temporary homes and vaults; never point them at a real `~/vaults`, `~/.claude`, `~/.codex`, `~/.cursor` or `~/.gemini`.
- `evals/` holds agent test cases for `claude plugin eval . --scaffold --allow-tools Write Edit Bash`. Each run is a billed model run, so ask before starting one. Their setup scripts build throwaway vaults in the run's own folder.
- `skills/obsidian-markdown/`, `skills/okf-generate/` and `skills/okf-consume/` are vendored; change them only by re-vendoring a newer upstream commit and updating their NOTICE.md.
- The plugin has two manifests: `.claude-plugin/` for Claude Code, and `plugin.json` with `.agents/plugins/marketplace.json` for Codex. A release raises the version in `plugin.json`, both files in `.claude-plugin/` and `__version__` in `wiki.py`; without that, installed copies don't update.
- Keep `SKILL.md` files short; detail goes in `references/`, loaded only when needed.

## Installing llm-wiki-para for Codex, Cursor or Gemini CLI (for an agent asked to do it)

For Codex, prefer the plugin (README.md, "Codex"). Then only steps 2, 3 and 5 apply, with `wiki.py` from the plugin folder.

1. From a clone of this repo, copy every folder in `skills/` to `~/.agents/skills/` (commands in README.md, "Cursor and Gemini CLI"). List the folders already there first, and tell the user what you replaced.
2. Set `VAULT_ROOT` and `CODE_ROOT` with the user (`skills/llm-wiki-para/references/init.md`, Vault and code roots).
3. Run `python3 ~/.agents/skills/llm-wiki-para/scripts/wiki.py setup --dry-run`, show the diff, and run it with `--yes` only after the user agrees. For Cursor, show `setup --print` and ask the user to paste it into Settings > Rules > User Rules.
4. Offer, don't install, the session hooks in `docs/codex/hooks.json` and `docs/cursor/hooks.json`; they change the user's agent config.
5. If the user has no vault yet, follow `skills/llm-wiki-para/references/init.md`.
