"""Does the program that sizes question L1b (scripts/size_excess.py) work out what it says? By hand and with known answers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from statistics import fmean, pstdev

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import size_excess as size
from size_excess import EVERY, RIGHT, After, Design, Job, Model

# Two templates with 100 pairs between them. Ends: overlapping, first turn, second turn. n: news, 1: wrong, 0: fine
COUNTED = {
    "model": "by hand", "templates": ["one", "other", "third"],
    "cells": {
        "one/other": {"right": 80, "failed": 20, "right 100": 4.0, "right nn0": 6.0, "right 0n0": 10.0, "failed n11": 5.0},
        "one/third": {"right": 50, "right n00": 2.0}, "other/other": {"right": 10, "right 011": 1.0},
    },
}
AFTER = After("by hand", 0.5, 0.2, 0.0, still_failing=0.0)


class ByHandTests(unittest.TestCase):
    def test_the_true_excess(self) -> None:
        """Only an overlapping run that is known to be wrong counts +1, only wrong turns -1. After news, half of the overlapping runs go wrong and a fifth of the turns."""
        right = 4 * 1 + 6 * (0.5 - 0.5 * 0.2) + 10 * (-0.5 * 0.2) + 2 * 0.5 - 1 * 1
        found = size.truth(Model(COUNTED), AFTER, np.ones(3))
        self.assertAlmostEqual(found[RIGHT], right / 140)
        self.assertAlmostEqual(found[EVERY], (right + 5 * (0.5 - 1)) / 160)

    def test_how_often_an_order_has_news(self) -> None:
        model = Model(COUNTED)
        self.assertAlmostEqual(model.share(RIGHT, 0), (6 + 2) / 140)
        self.assertAlmostEqual(model.share(RIGHT, 1), (6 + 10) / 140)
        self.assertAlmostEqual(model.share(EVERY, 0), (6 + 2 + 5) / 160)

    def test_how_often_the_order_can_matter(self) -> None:
        model = Model(COUNTED)
        self.assertAlmostEqual(model.order_can_matter(RIGHT), (4 + 6 + 10 + 2 + 1) / 140)
        self.assertAlmostEqual(model.order_can_matter(EVERY), (4 + 6 + 10 + 2 + 1 + 5) / 160)

    def test_the_orders_that_go_on(self) -> None:
        """Of the 8 overlapping runs with news, 6 also have news in the first turn. Where an agent failed alone, only the overlapping run has news here."""
        in_turn, overlapping = size.orders_that_go_on(Model(COUNTED), Design(80, 30, 7))
        self.assertAlmostEqual(in_turn, 80 * 6 / 8 + 30)
        self.assertAlmostEqual(overlapping, 7)  # those of the first kind exist for L1a


class KnownAnswerTests(unittest.TestCase):
    def test_the_estimate_is_right_on_average(self) -> None:
        """For the same templates every time, whatever is counted after a failure alone, and also if the turns are drawn by themselves."""
        often, places = np.array([1.5, 0.5, 1.0]), np.arange(3)
        true, model = size.truth(Model(COUNTED), AFTER, often), Model(COUNTED)
        for design in (Design(20, 20, 20), Design(0, 0, 20, 30)):
            for with_ends in (True, False):
                rng = np.random.default_rng(1)
                found = [size.one_study(model, AFTER, design, often, places, rng, with_ends) for _world in range(3000)]
                for population in (RIGHT, EVERY):
                    with self.subTest(design=design, with_ends=with_ends, population=population):
                        values = [some[population][0] for some in found]
                        self.assertLess(abs(fmean(values) - true[population]), 4 * pstdev(values) / len(values) ** 0.5)

    def test_the_interval_for_these_tasks(self) -> None:
        """By hand: 20 draws in each group, nobody ever goes wrong after news. Then only the two invented draws are left."""
        found = size.one_study(Model(COUNTED), After("never", 0, 0, 0.0), Design(20, 20, 0), np.ones(3), np.arange(3), np.random.default_rng(1))
        self.assertAlmostEqual(found[RIGHT][-1], (8**2 + 10**2) * 2 / 22**2 / 140**2)
        with_errors = size.repeat(Job(COUNTED, AFTER, Design(200, 200, 200), fixed=True, worlds=500))[EVERY]
        self.assertGreater(with_errors["holds_the_truth_for_these"], 0.92)
        self.assertAlmostEqual(with_errors["half_width_for_these"] / with_errors["spread"], 1.96, delta=0.2)

    def test_more_draws_make_it_surer(self) -> None:
        few, many = (size.repeat(Job(COUNTED, AFTER, Design(n, n, n), fixed=True, worlds=300))[EVERY]["spread"] for n in (20, 320))
        self.assertAlmostEqual(few / many, 4, delta=0.8)  # 16 times as many draws halve it twice

    def test_a_left_out_template_takes_its_pairs_along(self) -> None:
        """Without the template "other", nothing but the pairs of "one" and "third" is left."""
        found = size.one_study(Model(COUNTED), After("never", 0, 0, 0.0), Design(20, 20, 20), np.ones(3), np.arange(3), np.random.default_rng(1))
        self.assertAlmostEqual(found[RIGHT][0], (4 - 1) / 140)
        self.assertAlmostEqual(found[RIGHT][2], 0)
        self.assertAlmostEqual(found[RIGHT][1], -1 / 10)


if __name__ == "__main__":
    unittest.main()
