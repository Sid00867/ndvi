# NDVI Framework

Automated Sentinel-2 NDVI mapping as a production-grade automated tiling orchestration framework.

## Architecture overview

The framework separates boundary loading, grid generation, Earth Engine processing, task orchestration, and local post-processing into dedicated modules. Configuration is read from `config/config.yaml`, and the orchestrator wires modules together without triggering Earth Engine authentication at import time. GEE-specific code is isolated under `src/gee/`, while grid and post-processing modules contain no `ee` imports. The task manager records task state to JSON so demo runs can be inspected and full-country runs can be resumed or audited operationally.

## Prerequisites

- A Google Earth Engine account with access to Sentinel-2 Surface Reflectance.
- A Google Cloud project enabled for Earth Engine.
- Local authentication via:

```bash
earthengine authenticate
```

Set `gee.project_id` in `config/config.yaml` before running the GEE pipeline.

## India boundary download instructions

This repository intentionally does not bundle India administrative boundaries. Download India boundaries from [Natural Earth Admin 0 Countries](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/) or [GADM India](https://gadm.org/download_country.html), convert/filter the data to India if needed, and save it as:

```text
data/boundaries/india.geojson
```

The loader dissolves all features into a single EPSG:4326 geometry, so state-level or multipart country features are both acceptable.

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On macOS or Linux, activate with `source .venv/bin/activate`.

## Configuration

All runtime settings live in `config/config.yaml`.

- `gee`: Earth Engine project ID and Google Drive export folder.
- `sentinel`: Sentinel-2 collection ID, date range, and maximum cloud cover.
- `grid`: tile size in degrees and the representative demo tile IDs.
- `processing`: export scale and maximum pixel allowance.
- `task_manager`: polling cadence, retry count, active batch size, submission delay, retry backoff, and timeout.
- `data`: local India boundary path.
- `output`: manifest, GeoTIFF, PNG, grid plot, statistics, histogram, and log paths.

The default export scale is `100m` for demo practicality. `10m` Sentinel-2 exports are the production target but can become very large across full-country tile sets.

## Usage

Run the five-tile demo GEE workflow:

```bash
python cli.py run --demo
```

Run the full generated tile grid:

```bash
python cli.py run --no-demo
```

Generate the tile grid visualization without connecting to GEE:

```bash
python cli.py visualize-grid
```

Pretty-print the latest manifest:

```bash
python cli.py show-manifest
```

Pass a custom config file to any command:

```bash
python cli.py visualize-grid --config path/to/config.yaml
```

## Output structure

- `manifests/run_manifest.json`: task submission, status, retry, and completion details.
- `data/outputs/geotiffs/`: local NDVI GeoTIFFs after Drive exports are downloaded or synced.
- `data/outputs/pngs/`: rendered PNG thumbnails for local GeoTIFF outputs.
- `data/outputs/tile_grid.png`: India fishnet map with sample tiles highlighted.
- `data/outputs/ndvi_stats.csv`: per-tile NDVI summary statistics.
- `data/outputs/ndvi_histogram.png`: mean NDVI chart by tile.
- `logs/run.log`: orchestration and processing logs.

## Scalability notes

The framework generates a complete tile grid of approximately N tiles over India at 1° resolution. The demo run processes a stratified sample of 5 tiles covering arid, agricultural, forested, coastal, and semi-arid land cover types. Full-country execution requires setting demo=False in the CLI — the task manager handles GEE export quota via rate-limited batching and exponential backoff on retries.

## Limitations and future work

The framework exports GeoTIFFs to Google Drive because that is the most portable Earth Engine export target; local thumbnail and statistics generation requires downloading or syncing those files into `data/outputs/geotiffs/`. The demo does not run all of India, does not bundle boundaries, and does not include a web dashboard, database, Docker image, or QGIS workflow. Future production work could add Drive synchronization, cloud storage exports, richer resume semantics, QA masks beyond simple cloud percentage filtering, and country-scale scheduling outside a single CLI process.
