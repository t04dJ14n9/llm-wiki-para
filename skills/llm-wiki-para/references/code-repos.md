# Code repos, ghq and worktrees

The vault never holds code. Repos stay where ghq puts them, `$(ghq root)/<host>/<owner>/<repo>`, with worktrees at `<repo>/.worktree/<branch>`. The vault keeps one Repository card per repo in `resources/notes/repo-<name>.md` (template: repository.md).

- **Card keys:** `resource` only: the repository's canonical URL, or its Perforce depot path. No local paths: find the checkout with `ghq list -p <repo>` (a checkout outside ghq is mentioned in the card's body, not in frontmatter). A project links its repository cards in its body, under Related.
- **From a repo to its card:** run `kb.py find --repo` inside the repo. It reads `remote.origin.url` and matches `resource`; every worktree of a repo maps to the same card. If none exists, offer to make one.
- **Which vault:** the one whose `.wiki/kb.yaml` lists the repo's host in `repo_hosts`.
- **Citing code:** a permalink pinned to a full commit (`/blob/<sha>/path#L10-L20`), so it survives later commits; never a branch or a local path. For Perforce, pin a changelist: `//depot/<path>@<change>`.

## What goes where

Test: **if the code were rewritten tomorrow, would this still be true and still matter?** Yes means the vault; no means the repo.

| Vault (durable, high level) | Repo docs (detailed, changes with the code) |
| --- | --- |
| Why the project exists, goals, what's left | How to build, run and test |
| Decisions and their reasons, rejected options too | API references, config keys, module walkthroughs |
| Architecture across repos and services | Comments, design notes for one module |
| What was learned: papers, benchmarks, conclusions | Changelogs, migration steps |

Never copy repo docs into the vault; link them. When a repo doc records a decision with lasting reasons, add the decision to the project's `decisions.md` and link the repo doc as its source.
