"""Road geometry: the drivable region, off-road distance, and conflict-area distance.

These are the primitives the plausibility detector and the whole safety policy are built
on, so they are checked against hand-computed values rather than against themselves.
"""

from __future__ import annotations

import unittest

from v2xguard.sim.geometry import Corridor, RoadNetwork, blind_intersection


class TestCorridor(unittest.TestCase):
    def setUp(self) -> None:
        self.ew = Corridor("x", 0.0, 3.2, (-200.0, 200.0), name="EW")

    def test_inside_is_zero_distance(self):
        self.assertEqual(self.ew.distance(0.0, 0.0), 0.0)
        self.assertEqual(self.ew.distance(150.0, 3.2), 0.0)  # exactly on the edge
        self.assertTrue(self.ew.contains(-50.0, -1.0))

    def test_lateral_distance_excludes_the_half_width(self):
        # 5 m from the centreline of a 3.2 m half-width corridor is 1.8 m off-road.
        self.assertAlmostEqual(self.ew.distance(0.0, 5.0), 1.8)
        self.assertAlmostEqual(self.ew.distance(0.0, -5.0), 1.8)

    def test_longitudinal_distance_past_the_end(self):
        self.assertAlmostEqual(self.ew.distance(250.0, 0.0), 50.0)

    def test_diagonal_distance_is_euclidean_not_manhattan(self):
        # 3 m past the end and 4 m to the side -> 5 m, not 7 m.
        self.assertAlmostEqual(self.ew.distance(203.0, 7.2), 5.0)

    def test_axis_swap_for_y_corridor(self):
        ns = Corridor("y", 0.0, 3.2, (-200.0, 200.0))
        self.assertEqual(ns.distance(0.0, 100.0), 0.0)
        self.assertAlmostEqual(ns.distance(10.0, 0.0), 6.8)

    def test_rejects_malformed_definitions(self):
        with self.assertRaises(ValueError):
            Corridor("z", 0.0, 3.2, (-1.0, 1.0))
        with self.assertRaises(ValueError):
            Corridor("x", 0.0, 0.0, (-1.0, 1.0))
        with self.assertRaises(ValueError):
            Corridor("x", 0.0, 3.2, (1.0, -1.0))


class TestRoadNetwork(unittest.TestCase):
    def setUp(self) -> None:
        self.net = blind_intersection()

    def test_distance_to_road_is_the_union_minimum(self):
        # (10, 10) is off both corridors; the nearer one wins.
        self.assertAlmostEqual(self.net.distance_to_road(10.0, 10.0), 6.8)
        self.assertEqual(self.net.distance_to_road(0.0, 0.0), 0.0)
        self.assertEqual(self.net.distance_to_road(-80.0, 0.0), 0.0)
        self.assertEqual(self.net.distance_to_road(0.0, -80.0), 0.0)

    def test_lateral_offset_leaves_the_road_longitudinal_does_not(self):
        """The asymmetry the study treats as a first-class factor."""
        on_road_x, on_road_y = -50.0, 0.0
        longitudinal = self.net.distance_to_road(on_road_x + 40.0, on_road_y)
        lateral = self.net.distance_to_road(on_road_x, on_road_y + 40.0)
        self.assertEqual(longitudinal, 0.0)
        self.assertGreater(lateral, 30.0)

    def test_conflict_area_membership(self):
        self.assertTrue(self.net.in_conflict_area(0.0, 0.0))
        self.assertTrue(self.net.in_conflict_area(3.2, -3.2))
        self.assertFalse(self.net.in_conflict_area(3.3, 0.0))

    def test_distance_to_conflict_area_signs_for_all_four_headings(self):
        h = self.net.conflict_half_size
        # North-bound, still approaching.
        self.assertAlmostEqual(
            self.net.distance_to_conflict_area(0.0, -10.0, 90.0), 10.0 - h
        )
        # North-bound, already past.
        self.assertLess(self.net.distance_to_conflict_area(0.0, 10.0, 90.0), 0.0)
        # South-bound at the same point is approaching from the other side.
        self.assertAlmostEqual(
            self.net.distance_to_conflict_area(0.0, 10.0, 270.0), 10.0 - h
        )
        # East-bound and west-bound along x.
        self.assertAlmostEqual(
            self.net.distance_to_conflict_area(-10.0, 0.0, 0.0), 10.0 - h
        )
        self.assertAlmostEqual(
            self.net.distance_to_conflict_area(10.0, 0.0, 180.0), 10.0 - h
        )

    def test_distance_to_conflict_area_uses_the_dominant_axis(self):
        # A heading of 44 degrees is predominantly along x, 46 predominantly along y.
        along_x = self.net.distance_to_conflict_area(-10.0, -20.0, 44.0)
        along_y = self.net.distance_to_conflict_area(-10.0, -20.0, 46.0)
        self.assertAlmostEqual(along_x, 10.0 - self.net.conflict_half_size)
        self.assertAlmostEqual(along_y, 20.0 - self.net.conflict_half_size)

    def test_heading_is_normalised(self):
        self.assertAlmostEqual(
            self.net.distance_to_conflict_area(0.0, -10.0, 450.0),
            self.net.distance_to_conflict_area(0.0, -10.0, 90.0),
        )

    def test_rejects_malformed_networks(self):
        with self.assertRaises(ValueError):
            RoadNetwork([], 3.2)
        with self.assertRaises(ValueError):
            RoadNetwork([Corridor("x", 0.0, 3.2, (-1.0, 1.0))], 0.0)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
