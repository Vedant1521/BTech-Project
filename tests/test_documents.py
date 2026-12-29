"""The documents: links, the two maps, the numbers of the checklist, and nothing in the repository that must stay private."""
from __future__ import annotations

import json
import re
import subprocess
import unittest
from collections import Counter
from datetime import datetime
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?!https?:|mailto:)([^)\s]+)\)")
WITH_BLANK = re.compile(r"\]\(([^()\s]+\s[^)\"]*)\)")  # GitHub shows such a link as plain text
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
KEYS = re.compile(r"nvapi-[\w-]{20}|AIza[\w-]{30}|\bAQ\.[\w-]{30}|\bsk-[\w-]{20}|gsk_\w{20}|gh[pousr]_\w{30}|KGAT_\w{20}|-----BEGIN [A-Z ]*PRIVATE KEY")


def git(*command: str) -> str:
    try:
        return subprocess.run(["git", *command], cwd=ROOT, capture_output=True, check=True).stdout.decode()
    except (OSError, subprocess.CalledProcessError) as problem:
        raise unittest.SkipTest("needs the git repository with its history") from problem


def tracked() -> list[Path]:
    return [ROOT / name for name in git("ls-files", "-z").split("\0") if name and (ROOT / name).is_file()]


@cache
def anchors(page: Path) -> set[str]:
    """The names that GitHub gives the headings of a page."""
    text = re.sub(r"^```.*?^```", "", page.read_text(encoding="utf-8"), flags=re.M | re.S)
    slugs = []
    for heading in re.findall(r"^#{1,6}\s+(.*)$", text, re.M):
        words = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.strip()).replace("`", "").replace("*", "").lower()
        slugs.append(re.sub(r"[^\w\- ]", "", words).replace(" ", "-"))
    seen: Counter[str] = Counter()
    names = set()
    for slug in slugs:
        names.add(f"{slug}-{seen[slug]}" if seen[slug] else slug)
        seen[slug] += 1
    return names


def broken_links(page: Path) -> list[str]:
    broken = []
    for link in LINK.findall(page.read_text(encoding="utf-8")):
        path, _, anchor = link.partition("#")
        target = (page.parent / path.replace("%20", " ")).resolve() if path else page
        inside = target.suffix != ".md" or not anchor or re.fullmatch(r"L\d+(-L?\d+)?", anchor)
        if not target.exists() or not (inside or anchor in anchors(target)):
            broken.append(link)
    return broken


