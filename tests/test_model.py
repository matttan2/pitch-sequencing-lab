import unittest

from clean_data import classify
from run_model import build_model, fit


def pitch(count, code, outcome, season=2023):
    balls, strikes = map(int, count.split("-"))
    return {"balls": balls, "strikes": strikes, "type": code, "name": code,
            "outcome": outcome, "season": season}


class PitchModelTest(unittest.TestCase):
    def test_terminal_events_and_two_strike_fouls(self):
        self.assertEqual(classify("", "foul", 3, 2), "foul")
        self.assertEqual(classify("", "foul_tip", 3, 2), "strikeout")
        self.assertEqual(classify("", "foul_bunt", 3, 2), "strikeout")
        self.assertEqual(classify("", "blocked_ball", 3, 2), "walk")
        self.assertEqual(classify("field_error", "hit_into_play", 0, 0), "other")

    def test_full_count_self_loop(self):
        pitches = [pitch("3-2", "CH", "foul"), pitch("3-2", "CH", "in_play_out")]
        state = fit(pitches, 1)["states"]["3-2"]
        self.assertEqual(state["actions"][0]["immediate"], 2.5)
        self.assertEqual(state["optimal"]["reward"], 5)
        self.assertEqual(state["optimal"]["pitches"], 2)
        self.assertEqual(state["optimal"]["outcomes"]["in_play_out"], 1)
        sparse = fit(pitches, 10)["states"]["3-2"]
        self.assertIsNone(sparse["optimal"])
        self.assertIsNotNone(sparse["observed"])

    def test_future_counts_can_change_the_best_action(self):
        pitches = [pitch("0-0", "FF", "in_play_out"), pitch("0-0", "CH", "strike"),
                   pitch("0-1", "CH", "in_play_out")]
        state = fit(pitches, 1)["states"]["0-0"]
        self.assertEqual(state["greedy_pitch"], "FF")
        self.assertEqual(state["optimal_pitch"], "CH")
        self.assertEqual(state["optimal"]["reward"], 6)

    def test_pooling_uses_pitch_counts_and_preserves_empty_seasons(self):
        pitches = [pitch("0-0", "FF", "in_play_out")] * 3 + [pitch("0-0", "FF", "hit", 2024)]
        model = build_model({"pitcher": {}, "pitches": pitches,
                             "audit": [{"season": year} for year in (2023, 2024, 2025)]}, 1)
        self.assertEqual(model["datasets"]["2025"]["n"], 0)
        self.assertEqual(model["datasets"]["2024"]["n"], 1)
        state = model["datasets"]["all"]["states"]["0-0"]
        self.assertEqual(state["observed"]["outcomes"]["in_play_out"], 0.75)
