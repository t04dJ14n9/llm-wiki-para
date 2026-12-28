"""Tests for skills/llm-wiki-para-review/scripts/review.py (queue, write, lookback). Standard library only: python tests/test_wiki_review.py -v

Expected numbers come from kb v0.1's FSRS-6 code (personal-migration worktree) run on the same fixtures.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "llm-wiki-para-review" / "scripts" / "review.py"

# The script is loaded by path (its skill folder is not a package). It must be registered
# in sys.modules before it runs, or dataclasses cannot resolve its annotations.
_spec = importlib.util.spec_from_file_location("kb_review", SCRIPT)
review = importlib.util.module_from_spec(_spec)
sys.modules["kb_review"] = review
_spec.loader.exec_module(review)

SETTINGS = "timezone: Australia/Perth\nlanguage: en\nextensions: [daily, review]\n"


def make_vault(case: unittest.TestCase, files: dict[str, str]) -> Path:
    """A temp vault in kb 0.2 layout: .wiki/config.yaml plus the given files, relative to the root."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    root = Path(tmp.name).resolve()
    files = {".wiki/config.yaml": SETTINGS, **files}
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            status = review.main(argv)
        except SystemExit as exc:  # argparse usage errors
            status = exc.code
    return status, out.getvalue(), err.getvalue()


GIT = shutil.which("git")


def git(repo: Path, *args: str, when: str = "") -> str:
    env = dict(os.environ)
    if when:
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=kb test", "-c", "user.email=kb@example.com",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
        env=env, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return done.stdout


