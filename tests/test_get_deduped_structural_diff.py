import unittest

from rp_expr import get_deduped_structural_diff


class TestGetDedupedDiff(unittest.TestCase):
    def test_identical_repeated_sequences(self):
        self.assertEqual(get_deduped_structural_diff([0, 1] * 5, [0, 1] * 5), 0.0)

    def test_repeat_count_diff_5_vs_4_is_bucketed_away(self):
        self.assertEqual(get_deduped_structural_diff([0, 1] * 5, [0, 1] * 4), 0.0)

    def test_large_repeat_count_difference_is_smaller_than_1_vs_300(self):
        close = get_deduped_structural_diff([0, 1] * 300, [0, 1] * 250)
        far = get_deduped_structural_diff([0, 1] * 1, [0, 1] * 300)
        self.assertAlmostEqual(close, 1 / 9)
        self.assertAlmostEqual(far, 0.6)
        self.assertLess(close, far)

    def test_repeat_count_within_same_bucket_can_cancel(self):
        self.assertEqual(get_deduped_structural_diff([0, 1] * 300, [0, 1] * 200), 0.0)

    def test_different_operator_motif_has_high_score(self):
        score = get_deduped_structural_diff([0, 1] * 5, [0, 2] * 5)
        self.assertAlmostEqual(score, 6 / 7)

    def test_reordered_motif_is_detected(self):
        score = get_deduped_structural_diff([0, 1, 2] * 5, [0, 2, 1] * 5)
        self.assertAlmostEqual(score, 4 / 7)

    def test_extra_tail_is_detected(self):
        score = get_deduped_structural_diff([0, 1] * 5, [0, 1] * 4 + [2])
        self.assertAlmostEqual(score, 1 / 3)

    def test_single_token_sequences(self):
        self.assertEqual(get_deduped_structural_diff([0], [0]), 0.0)
        self.assertEqual(get_deduped_structural_diff([0], [1]), 1.0)

    def test_returns_none_when_both_sequences_are_empty(self):
        self.assertIsNone(get_deduped_structural_diff([], []))
        self.assertEqual(get_deduped_structural_diff([], [0, 1] * 3), 1.0)

    def test_score_is_in_unit_interval(self):
        cases = [
            ([0, 1] * 5, [0, 1] * 5),
            ([0, 1] * 5, [0, 1] * 4),
            ([0, 1] * 300, [0, 1] * 250),
            ([0, 1] * 1, [0, 1] * 300),
            ([0, 1] * 5, [0, 2] * 5),
            ([0, 1, 2] * 5, [0, 2, 1] * 5),
        ]
        for a, b in cases:
            score = get_deduped_structural_diff(a, b)
            self.assertIsNotNone(score)
            self.assertGreaterEqual(score, 0.0)
            self.assertLessEqual(score, 1.0)


if __name__ == "__main__":
    unittest.main()
