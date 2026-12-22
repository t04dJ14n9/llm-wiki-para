# Code repos and worktrees

The vault never holds code. Every checkout, from any version control system, has one place:

```text
<CODE_ROOT>/<host>/<path>
  github.com/example/home-lab          git: https://github.com/example/home-lab
  p4.example.com/Depot/main/Source     Perforce: //Depot/main/Source on p4.example.com
<repo>/.worktree/<branch>              worktrees
```

- **Find a checkout:** build the path from the card's `resource`, without the scheme, port or trailing `.git`. `CODE_ROOT` can list several folders: try each in order.
- **Get a missing one:** clone or sync it to that path under the first root, with the VCS's own command, when the user wants it on this machine. For Perforce, set the client's `Root` to that folder; its view can stay sparse.

The vault keeps one Repository card per repo in `resources/notes/repo-<name>.md` (template: repository.md).

- **Card keys:** `resource` only: the repository's canonical URL, or its Perforce depot path. No local paths. Mention a checkout outside `CODE_ROOT` in the card's body, not in frontmatter. A project lists its repository cards in its `moc.md`.
- **From a repo to its card:** run `kb.py find --repo` inside the repo. It reads `remote.origin.url` and matches `resource`; every worktree of a repo maps to the same card. If none exists, offer to make one. A Perforce folder has no Git remote, so use `kb.py find <name> --type Repository`.
- **Which vault:** the one whose `.wiki/kb.yaml` lists the repo's host in `repo_hosts`, Perforce hosts included.
- **Citing code:** a permalink pinned to a full commit (`/blob/<sha>/path#L10-L20`), so it survives later commits; never a branch or a local path. For Perforce, pin a changelist: `//depot/<path>@<change>`.

## What goes where

Test: **if the code were rewritten tomorrow, would this still be true and still matter?** Yes means the vault; no means the repo.

| Vault (durable, high level) | Repo docs (detailed, changes with the code) |
| --- | --- |
| Why the project exists, goals, what's open | How to build, run and test |
| Decisions and their reasons, rejected options too | API references, config keys, module walkthroughs |
| Architecture across repos and services | Comments, design notes for one module |
| What was learned: papers, benchmarks, conclusions | Changelogs, migration steps |

Never copy repo docs into the vault; link them. When a repo doc records a decision with lasting reasons, add it as a decision note in the project's `decisions/` and link the repo doc as its source.
