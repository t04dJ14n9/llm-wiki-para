<h1 align="center">llm-wiki-para</h1>

<p align="center">
  <strong>Build a knowledge base with the coding agent you already use.</strong><br>
  Keep the sources, connect the notes, and track each change in Git.
</p>

<p align="center">
  <a href="#install">Install</a> &nbsp; · &nbsp;
  <a href="#first-vault">First vault</a> &nbsp; · &nbsp;
  <a href="#inside-the-vault">Layout</a> &nbsp; · &nbsp;
  <a href="#find-a-project">Projects</a> &nbsp; · &nbsp;
  <a href="#project-history">Project history</a> &nbsp; · &nbsp;
  <a href="#the-script">Commands</a> &nbsp; · &nbsp;
  <a href="#okf">OKF</a>
</p>

![A paper from the inbox becomes a linked note on spaced practice and a decision in a study project](docs/vault-workflow.svg)

**Claude Code · Codex · Cursor · Gemini CLI** &nbsp; / &nbsp; **Markdown · Git · OKF 0.3**

Drop a paper into `inbox/`. Ask your agent to file it, cite the exact passage, and link it to a project. The PDF stays in `assets/`, its full text stays in a source note, and your interpretation goes in a separate note. You can follow a claim back to a page or use Git to see how your thinking changed.

The agent writes notes directly in the wiki, including drafts and analysis. Each save updates relevant maps, indexes and project records and gets a local Git commit. Reserve `inbox/` for notes you write and files or clips you put there. The agent files or discards only the items you choose.

New decisions and changes to existing decisions, including retirement, need your explicit approval. Until then a proposal stays a draft note. Nothing is pushed unless you ask or the vault turns on automatic sync.

## Try a reading workflow

> I put a paper about spaced recall in my inbox. Keep the original, find the passage on review intervals, and link it to my study plan. Save your analysis as a separate concept note.

The source and analysis are available immediately. If you confirm a change to your study plan, the agent can record the decision too.

| What you can open | What you find |
| --- | --- |
| `resources/notes/recall.md` | The complete source text and a link to the original paper |
| `resources/notes/review.md` | Your explanation and a citation such as `[p. 7](/assets/recall.pdf#page=7)` |
| `projects/study/decisions/001-….md` | One decision, its status and reasons, and in its backlinks everything that cites it |
| `index.md` | The top-level folders, then notes with a short description |

Open the vault with Obsidian, VS Code or any Markdown editor. For side-by-side notes and papers, **VSCodian** adds Live Preview, PDF highlights and links back to the quoted passage in VS Code and Cursor.

## Inside the vault

Organize actions with **PARA**. Group reusable knowledge with **maps of content**, so a note can belong to several subjects without being duplicated.

```text
vault/
├── index.md             Start here
├── inbox/               Your notes, clips and files awaiting selection
├── projects/<project>/
│   ├── overview.md      Goal, scope and maps
│   ├── todo.md          Questions and tasks by topic, ticked when done
│   ├── log.md           What was done, by date
│   ├── decisions/       One note per choice, with its status and reasons
│   ├── facts/           One note per finding, with its evidence
│   ├── moc.md           Project map
│   └── notes/           Project reports and evidence
├── areas/               Ongoing responsibilities and the tools for them
├── resources/
│   ├── moc.md           Map of reusable knowledge
│   └── notes/           Source texts and your own notes
├── archives/            Finished projects and areas
├── assets/              Original documents and images in Git LFS
└── daily/               Optional plans and review prompts
```

**Find a file.** Start at `index.md`. Each index lists immediate children. Folders come first. The index groups direct notes by `status` under `## stable`, `## draft` and `## deprecated`, skipping empty groups. Even a single group keeps its heading. Within each group, notes follow ascending filename order except for numbered records. Each note link shows the filename without `.md` followed by a short description. A folder appears when it has an eligible typed note anywhere in its tree. Maps and extracts count. Use `wiki.py find <words>` to search across the vault or `rg` to search the text.

**Retired notes.** Keep the original text and sources at the old path. Set `status: deprecated` and point `superseded_by` to the replacement. Retired notes appear last in every folder index, including archives and numbered decision and fact registers. A search for an old title returns the replacement once. Use `wiki.py find <words> --include-deprecated` to see original matches, or `-[status:deprecated]` in Obsidian Search to exclude retired pages.

