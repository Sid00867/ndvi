"""Visualization utilities for NDVI outputs and tile grids."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio

logger = logging.getLogger(__name__)


def geotiff_to_png(geotiff_path: str, output_path: str, colormap: str = "RdYlGn") -> None:
    """Render a single-band NDVI GeoTIFF to a PNG thumbnail."""
    source = Path(geotiff_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.open(source) as dataset:
        ndvi = dataset.read(1, masked=True)

    normalized = np.ma.clip((ndvi + 1.0) / 2.0, 0.0, 1.0)
    tile_id = _tile_id_from_path(source)

    fig, ax = plt.subplots(figsize=(7, 6))
    image = ax.imshow(normalized, cmap=colormap, vmin=0, vmax=1)
    ax.set_title(f"NDVI tile {tile_id}")
    ax.axis("off")
    colorbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    colorbar.set_label("NDVI (-1 to 1)")
    colorbar.set_ticks([0, 0.25, 0.5, 0.75, 1.0])
    colorbar.set_ticklabels(["-1.0", "-0.5", "0.0", "0.5", "1.0"])
    fig.tight_layout()
    fig.savefig(destination, dpi=150)
    plt.close(fig)
    logger.info("Saved NDVI thumbnail to %s", destination)


def plot_tile_grid(
    grid_gdf: gpd.GeoDataFrame,
    sample_gdf: gpd.GeoDataFrame,
    india_boundary: gpd.GeoDataFrame,
    output_path: str,
) -> None:
    """Plot all India tiles and highlight the configured sample subset."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(10, 11))
    grid_gdf.plot(
        ax=ax,
        facecolor="#e5e7eb",
        edgecolor="#9ca3af",
        linewidth=0.4,
        label=f"All tiles ({len(grid_gdf)})",
    )
    india_boundary.boundary.plot(ax=ax, color="#374151", linewidth=1.1)
    sample_gdf.plot(
        ax=ax,
        facecolor="#22c55e",
        edgecolor="#166534",
        linewidth=0.8,
        alpha=0.75,
        label=f"Sample tiles ({len(sample_gdf)})",
    )

    for _, row in sample_gdf.iterrows():
        ax.text(
            row.geometry.centroid.x,
            row.geometry.centroid.y,
            str(int(row["tile_id"])),
            ha="center",
            va="center",
            fontsize=8,
            color="#052e16",
            weight="bold",
        )

    ax.set_title("India Sentinel-2 NDVI Tile Grid")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.grid(False)
    ax.legend(loc="lower left", frameon=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.tight_layout()
    fig.savefig(destination, dpi=150)
    plt.close(fig)
    logger.info("Saved tile grid plot to %s", destination)


def plot_ndvi_histogram(stats_df: pd.DataFrame, output_path: str) -> None:
    """Plot mean NDVI per tile using an NDVI colormap."""
    if stats_df.empty:
        raise ValueError("Cannot plot NDVI histogram for an empty statistics DataFrame.")

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    values = stats_df["mean"].clip(-1, 1)
    colors = plt.get_cmap("RdYlGn")((values + 1.0) / 2.0)

    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.bar(stats_df["tile_id"].astype(str), stats_df["mean"], color=colors)
    ax.axhline(0, color="#6b7280", linewidth=0.8)
    ax.set_title("Mean NDVI by Tile")
    ax.set_xlabel("Tile ID")
    ax.set_ylabel("Mean NDVI")
    ax.set_ylim(-1, 1)
    for bar, tile_id in zip(bars, stats_df["tile_id"], strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            str(int(tile_id)),
            ha="center",
            va="bottom" if bar.get_height() >= 0 else "top",
            fontsize=8,
        )
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.tight_layout()
    fig.savefig(destination, dpi=150)
    plt.close(fig)
    logger.info("Saved NDVI histogram to %s", destination)


def _tile_id_from_path(path: Path) -> int:
    match = re.search(r"tile[_-](\d+)", path.stem)
    if not match:
        return -1
    return int(match.group(1))
