"""Rate-limited Earth Engine task orchestration."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

TERMINAL_STATES = {"COMPLETED", "FAILED", "CANCELLED", "TIMEOUT"}
ACTIVE_STATES = {"READY", "RUNNING", "SUBMITTED"}


class TaskManager:
    """Submit, poll, retry, and persist Earth Engine export task state."""

    def __init__(self, config: dict):
        """Initialize task manager state from config."""
        self.config = config
        self.project_root = Path(config.get("_project_root", "."))
        self.manifest_path = self._resolve_path(config["output"]["manifest_path"])
        self.batch_size = int(config["task_manager"]["batch_size"])
        self.poll_interval_sec = int(config["task_manager"]["poll_interval_sec"])
        self.max_retries = int(config["task_manager"]["max_retries"])
        self.submission_delay_sec = float(config["task_manager"]["submission_delay_sec"])
        self.retry_backoff_base_sec = float(config["task_manager"]["retry_backoff_base_sec"])
        self.retry_backoff_max_sec = float(config["task_manager"]["retry_backoff_max_sec"])
        self._task_records: dict[int, dict[str, Any]] = {}
        self.manifest = {
            "run_timestamp": datetime.now(timezone.utc).isoformat(),
            "total_tiles": 0,
            "completed": 0,
            "failed": 0,
            "tiles": {},
        }

    def submit_batch(self, tasks: list[dict]) -> None:
        """Register tasks and submit up to the configured active batch size."""
        self.manifest["total_tiles"] = len(tasks)
        for item in tasks:
            tile_id = int(item["tile_id"])
            self._task_records[tile_id] = {
                "task": item["task"],
                "task_factory": item.get("task_factory"),
                "retries": 0,
                "status": "PENDING",
                "next_retry_at": 0.0,
            }
            self.manifest["tiles"][str(tile_id)] = {
                "tile_id": tile_id,
                "status": "PENDING",
                "retries": 0,
                "submitted_at": None,
                "completed_at": None,
                "last_error": None,
            }

        self._submit_available_tasks()
        self.write_manifest()

    def poll_until_complete(self, timeout_sec: int = 3600) -> None:
        """Poll registered tasks until completion, failure, or timeout."""
        start_time = time.time()
        total = len(self._task_records)

        while not self._all_terminal():
            if time.time() - start_time > timeout_sec:
                self._mark_remaining_timeout()
                break

            for tile_id, record in list(self._task_records.items()):
                if record["status"] not in ACTIVE_STATES:
                    continue
                self._poll_task(tile_id, record)

            self._submit_available_tasks()
            self._refresh_summary_counts()
            print(f"{self.manifest['completed']}/{total} tasks complete")
            self.write_manifest()

            if not self._all_terminal():
                time.sleep(self.poll_interval_sec)

        self._refresh_summary_counts()
        self.write_manifest()

    def write_manifest(self) -> None:
        """Write the current task manifest JSON to disk."""
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self._refresh_summary_counts()
        with self.manifest_path.open("w", encoding="utf-8") as file_obj:
            json.dump(self.manifest, file_obj, indent=2, sort_keys=True)

    def load_manifest(self) -> dict:
        """Load an existing manifest if one exists for resumability review."""
        if not self.manifest_path.exists():
            return {}
        with self.manifest_path.open("r", encoding="utf-8") as file_obj:
            return json.load(file_obj)

    def _resolve_path(self, path_value: str) -> Path:
        path = Path(path_value)
        if path.is_absolute():
            return path
        return self.project_root / path

    def _submit_available_tasks(self) -> None:
        active_count = sum(
            1 for record in self._task_records.values() if record["status"] in ACTIVE_STATES
        )
        available_slots = max(self.batch_size - active_count, 0)
        if available_slots == 0:
            return

        now = time.time()
        pending = [
            (tile_id, record)
            for tile_id, record in self._task_records.items()
            if record["status"] == "PENDING" and record["next_retry_at"] <= now
        ]
        for tile_id, record in pending[:available_slots]:
            self._start_task(tile_id, record)
            time.sleep(self.submission_delay_sec)

    def _start_task(self, tile_id: int, record: dict[str, Any]) -> None:
        try:
            record["task"].start()
            record["status"] = "RUNNING"
            tile_manifest = self.manifest["tiles"][str(tile_id)]
            tile_manifest["status"] = "RUNNING"
            tile_manifest["submitted_at"] = datetime.now(timezone.utc).isoformat()
            logger.info("Submitted tile %s export task.", tile_id)
        except Exception as exc:
            self._handle_failed_task(tile_id, record, f"Task start failed: {exc}")

    def _poll_task(self, tile_id: int, record: dict[str, Any]) -> None:
        try:
            status = record["task"].status()
        except Exception as exc:
            self._handle_failed_task(tile_id, record, f"Task status polling failed: {exc}")
            return

        state = status.get("state", "UNKNOWN")
        tile_manifest = self.manifest["tiles"][str(tile_id)]
        tile_manifest["status"] = state

        if state == "COMPLETED":
            record["status"] = "COMPLETED"
            tile_manifest["completed_at"] = datetime.now(timezone.utc).isoformat()
            logger.info("Tile %s export completed.", tile_id)
        elif state in {"FAILED", "CANCELLED"}:
            error_message = status.get("error_message") or status.get("description") or state
            self._handle_failed_task(tile_id, record, error_message)
        elif state in ACTIVE_STATES:
            record["status"] = state
        else:
            logger.warning("Tile %s returned unexpected task state %s.", tile_id, state)
            record["status"] = state

    def _handle_failed_task(self, tile_id: int, record: dict[str, Any], error_message: str) -> None:
        tile_manifest = self.manifest["tiles"][str(tile_id)]
        tile_manifest["last_error"] = error_message

        if record["retries"] < self.max_retries:
            record["retries"] += 1
            tile_manifest["retries"] = record["retries"]
            record["status"] = "PENDING"
            retry_delay = min(
                self.retry_backoff_base_sec**record["retries"],
                self.retry_backoff_max_sec,
            )
            record["next_retry_at"] = time.time() + retry_delay
            record["task"] = self._fresh_task(record)
            tile_manifest["status"] = "PENDING_RETRY"
            logger.warning(
                "Tile %s failed; scheduling retry %s/%s.",
                tile_id,
                record["retries"],
                self.max_retries,
            )
            return

        record["status"] = "FAILED"
        tile_manifest["status"] = "FAILED"
        tile_manifest["completed_at"] = datetime.now(timezone.utc).isoformat()
        logger.error("Tile %s failed after %s retries: %s", tile_id, self.max_retries, error_message)

    def _fresh_task(self, record: dict[str, Any]) -> Any:
        task_factory: Callable[[], Any] | None = record.get("task_factory")
        if task_factory is None:
            logger.warning("No task_factory supplied; retrying with the original task object.")
            return record["task"]
        return task_factory()

    def _mark_remaining_timeout(self) -> None:
        for tile_id, record in self._task_records.items():
            if record["status"] in TERMINAL_STATES:
                continue
            record["status"] = "TIMEOUT"
            tile_manifest = self.manifest["tiles"][str(tile_id)]
            tile_manifest["status"] = "TIMEOUT"
            tile_manifest["completed_at"] = datetime.now(timezone.utc).isoformat()
            logger.error("Tile %s timed out before task completion.", tile_id)

    def _all_terminal(self) -> bool:
        return all(record["status"] in TERMINAL_STATES for record in self._task_records.values())

    def _refresh_summary_counts(self) -> None:
        statuses = [tile["status"] for tile in self.manifest["tiles"].values()]
        self.manifest["completed"] = sum(1 for status in statuses if status == "COMPLETED")
        self.manifest["failed"] = sum(
            1 for status in statuses if status in {"FAILED", "CANCELLED", "TIMEOUT"}
        )
