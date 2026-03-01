"""Persistence helpers for camera captures and metadata records."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from uuid import uuid4


class CameraCaptureStore:
    """Save captured JPEG frames and append metadata records."""

    def __init__(self, base_dir: str = "/app/data/camera"):
        self._base_dir = Path(base_dir)
        self._images_dir = self._base_dir / "captures"
        self._records_path = self._base_dir / "captures.jsonl"
        self._images_dir.mkdir(parents=True, exist_ok=True)

    def save_capture(
        self,
        jpeg_data: bytes,
        *,
        quality: int,
        robot_state: dict[str, Any] | None = None,
        calibration: dict[str, Any] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        capture_id = uuid4().hex
        timestamp = time.time()
        image_name = f"{capture_id}.jpg"
        image_path = self._images_dir / image_name
        image_path.write_bytes(jpeg_data)

        record = {
            "capture_id": capture_id,
            "timestamp": timestamp,
            "image_file": image_name,
            "image_path": str(image_path),
            "jpeg_quality": quality,
            "robot_state": robot_state,
            "camera_calibration": calibration,
            "notes": notes,
        }

        with open(self._records_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        return record

