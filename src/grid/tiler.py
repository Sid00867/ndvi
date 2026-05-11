"""Fishnet tile generation utilities."""

from __future__ import annotations

import logging
import math
from typing import Sequence

import geopandas as gpd
from shapely.geometry import box
from shapely.ops import unary_union

logger = logging.getLogger(__name__)


def generate_tile_grid(
    boundary_gdf: gpd.GeoDataFrame,
    tile_size_deg: float,
) -> gpd.GeoDataFrame:
    """Generate a rectangular fishnet grid clipped by boundary intersection."""
    if boundary_gdf.empty:
        raise ValueError("Cannot generate tiles for an empty boundary GeoDataFrame.")
    if tile_size_deg <= 0:
        raise ValueError(f"tile_size_deg must be positive, got {tile_size_deg}.")

    boundary = boundary_gdf.to_crs("EPSG:4326")
    boundary_geometry = unary_union(boundary.geometry)
    minx, miny, maxx, maxy = boundary_geometry.bounds

    lon_start = math.floor(minx / tile_size_deg) * tile_size_deg
    lon_stop = math.ceil(maxx / tile_size_deg) * tile_size_deg
    lat_start = math.floor(miny / tile_size_deg) * tile_size_deg
    lat_stop = math.ceil(maxy / tile_size_deg) * tile_size_deg

    logger.info(
        "Generating %.3f degree fishnet over bounds %.3f, %.3f, %.3f, %.3f",
        tile_size_deg,
        lon_start,
        lat_start,
        lon_stop,
        lat_stop,
    )

    records = []
    tile_id = 0
    lat = lat_start
    while lat < lat_stop:
        lon = lon_start
        while lon < lon_stop:
            tile_geometry = box(lon, lat, lon + tile_size_deg, lat + tile_size_deg)
            if tile_geometry.intersects(boundary_geometry):
                centroid = tile_geometry.centroid
                records.append(
                    {
                        "tile_id": tile_id,
                        "centroid_lat": centroid.y,
                        "centroid_lon": centroid.x,
                        "geometry": tile_geometry,
                    }
                )
                tile_id += 1
            lon += tile_size_deg
        lat += tile_size_deg

    grid = gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")
    if grid.empty:
        raise ValueError(
            "Generated zero intersecting tiles. Check the boundary geometry and tile_size_deg."
        )

    return grid.set_index("tile_id", drop=False)


def get_sample_tiles(grid_gdf: gpd.GeoDataFrame, indices: Sequence[int]) -> gpd.GeoDataFrame:
    """Return the configured sample tiles by tile_id index."""
    missing = [idx for idx in indices if idx not in grid_gdf.index]
    if missing:
        max_tile_id = int(grid_gdf.index.max()) if not grid_gdf.empty else "none"
        raise IndexError(
            f"Sample tile indices {missing} are not present in the generated grid. "
            f"Available tile_id range ends at {max_tile_id}."
        )
    return grid_gdf.loc[list(indices)].copy()
