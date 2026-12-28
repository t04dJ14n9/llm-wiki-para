"""Spaced recall and look-back for an llm-wiki-para vault. Standard library only (3.9+).

    python3 review.py [queue|write|lookback] [--date YYYY-MM-DD] [--limit N] [--vault PATH] [--dry-run]

  queue     the recall items due on the date, most forgotten first (--limit, default 5; 0 = all)
  write     add up to --limit of them to the date's daily note under ## Review, unrated.
            Creates that daily note only when it is missing. --dry-run prints and writes nothing.
  lookback  what the vault recorded 1, 3, 7, 14, 30, 60 and 90 days earlier: notes created,
            project records, daily-note bullets and the vault's Git commits (read-only)

An item is a note with an `x-wiki-learned: YYYY-MM-DD` date and a `## Recall` section. Each
block written to `## Review` carries the note's questions (v0.1's format). Nothing
is stored: each schedule is replayed from the ratings under `## Review` in the daily notes
(`**Rating:** again|hard|good|easy`; the older `**Result:** pass|miss` counts as good|again).
The learned day counts as a first `good`. The replay runs through FSRS-6 with the published
default weights and 90% desired retention, so the same files always give the same schedule.

The vault is --vault PATH, else the folder holding `.wiki/config.yaml` at or above the working
directory. Its `timezone`, or the computer's local time zone when it has none, sets today.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, unquote
from zoneinfo import ZoneInfo

SETTINGS = Path(".wiki") / "config.yaml"
DAILY_LIMIT = 5
OFFSETS = (1, 3, 7, 14, 30, 60, 90)
RESERVED = ("index.md", "log.md")
REVIEW_HEADINGS = ("review", "recall review")
RECORDS = ("tasks", "facts", "decisions")
DAILY_SECTIONS = ("Log", "Reflection")

# ----------------------------------------------------------------------------- FSRS-6

DEFAULT_WEIGHTS = (
    0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
    1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542,
)
RETENTION = 0.9
RATINGS = {"again": 1, "hard": 2, "good": 3, "easy": 4}
STABILITY_MIN = 0.001
MAX_INTERVAL = 36500


@dataclass(frozen=True)
class Card:
    stability: float
    difficulty: float


class Scheduler:
    """FSRS-6 with the default weights. Retrievability after t days is (1 + F t / S) ** -w20,
    so a card with stability S is recalled 90% of the time after S days."""

    def __init__(self, retention: float = RETENTION) -> None:
        self.w = DEFAULT_WEIGHTS
        self.retention = retention
        self.decay = -self.w[20]
        self.factor = 0.9 ** (1 / self.decay) - 1

    def retrievability(self, elapsed_days: float, stability: float) -> float:
        return (1 + self.factor * max(elapsed_days, 0) / stability) ** self.decay

    def interval(self, stability: float) -> int:
        days = stability / self.factor * (self.retention ** (1 / self.decay) - 1)
        return int(min(max(round(days), 1), MAX_INTERVAL))

    def _init_difficulty(self, grade: int, clamp: bool = True) -> float:
        d = self.w[4] - math.exp(self.w[5] * (grade - 1)) + 1
        return min(max(d, 1.0), 10.0) if clamp else d

    def _next_difficulty(self, d: float, grade: int) -> float:
        delta = -self.w[6] * (grade - 3)
        damped = d + delta * (10 - d) / 9
        reverted = self.w[7] * self._init_difficulty(4, clamp=False) + (1 - self.w[7]) * damped
        return min(max(reverted, 1.0), 10.0)

    def _short_term(self, s: float, grade: int) -> float:
        w = self.w
        increase = math.exp(w[17] * (grade - 3 + w[18])) * s ** -w[19]
        if grade >= 3:
            increase = max(increase, 1.0)
        return s * increase

    def _recall(self, s: float, d: float, r: float, grade: int) -> float:
        w = self.w
        hard = w[15] if grade == 2 else 1.0
        easy = w[16] if grade == 4 else 1.0
        return s * (1 + math.exp(w[8]) * (11 - d) * s ** -w[9] * (math.exp(w[10] * (1 - r)) - 1) * hard * easy)

    def _forget(self, s: float, d: float, r: float) -> float:
        w = self.w
        long_term = w[11] * d ** -w[12] * ((s + 1) ** w[13] - 1) * math.exp(w[14] * (1 - r))
        short_term = s / math.exp(w[17] * w[18])
        return min(long_term, short_term)

    def first(self, grade: int) -> Card:
        return Card(max(self.w[grade - 1], STABILITY_MIN), self._init_difficulty(grade))

    def review(self, card: Card | None, grade: int, elapsed_days: float) -> Card:
        """The card after a review graded 1-4, `elapsed_days` after the previous one."""
        if card is None:
            return self.first(grade)
        s, d = card.stability, card.difficulty
        if elapsed_days < 1:
            s2 = self._short_term(s, grade)
        else:
            r = self.retrievability(elapsed_days, s)
            s2 = self._recall(s, d, r, grade) if grade > 1 else self._forget(s, d, r)
        return Card(max(s2, STABILITY_MIN), self._next_difficulty(d, grade))


# ----------------------------------------------------------------------------- vault and notes


class VaultError(Exception):
    pass


_KEY = re.compile(r"^([A-Za-z0-9_][\w.\-]*)[ \t]*:(?:[ \t]+(.*))?$")


def _scalar(raw: str) -> str:
    value = raw.strip()
    if value[:1] in ("'", '"') and len(value) >= 2 and value[-1] == value[0]:
        return value[1:-1]
    return re.split(r"[ \t]+#", value, maxsplit=1)[0].strip()


def parse_mapping(text: str) -> dict[str, str]:
    """Top-level `key: value` scalars. Indented lines (nested maps, lists) are skipped."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip() or line[0] in " \t#":
            continue
        match = _KEY.match(line)
        if match:
            found[match[1]] = _scalar(match[2] or "")
    return found


