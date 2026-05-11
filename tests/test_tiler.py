"""Tests for tile grid generation."""

from __future__ import annotations

import unittest

import geopandas as gpd
from shapely.geometry import box

from src.grid.tiler import generate_tile_grid, get_sample_tiles


class TilerTests(unittest.TestCase):
    """Validate fishnet creation and sample selection."""

    def setUp(self) -> None:
        """Create a synthetic boundary that spans six one-degree tiles."""
        self.boundary = gpd.GeoDataFrame(
            {"name": ["Synthetic"]},
            geometry=[box(0.2, 0.2, 2.8, 1.8)],
            crs="EPSG:4326",
        )

    def test_tile_grid_covers_expected_bounding_box(self) -> None:
        """Generated tiles should cover the rounded boundary extent."""
        grid = generate_tile_grid(self.boundary, 1.0)
        minx, miny, maxx, maxy = grid.total_bounds

        self.assertEqual((minx, miny, maxx, maxy), (0.0, 0.0, 3.0, 2.0))
        self.assertEqual(len(grid), 6)

    def test_all_tiles_have_valid_non_empty_geometries(self) -> None:
        """Every generated tile geometry should be valid and non-empty."""
        grid = generate_tile_grid(self.boundary, 1.0)

        self.assertTrue(grid.geometry.is_valid.all())
        self.assertFalse(grid.geometry.is_empty.any())

    def test_sample_tile_selection_returns_right_count(self) -> None:
        """Sample selection should preserve requested tile IDs."""
        grid = generate_tile_grid(self.boundary, 1.0)
        sample = get_sample_tiles(grid, [0, 2, 5])

        self.assertEqual(len(sample), 3)
        self.assertEqual(sample["tile_id"].tolist(), [0, 2, 5])

    def test_invalid_sample_tile_selection_fails_loudly(self) -> None:
        """Missing sample IDs should raise a useful exception."""
        grid = generate_tile_grid(self.boundary, 1.0)

        with self.assertRaisesRegex(IndexError, "not present"):
            get_sample_tiles(grid, [99])


if __name__ == "__main__":
    unittest.main()