**Folder rows.** After adding the first eligible note, run `wiki.py index`. A folder row is just its name and link, for example `- [study/](/projects/study/index.md)`. To say what a folder holds, write it in a note inside it, such as `overview.md`. Later edits to a note’s description update only the index beside it. Retired notes remain listed. Moving the last note out of a branch removes its generated indexes and folder rows. Preview changes with `wiki.py index --check`.

**Browse by subject.** Open `moc.md` in Outline to see topics and nested subtopics. A Kubernetes map might branch into networking and the control plane. `wiki.py check` warns when a map section exceeds 20 direct entries. Set `moc_group_limit` in `.wiki/config.yaml` to change that threshold.

In VS Code Explorer, `AGENTS.md`, `README.md` and `index.md` stay visible together at the root. Only the root index has OKF frontmatter. The pre-commit hook builds indexes from staged edits. See [folder indexes and migration](skills/llm-wiki-para/references/conventions.md#folder-indexes) for the format and upgrade steps.

**Keep the history readable.** A project's log and facts only grow. Git records revisions, and session sync only fast-forwards, keeping uncommitted edits. The optional [daily](skills/llm-wiki-para-daily/SKILL.md) and [review](skills/llm-wiki-para-review/SKILL.md) skills bring earlier material back for recall.

## Check the wiki periodically

Ask the agent to [lint the vault](skills/llm-wiki-para/references/content-review.md). It combines structural checks with a review of contradictions, stale claims, duplicate explanations and missing cross-references. Choose a scope or cadence that fits the vault. A review alone leaves the files unchanged.

> Review the last month of edits and their neighbors. Show me which notes answer the same question, what a merge would preserve and where a link would be enough.

## Find a project

![The Study plan map in VSCodian, with Projects and Outline open beside it](docs/projects.png)

In the VSCodian preview build, run **View: Show VSCodian** and expand **Projects**. Start with **Resources** for the shared map, or expand a project to open its overview, map or logs. Archived projects stay folded under **Archives**. The tree shows only the files you have.

For example, to find the evidence behind a study plan, open **Study plan → Map**. Choose **Review intervals** in **Outline**, then follow the link to the experiment. To see why you picked that interval, open **Study plan → Decisions**. The individual notes stay off the sidebar.

You can follow the same route in any Markdown editor. Start at `projects/<name>/moc.md` for the project or `resources/moc.md` for reusable research. Each map links to its own `notes/` folder.

## Install

Start with Python 3.9+, Git and Git LFS. Node is not needed. Install from a local clone so you can inspect the skill before running it.

```sh
git clone https://github.com/t04dJ14n9/llm-wiki-para.git
cd llm-wiki-para
```

For PDF extraction, install `uv` so the ingest tools can run with `uvx`.

### Running the Python helper

Run `wiki.py` directly with Python 3.9 or newer from the folder you want to work in.
For an installation in `~/.agents/skills`, use these commands.

```sh
python3 ~/.agents/skills/llm-wiki-para/scripts/wiki.py roots
```

```powershell
python "$HOME/.agents/skills/llm-wiki-para/scripts/wiki.py" roots
```

For plugin installs, use the script in the installed skill directory. The examples
below use `wiki.py` as shorthand. No extra launcher or package installation is needed.

### Vault and code folders

Tell the agents where your vaults and your code live. Each variable can list several folders, separated by `:` (`;` on Windows).

```sh
export VAULT_ROOT="$HOME/vaults"          # vaults at <root>/<name>/
export CODE_ROOT="$HOME/code:/data/p4"    # checkouts at <root>/<host>/<path>, Git or Perforce
```

Put them in your shell profile, and under `env` in `~/.claude/settings.json` for Claude Code. `wiki.py setup` then writes the folders into the user-level block. Or ask your agent to do it: the steps are in [vault and code roots](skills/llm-wiki-para/references/init.md#vault-and-code-roots).

For [machine-specific roots and SSH](skills/llm-wiki-para/references/init.md#machine-specific-roots-and-ssh), add `~/.config/llm-wiki-para/roots.json` and run `wiki.py roots`. Each path can include an SSH alias and a one-line description. Local vault operations stay on this machine.

### Claude Code

```text
/plugin marketplace add .
/plugin install llm-wiki-para@llm-wiki-para
```

You get the skills, `/llm-wiki-para:init`, and the SessionStart hook. It syncs every vault, tells the agent where they are, and lists what it pulled and the last 10 commits of the vault in use: the one around the current folder, or the one whose `repo_hosts` has the current repo's host. It runs again after `/clear` and after compaction.

**Updates.** Claude Code leaves auto-update off for a marketplace like this one. To turn it on, open `/plugin`, **Marketplaces**, `llm-wiki-para`, or set it in `~/.claude/settings.json`:

```json
{"extraKnownMarketplaces": {"llm-wiki-para": {"source": {"source": "github", "repo": "t04dJ14n9/llm-wiki-para"}, "autoUpdate": true}}}
```

Every agent with the session-start hook also looks for a newer version on GitHub once a day, and tells you how to update that copy. It sends nothing about you or your vaults and installs nothing by itself. Set `WIKI_RELEASE_URL` to an empty value to turn the check off.

### Codex

```sh
codex plugin marketplace add t04dJ14n9/llm-wiki-para
codex plugin add llm-wiki-para@llm-wiki-para
```

Then open `/hooks` in Codex and trust the plugin's hooks: Codex skips them until you do, and again after an update changes them. Codex updates a plugin installed from GitHub by itself when it starts. A plugin installed from a local clone stays as it is until you run `codex plugin add` again.

If you also keep the copies below for Cursor or Gemini CLI, Codex shows each skill twice. Turn a copy off in `~/.codex/config.toml`, one entry per skill, with its full path:

```toml
[[skills.config]]
path = "/home/you/.agents/skills/llm-wiki-para/SKILL.md"
enabled = false
```

### Cursor and Gemini CLI, or Codex without the plugin

```sh
mkdir -p ~/.agents/skills && cp -R skills/. ~/.agents/skills/
```

On Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force "$HOME\.agents\skills" | Out-Null
Copy-Item -Recurse -Force skills\* "$HOME\.agents\skills\"
```

This copies the six skills to `~/.agents/skills/`, which Codex, Cursor and Gemini CLI all read. Run it again after `git pull` to update. If you have Node, `npx skills add . -g --agent codex cursor gemini-cli --skill '*'` also works. Then add the user-level block, which tells the agent the vaults exist and when to use them:

```sh
python3 ~/.agents/skills/llm-wiki-para/scripts/wiki.py setup          # shows the diff, asks; writes ~/.claude/CLAUDE.md, ~/.codex/AGENTS.md, ~/.gemini/GEMINI.md
python3 ~/.agents/skills/llm-wiki-para/scripts/wiki.py setup --print  # for Cursor: paste into Settings > Rules > User Rules
```

Optional start-of-session sync:

- **Codex without the plugin:** merge `docs/codex/hooks.json` into `~/.codex/hooks.json`, then trust it once with `/hooks`.
- **Cursor:** merge `docs/cursor/hooks.json` into `~/.cursor/hooks.json`. Cursor's sessionStart context doesn't always reach the model, so the user-level block also tells the agent to run `wiki.py sync` before it writes.
- **Gemini CLI:** no hook yet; the user-level block in `~/.gemini/GEMINI.md` tells the agent to run `wiki.py sync` before it writes.

<details>
<summary>Compare agent support and startup hooks</summary>


| | Claude Code | Codex | Cursor | Gemini CLI |
| --- | --- | --- | --- | --- |
| Skills | plugin, auto-loaded | plugin, or `~/.agents/skills/` | `~/.agents/skills/` | `~/.agents/skills/` |
| `/llm-wiki-para:init` | slash command | ask "set up an llm-wiki-para vault"; the skill's references/init.md has the steps | same as Codex | same as Codex |
| Sync on start | plugin hook | plugin hook, or optional `hooks.json`; trusted in `/hooks` | optional `hooks.json`; the user-level line is the backstop | the user-level line |
| User-level line | `wiki.py setup` writes `~/.claude/CLAUDE.md` | `~/.codex/AGENTS.md` | paste `setup --print` into User Rules | `~/.gemini/GEMINI.md` |
| PDF viewer tools (optional) | when a viewer's MCP server is configured | same | same | same |

</details>

### Updating the inbox rules

When upgrading an existing installation, review `wiki.py setup --dry-run` and refresh your user-level instructions with `wiki.py setup`. Older vaults may still have their own inbox rule in `AGENTS.md`. The vault’s rule takes precedence and `init` leaves it intact. See [upgrading earlier inbox rules](skills/llm-wiki-para/references/init.md#upgrading-earlier-inbox-rules).

## First vault

```sh
python3 skills/llm-wiki-para/scripts/wiki.py init reading --description "Reading notes, papers and study plans."
```

In Claude Code, run `/llm-wiki-para:init reading` instead. The vault lives in `reading/` in your first `VAULT_ROOT` folder, `~/vaults/` by default. A fresh vault starts with `resources/moc.md` and just two indexes, `index.md` and `resources/index.md`. Other folders get indexes with their first eligible note. By default, `init` sets up Git LFS, installs a pre-commit hook and creates one commit. On an existing folder, `init` adds only what is missing. See [vault setup](skills/llm-wiki-para/references/init.md) for editor settings, Git LFS, hooks and other defaults.

## Note names

Name files in any language, with spaces and mixed case. To use the filename as the note's title too, set this in `.wiki/config.yaml`.

```yaml
titles: filename
```

For example, `Python 入门.md` gets `title: "Python 入门"`. Run `wiki.py check` to see mismatches and `wiki.py check --fix` to update titles and indexes. The [naming rules](skills/llm-wiki-para/references/init.md#file-names) also cover renaming and extraction. By default a title is independent of its filename. A vault that wants ASCII slugs can set `filenames: ascii`.

## Project history

Questions and tasks are checkboxes in `todo.md`, under a heading per topic, so an editor's outline shows them. Finished items stay in place, ticked. What was done goes into `log.md` under dated headings, newest first, and earlier lines never change. Each decision and each finding is a numbered note of its own in `decisions/` or `facts/`, so its backlinks show what cites it; a generated index lists them by descending number within each status group. Only a decision's status changes later. `wiki.py check` compares all three with Git history. Projects that keep them in `decisions.md` and `facts.md` still work, and `wiki.py split` converts one. The pre-commit hook checks the staged version. See [projects](skills/llm-wiki-para/references/projects.md).

## The script

Run commands from the vault root. Here `wiki.py` stands for `python3 /path/to/llm-wiki-para/skills/llm-wiki-para/scripts/wiki.py`.

```text
wiki.py find --vaults | <words> | --key <url|id|sha256> | --file <path> | --repo
wiki.py check [--staged] [--fix] [--archive] [--okf | --okf-raw]
wiki.py index [--check]
wiki.py mv <from> <to>
wiki.py sync [--vault v] [--hook] [--background] [--format cursor]
wiki.py log [path] [--since 7.days]
wiki.py refresh [note...] [--dry-run] [--changed | --unchanged]
wiki.py reviewed <note>...
wiki.py init <name> [...]
wiki.py hash <file>
wiki.py extract /assets/<file> [--type TYPE | --secondary] [--title TITLE]
wiki.py setup [--remove] [--yes] [--dry-run] [--print]
```

`sync` fetches every vault in parallel (8 s each, no prompts) and only ever fast-forwards a clean vault that is behind. It warns about a vault that is behind with local changes, diverged, or mid-merge, notes unpushed commits, says when it is offline, skips a vault with `index.lock`, and starts `git lfs pull` in the background after a fast-forward. It never merges, rebases, stashes, resets or pushes, unless the vault turns on automatic sync.

**Automatic sync.** With `auto_sync: true` in a vault's `.wiki/config.yaml`, `sync` also pushes local commits, after rebasing them when the remote moved. The rebase runs in a temporary worktree, so uncommitted edits stay as they are; when both sides changed the same lines, nothing changes and the agent asks you. It never force-pushes and never commits for you. The Claude Code plugin syncs at session start and session end. The setting is committed with the vault, so it applies to everyone who shares it.

## Sources

Keep the original in `/assets/<slug>.<ext>` under Git LFS. Run `wiki.py extract /assets/<slug>.pdf --title "<title>"` to create `resources/notes/<slug>.md`. The note holds the full text after an `Original:` link. Complete the frontmatter with the canonical URL, authors, publication date, page count when known and a one-sentence summary in `description`. Web clips and video transcripts become the source notes directly. Their originals can stay online.

For evidence that belongs to just one project, add `--project projects/study` to the extraction command. The source note goes in `projects/study/notes/`. Add it to `projects/study/moc.md` under the relevant topic. Keep the original in `assets/`.

Search the source note for exact quotes. Keep its text unchanged. Put analysis, takeaways and recall questions in concept notes (`type: Note`) that link the source and cite pages such as `[p. 4](/assets/<slug>.pdf#page=4)`.

For another file of the same source, use `wiki.py extract /assets/<slug>-2.pdf --secondary` and add the printed entry to the source note's `x-wiki-files`. Link the source once in the map. Its folder index lists the source and each typed extract separately.

## OKF

llm-wiki-para notes are OKF 0.3 concepts, and llm-wiki-para ships the official okf-generate and okf-consume skills unchanged, pinned to one upstream commit. The llm-wiki-para skill sends every write through okf-generate's rules (sources and footnotes for claims, honest `generated`, no invented `verified`) and overrides six of its steps: llm-wiki-para's folders, links from the vault root, indexes from `wiki.py index`, no `log.md`, an explicit `status` on every note, and moves with `wiki.py mv` instead of deprecated stubs. `wiki.py check --okf` runs okf-generate's validator on a vault; it needs PyYAML or uv. If you also install the upstream OKF plugin, you will have two copies of these skills, so install only one.

The normal OKF report separates expected findings in preserved captures and non-concept files. Inbox findings stay visible. Use `wiki.py check --okf-raw` for all upstream findings. [How to read the report](skills/llm-wiki-para/references/conventions.md#reading-the-okf-report).

<details>
<summary>Repository guide and bundled skills</summary>


```text
.claude-plugin/                   plugin.json and marketplace.json (Claude Code)
commands/init.md                  /llm-wiki-para:init (Claude Code)
hooks/hooks.json                  SessionStart: sync every vault (Claude Code)
skills/llm-wiki-para/             the core skill: SKILL.md, references/, templates/, clipper/, scripts/wiki.py
skills/llm-wiki-para-daily/       daily notes extension
skills/llm-wiki-para-review/      recall and look-back extension (scripts/review.py)
skills/obsidian-markdown/         vendored from kepano/obsidian-skills (MIT)
skills/okf-generate/              vendored from open-knowledge-format (Apache-2.0): OKF writing rules and validator
skills/okf-consume/               vendored from open-knowledge-format (Apache-2.0): reading OKF bundles with trust checks
docs/codex/hooks.json             optional SessionStart hook for Codex
docs/cursor/hooks.json            optional sessionStart hook for Cursor
tests/run.py                      runs tests/test_wiki.py in parallel: python tests/run.py
```

`skills/` is the single source of truth: Claude Code and Codex load it through the plugin, and the same folders are copied to `~/.agents/skills/` for Codex, Cursor and Gemini CLI. `scripts/wiki.py` lives inside the llm-wiki-para skill so every install carries it.

New vaults use `.wiki/config.yaml`, `x-wiki-*` extension fields and `wiki:` markers. To upgrade an existing vault, run `wiki.py migrate` to preview the changes and `wiki.py migrate --apply` to write them. The helper renames top-level extension keys, the settings file and the Web Clipper template. It leaves note bodies and original attribution intact. Review the diff before committing. Update any custom hooks or agent instructions pointing to the old script, then reimport the clipper template if you use it.

</details>

## Version 0.3 limits

- There is no automatic converter for existing claude-obsidian vaults. Review existing content before moving it into the new layout.
- Daily notes and recall are bundled. PDF annotation storage belongs to your reader.

## License

llm-wiki-para is released under the MIT License (see `LICENSE`). The vendored `skills/obsidian-markdown/` keeps its own MIT License, and `skills/okf-generate/` and `skills/okf-consume/` keep the Apache License 2.0, each with its own license file and a NOTICE.md naming the upstream commit.
