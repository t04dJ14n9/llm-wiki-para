Vendored unchanged from https://github.com/kepano/obsidian-skills
(plugins/obsidian/skills/obsidian-markdown) at commit 43d0e1faa2c671b07264cfd5e2406d6f5745eba5,
under the MIT License in LICENSE (Copyright (c) 2026 Steph Ango).

In llm-wiki-para vaults `.obsidian/app.json` sets `useMarkdownLinks: true` and `newLinkFormat: absolute`,
so this skill's own "Vault settings" section already tells agents to write Markdown links.
llm-wiki-para adds one rule: those links start with `/`.
