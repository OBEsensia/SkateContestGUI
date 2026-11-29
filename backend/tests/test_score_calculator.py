import unittest

from score_calculator import (
    ROUNDING_PRECISION,
    RunScore,
    calculate_average_score,
    process_run,
)


class TestScoreCalculator(unittest.TestCase):
    """Unit tests for score averaging and run processing."""

    def test_three_judges_exact_and_rounded_average(self) -> None:
        """Average all 3 scores and round to configured precision."""
        self.assertEqual(calculate_average_score([80.0, 90.0, 85.0]), 85.0)
        expected = round((85.0 + 90.0 + 88.0) / 3.0, ROUNDING_PRECISION)
        self.assertEqual(
            calculate_average_score([85.0, 90.0, 88.0]),
            expected,
        )

    def test_three_judges_boundary_scores(self) -> None:
        """Handle boundary values 0.0 and 100.0 properly."""
        self.assertEqual(calculate_average_score([0.0, 0.0, 0.0]), 0.0)
        self.assertEqual(calculate_average_score([100.0, 100.0, 100.0]), 100.0)

    def test_five_judges_drops_lowest_and_highest(self) -> None:
        """Drop min and max out of 5 scores and average middle 3."""
        result = calculate_average_score([70.0, 95.0, 85.0, 88.0, 90.0])
        expected = round((85.0 + 88.0 + 90.0) / 3.0, ROUNDING_PRECISION)
        self.assertEqual(result, expected)

    def test_five_judges_with_duplicate_extremes(self) -> None:
        """Drop only one copy of duplicate min/max scores."""
        result = calculate_average_score([50.0, 50.0, 80.0, 90.0, 90.0])
        expected = round((50.0 + 80.0 + 90.0) / 3.0, ROUNDING_PRECISION)
        self.assertEqual(result, expected)

    def test_process_run_populates_run_score(self) -> None:
        """Return a populated RunScore dataclass."""
        raw_scores = [75.0, 82.5, 91.0]
        run_result = process_run(
            competitor_id=42, run_number=2, scores=raw_scores
        )
        self.assertIsInstance(run_result, RunScore)
        self.assertEqual(run_result.competitor_id, 42)
        self.assertEqual(run_result.run_number, 2)
        self.assertEqual(run_result.raw_scores, raw_scores)
        self.assertEqual(run_result.final_score, 82.833)

    def test_invalid_judge_counts_raise_value_error(self) -> None:
        """Raise ValueError whenever score count is not 3 or 5."""
        invalid_inputs = [
            [],
            [80.0],
            [80.0, 85.0],
            [80.0, 85.0, 90.0, 95.0],
            [70.0, 75.0, 80.0, 85.0, 90.0, 95.0],
        ]
        for scores in invalid_inputs:
            with self.subTest(count=len(scores)):
                with self.assertRaises(ValueError):
                    calculate_average_score(scores)


if __name__ == "__main__":
    unittest.main()