class DocumentTests(unittest.TestCase):
    def test_every_link_leads_somewhere(self) -> None:
        pages = [path for path in tracked() if path.suffix == ".md"]
        self.assertGreater(len(pages), 30)
        self.assertEqual({str(page.relative_to(ROOT)): links for page in pages if (links := broken_links(page))}, {})
        self.assertEqual({str(page.relative_to(ROOT)): links for page in pages if (links := WITH_BLANK.findall(CODE.sub("", page.read_text(encoding="utf-8"))))}, {})
        self.assertEqual(WITH_BLANK.findall('[a](b.md) [a](b.md "title") (c d) [a](b.md and c.md)'), ["b.md and c.md"])

    def test_every_document_is_on_the_map(self) -> None:
        text = (ROOT / "docs/README.md").read_text(encoding="utf-8")
        listed = {link.partition("#")[0] for link in LINK.findall(text)}
        self.assertEqual({path.name for path in (ROOT / "docs").glob("*.md")} - {"README.md"} - listed, set())

    def test_every_record_is_on_the_map(self) -> None:
        text = (ROOT / "runs/README.md").read_text(encoding="utf-8")
        folders = {path.relative_to(ROOT).parts[1] for path in tracked() if path.is_relative_to(ROOT / "runs")} - {"README.md"}
        self.assertEqual({folder for folder in folders if f"]({folder})" not in text}, set())

    def test_the_frozen_rules_have_not_changed(self) -> None:
        """After the freeze, only the deviations and the result may change. They have headings of their own."""

        def sections(text: str) -> dict[str, str]:
            return {part.partition("\n")[0]: part.strip() for part in re.split(r"^(?=## )", text, flags=re.M)[1:]}

        table = re.findall(r"^\| `(rules-[\w-]+)` \| \[[^\]]+\]\(([\w.-]+)\) \| `(\w{7})` \|$", (ROOT / "docs/README.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(len(table), 11)
        for tag, page, commit in table:
            with self.subTest(tag=tag):
                then, now = sections(git("show", f"{commit}:docs/{page}")), sections((ROOT / "docs" / page).read_text(encoding="utf-8"))
                self.assertIn(then.get("## Result"), (None, "## Result\n\nNot run yet.", "## Result\n\nNot done yet."), "there was a result already")
                later = re.compile("## (Deviations|Result)")
                self.assertEqual({name: text for name, text in then.items() if not later.match(name)}, {name: text for name, text in now.items() if not later.match(name)})
                if git("tag", "--list", tag):  # a copy of the repository does not always bring its tags
                    self.assertEqual(git("rev-parse", f"{tag}^{{commit}}")[:7], commit)

    def test_the_checklist_has_every_number_once_and_in_order(self) -> None:
        text = (ROOT / "docs/progress-checklist.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^- \[[x ]\] \*\*(M\d\d) ", text, re.M), [f"M{n:02}" for n in range(1, 22)])
        steps: dict[int, list[int]] = {}
        for part, number in re.findall(r"^- \[[x ]\] \*\*(\d)\.(\d+) ", text, re.M):
            steps.setdefault(int(part), []).append(int(number))
        self.assertEqual(set(steps), {2, 3, 4, 5})
        for part, numbers in steps.items():
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)), f"part {part} is not in order, so nobody finds a step")

    def test_the_status_pages_are_as_new_as_the_log(self) -> None:
        """They say which day they describe. With an old date they look as if nothing had happened since."""
        newest = max(re.findall(r"^## (\d{4}-\d\d-\d\d) ", (ROOT / "docs/research-log.md").read_text(encoding="utf-8"), re.M))
        for page, words in (("docs/progress-checklist.md", "As of"), ("docs/team-summary.md", "As of"), ("README.md", "State on")):
            with self.subTest(page=page):
                (day,) = re.findall(rf"\*\*{words} (.+?)\.\*\*", (ROOT / page).read_text(encoding="utf-8"))
                self.assertGreaterEqual(datetime.strptime(day, "%d %B %Y").date().isoformat(), newest)

    def test_the_team_summary_has_every_iteration(self) -> None:
        log, summary = ((ROOT / "docs" / name).read_text(encoding="utf-8") for name in ("research-log.md", "team-summary.md"))
        logged = {int(number) for number in re.findall(r"^## \S+ — Iteration (\d+)", log, re.M)}
        self.assertGreater(len(logged), 25)
        self.assertEqual({int(number) for number in re.findall(r"^\| (\d+) \|", summary, re.M)}, logged)

    def test_the_readme_names_the_open_steps(self) -> None:
        """The README repeats the plan, so it has to follow the checklist."""
        plan = (ROOT / "README.md").read_text(encoding="utf-8").partition("\n## What is still missing")[2].partition("\n## ")[0]
        named = set()
        for part, first, last in re.findall(r"\b([2-5])\.(\d+)(?: to [2-5]\.(\d+))?", plan):
            named |= {f"{part}.{number}" for number in range(int(first), int(last or first) + 1)}
        checklist = (ROOT / "docs/progress-checklist.md").read_text(encoding="utf-8")
        self.assertEqual(named, set(re.findall(r"^- \[ \] \*\*([2-5]\.\d+) ", checklist, re.M)))


class PrivateTests(unittest.TestCase):
    def test_no_keys(self) -> None:
        found = []
        for path in tracked():
            if path.suffix not in (".pdf", ".png"):
                if key := KEYS.search(path.read_text(encoding="utf-8", errors="replace")):
                    found.append(f"{path.relative_to(ROOT)}: {key[0][:6]}…")
        self.assertEqual(found, [])

    def test_the_example_names_every_key_and_holds_none(self) -> None:
        lines = [line for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
        for line in lines:
            self.assertRegex(line, r"^[A-Z_]+=$")
        read = {name for path in tracked() if path.suffix == ".py" and path.relative_to(ROOT).parts[0] in ("src", "scripts")
                for name in re.findall(r"""["']([A-Z]+(?:_API_KEY|_API_TOKEN))["']""", path.read_text(encoding="utf-8"))}
        self.assertIn("KAGGLE_API_TOKEN", read)
        self.assertEqual(read - {line[:-1] for line in lines}, set())

    def test_no_replies_of_the_free_services(self) -> None:
        """Their terms may not allow us to publish them. Notes about failed requests are fine."""
        with_text = []
        for path in tracked():
            self.assertNotEqual(path.name, ".env")
            if path.suffix == ".jsonl":
                rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
                if any("failed" not in row for row in rows):
                    with_text.append(str(path.relative_to(ROOT)))
        self.assertEqual(with_text, [])


if __name__ == "__main__":
    unittest.main()
