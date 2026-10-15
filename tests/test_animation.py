"""Independent consumption of authored shared preview recipes and local limits."""

import json
import unittest
from pathlib import Path

from custom_components.vestahome.domain.animation import (
    MAX_TICKS,
    AnimationError,
    forward_sequence,
    plan_timeline,
    transition_frames,
)
from custom_components.vestahome.domain.message import LogicalMessage

ROOT = Path(__file__).resolve().parents[1]


def message(cells=(), fill="A"):
    bits = [[fill] * 22 for _ in range(6)]
    for row, column, value in cells:
        bits[row][column] = value
    return LogicalMessage(bits)


class AnimationTests(unittest.TestCase):
    def test_shared_vectors(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/animation-v1.json").read_text("utf-8")
        )
        self.assertEqual(vectors["schemaVersion"], 1)
        self.assertEqual(len(vectors["transitions"]), 6)
        for vector in vectors["transitions"]:
            with self.subTest(strategy=vector["strategy"]):
                self.assert_transition(vector)
        for vector in vectors["bits"]:
            with self.subTest(bit=vector):
                self.assertEqual(
                    forward_sequence(vector["source"], vector["target"], vector["appearance"]),
                    tuple(vector["expected"]),
                )
        for vector in vectors["timelines"]:
            with self.subTest(timeline=vector["id"]):
                actual = plan_timeline(
                    message(),
                    tuple(message(cells) for cells in vector["targets"]),
                    group_ticks=vector["groupTicks"],
                    flap_ticks=vector["flapTicks"],
                )
                self.assertEqual(len(actual), len(vector["expected"]))
                for frame, expected in zip(actual, vector["expected"], strict=True):
                    self.assertEqual(frame.delay_ticks, expected["delayTicks"])
                    self.assertEqual(frame.message, message(expected["cells"]))

    def assert_transition(self, vector):
        source, target = message(fill="Blank"), message()
        frames = transition_frames(source, target, vector["strategy"], vector["stepSize"])
        previous = set()
        if vector["axis"] == "random":
            self.assertEqual(len(frames), len(vector["changedCounts"]))
            for frame, count in zip(frames, vector["changedCounts"], strict=True):
                active = {
                    (row, column)
                    for row in range(6)
                    for column in range(22)
                    if frame.bits[row][column] == "A"
                }
                self.assertTrue(previous <= active)
                self.assertEqual(len(active), count)
                self.assertEqual(frame, message([(r, c, "A") for r, c in active], "Blank"))
                previous = active
        else:
            self.assertEqual(len(frames), len(vector["groups"]))
            axes = set()
            for frame, group in zip(frames, vector["groups"], strict=True):
                axes.update(group)
                cells = []
                for row in range(6):
                    for column in range(22):
                        axis = {"row": row, "column": column, "diagonal": row + column}
                        if axis[vector["axis"]] in axes:
                            cells.append((row, column, "A"))
                self.assertEqual(frame, message(cells, "Blank"))
        self.assertEqual(frames[-1], target)
        self.assertEqual(source, message(fill="Blank"))

    def test_local_validation_and_bounds(self):
        for step in (0, -1, True, 1.5, "1"):
            with self.subTest(step=step), self.assertRaises(AnimationError):
                transition_frames(message(), message(), "row", step)
        with self.assertRaises(AnimationError):
            transition_frames(message(), message(), "unknown")
        for value in (-1, True, 1.5, MAX_TICKS + 1):
            with self.subTest(ticks=value), self.assertRaises(AnimationError):
                plan_timeline(message(), (), group_ticks=value)
        with self.assertRaises(AnimationError):
            plan_timeline(message(), (), flap_ticks=0)
        with self.assertRaises(AnimationError):
            plan_timeline(message(), (message(),) * 133)
        with self.assertRaises(AnimationError):
            plan_timeline(message(), (None,))
        for args in (("bad", "A", "Black"), ("A", "B", "bad"), (None, "A", "White")):
            with self.subTest(args=args), self.assertRaises(AnimationError):
                forward_sequence(*args)
        self.assertEqual(transition_frames(message(), message(), "row", 100), (message(),))

    def test_timeline_overflow_budget_and_immutability(self):
        source, target = message(), message([(0, 0, "C")])
        with self.assertRaises(AnimationError) as error:
            plan_timeline(source, (target,), flap_ticks=MAX_TICKS)
        self.assertEqual(error.exception.code, "animation_timing")
        targets = tuple(message(fill="Violet" if i % 2 == 0 else "Blue") for i in range(12))
        with self.assertRaises(AnimationError) as error:
            plan_timeline(source, targets)
        self.assertEqual(error.exception.code, "animation_budget")
        frames = plan_timeline(source, (target,), flap_ticks=1)
        self.assertEqual([frame.message.bits[0][0] for frame in frames], ["B", "C"])
        self.assertEqual(source, message())
        self.assertEqual(target, message([(0, 0, "C")]))
        with self.assertRaises(TypeError):
            frames[0].message.bits[0][0] = "D"
