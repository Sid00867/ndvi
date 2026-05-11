"""NDVI GeoTIFF statistics utilities."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

logger = logging.getLogger(__name__)


def compute_tile_stats(geotiff_path: str, tile_id: int) -> dict:
    """Compute summary NDVI statistics for one GeoTIFF."""
    path = Path(geotiff_path)
    if not path.exists():
        raise FileNotFoundError(f"GeoTIFF not found for tile {tile_id}: {path}")

    with rasterio.open(path) as dataset:
        band = dataset.read(1, masked=True)
        values = band.compressed().astype(float)

    values = values[np.isfinite(values)]
    if values.size == 0:
        raise ValueError(f"Tile {tile_id}: no valid NDVI pixels found in {path}.")

    return {
        "tile_id": int(tile_id),
        "mean": float(np.mean(values)),
        "std": float(np.std(values)),
        "min": float(np.min(values)),
        "max": float(np.max(values)),
        "p25": float(np.percentile(values, 25)),
        "p75": float(np.percentile(values, 75)),
    }


def aggregate_stats(geotiff_dir: str) -> pd.DataFrame:
    """Aggregate NDVI statistics for all GeoTIFFs in a directory."""
    directory = Path(geotiff_dir)
    if not directory.exists():
        raise FileNotFoundError(f"GeoTIFF directory does not exist: {directory}")

    rows = []
    for path in sorted(list(directory.glob("*.tif")) + list(directory.glob("*.tiff"))):
        tile_id = _tile_id_from_path(path)
        rows.append(compute_tile_stats(str(path), tile_id))

    if not rows:
        return pd.DataFrame(columns=["tile_id", "mean", "std", "min", "max", "p25", "p75"])

    return pd.DataFrame(rows).sort_values("tile_id").reset_index(drop=True)


def _tile_id_from_path(path: Path) -> int:
    match = re.search(r"tile[_-](\d+)", path.stem)
    if not match:
        raise ValueError(
            f"Could not infer tile_id from {path.name}. Expected a name like ndvi_tile_42.tif."
        )
    return int(match.group(1))
