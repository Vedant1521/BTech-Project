"""The paper: its numbers agree with the reports, and the LaTeX is free of the mistakes that can be found without building it."""
from __future__ import annotations

import re
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_paper  # noqa: E402

PAPER = ROOT / "paper"
OWN = {"RQ", "Pr", "Alph"}  # commands with a capital letter that are not numbers


def without_comments(path: Path) -> str:
    return re.sub(r"(?<!\\)%.*", "", path.read_text(encoding="utf-8"))


def read_in(path: Path) -> list[Path]:
    """A file and everything it reads in, in this order."""
    found = [path]
    for name in re.findall(r"\\input\{([^}]+)\}", without_comments(path)):
        found += read_in(PAPER / f"{name}.tex")
    return found


class NumberTests(unittest.TestCase):
    def test_the_generated_files_agree_with_the_reports(self) -> None:
        self.assertEqual(make_paper.out_of_date(), [], "run scripts/make_paper.py")

    def test_every_number_is_used_and_every_used_number_exists(self) -> None:
        text = "\n".join(without_comments(path) for path in read_in(PAPER / "main.tex") if path.name != "numbers.tex")
        used = set(re.findall(r"\\([A-Z][A-Za-z]+)", text)) - OWN
        self.assertEqual(used, {number.macro for number in make_paper.numbers()})

    def test_text_and_table_count_the_same_runs(self) -> None:
        total = re.findall(r"^Together & .*$", (PAPER / "generated/table-runs.tex").read_text(encoding="utf-8"), re.M)
        usable = {number.macro: number.shown for number in make_paper.numbers()}["UsableRuns"]
        self.assertEqual([row.split(" & ")[3] for row in total], [usable])

    def test_no_measured_share_is_typed_by_hand(self) -> None:
        for name in ("abstract", "introduction", "results"):
            self.assertEqual(re.findall(r"[\d.]+\s*\\%", without_comments(PAPER / f"sections/{name}.tex")), [], name)

    def test_how_numbers_look(self) -> None:
        self.assertEqual([make_paper.percent(x) for x in (0, 0.00031, 0.0163, 0.0996, 0.294, 1)], [r"0\%", r"0.03\%", r"1.6\%", r"10\%", r"29\%", r"100\%"])
        self.assertEqual(make_paper.interval([0.0, 0.0259]), "[0, 2.6]")
        self.assertEqual((make_paper.whole(4694557.4), make_paper.decimal(-0.05, 2), make_paper.p_value(0.00005), make_paper.p_value(0.71)), ("4{,}694{,}557", "$-$0.05", "<0.001", "=0.71"))


class LatexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.files = read_in(PAPER / "main.tex")
        self.text = "\n".join(map(without_comments, self.files))

    def test_every_file_is_read_in(self) -> None:
        self.assertEqual({path for path in PAPER.rglob("*.tex")} - set(self.files), set())
        self.assertEqual([path for path, times in Counter(self.files).items() if times > 1], [])

    def test_every_citation_has_an_entry(self) -> None:
        keys = re.findall(r"^@\w+\{([^,]+),", (PAPER / "references.bib").read_text(encoding="utf-8"), re.M)
        self.assertEqual([key for key, times in Counter(keys).items() if times > 1], [])
        cited = {key.strip() for group in re.findall(r"\\cite(?:\[[^\]]*\])*\{([^}]+)\}", self.text) for key in group.split(",")}
        self.assertEqual(cited - set(keys), set())

    def test_every_reference_has_a_label(self) -> None:
        labels = re.findall(r"\\label\{([^}]+)\}", self.text)
        self.assertEqual([label for label, times in Counter(labels).items() if times > 1], [])
        self.assertEqual(set(re.findall(r"\\(?:auto|eq|page)?ref\{([^}]+)\}", self.text)) - set(labels), set())
        # They share one counter with the theorems, so \\autoref would call all of them theorems.
        self.assertEqual(re.findall(r"\\autoref\{(?!thm:|sec:|tab:|fig:)[^}]+\}", self.text), [])

    def test_brackets_and_environments_close(self) -> None:
        for path in self.files:
            text = re.sub(r"\\[{}$%&_#\\]", "", without_comments(path))
            depth = 0
            for sign in re.findall(r"[{}]", text):
                depth += 1 if sign == "{" else -1
                self.assertGreaterEqual(depth, 0, path.name)
            self.assertEqual(depth, 0, path.name)
            self.assertEqual(text.count("$") % 2, 0, path.name)
            open_: list[str] = []
            for what, name in re.findall(r"\\(begin|end)\{([^}]+)\}", text):
                if what == "begin":
                    open_.append(name)
                else:
                    self.assertEqual(open_.pop() if open_ else None, name, path.name)
            self.assertEqual(open_, [], path.name)

    def test_every_row_of_a_table_has_all_columns(self) -> None:
        for path in self.files:
            for columns, body in re.findall(r"\\begin\{tabular\}\{([lcr]+)\}(.*?)\\end\{tabular\}", without_comments(path), re.S):
                for row in re.sub(r"\\(top|mid|bottom)rule", "", body).split(r"\\")[:-1]:
                    self.assertEqual(len(re.findall(r"(?<!\\)&", row)) + 1, len(columns), (path.name, row.strip()[:60]))


if __name__ == "__main__":
    unittest.main()
