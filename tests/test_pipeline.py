"""Tests for Earth Engine pipeline construction with a mocked ee module."""

from __future__ import annotations

import sys
import types
import unittest

from src.gee.pipeline import compute_ndvi_for_tile, create_export_task


class FakeGeometry:
    """Fake ee.Geometry wrapper."""

    def __init__(self, geojson: dict):
        self.geojson = geojson


class FakeImage:
    """Fake ee.Image that records NDVI operations."""

    def __init__(self) -> None:
        self.normalized_bands = None
        self.name = None
        self.clipped_to = None

    def normalizedDifference(self, bands: list[str]) -> "FakeImage":
        ndvi = FakeImage()
        ndvi.normalized_bands = bands
        return ndvi

    def rename(self, name: str) -> "FakeImage":
        self.name = name
        return self

    def clip(self, geometry: FakeGeometry) -> "FakeImage":
        self.clipped_to = geometry
        return self


class FakeImageCollection:
    """Fake ee.ImageCollection that records filter calls."""

    def __init__(self, collection_name: str):
        fake_ee.last_collection = self
        self.collection_name = collection_name
        self.bounds = None
        self.date_range = None
        self.cloud_filter = None

    def filterBounds(self, geometry: FakeGeometry) -> "FakeImageCollection":
        self.bounds = geometry
        return self

    def filterDate(self, date_start: str, date_end: str) -> "FakeImageCollection":
        self.date_range = (date_start, date_end)
        return self

    def filter(self, cloud_filter: tuple) -> "FakeImageCollection":
        self.cloud_filter = cloud_filter
        return self

    def median(self) -> FakeImage:
        return FakeImage()


class FakeFilter:
    """Fake ee.Filter namespace."""

    @staticmethod
    def lte(field: str, value: int) -> tuple:
        return ("lte", field, value)


class FakeExportImage:
    """Fake ee.batch.Export.image namespace."""

    @staticmethod
    def toDrive(**kwargs):
        return types.SimpleNamespace(params=kwargs, started=False, start=lambda: None)


fake_ee = types.SimpleNamespace(
    Geometry=FakeGeometry,
    ImageCollection=FakeImageCollection,
    Filter=FakeFilter,
    batch=types.SimpleNamespace(
        Export=types.SimpleNamespace(image=FakeExportImage),
    ),
    last_collection=None,
)


class PipelineTests(unittest.TestCase):
    """Validate GEE pipeline construction without a live GEE connection."""

    def setUp(self) -> None:
        """Install the fake ee module and create minimal config."""
        sys.modules["ee"] = fake_ee
        fake_ee.last_collection = None
        self.config = {
            "gee": {"export_folder": "ndvi_outputs"},
            "sentinel": {
                "collection": "COPERNICUS/S2_SR_HARMONIZED",
                "date_start": "2023-11-01",
                "date_end": "2024-02-28",
                "cloud_threshold": 20,
            },
            "processing": {"scale_m": 100, "max_pixels": 1e9},
        }
        self.tile_geometry = {
            "type": "Polygon",
            "coordinates": [
                [
                    [77.0, 12.0],
                    [78.0, 12.0],
                    [78.0, 13.0],
                    [77.0, 13.0],
                    [77.0, 12.0],
                ]
            ],
        }

    def test_ndvi_band_computation_logic(self) -> None:
        """NDVI should be computed from Sentinel-2 B8 and B4 bands."""
        image = compute_ndvi_for_tile(self.tile_geometry, self.config)

        self.assertEqual(image.normalized_bands, ["B8", "B4"])
        self.assertEqual(image.name, "NDVI")
        self.assertIsInstance(image.clipped_to, FakeGeometry)

    def test_collection_filters_use_config_values(self) -> None:
        """Sentinel collection, dates, bounds, and cloud filter should come from config."""
        compute_ndvi_for_tile(self.tile_geometry, self.config)
        collection = fake_ee.last_collection

        self.assertEqual(collection.collection_name, "COPERNICUS/S2_SR_HARMONIZED")
        self.assertEqual(collection.date_range, ("2023-11-01", "2024-02-28"))
        self.assertEqual(collection.cloud_filter, ("lte", "CLOUDY_PIXEL_PERCENTAGE", 20))
        self.assertIsInstance(collection.bounds, FakeGeometry)

    def test_export_task_created_with_correct_parameters(self) -> None:
        """Export task should target Drive with configured folder, scale, and limits."""
        image = compute_ndvi_for_tile(self.tile_geometry, self.config)
        task = create_export_task(image, 42, self.tile_geometry, self.config)

        self.assertEqual(task.params["description"], "ndvi_tile_42")
        self.assertEqual(task.params["folder"], "ndvi_outputs")
        self.assertEqual(task.params["fileNamePrefix"], "ndvi_tile_42")
        self.assertEqual(task.params["scale"], 100)
        self.assertEqual(task.params["maxPixels"], 1e9)
        self.assertIs(task.params["image"], image)

    def tearDown(self) -> None:
        """Remove fake ee module from import cache."""
        sys.modules.pop("ee", None)


if __name__ == "__main__":
    unittest.main()
