"""Google Earth Engine authentication helpers."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def initialize_gee(project_id: str) -> None:
    """Initialize Google Earth Engine for the configured project."""
    if not project_id or project_id == "your-gee-project-id":
        raise ValueError(
            "gee.project_id is not configured. Set your Google Earth Engine project "
            "ID in the configuration file before running the GEE pipeline."
        )

    try:
        import ee

        ee.Initialize(project=project_id)
        logger.info("Initialized Google Earth Engine project %s", project_id)
    except ImportError as exc:
        raise RuntimeError(
            "The earthengine-api package is not installed. Run "
            "`pip install -r requirements.txt` and try again."
        ) from exc
    except Exception as exc:
        ee_exception = getattr(getattr(__import__("ee"), "ee_exception", None), "EEException", None)
        if ee_exception is not None and isinstance(exc, ee_exception):
            message = (
                "Google Earth Engine is not authenticated. Run "
                "`earthengine authenticate` first, verify the configured project ID, "
                "then rerun the pipeline."
            )
            logger.error(message)
            raise RuntimeError(message) from exc
        raise