def split_frontmatter(text: str) -> tuple[str, str]:
    """(frontmatter, body); the frontmatter is empty when the note has none."""
    lines = text.split("\n")
    if lines[0].rstrip() != "---":
        return "", text
    for i in range(1, len(lines)):
        if lines[i].rstrip() in ("---", "..."):
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
    return "", text


_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
_COMMENT = re.compile(r"<!--.*?-->|%%.*?%%", re.DOTALL)
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)")
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
_SECTION_HEADING = re.compile(r"^(#{1,2})[ \t]+(.+?)[ \t#]*$", re.MULTILINE)
_LINK = re.compile(
    r"(!?)\[((?:[^\[\]\n]|\[[^\[\]\n]*\])*)\]\(((?:[^()\s]|\([^()\s]*\))+)(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'))?\)"
)
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_LINK_SAFE = "/._-~!$&'*+,;=:@"


def _blank(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


def mask(text: str) -> str:
    """The same text, same length and line breaks, with fenced code, comments and code spans blanked."""
    out: list[str] = []
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        if fence is None:
            opened = _FENCE_OPEN.match(line)
            if opened:
                fence = opened[1]
                out.append(_blank(line))
            else:
                out.append(line)
            continue
        closed = _FENCE_CLOSE.match(line)
        out.append(_blank(line))
        if closed and closed[1][0] == fence[0] and len(closed[1]) >= len(fence):
            fence = None
    masked = "".join(out)
    masked = _COMMENT.sub(lambda m: _blank(m[0]), masked)
    return _CODE_SPAN.sub(lambda m: _blank(m[0]), masked)


@dataclass
class Note:
    path: Path
    meta: dict[str, str]
    body: str

    @property
    def type(self) -> str:
        return self.meta.get("type", "")

    @property
    def is_concept(self) -> bool:
        return self.path.name not in RESERVED and bool(self.type)

    @property
    def is_catalog(self) -> bool:
        return self.type == "MOC" or self.meta.get("methodology_role") == "moc"

    @property
    def title(self) -> str:
        value = self.meta.get("title", "").strip()
        if value:
            return value
        for level, text in headings(self):
            if level == 1:
                return text
        return self.path.stem


def read_note(path: Path) -> Note:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    fm, body = split_frontmatter(text)
    fm = re.sub(r"(?m)^x-kb-(?=[A-Za-z0-9_-]+[ \t]*:)", "x-wiki-", fm)
    return Note(path, parse_mapping(fm), body)


def headings(note: Note) -> list[tuple[int, str]]:
    """(level, text) of each ATX heading outside code, read from the original text."""
    found: list[tuple[int, str]] = []
    for raw, hidden in zip(note.body.split("\n"), mask(note.body).split("\n")):
        if re.match(r"^#{1,6}[ \t]+", hidden):
            match = _HEADING.match(raw)
            if match:
                found.append((len(match[1]), match[2].strip()))
    return found


def has_heading(note: Note, text: str, level: int) -> bool:
    return any(lvl == level and found.lower() == text.lower() for lvl, found in headings(note))


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def github_slug(text: str) -> str:
    text = re.sub(r"[`*~]", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def clip(text: str, n: int = 200) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def settings_path(root: Path) -> Path:
    config = root / SETTINGS
    return config if config.is_file() else root / ".wiki/kb.yaml"


def find_vault(explicit: str | None, start: Path) -> Path:
    if explicit:
        root = Path(explicit).expanduser().resolve()
        if not settings_path(root).is_file():
            raise VaultError(f"{root} has no .wiki/config.yaml")
        return root
    for folder in (start.resolve(), *start.resolve().parents):
        if settings_path(folder).is_file():
            return folder
    raise VaultError("no wiki vault found: pass --vault PATH, or run inside a vault with .wiki/config.yaml")


def now_in(root: Path) -> datetime:
    """The current time in the vault's timezone (config.yaml `timezone`), or local time if it has none or tzdata is missing."""
    text = settings_path(root).read_text(encoding="utf-8", errors="replace")
    name = parse_mapping(text).get("timezone")
    if not name:
        return datetime.now().astimezone()
    try:
        return datetime.now(ZoneInfo(name))
    except (KeyError, ValueError, OSError):
        return datetime.now().astimezone()


def walk_notes(root: Path, skip_top: tuple[str, ...] = ()) -> list[Path]:
    """Every .md file under the vault root in a stable order, skipping dot entries, symlinks and skip_top folders."""
    found: list[Path] = []
    for current, dirs, files in os.walk(root):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (here / d).is_symlink())
        for name in sorted(files):
            path = here / name
            if name.startswith(".") or not name.endswith(".md") or path.is_symlink():
                continue
            if path.relative_to(root).parts[0] in skip_top:
                continue
            found.append(path)
    return found


def link(root: Path, path: Path) -> str:
    """Root-relative, percent-encoded Markdown destination, e.g. /resources/notes/Some%20note.md."""
    return quote("/" + path.resolve().relative_to(root).as_posix(), safe=_LINK_SAFE)


def resolve_link(root: Path, source: Path, raw: str) -> Path:
    target = unquote(raw.partition("#")[0])
    if not target:
        return source.resolve()
    base = root if target.startswith("/") else source.parent
    return (base / target.lstrip("/")).resolve()


def link_targets(root: Path, source: Path, text: str) -> list[Path]:
    """Files that the internal Markdown links in `text` point to, in order."""
    found = []
    for match in _LINK.finditer(mask(text)):
        dest = text[match.start(3):match.end(3)]
        if _SCHEME.match(dest) or not dest.partition("#")[0]:
            continue
        path = resolve_link(root, source, dest)
        if path.is_relative_to(root):
            found.append(path)
    return found


# ----------------------------------------------------------------------------- recall


@dataclass
class Item:
    path: Path
    title: str
    learned: date
    history: list[tuple[date, int]] = field(default_factory=list)
    card: Card | None = None
    last: date | None = None
    due: date | None = None
    retrievability: float = 1.0


def review_items(root: Path) -> dict[Path, Item]:
    items: dict[Path, Item] = {}
    for path in walk_notes(root, skip_top=("assets",)):
        note = read_note(path)
        learned = parse_date(note.meta.get("x-wiki-learned"))
        if note.is_concept and learned is not None and has_heading(note, "Recall", 2):
            items[path.resolve()] = Item(path, note.title, learned)
    return items


def daily_notes(root: Path) -> list[tuple[date, Path]]:
    folder = root / "daily"
    found: list[tuple[date, Path]] = []
    if folder.is_dir():
        for path in folder.rglob("*.md"):
            match = re.search(r"(\d{4}-\d{2}-\d{2})", path.stem)
            day = parse_date(match[1]) if match else None
            if day:
                found.append((day, path))
    return sorted(found)


def grade_of(key: str, value: str) -> int | None:
    value = value.lower()
    if key.lower() == "rating":
        return RATINGS.get(value)
    return {"pass": 3, "miss": 1}.get(value)


_ITEM = re.compile(r"^###[ \t]+\[(?P<title>[^\]]*)\]\((?P<target>[^)\s]+)\)[ \t]*$")
_RATING = re.compile(r"^\*\*(?P<key>Rating|Result):\*\*[ \t]*(?P<value>[A-Za-z]*)", re.IGNORECASE)


def parse_review_section(text: str) -> list[tuple[str, int]]:
    """(link target, grade) for each rated item under a Review heading."""
    entries: list[tuple[str, int]] = []
    in_review = False
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            in_review = line[3:].strip().lower() in REVIEW_HEADINGS
            current = None
            continue
        if not in_review:
            continue
        if line.startswith("### "):
            match = _ITEM.match(line)
            current = match["target"] if match else None
            continue
        rating = _RATING.match(line.strip())
        if rating and current:
            grade = grade_of(rating["key"], rating["value"])
            if grade:
                entries.append((current, grade))
                current = None
    return entries


def replay(root: Path, items: dict[Path, Item], scheduler: Scheduler, up_to: date) -> None:
    events: dict[Path, list[tuple[date, int]]] = {p: [] for p in items}
    for day, path in daily_notes(root):
        if day > up_to:
            continue
        text = path.read_bytes().decode("utf-8", errors="replace")
        for target, grade in parse_review_section(text):
            resolved = resolve_link(root, path, target)
            if resolved in events:
                events[resolved].append((day, grade))
    for key, item in items.items():
        # The learned day is a first `good`; same-day ratings replay after it.
        history = [(item.learned, 3)] + sorted(e for e in events[key] if e[0] >= item.learned)
        card: Card | None = None
        last: date | None = None
        for day, grade in history:
            card = scheduler.review(card, grade, (day - last).days if last else 0)
            last = day
        assert card is not None and last is not None
        item.history, item.card, item.last = history, card, last
        item.due = last + timedelta(days=scheduler.interval(card.stability))


def due_items(root: Path, on: date, limit: int) -> list[Item]:
    scheduler = Scheduler()
    items = review_items(root)
    replay(root, items, scheduler, up_to=on)
    due = []
    for item in items.values():
        assert item.card and item.last and item.due
        item.retrievability = scheduler.retrievability((on - item.last).days, item.card.stability)
        if item.due <= on and item.last < on:
            due.append(item)
    due.sort(key=lambda i: (i.retrievability, i.due, i.title))
    return due[:limit] if limit > 0 else due


def daily_path(root: Path, day: date) -> Path:
    return root / "daily" / f"{day.isoformat()}.md"


def daily_skeleton(day: date, now_iso: str) -> str:
    iso = day.isoformat()
    sections = ("Plan", "Log", "Captures", "Review", "Reflection")
    lines = [
        "---",
        "type: Daily",
        f'title: "{iso}"',
        f'description: "Daily note for {iso}"',
        "status: draft",
        f'generated: {{by: "llm-wiki-para-review/review.py", at: "{now_iso}"}}',
        "---",
        f"# {iso}",
        "",
    ]
    for name in sections:
        lines += [f"## {name}", ""]
    return "\n".join(lines)


_PROMPT = re.compile(r"^(?:[-*+]|\d+[.)]|>\s*\[!question\][+-]?)\s+(.+)", re.IGNORECASE)


def recall_questions(note: Note) -> list[str]:
    """The questions in the note's Recall section: list items and question callouts, with wrapped lines joined."""
    prompts: list[str] = []
    in_recall = continuing = False
    for raw, masked in zip(note.body.split("\n"), mask(note.body).split("\n")):
        if re.match(r"^#{1,2}\s", masked):
            in_recall = masked[2:].strip(" #\t").lower() == "recall"
            continuing = False
            continue
        if not in_recall:
            continue
        match = _PROMPT.match(raw) if masked.strip() else None
        if match:
            prompts.append(match[1].strip())
            continuing = not raw.startswith(">")
        elif continuing and raw.startswith(("  ", "\t")) and raw.strip():
            prompts[-1] += " " + raw.strip()
        else:
            continuing = False
    return prompts


def review_block(root: Path, item: Item) -> str:
    """One unrated item in v0.1's format: the title link, the due date, the questions, then empty Answer and Rating lines."""
    questions = recall_questions(read_note(item.path))
    prompt = "\n".join(f"- {question}" for question in questions) or "Answer the Recall questions in the linked note."
    due = f"Due {item.due.isoformat()}.\n\n" if item.due else ""
    safe_title = item.title.replace("]", ")")
    return f"### [{safe_title}]({link(root, item.path)})\n\n{due}{prompt}\n\n**Answer:**\n\n**Rating:**\n"


def _listed(root: Path, path: Path, text: str) -> set[Path]:
    """Files already listed under a Review heading in the daily note."""
    listed: set[Path] = set()
    in_review = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_review = line[3:].strip().lower() in REVIEW_HEADINGS
        elif in_review:
            match = _ITEM.match(line)
            if match:
                listed.add(resolve_link(root, path, match["target"]))
    return listed


def insert_block(text: str, addition: str) -> str:
    """Put `addition` at the end of the Review section; without one, before Reflection, else at the end."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("## ") and line[3:].strip().lower() in REVIEW_HEADINGS:
            j = i + 1
            while j < len(lines) and not lines[j].startswith("## "):
                j += 1
            head = lines[:j]
            if not head[-1].endswith("\n"):
                head[-1] += "\n"
            if head[-1].strip():
                head.append("\n")
            return "".join(head + [addition + "\n"] + lines[j:])
    section = f"## Review\n\n{addition}\n"
    for i, line in enumerate(lines):
        if line.startswith("## ") and line[3:].strip().lower() == "reflection":
            before = lines[:i]
            if before and before[-1].strip():
                before.append("\n")
            return "".join(before + [section + "\n"] + lines[i:])
    if not text.strip():
        return section
    return text.rstrip("\n") + "\n\n" + section


def plan_write(root: Path, items: list[Item], on: date, now_iso: str) -> tuple[Path, str | None, list[Item], bool]:
    """(daily path, new text or None when nothing is to be added, items added, whether the note is new)."""
    path = daily_path(root, on)
    created = not path.is_file()
    if created:
        text = daily_skeleton(on, now_iso)
    else:
        text = path.read_bytes().decode("utf-8")
    listed = _listed(root, path, text)
    added: list[Item] = []
    for item in items:
        key = item.path.resolve()
        if key not in listed:
            listed.add(key)
            added.append(item)
    if not added:
        return path, None, added, created
    addition = "\n".join(review_block(root, item) for item in added)
    return path, insert_block(text, addition), added, created


# ----------------------------------------------------------------------------- look-back

LOOKBACK_SKIP = ("daily", "inbox", "assets")
RECORD_FOLDERS = ("projects", "archives")
# The vault's own housekeeping commits: regenerated indexes and tidying, not the owner's work.
HOUSEKEEPING_VERBS = ("chore", "index")
COMMITS_GROUP = "Commits"
_DATED_LINE = re.compile(r"^\d{4}-\d{2}-\d{2} · ")
_ENTRY = re.compile(r"^### ", re.MULTILINE)
_TOP_ENTRY = re.compile(r"^## (?=[0-9]+ )", re.MULTILINE)
_SUBJECT = re.compile(r"^(?P<verb>[a-z]+)(?:\((?P<scope>[^)]*)\))?!?:[ \t]*(?P<what>.*)$")
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class Target(NamedTuple):
    """Where a look-back line points: a file (None for the Commits group), and the heading inside it when there is one."""

    path: Path | None
    anchor: str = ""


def section(text: str, heading: str) -> str:
    """Body of the first `## heading` (any case), up to the next `#` or `##` heading."""
    masked = mask(text)
    for match in _SECTION_HEADING.finditer(masked):
        if match[1] == "##" and match[2].strip().lower() == heading.lower():
            stop = _SECTION_HEADING.search(masked, match.end())
            return text[match.end(): stop.start() if stop else len(text)]
    return ""


def strip_links(text: str) -> str:
    """Internal Markdown links replaced by their labels; external links stay as written."""
    out: list[str] = []
    last = 0
    for match in _LINK.finditer(mask(text)):
        if _SCHEME.match(text[match.start(3):match.end(3)]) or match.start() < last:
            continue
        out += [text[last:match.start()], text[match.start(2):match.end(2)]]
        last = match.end()
    return "".join(out) + text[last:]


def lookback_notes(root: Path) -> dict[Path, Note]:
    notes: dict[Path, Note] = {}
    for path in walk_notes(root, skip_top=LOOKBACK_SKIP):
        if path.name in RESERVED:
            continue
        note = read_note(path)
        if note.is_concept and note.type != "meta":
            notes[path.resolve()] = note
    return notes


def is_record(root: Path, path: Path) -> bool:
    """A project's facts file (or a legacy tasks or decisions file), whose entries are listed one by one."""
    return path.stem in RECORDS and path.relative_to(root).parts[0] in RECORD_FOLDERS


def project_logs(root: Path) -> list[Path]:
    """Each project's own log.md (OKF section 9), whose `## YYYY-MM-DD` sections are read by date."""
    return sorted(p.resolve() for folder in RECORD_FOLDERS for p in (root / folder).rglob("log.md")
                  if p.is_file() and (p.parent / "overview.md").is_file()
                  and not any(part.startswith(".") for part in p.relative_to(root).parts))


def daily_template_lines(root: Path) -> set[str]:
    """Stripped lines of a vault's own daily template, so untouched template text is not listed."""
    path = root / ".wiki" / "templates" / "daily.md"
    if path.is_file():
        return {line.strip() for line in path.read_text(encoding="utf-8").splitlines()}
    return set()


def vault_zone(root: Path) -> tzinfo | None:
    """The vault's timezone (config.yaml `timezone`, as for today).

    None means the computer's local zone: the vault sets none, or tzdata is missing.
    """
    name = parse_mapping(settings_path(root).read_text(encoding="utf-8", errors="replace")).get("timezone")
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        return None


def in_git_repo(root: Path) -> bool:
    """True when the vault folder is the top of a Git repository, not a folder inside some other repository."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
    except OSError:  # no git installed
        return False
    return done.returncode == 0 and Path(done.stdout.strip()).resolve() == root.resolve()


def git_history(root: Path) -> list[tuple[datetime, str, str]]:
    """Every non-merge commit of the vault's repository in git's order: (author time, short sha, subject).

    The history is read once and bucketed by day. `git log --since` stops walking at the first
    commit older than the cutoff, and commit dates are not always in order (a merge is dated when
    it was made, for example), so a date window would silently drop commits.
    """
    done = subprocess.run(
        ["git", "-C", str(root), "log", "--no-merges", "--format=%aI%x09%h%x09%s"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if done.returncode != 0:
        return []
    history = []
    for line in done.stdout.splitlines():
        authored, sha, subject = line.split("\t", 2)
        history.append((datetime.fromisoformat(authored), sha, subject))
    return history


def commits_on(history: list[tuple[datetime, str, str]], day: date, zone: tzinfo | None) -> list[tuple[str, str]]:
    """(short sha, subject) of the commits authored on `day` in the vault's timezone, oldest first."""
    dated = sorted(history, key=lambda commit: commit[0])
    return [(sha, subject) for when, sha, subject in dated if when.astimezone(zone).date() == day]


def commit_target(root: Path, scope: str | None) -> Target | None:
    """The note, project or area that a commit's scope names, as in `ingest(slug)`, when that file exists."""
    if not scope or not _SLUG.fullmatch(scope):
        return None
    for path in (root / "resources" / "notes" / f"{scope}.md", root / "projects" / scope / "overview.md",
                 root / "areas" / f"{scope}.md"):
        if path.is_file():
            return Target(path.resolve())
    return None


def events_on(root: Path, notes: dict[Path, Note], day: date, template: set[str],
              commits: list[tuple[str, str]]) -> list[tuple[Target, str, str]]:
    """(target, kind, text) for everything the vault recorded on `day`."""
    iso = day.isoformat()
    events: list[tuple[Target, str, str]] = []
    logged: set[Path] = set()  # notes that a commit already covers

    for sha, subject in commits:
        match = _SUBJECT.match(subject)
        if match and match["verb"] in HOUSEKEEPING_VERBS:
            continue
        target = commit_target(root, match["scope"] if match else None) or Target(None, COMMITS_GROUP)
        if target.path is not None:
            logged.add(target.path)
        events.append((target, f"commit {sha}", clip(subject)))

    for path, note in notes.items():
        if parse_date(note.meta.get("created")) != day or note.is_catalog or path in logged:
            continue
        if is_record(root, path):
            continue  # listed entry by entry below
        kind = f"new {note.meta.get('methodology_role') or note.type}"
        events.append((Target(path), kind, clip(note.meta.get("description", ""))))

    for path, note in notes.items():
        for kind, key in (("Decision", "x-wiki-decided"), ("Fact", "x-wiki-found")):
            if note.type == kind and parse_date(note.meta.get(key)) == day \
                    and path.relative_to(root).parts[0] in RECORD_FOLDERS:
                events.append((Target(path), kind.lower(), clip(note.meta.get("description", ""))))

    for path in project_logs(root):
        for line in section(path.read_text(encoding="utf-8", errors="replace"), iso).splitlines():
            if line.startswith(("- ", "* ")):
                events.append((Target(path, iso), "log", clip(line[2:])))

    for path, note in notes.items():
        if not is_record(root, path):
            continue
        # Entries are ## headings; older files have ### under a "## Entries" heading.
        for entry in _ENTRY.split(section(note.body, "Entries"))[1:] or _TOP_ENTRY.split(note.body)[1:]:
            title, _, body = entry.partition("\n")
            title = title.strip()
            for line in body.splitlines():
                if iso in line:
                    what = body if _DATED_LINE.match(line) else line
                    events.append((Target(path, title), path.stem, f"{title}: {clip(what)}"))

    day_path = daily_path(root, day)
    daily = read_note(day_path).body if day_path.is_file() else ""
    for heading in DAILY_SECTIONS:
        for line in section(daily, heading).splitlines():
            if line.startswith(("- ", "* ")) and line.strip() not in template:
                found = link_targets(root, day_path, line)
                target = Target(found[0]) if found else Target(day_path, heading)
                events.append((target, f"daily {heading.lower()}", clip(strip_links(line[2:]))))
    return events


def shown_today(root: Path, today: date) -> set[Path]:
    """Files already listed in today's or yesterday's Review section."""
    found: set[Path] = set()
    for day in (today, today - timedelta(days=1)):
        path = daily_path(root, day)
        if path.is_file():
            body = read_note(path).body
            review = "".join(section(body, h) for h in REVIEW_HEADINGS)
            found.update(link_targets(root, path, review))
    return found


def label(root: Path, notes: dict[Path, Note], target: Target) -> tuple[str, str]:
    """(link text, link destination) for a target; the Commits group has no file, so no destination."""
    if target.path is None:
        return target.anchor, ""
    href = link(root, target.path)
    if target.anchor and target.path.name == "log.md":
        return f"{target.path.parent.name} log, {target.anchor}", f"{href}#{github_slug(target.anchor)}"
    if target.anchor:
        return target.anchor, f"{href}#{github_slug(target.anchor)}"
    if target.path in notes:
        return notes[target.path].title, href
    return target.path.name.removesuffix(".md"), href


def candidates(root: Path, today: date) -> list[tuple[str, str, list[dict[str, object]]]]:
    """(title, link, items) per target, in the order first seen, offsets oldest last."""
    notes = lookback_notes(root)
    template = daily_template_lines(root)
    shown = shown_today(root, today)
    zone = vault_zone(root)
    history = git_history(root) if in_git_repo(root) else []
    grouped: dict[Target, list[dict[str, object]]] = {}
    for offset in OFFSETS:
        day = today - timedelta(days=offset)
        commits = commits_on(history, day, zone)
        for target, kind, text in events_on(root, notes, day, template, commits):
            if target.path not in shown:
                grouped.setdefault(target, []).append(
                    {"days_ago": offset, "date": day.isoformat(), "kind": kind, "text": text}
                )
    rows = []
    for target, items in grouped.items():
        title, href = label(root, notes, target)
        rows.append((title, href, items))
    return rows


def render_lookback(today: date, rows: list[tuple[str, str, list[dict[str, object]]]]) -> str:
    lines = [f"## Look back candidates for {today.isoformat()}", ""]
    for title, href, items in rows:
        lines.append(f"- [{title}]({href})" if href else f"- {title}")
        for item in items:
            lines.append(
                f"  - {item['days_ago']} day(s) ago ({item['date']}), {item['kind']}"
                + (f": {item['text']}" if item["text"] else "")
            )
    if not rows:
        lines.append("Nothing recorded on the look-back days.")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- command line


def _iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a YYYY-MM-DD date: {value}") from None


def _limit(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {value}") from None
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 (no limit) or more")
    return number


def queue_text(root: Path, items: list[Item]) -> str:
    lines = []
    for item in items:
        path = item.path.resolve().relative_to(root).as_posix()
        lines.append(
            f"{item.title}  ({path}, due {item.due.isoformat()}, recall now {round(item.retrievability, 3):.0%})"
        )
    return "\n".join(lines) if lines else "Nothing is due."


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="review.py",
        description="Spaced recall (FSRS-6, replayed from daily notes) and look-back for an llm-wiki-para vault.",
    )
    parser.add_argument("command", nargs="?", default="queue", choices=("queue", "write", "lookback"))
    parser.add_argument("--date", type=_iso_date, help="as if today were YYYY-MM-DD")
    parser.add_argument(
        "--limit", type=_limit, default=DAILY_LIMIT,
        help=f"items to list or write (default {DAILY_LIMIT}; 0 = all)",
    )
    parser.add_argument("--vault", help="the vault root (the folder holding .wiki/config.yaml)")
    parser.add_argument("--dry-run", action="store_true", help="write: print the change and write nothing")
    args = parser.parse_args(argv)
    if args.dry_run and args.command != "write":
        parser.error("--dry-run applies to write only")

    try:
        root = find_vault(args.vault, Path.cwd())
        now = now_in(root)
        on = args.date or now.date()
        if args.command == "lookback":
            print(render_lookback(on, candidates(root, on)))
            return 0
        items = due_items(root, on, args.limit)
        if args.command == "queue":
            print(queue_text(root, items))
            return 0
        path, new_text, added, created = plan_write(root, items, on, now.isoformat(timespec="seconds"))
        rel = path.relative_to(root).as_posix()
        if new_text is None:
            reason = "no recall item is due" if not items else "today's Review already lists every due item"
            print(f"Nothing to write: {reason}.")
            return 0
        verb = "Would write" if args.dry_run else "Wrote"
        new_note = " (new daily note)" if created else ""
        print(f"{verb} {rel}{new_note}: {len(added)} item(s) under ## Review")
        for item in added:
            print(f"  {item.title}  ({link(root, item.path)})")
        if not args.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(new_text.encode("utf-8"))
        return 0
    except VaultError as exc:
        print(f"review: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
