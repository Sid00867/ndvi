"""Command line interface for the NDVI framework."""

from __future__ import annotations

import json

import click

from src import orchestrator


@click.group()
def cli() -> None:
    """Run and inspect the NDVI mapping framework."""


@cli.command()
@click.option("--demo/--no-demo", default=True, show_default=True)
@click.option("--config", "config_path", default="config/config.yaml", show_default=True)
def run(demo: bool, config_path: str) -> None:
    """Run the GEE NDVI export pipeline."""
    orchestrator.run(demo=demo, config_path=config_path)


@cli.command("visualize-grid")
@click.option("--config", "config_path", default="config/config.yaml", show_default=True)
def visualize_grid(config_path: str) -> None:
    """Generate the tile grid plot without a GEE connection."""
    output_path = orchestrator.visualize_grid(config_path=config_path)
    click.echo(f"Saved tile grid visualization to {output_path}")


@cli.command("show-manifest")
@click.option("--config", "config_path", default="config/config.yaml", show_default=True)
def show_manifest(config_path: str) -> None:
    """Pretty-print the configured task manifest JSON."""
    manifest = orchestrator.show_manifest(config_path=config_path)
    click.echo(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    cli()
