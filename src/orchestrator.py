"""Main NDVI pipeline orchestration entry point."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import yaml
from shapely.geometry import mapping

from src.gee import auth, pipeline
from src.gee.task_manager import TaskManager
from src.grid.boundary import load_india_boundary
from src.grid.tiler import generate_tile_grid, get_sample_tiles
from src.postprocess.stats import aggregate_stats
from src.postprocess.visualize import geotiff_to_png, plot_ndvi_histogram, plot_tile_grid

logger = logging.getLogger(__name__)


def load_config(config_path: str = "config/config.yaml") -> dict:
    """Load framework configuration from YAML and attach project-root metadata."""
    path = Path(config_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as file_obj:
        config = yaml.safe_load(file_obj) or {}

    config["_config_path"] = str(path)
    config["_project_root"] = str(path.parent.parent)
    return config


def configure_logging(config: dict) -> None:
    """Configure root logging to write to console and logs/run.log."""
    log_path = Path(_resolve_path(config, config["output"]["log_path"]))
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
        force=True,
    )


def run(demo: bool = True, config_path: str = "config/config.yaml") -> None:
    """Run the full NDVI export and post-processing pipeline."""
    config = load_config(config_path)
    configure_logging(config)

    auth.initialize_gee(config["gee"]["project_id"])

    india_boundary = load_india_boundary(_resolve_path(config, config["data"]["boundary_path"]))
    grid_gdf = generate_tile_grid(india_boundary, float(config["grid"]["tile_size_deg"]))
    logger.info("Generated %s intersecting India tiles.", len(grid_gdf))

    if demo:
        selected_tiles = get_sample_tiles(grid_gdf, config["grid"]["sample_tile_indices"])
    else:
        selected_tiles = grid_gdf
    logger.info("Selected %s tiles for processing.", len(selected_tiles))

    tasks = []
    for _, tile in selected_tiles.iterrows():
        tile_id = int(tile["tile_id"])
        tile_geometry_geojson = mapping(tile.geometry)

        def task_factory(
            current_tile_id: int = tile_id,
            current_geometry: dict = tile_geometry_geojson,
        ):
            ndvi_image = pipeline.compute_ndvi_for_tile(current_geometry, config)
            return pipeline.create_export_task(ndvi_image, current_tile_id, current_geometry, config)

        tasks.append(
            {
                "tile_id": tile_id,
                "task": task_factory(),
                "task_factory": task_factory,
            }
        )

    task_manager = TaskManager(config)
    task_manager.submit_batch(tasks)
    task_manager.poll_until_complete(timeout_sec=int(config["task_manager"]["timeout_sec"]))
    task_manager.write_manifest()

    _run_postprocessing(config, grid_gdf, selected_tiles, india_boundary)
    summary = (
        f"Pipeline complete. {len(selected_tiles)} tiles processed. "
        "See manifests/ for details."
    )
    logger.info(summary)
    print(summary)


def visualize_grid(config_path: str = "config/config.yaml") -> Path:
    """Generate the tile grid visualization without connecting to GEE."""
    config = load_config(config_path)
    configure_logging(config)
    india_boundary = load_india_boundary(_resolve_path(config, config["data"]["boundary_path"]))
    grid_gdf = generate_tile_grid(india_boundary, float(config["grid"]["tile_size_deg"]))
    sample_gdf = get_sample_tiles(grid_gdf, config["grid"]["sample_tile_indices"])
    output_path = Path(_resolve_path(config, config["output"]["grid_plot_path"]))
    plot_tile_grid(grid_gdf, sample_gdf, india_boundary, str(output_path))
    return output_path


def show_manifest(config_path: str = "config/config.yaml") -> dict:
    """Load the configured manifest JSON for display."""
    config = load_config(config_path)
    manifest_path = Path(_resolve_path(config, config["output"]["manifest_path"]))
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    with manifest_path.open("r", encoding="utf-8") as file_obj:
        return json.load(file_obj)


def _run_postprocessing(
    config: dict,
    grid_gdf,
    selected_tiles,
    india_boundary,
) -> None:
    geotiff_dir = Path(_resolve_path(config, config["output"]["geotiff_dir"]))
    png_dir = Path(_resolve_path(config, config["output"]["png_dir"]))
    geotiff_dir.mkdir(parents=True, exist_ok=True)
    png_dir.mkdir(parents=True, exist_ok=True)

    geotiffs = sorted(list(geotiff_dir.glob("*.tif")) + list(geotiff_dir.glob("*.tiff")))
    if not geotiffs:
        logger.warning(
            "No local GeoTIFFs found in %s. GEE Drive exports must be downloaded or "
            "synced here before PNG/statistics post-processing can run.",
            geotiff_dir,
        )
    for geotiff_path in geotiffs:
        geotiff_to_png(str(geotiff_path), str(png_dir / f"{geotiff_path.stem}.png"))

    if geotiffs:
        stats_df = aggregate_stats(str(geotiff_dir))
        stats_path = Path(_resolve_path(config, config["output"]["stats_csv_path"]))
        stats_path.parent.mkdir(parents=True, exist_ok=True)
        stats_df.to_csv(stats_path, index=False)
        plot_ndvi_histogram(stats_df, _resolve_path(config, config["output"]["histogram_path"]))

    plot_tile_grid(
        grid_gdf,
        selected_tiles,
        india_boundary,
        _resolve_path(config, config["output"]["grid_plot_path"]),
    )


def _resolve_path(config: dict, path_value: str) -> str:
    path = Path(path_value)
    if path.is_absolute():
        return str(path)
    return str(Path(config["_project_root"]) / path)
