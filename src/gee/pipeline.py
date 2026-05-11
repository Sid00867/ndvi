"""Per-tile Sentinel-2 NDVI computation and export creation."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _get_ee() -> Any:
    """Import Earth Engine lazily so package imports never authenticate implicitly."""
    try:
        import ee
    except ImportError as exc:
        raise RuntimeError(
            "The earthengine-api package is required for GEE processing. Run "
            "`pip install -r requirements.txt` before submitting tasks."
        ) from exc
    return ee


def compute_ndvi_for_tile(tile_geometry_geojson: dict, config: dict) -> Any:
    """Build an Earth Engine NDVI image for a single tile geometry."""
    ee = _get_ee()
    sentinel_config = config["sentinel"]
    geometry = ee.Geometry(tile_geometry_geojson)

    collection = (
        ee.ImageCollection(sentinel_config["collection"])
        .filterBounds(geometry)
        .filterDate(sentinel_config["date_start"], sentinel_config["date_end"])
        .filter(ee.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", sentinel_config["cloud_threshold"]))
    )

    composite = collection.median()
    ndvi = composite.normalizedDifference(["B8", "B4"]).rename("NDVI").clip(geometry)
    logger.debug("Created NDVI image for tile geometry.")
    return ndvi


def create_export_task(
    ndvi_image: Any,
    tile_id: int,
    tile_geometry_geojson: dict,
    config: dict,
) -> Any:
    """Create an Earth Engine Drive export task for a tile NDVI image."""
    ee = _get_ee()
    geometry = ee.Geometry(tile_geometry_geojson)
    task = ee.batch.Export.image.toDrive(
        image=ndvi_image,
        description=f"ndvi_tile_{tile_id}",
        folder=config["gee"]["export_folder"],
        fileNamePrefix=f"ndvi_tile_{tile_id}",
        region=geometry,
        scale=int(config["processing"]["scale_m"]),
        maxPixels=float(config["processing"]["max_pixels"]),
    )
    logger.debug("Created export task for tile %s.", tile_id)
    return task
