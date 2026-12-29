# Code repos and worktrees

The vault never holds code. Every checkout, from any version control system, has one place:

```text
<CODE_ROOT>/<host>/<path>
  github.com/example/home-lab          Git, resource: https://github.com/example/home-lab
  p4.example.com/Depot/main/Source     Perforce, resource: p4://p4.example.com/Depot/main/Source
<repo>/.worktree/<branch>              worktrees
```

- **Which VCS:** the path doesn't say. Read it from the card's `resource`: `p4://` is Perforce, any other repository URL is Git. Without a card, look in the checkout: `.git` means Git, a `P4CONFIG` file (often `.p4config`) means Perforce. With neither, ask the user; don't guess from the host's name.
- **Find a checkout:** build the path from the card's `resource`, without the scheme, port or trailing `.git`. Run `wiki.py roots`, choose the host by its description, then try matching folders in order. On an SSH host, run Git, worktrees, builds and language servers there. See [machine-specific roots](init.md#machine-specific-roots-and-ssh).
- **Get a missing one:** clone or sync it to that path under the first root, with the VCS's own command, when the user wants it on this machine. For Perforce, set the client's `Root` to that folder; its view can stay sparse.

The vault keeps one Repository card per repo in `resources/notes/repo-<name>.md` (template: repository.md).

- **Card keys:** `resource` only: the repository's canonical URL, or `p4://<server host>/<depot path>` for Perforce, naming the folder that is checked out, without `/...`. `p4://` is this skill's notation: for `p4` commands, drop the scheme and host to get `//<depot path>`. No local paths. Mention a checkout outside `CODE_ROOT` in the card's body, not in frontmatter. A project lists its repository cards in its `moc.md`.
- **From a repo to its card:** run `wiki.py find --repo` inside the repo. It reads `remote.origin.url` and matches `resource`; every worktree of a repo maps to the same card. If none exists, offer to make one. A Perforce folder has no Git remote, so use `wiki.py find <name> --type Repository`.
- **Which vault:** the one whose `.wiki/config.yaml` lists the repo's host in `repo_hosts`, Perforce hosts included.
- **Citing code:** a permalink pinned to a full commit (`/blob/<sha>/path#L10-L20`), so it survives later commits; never a branch or a local path. For Perforce, pin a changelist: `//depot/<path>@<change>`.

## What goes where

Test: **if the code were rewritten tomorrow, would this still be true and still matter?** Yes means the vault; no means the repo.

| Vault (durable, high level) | Repo docs (detailed, changes with the code) |
| --- | --- |
| Why the project exists, goals, what's open | How to build, run and test |
| Decisions and their reasons, rejected options too | API references, config keys, module walkthroughs |
| Architecture across repos and services | Comments, design notes for one module |
| What was learned: papers, benchmarks, conclusions | Changelogs, migration steps |

Link to repo docs without copying them into the vault. If a lasting decision is missing, cite the repo doc in a draft proposal note under the project’s `notes/` and link it from the project map. [Confirm the decision with the user](projects.md#following-decisions) before adding it to project records.
