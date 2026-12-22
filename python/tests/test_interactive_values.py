"""Values written back to the fields after a drag: snapped to round numbers, else 3 figures."""

import unittest

from interactive_values import plain_text, snap_text


class SnapTextTests(unittest.TestCase):
    def test_snap_to_integer(self):
        self.assertEqual(snap_text(1.98, 10), "2")
        self.assertEqual(snap_text(-3.01, 10), "-3")

    def test_snap_to_pi_multiple(self):
        self.assertEqual(snap_text(1.575, 10), "pi/2")
        self.assertEqual(snap_text(3.14, 10), "pi")
        self.assertEqual(snap_text(2.36, 10), "3*pi/4")
        self.assertEqual(snap_text(-1.57, 10), "-pi/2")
        self.assertEqual(snap_text(6.28, 10), "2*pi")

    def test_snap_to_mirror(self):
        self.assertEqual(snap_text(-0.731, 10, mirror=-0.73), "-0.73")
        self.assertEqual(snap_text(-1.2, 10, mirror=-1.19, mirror_text="-a"), "-a")

    def test_plain_three_figures(self):
        self.assertEqual(snap_text(0.12345, 1), "0.123")
        self.assertEqual(snap_text(1234.56, 1), "1234.56")
        self.assertEqual(snap_text(12.34, 0.1), "12.34")
        self.assertEqual(snap_text(0.00123456, 1), "0")

    def test_outside_the_plain_range_uses_an_exponent(self):
        self.assertEqual(plain_text(123456.7), "1.23e+05")

    def test_snap_tolerance_follows_the_span(self):
        self.assertEqual(snap_text(1.97, 10), "2")
        self.assertEqual(snap_text(1.97, 1), "1.97")

    def test_infinite_value_is_written_as_infinity(self):
        self.assertEqual(snap_text(float("inf"), 10), "oo")
        self.assertEqual(snap_text(float("-inf"), 10), "-oo")

    def test_slider_steps_away_from_an_integer_stay(self):
        # A slider of range 10 moves in steps of 0.1: 1.1 must not snap back to 1.
        self.assertEqual(snap_text(1.1, 10), "1.1")
        self.assertEqual(snap_text(1.5, 10), "1.5")
        self.assertEqual(snap_text(8.5, 12), "8.5")

    def test_a_narrow_view_far_from_zero_keeps_its_digits(self):
        # On [100, 101], three figures would write 100.5 as 100.
        self.assertEqual(snap_text(100.5, 1.2), "100.5")
        self.assertEqual(snap_text(-100.437, 1.2), "-100.437")

    def test_a_tenth_of_the_view_is_a_round_number(self):
        self.assertEqual(snap_text(0.4987, 1.2), "0.5")
        self.assertEqual(snap_text(0.47, 1.2), "0.47")


if __name__ == "__main__":
    unittest.main()
