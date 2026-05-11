"""Administrative boundary loading utilities."""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
from shapely.ops import unary_union

logger = logging.getLogger(__name__)


def load_india_boundary(geojson_path: str) -> gpd.GeoDataFrame:
    """Load and dissolve the India boundary into a single EPSG:4326 feature."""
    path = Path(geojson_path)
    if not path.exists():
        raise FileNotFoundError(
            f"India boundary GeoJSON not found at {path}. Download India admin "
            "boundaries from Natural Earth "
            "(https://www.naturalearthdata.com/downloads/10m-cultural-vectors/) "
            "or GADM (https://gadm.org/download_country.html), convert/filter to "
            "India if needed, and save it as data/boundaries/india.geojson."
        )

    logger.info("Loading India boundary from %s", path)
    boundary = gpd.read_file(path)
    if boundary.empty:
        raise ValueError(f"India boundary file at {path} contains no features.")

    if boundary.crs is None:
        logger.warning("Boundary file has no CRS; assuming EPSG:4326.")
        boundary = boundary.set_crs("EPSG:4326")

    boundary = boundary.to_crs("EPSG:4326")
    dissolved_geometry = unary_union(boundary.geometry)
    if dissolved_geometry.is_empty:
        raise ValueError(f"India boundary file at {path} dissolved to an empty geometry.")

    return gpd.GeoDataFrame(
        {"name": ["India"]},
        geometry=[dissolved_geometry],
        crs="EPSG:4326",
    )