def commit(repo: Path, subject: str, when: str) -> str:
    """Commit everything, authored and committed at `when`; returns the short sha."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", subject, when=when)
    return git(repo, "rev-parse", "--short", "HEAD").strip()


# ----------------------------------------------------------------------------- FSRS-6

class SchedulerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.s = review.Scheduler()

    def test_curve_definition(self) -> None:
        for stability in (0.5, 2.3, 40.0):
            self.assertAlmostEqual(0.9, self.s.retrievability(stability, stability), places=9)
            self.assertEqual(max(1, round(stability)), self.s.interval(stability))
        self.assertAlmostEqual(1.0, self.s.retrievability(0, 5))

    def test_first_reviews_use_the_published_initial_stabilities(self) -> None:
        self.assertEqual([0.212, 1.2931, 2.3065, 8.2956], [self.s.first(g).stability for g in (1, 2, 3, 4)])
        self.assertEqual(1.0, self.s.first(4).difficulty)

    def test_monotonic_behaviour(self) -> None:
        card = self.s.first(3)
        after = {g: self.s.review(card, g, 3) for g in (1, 2, 3, 4)}
        self.assertLess(after[1].stability, card.stability)
        self.assertLess(after[2].stability, after[3].stability)
        self.assertLess(after[3].stability, after[4].stability)
        self.assertGreater(after[1].difficulty, after[3].difficulty)
        late = self.s.review(card, 3, 10)
        self.assertGreater(late.stability, after[3].stability, "a later successful recall grows stability more")
        self.assertGreaterEqual(self.s.review(card, 3, 0).stability, card.stability)


# ----------------------------------------------------------------------------- queue and replay

class ReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_vault(self, {
            "resources/notes/kv-cache.md": "---\ntype: Note\nx-wiki-learned: 2026-12-01\n---\n# KV cache\n\n## Recall\n\n1. Why does it grow?\n",
            "resources/notes/no-recall.md": "---\ntype: Note\nx-wiki-learned: 2026-12-01\n---\n# No recall\n",
            "resources/notes/unlearned.md": "---\ntype: Note\n---\n# Unlearned\n\n## Recall\n\n- Q?\n",
            "assets/kv-cache-copy.md": "---\ntype: Note\nx-wiki-learned: 2026-12-01\n---\n# Asset copy\n\n## Recall\n\n- Q?\n",
        })

    def write_daily(self, day: str, body: str) -> None:
        path = self.root / "daily" / f"{day}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\ntype: Daily\n---\n{body}", encoding="utf-8")

    def test_only_learned_notes_with_recall_are_items(self) -> None:
        items = review.review_items(self.root)
        self.assertEqual(["KV cache"], [i.title for i in items.values()])

    def test_schedule_is_replayed_from_daily_notes(self) -> None:
        self.assertEqual(["KV cache"], [i.title for i in review.due_items(self.root, date(2026, 12, 3), 5)])
        self.write_daily("2026-12-03", "## Review\n\n### [KV cache](/resources/notes/kv-cache.md)\n\n**Rating:** good\n")
        self.assertEqual([], review.due_items(self.root, date(2026, 12, 4), 5))
        item = review.due_items(self.root, date(2027, 1, 30), 5)[0]
        self.assertEqual(2, len(item.history), "the learned day counts as the first review")
        self.assertEqual(date(2026, 12, 3), item.last)
        # A legacy miss, through a relative link, shortens the interval.
        self.write_daily("2026-12-03", "## Recall review\n\n### [KV cache](../resources/notes/kv-cache.md)\n**Result:** miss\n")
        missed = review.due_items(self.root, date(2027, 1, 30), 5)[0]
        self.assertLess(missed.due, item.due)

    def test_future_ratings_do_not_change_an_earlier_query(self) -> None:
        self.write_daily("2026-12-01", "## Review\n\n### [KV cache](/resources/notes/kv-cache.md)\n**Rating:** again\n")
        self.write_daily("2026-12-03", "## Recall review\n\n### [KV cache](../resources/notes/kv-cache.md)\n**Result:** miss\n")
        self.write_daily("2027-02-01", "## Review\n\n### [KV cache](/resources/notes/kv-cache.md)\n**Rating:** easy\n")
        jan = review.due_items(self.root, date(2027, 1, 30), 5)[0]
        # The same-day `again` replays after the learned-day `good`; the 2027 `easy` is ignored.
        self.assertEqual([(date(2026, 12, 1), 3), (date(2026, 12, 1), 1), (date(2026, 12, 3), 1)], jan.history)

    def test_rating_forms(self) -> None:
        cases = {
            "**Rating:** again": 1, "**Rating:** hard": 2, "**Rating:** good": 3, "**Rating:** easy": 4,
            "**Result:** miss": 1, "**Result:** pass": 3,
            "**Result:**\n\n**Rating:** hard": 2,  # an empty Result is not a grade; the Rating after it is
            "**Rating:** maybe": None,
        }
        for text, grade in cases.items():
            with self.subTest(text=text):
                found = review.parse_review_section(f"## Review\n\n### [A](/a.md)\n{text}\n")
                self.assertEqual([("/a.md", grade)] if grade else [], found)

    def test_unrelated_heading_ends_the_item(self) -> None:
        self.assertEqual([], review.parse_review_section("## Review\n### [A](/a.md)\n### Notes\n**Rating:** good\n"))

    def test_recall_heading_inside_code_is_not_an_item(self) -> None:
        other = make_vault(self, {
            "resources/notes/code.md": "---\ntype: Note\nx-wiki-learned: 2026-12-01\n---\n# Code\n\n```\n## Recall\n```\n",
        })
        self.assertEqual({}, review.review_items(other))

    def test_queue_order_and_due_dates_match_v01(self) -> None:
        root = make_vault(self, {
            "resources/notes/Alpha.md": "---\ntype: Note\ntitle: Alpha\nx-wiki-learned: 2026-11-01\n---\n## Recall\n\n- Q?\n",
            "resources/notes/Beta.md": "---\ntype: Note\ntitle: Beta\nx-wiki-learned: 2026-11-20\n---\n## Recall\n\n- Q?\n",
            "resources/notes/Gamma.md": "---\ntype: Note\ntitle: Gamma\nx-wiki-learned: 2026-10-01\n---\n## Recall\n\n- Q?\n",
            "daily/2026-11-22.md": "---\ntype: Daily\n---\n## Review\n\n### [Beta](/resources/notes/Beta.md)\n\n**Rating:** good\n",
            "daily/2026-10-05.md": "---\ntype: Daily\n---\n## Review\n\n### [Gamma](/resources/notes/Gamma.md)\n\n**Rating:** again\n",
            "daily/2026-12-01.md": "---\ntype: Daily\n---\n## Review\n\n### [Alpha](/resources/notes/Alpha.md)\n\n**Result:** pass\n",
        })
        # v0.1 (FSRS-6, same ratings): Gamma first (lowest recall), then Beta; Alpha is not due.
        due = review.due_items(root, date(2026, 12, 20), 0)
        self.assertEqual([("Gamma", "2026-10-06", 0.482), ("Beta", "2026-12-03", 0.824)],
                         [(i.title, i.due.isoformat(), round(i.retrievability, 3)) for i in due])
        self.assertEqual(["Gamma"], [i.title for i in review.due_items(root, date(2026, 12, 20), 1)])
        # On 2026-12-03 Beta is due exactly; v0.1 gives the same two items, Gamma then Beta.
        self.assertEqual([("Gamma", 0.501), ("Beta", 0.9)],
                         [(i.title, round(i.retrievability, 3)) for i in review.due_items(root, date(2026, 12, 3), 0)])
        self.assertEqual("Gamma  (resources/notes/Gamma.md, due 2026-10-06, recall now 48%)",
                         review.queue_text(root, review.due_items(root, date(2026, 12, 20), 1)))

    def test_nothing_due(self) -> None:
        self.assertEqual("Nothing is due.", review.queue_text(self.root, []))


# ----------------------------------------------------------------------------- write

class WriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_vault(self, {
            "resources/notes/Alpha.md": "---\ntype: Note\ntitle: Alpha\nx-wiki-learned: 2026-11-01\n---\n## Recall\n\n- Q?\n",
            "resources/notes/Beta.md": "---\ntype: Note\ntitle: Beta\nx-wiki-learned: 2026-11-20\n---\n## Recall\n\n- Q?\n",
        })
        self.on = "2026-12-20"

    def test_creates_only_the_daily_note_and_lists_items_unrated(self) -> None:
        before = snapshot(self.root)
        status, out, _ = run(["write", "--date", self.on, "--vault", str(self.root)])
        self.assertEqual(0, status)
        self.assertIn("Wrote daily/2026-12-20.md (new daily note): 2 item(s) under ## Review", out)
        after = snapshot(self.root)
        self.assertEqual({f"daily/{self.on}.md"}, set(after) - set(before))
        self.assertEqual(before, {k: v for k, v in after.items() if k in before})
        text = after[f"daily/{self.on}.md"].decode("utf-8")
        self.assertIn("### [Alpha](/resources/notes/Alpha.md)", text)
        self.assertIn("### [Beta](/resources/notes/Beta.md)", text)
        self.assertEqual(2, text.count("**Rating:**\n"))
        self.assertLess(text.index("## Review"), text.index("### [Alpha]"))
        self.assertLess(text.index("### [Beta]"), text.index("## Reflection"))

    def test_second_write_adds_nothing(self) -> None:
        run(["write", "--date", self.on, "--vault", str(self.root)])
        once = snapshot(self.root)
        status, out, _ = run(["write", "--date", self.on, "--vault", str(self.root)])
        self.assertEqual(0, status)
        self.assertIn("Nothing to write: today's Review already lists every due item.", out)
        self.assertEqual(once, snapshot(self.root))

    def test_keeps_look_back_bullets_and_the_user_text(self) -> None:
        daily = self.root / "daily" / f"{self.on}.md"
        daily.parent.mkdir(parents=True)
        daily.write_text(
            "---\ntype: Daily\n---\n# 2026-12-20\n\n## Log\n\n- Did a thing.\n\n## Review\n\n"
            "**3 days ago** · [Alpha](/resources/notes/Alpha.md) — the decision still holds.\n\n"
            "## Reflection\n\nJournal line.\n",
            encoding="utf-8",
        )
        run(["write", "--date", self.on, "--vault", str(self.root)])
        text = daily.read_text(encoding="utf-8")
        self.assertIn("## Log\n\n- Did a thing.\n", text)
        self.assertLess(text.index("**3 days ago**"), text.index("### [Alpha]"))
        self.assertIn("### [Beta](/resources/notes/Beta.md)", text)
        self.assertIn("## Reflection\n\nJournal line.\n", text)

    def test_review_section_is_created_before_reflection(self) -> None:
        daily = self.root / "daily" / f"{self.on}.md"
        daily.parent.mkdir(parents=True)
        daily.write_text("---\ntype: Daily\n---\n## Log\n\n## Reflection\n\nJournal.\n", encoding="utf-8")
        run(["write", "--date", self.on, "--vault", str(self.root)])
        text = daily.read_text(encoding="utf-8")
        self.assertLess(text.index("## Log"), text.index("## Review"))
        self.assertLess(text.index("## Review"), text.index("### [Alpha]"))
        self.assertLess(text.index("### [Beta]"), text.index("## Reflection"))

    def test_limit_caps_the_items(self) -> None:
        status, out, _ = run(["write", "--date", self.on, "--limit", "1", "--vault", str(self.root)])
        self.assertEqual(0, status)
        self.assertIn("1 item(s)", out)
        self.assertEqual(1, (self.root / "daily" / f"{self.on}.md").read_text(encoding="utf-8").count("**Rating:**"))

    def test_dry_run_writes_nothing(self) -> None:
        before = snapshot(self.root)
        status, out, _ = run(["write", "--date", self.on, "--vault", str(self.root), "--dry-run"])
        self.assertEqual(0, status)
        self.assertTrue(out.startswith("Would write daily/2026-12-20.md (new daily note): 2 item(s)"), out)
        self.assertEqual(before, snapshot(self.root))

    def test_nothing_due_writes_nothing(self) -> None:
        status, out, _ = run(["write", "--date", "2026-11-01", "--vault", str(self.root)])
        self.assertEqual(0, status)
        self.assertIn("Nothing to write: no recall item is due.", out)
        self.assertFalse((self.root / "daily" / "2026-11-01.md").exists())


    def test_block_carries_the_questions_as_v01_wrote_them(self) -> None:
        # Same note, daily note and date as kb v0.1 with include_questions on; only the /wiki/ link prefix differs.
        root = make_vault(self, {
            "resources/notes/Mixed prompts.md": NOTE_WITH_QUESTIONS,
            "daily/2026-12-10.md": "## Review\n\n- Look back\n\n## Reflection\n\nJournal\n",
        })
        status, _, _ = run(["write", "--date", "2026-12-10", "--vault", str(root)])
        self.assertEqual(0, status)
        self.assertEqual(EXPECTED_V01_DAILY, (root / "daily" / "2026-12-10.md").read_text(encoding="utf-8"))

    def test_item_without_questions_gets_the_v01_fallback_line(self) -> None:
        root = make_vault(self, {"resources/notes/Bare.md": "---\ntype: Note\ntitle: Bare\n---\n## Recall\n\nNo list here.\n"})
        item = review.Item(root / "resources" / "notes" / "Bare.md", "Bare", date(2026, 12, 1), due=date(2026, 12, 3))
        self.assertEqual(
            "### [Bare](/resources/notes/Bare.md)\n\nDue 2026-12-03.\n\n"
            "Answer the Recall questions in the linked note.\n\n**Answer:**\n\n**Rating:**\n",
            review.review_block(root, item),
        )


NOTE_WITH_QUESTIONS = (
    "---\ntype: Note\ntitle: Mixed prompts\nx-wiki-learned: 2026-12-01\n---\n"
    "## Recall\n\n- What does\n  `await` do?\n- Another question?\n\n"
    "1. Numbered question?\n\n>[!question] A callout?\nPrivate answer\n"
    "> [!tip]- Comment\n> - Feedback.\n\n> [!question]- 中文？\n\n"
    "[^paper]: footnote\n\n```\n- hidden\n```\n\n## Related\n\n- More links.\n"
)

EXPECTED_V01_DAILY = """## Review

