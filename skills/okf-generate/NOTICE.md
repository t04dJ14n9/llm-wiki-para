Vendored unchanged from https://github.com/open-knowledge-format/open-knowledge-format
(skills/okf-generate) at commit dfef2d1572aba0f9a1b7d305f6cf02836b62cce1,
under the Apache License 2.0 in LICENSE.md. Copyright the Open Knowledge Format contributors.
Only this NOTICE.md and the LICENSE.md copy were added.

In llm-wiki-para vaults the llm-wiki-para skill decides where files go, how links are written (from the vault root,
with a leading /), and how index.md is made (`kb.py index`); llm-wiki-para vaults keep no log.md, because
Git history is the log (`kb.py log`). Everything else in this skill applies as written.
To update: copy skills/okf-generate from a newer commit, change the commit above, and run
`kb.py check --okf` on a scratch vault.