- Look back

### [Mixed prompts](/resources/notes/Mixed%20prompts.md)

Due 2026-12-03.

- What does `await` do?
- Another question?
- Numbered question?
- A callout?
- 中文？

**Answer:**

**Rating:**

## Reflection

Journal
"""


# ----------------------------------------------------------------------------- look-back

TODAY = date(2026, 12, 20)  # offsets 1, 3, 7, 14, 30, 60 and 90 days ago: 12-19, 12-17, 12-13, 12-06, 11-20, 10-21, 09-21

LOOKBACK_FILES = {
    ".wiki/templates/daily.md": "---\ntitle: \"{{date}}\"\n---\n\n## Log\n\n- Template bullet\n",
    "log.md": "# Log\n\n## 2026-12-13\n\n* **save**: Beta note\n\nLOG FILE TEXT THAT IS NOT READ\n",
    "resources/notes/Alpha.md": "---\ntype: Note\ntitle: Alpha\ndescription: Alpha note\ncreated: 2026-12-19\n---\n\n# Alpha\n\nBody.\n",
    "resources/notes/Beta.md": "---\ntype: Note\ntitle: Beta\ndescription: Beta note\ncreated: 2026-12-13\n---\n\n# Beta\n",
    "resources/notes/Gamma.md": "---\ntype: Note\ntitle: Gamma\ndescription: Gamma note\ncreated: 2026-12-06\n---\n\n# Gamma\n",
    "resources/notes/Epsilon.md": "---\ntype: Note\ntitle: Epsilon\ndescription: Epsilon note\ncreated: 2026-10-21\n---\n\n# Epsilon\n",
    "resources/notes/Delta.md": "---\ntype: Note\ntitle: Delta\ndescription: Delta note\ncreated: 2026-09-21\n---\n\n# Delta\n",
    "resources/notes/Zeta.md": "---\ntype: Note\ntitle: Zeta\ndescription: Zeta note\ncreated: 2026-12-13\n---\n\n# Zeta\n",
    "resources/moc.md": "---\ntype: MOC\ntitle: Map\ncreated: 2026-12-17\n---\n\n- [Alpha](/resources/notes/Alpha.md)\n",
    "hot.md": "---\ntype: meta\ntitle: Hot\ncreated: 2026-09-21\n---\n\nHot cache.\n",
    "projects/Demo/tasks.md": (
        "---\ntype: Project Tasks\ntitle: Demo tasks\ncreated: 2026-11-01\n---\n\n## Entries\n\n"
        "### 1 Ship the parser\n\n2026-12-17 · [x] Parsed the first file. See [Alpha](/resources/notes/Alpha.md).\n\n"
        "### 2 Old task\n\n2026-11-20 · [ ] Pending.\n"
    ),
    "projects/Demo/decisions.md": (
        "---\ntype: Project Decisions\ntitle: Demo decisions\ncreated: 2026-11-01\n---\n\n## Entries\n\n"
        "### 3 Use plain text\n\n2026-11-20 · active · me\n\nKeep it plain.\n"
    ),
    "projects/New/overview.md": "---\ntype: Project\ntitle: New\ndescription: New project.\n---\n",
    "projects/New/log.md": "## 2026-12-17\n\n- Shipped the reader.\n\n## 2026-12-16\n\n- Not a look-back day.\n",
    "archives/2026/Old/overview.md": "---\ntype: Project\ntitle: Old\ndescription: Old project.\n---\n",
    "archives/2026/Old/log.md": "## 2026-11-20\n\n- Archived the old reader.\n",
    "projects/New/decisions/004-keep-it-small.md": (
        "---\ntype: Decision\ntitle: Keep it small\ndescription: Keep the reader small.\nstatus: stable\n"
        "x-wiki-decided: \"2026-12-13\"\n---\n\nKeep it small.\n"
    ),
    "projects/New/facts/002-reads-are-slow.md": (
        "---\ntype: Fact\ntitle: Reads are slow\ndescription: Reads take a second.\nstatus: stable\n"
        "x-wiki-found: \"2026-12-13\"\n---\n\nMeasured twice.\n"
    ),
    "projects/Top/decisions.md": (
        "---\ntype: Decisions\ntitle: Top decisions\ncreated: 2026-11-01\n---\n\n"
        "## 1 Use one level\n\n2026-11-20 · active · me\n\nOne level.\n"
    ),
    "daily/2026-12-17.md": (
        "---\ntype: Daily\ntitle: \"2026-12-17\"\n---\n\n## Log\n\n"
        "- Read [Alpha](/resources/notes/Alpha.md) again.\n- A plain note of the day.\n"
        "- Template bullet\n- See [docs](https://example.com) for more.\n\n"
        "## Reflection\n\n- Keep the parser small.\n"
    ),
    # Yesterday's Review lists Beta, so Beta's look-back items are left out.
    "daily/2026-12-19.md": "---\ntype: Daily\ntitle: \"2026-12-19\"\n---\n\n## Review\n\n### [Beta](/resources/notes/Beta.md)\n\n**Rating:** good\n",
}

# Rows as kb v0.1 gives them for the same fixture (its /wiki/ link prefix dropped), minus its log.md rows: kb 0.2 reads Git, not log.md.
LOOKBACK_ROWS = [
    ("Alpha", "/resources/notes/Alpha.md", [(1, "new Note", "Alpha note"), (3, "daily log", "Read Alpha again.")]),
    ("New log, 2026-12-17", "/projects/New/log.md#2026-12-17", [(3, "log", "Shipped the reader.")]),
    ("1 Ship the parser", "/projects/Demo/tasks.md#1-ship-the-parser",
     [(3, "tasks", "1 Ship the parser: 2026-12-17 · [x] Parsed the first file. See [Alpha](/resources/notes/Alpha.md).")]),
    ("Log", "/daily/2026-12-17.md#log",
     [(3, "daily log", "A plain note of the day."), (3, "daily log", "See [docs](https://example.com) for more.")]),
    ("Reflection", "/daily/2026-12-17.md#reflection", [(3, "daily reflection", "Keep the parser small.")]),
    ("Zeta", "/resources/notes/Zeta.md", [(7, "new Note", "Zeta note")]),
    ("Keep it small", "/projects/New/decisions/004-keep-it-small.md", [(7, "decision", "Keep the reader small.")]),
    ("Reads are slow", "/projects/New/facts/002-reads-are-slow.md", [(7, "fact", "Reads take a second.")]),
    ("Gamma", "/resources/notes/Gamma.md", [(14, "new Note", "Gamma note")]),
    ("Old log, 2026-11-20", "/archives/2026/Old/log.md#2026-11-20", [(30, "log", "Archived the old reader.")]),
    ("3 Use plain text", "/projects/Demo/decisions.md#3-use-plain-text",
     [(30, "decisions", "3 Use plain text: 2026-11-20 · active · me Keep it plain.")]),
    ("2 Old task", "/projects/Demo/tasks.md#2-old-task", [(30, "tasks", "2 Old task: 2026-11-20 · [ ] Pending.")]),
    ("1 Use one level", "/projects/Top/decisions.md#1-use-one-level",
     [(30, "decisions", "1 Use one level: 2026-11-20 · active · me One level.")]),
    ("Epsilon", "/resources/notes/Epsilon.md", [(60, "new Note", "Epsilon note")]),
    ("Delta", "/resources/notes/Delta.md", [(90, "new Note", "Delta note")]),
]


class LookbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_vault(self, LOOKBACK_FILES)

    def test_candidates_are_grouped_by_target_in_offset_order(self) -> None:
        rows = review.candidates(self.root, TODAY)
        got = [(t, h, [(i["days_ago"], i["kind"], i["text"]) for i in items]) for t, h, items in rows]
        self.assertEqual(LOOKBACK_ROWS, got)

    def test_each_offset_is_listed_on_its_own_day(self) -> None:
        by_offset = {}
        for _, _, items in review.candidates(self.root, TODAY):
            for item in items:
                by_offset.setdefault(item["days_ago"], set()).add(item["date"])
        self.assertEqual({1: {"2026-12-19"}, 3: {"2026-12-17"}, 7: {"2026-12-13"}, 14: {"2026-12-06"},
                          30: {"2026-11-20"}, 60: {"2026-10-21"}, 90: {"2026-09-21"}}, by_offset)

    def test_excluded_material_never_appears(self) -> None:
        text = review.render_lookback(TODAY, review.candidates(self.root, TODAY))
        for hidden in ("Beta note", "Map", "Hot", "Template bullet", "Linked Beta", "LOG FILE TEXT"):
            self.assertNotIn(hidden, text)

    def test_render_layout(self) -> None:
        lines = review.render_lookback(TODAY, review.candidates(self.root, TODAY)).splitlines()
        self.assertEqual(["## Look back candidates for 2026-12-20", ""], lines[:2])
        self.assertEqual("- [Alpha](/resources/notes/Alpha.md)", lines[2])
        self.assertEqual("  - 1 day(s) ago (2026-12-19), new Note: Alpha note", lines[3])

    def test_empty_vault_says_nothing_recorded(self) -> None:
        empty = make_vault(self, {"index.md": "---\nokf_version: \"0.3\"\n---\n"})
        self.assertEqual("## Look back candidates for 2026-12-20\n\nNothing recorded on the look-back days.",
                         review.render_lookback(TODAY, review.candidates(empty, TODAY)))

    def test_lookback_is_read_only_and_prints_the_render(self) -> None:
        before = snapshot(self.root)
        status, out, _ = run(["lookback", "--date", "2026-12-20", "--vault", str(self.root)])
        self.assertEqual(0, status)
        self.assertEqual(review.render_lookback(TODAY, review.candidates(self.root, TODAY)) + "\n", out)
        self.assertEqual(before, snapshot(self.root))


# ----------------------------------------------------------------------------- Git commits in look-back

@unittest.skipUnless(GIT, "git is not installed")
class CommitLookbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_vault(self, {
            "resources/notes/alpha.md": "---\ntype: Note\ntitle: Alpha\ndescription: Alpha note\ncreated: 2026-12-19\n---\n\n# Alpha\n",
            "resources/notes/delta.md": "---\ntype: Note\ntitle: Delta\ndescription: Delta note\ncreated: 2026-12-13\n---\n\n# Delta\n",
            "resources/notes/zeta.md": "---\ntype: Note\ntitle: Zeta\ndescription: Zeta note\ncreated: 2026-10-21\n---\n\n# Zeta\n",
            "projects/home-lab/overview.md": "---\ntype: Project\ntitle: Home Lab\n---\n\n# Home Lab\n",
        })
        git(self.root, "init", "-q")
        git(self.root, "symbolic-ref", "HEAD", "refs/heads/main")
        s = self.sha = {}
        s["start"] = commit(self.root, "chore: start the vault", "2026-09-01T09:00:00+08:00")  # outside every look-back day
        s["ingest"] = commit(self.root, "ingest(alpha): add the Alpha source", "2026-12-19T09:00:00+08:00")
        commit(self.root, "chore: tidy whitespace", "2026-12-19T10:00:00+08:00")  # housekeeping: skipped
        # 00:30 in Perth (UTC+8) is still the previous day in UTC: the vault's timezone decides the day.
        s["fix-early"] = commit(self.root, "fix(alpha): early morning check", "2026-12-19T00:30:00+08:00")
        s["headset"] = commit(self.root, "note(home-lab): record the router check", "2026-12-17T09:00:00+08:00")
        s["update"] = commit(self.root, "Update notes", "2026-12-17T11:00:00+08:00")  # no scope: the Commits group
        commit(self.root, "fix(delta): day two, outside the offsets", "2026-12-18T09:00:00+08:00")
        s["delta"] = commit(self.root, "fix(delta): wrong due date", "2026-12-13T08:00:00+08:00")
        commit(self.root, "index: regenerate", "2026-12-06T08:00:00+08:00")  # housekeeping: skipped
        s["decide"] = commit(self.root, "decide(home-lab): keep the wired backhaul", "2026-11-20T08:00:00+08:00")
        git(self.root, "checkout", "-q", "-b", "side")
        s["zeta"] = commit(self.root, "ingest(zeta): draft on a branch", "2026-10-21T08:00:00+08:00")
        git(self.root, "checkout", "-q", "main")
        git(self.root, "merge", "-q", "--no-ff", "--no-edit", "-m", "Merge branch 'side'", "side",
            when="2026-10-21T12:00:00+08:00")

    def test_commits_are_read_for_each_local_day_and_grouped(self) -> None:
        s = self.sha
        got = [(t, h, [(i["days_ago"], i["kind"], i["text"]) for i in items])
               for t, h, items in review.candidates(self.root, TODAY)]
        self.assertEqual(
            [
                ("Alpha", "/resources/notes/alpha.md", [
                    (1, f"commit {s['fix-early']}", "fix(alpha): early morning check"),
                    (1, f"commit {s['ingest']}", "ingest(alpha): add the Alpha source"),
                ]),
                ("Home Lab", "/projects/home-lab/overview.md", [
                    (3, f"commit {s['headset']}", "note(home-lab): record the router check"),
                    (30, f"commit {s['decide']}", "decide(home-lab): keep the wired backhaul"),
                ]),
                ("Commits", "", [(3, f"commit {s['update']}", "Update notes")]),
                ("Delta", "/resources/notes/delta.md", [(7, f"commit {s['delta']}", "fix(delta): wrong due date")]),
                ("Zeta", "/resources/notes/zeta.md", [(60, f"commit {s['zeta']}", "ingest(zeta): draft on a branch")]),
            ],
            got,
        )

    def test_the_commits_group_is_a_plain_line(self) -> None:
        text = review.render_lookback(TODAY, review.candidates(self.root, TODAY))
        self.assertIn(f"\n- Commits\n  - 3 day(s) ago (2026-12-17), commit {self.sha['update']}: Update notes", text)

    def test_a_vault_inside_another_repository_has_no_commit_entries(self) -> None:
        nested = self.root / "nested"
        (nested / ".wiki").mkdir(parents=True)
        (nested / ".wiki" / "config.yaml").write_text(SETTINGS, encoding="utf-8")
        (nested / "resources" / "notes").mkdir(parents=True)
        (nested / "resources" / "notes" / "alpha.md").write_text(
            "---\ntype: Note\ntitle: Alpha\ncreated: 2026-12-19\n---\n# Alpha\n", encoding="utf-8")
        kinds = [i["kind"] for _, _, items in review.candidates(nested, TODAY) for i in items]
        self.assertEqual(["new Note"], kinds)


# ----------------------------------------------------------------------------- command line

class CliTests(unittest.TestCase):
    def test_queue_is_the_default_command(self) -> None:
        root = make_vault(self, {"resources/notes/A.md": "---\ntype: Note\nx-wiki-learned: 2026-12-01\n---\n## Recall\n\n- Q?\n"})
        status, out, _ = run(["--date", "2026-12-03", "--vault", str(root)])
        self.assertEqual(0, status)
        self.assertIn("A  (resources/notes/A.md, due 2026-12-03, recall now 91%)", out)

    def test_vault_is_found_by_walking_up_from_the_working_directory(self) -> None:
        root = make_vault(self, {"deep/inside/x.txt": "x"})
        previous = Path.cwd()
        os.chdir(root / "deep" / "inside")
        try:
            status, out, _ = run(["lookback", "--date", "2026-12-20"])
        finally:
            os.chdir(previous)
        self.assertEqual(0, status)
        self.assertIn("## Look back candidates for 2026-12-20", out)

    def test_a_folder_without_settings_is_an_error(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        status, _, err = run(["queue", "--vault", tmp.name])
        self.assertEqual(1, status)
        self.assertIn("has no .wiki/config.yaml", err)

    def test_dry_run_applies_to_write_only(self) -> None:
        root = make_vault(self, {})
        status, _, _ = run(["queue", "--dry-run", "--vault", str(root)])
        self.assertEqual(2, status)

    def test_limit_must_be_a_non_negative_number(self) -> None:
        root = make_vault(self, {})
        for bad in ("-1", "many"):
            with self.subTest(limit=bad):
                status, _, _ = run(["queue", "--limit", bad, "--vault", str(root)])
                self.assertEqual(2, status)


if __name__ == "__main__":
    unittest.main()
