"""REST endpoints for camera control."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from camera_capture_store import CameraCaptureStore

router = APIRouter(prefix="/api/camera", tags=["camera"])

_WORKSPACE_REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "workspace" / "workspace_registry.json"
)

# Dependencies injected during app startup
_camera_executor = None
_robot_state_provider: Optional[Callable[[], dict[str, Any]]] = None
_capture_store: Optional[CameraCaptureStore] = None


def set_camera_executor(executor) -> None:
    """Set the camera executor instance (called during app initialization)."""
    global _camera_executor
    _camera_executor = executor


def set_robot_state_provider(provider: Callable[[], dict[str, Any]]) -> None:
    """Set callable that returns robot state for capture metadata."""
    global _robot_state_provider
    _robot_state_provider = provider


def set_capture_store(store: CameraCaptureStore) -> None:
    """Set persistent store used by capture endpoint."""
    global _capture_store
    _capture_store = store


def get_executor():
    """Get the camera executor, raising if not initialized."""
    if _camera_executor is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera executor not initialized",
        )
    return _camera_executor


def get_capture_store() -> CameraCaptureStore:
    """Get or lazily create capture store."""
    global _capture_store
    if _capture_store is None:
        base_dir = os.environ.get("CAMERA_DATA_DIR", "/app/data/camera")
        _capture_store = CameraCaptureStore(base_dir=base_dir)
    return _capture_store


def get_robot_state_snapshot() -> Optional[dict[str, Any]]:
    """Get robot state using configured provider."""
    if _robot_state_provider is None:
        return None
    try:
        return _robot_state_provider()
    except Exception:
        return None


def load_camera_calibration() -> dict[str, Any]:
    """Load camera calibration placeholders from workspace registry."""
    try:
        with open(_WORKSPACE_REGISTRY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    calibration = data.get("camera_calibration")
    return calibration if isinstance(calibration, dict) else {}


# --- Request/Response Models ---


class StreamStartRequest(BaseModel):
    """Request to start streaming."""

    fps: int = Field(default=15, ge=1, le=30, description="Target FPS")


class StreamResponse(BaseModel):
    """Response for stream control operations."""

    success: bool
    streaming: bool
    message: Optional[str] = None


class CameraStateResponse(BaseModel):
    """Response for camera state."""

    connected: bool
    streaming: bool
    stream_enabled: bool
    frame_size: Optional[dict] = None
    last_detection: Optional[dict] = None


class CaptureRequest(BaseModel):
    """Request model for persistent snapshot capture."""

    quality: int = Field(default=90, ge=1, le=100, description="JPEG quality")
    notes: Optional[str] = Field(default=None, description="Optional annotation or notes")


class CaptureResponse(BaseModel):
    """Response model for a persisted camera capture."""

    success: bool
    capture: dict[str, Any]


# --- Endpoints ---


@router.post("/stream/start", response_model=StreamResponse)
async def start_stream(request: StreamStartRequest = StreamStartRequest()):
    """Start streaming camera frames over WebSocket."""
    executor = get_executor()

    if not executor.is_ready():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera not connected",
        )

    started = await executor.start_streaming(fps=request.fps)

    return StreamResponse(
        success=True,
        streaming=True,
        message=f"Streaming started at {request.fps} FPS" if started else "Streaming already active",
    )


@router.post("/stream/stop", response_model=StreamResponse)
async def stop_stream():
    """Stop streaming camera frames."""
    executor = get_executor()

    stopped = await executor.stop_streaming()

    return StreamResponse(
        success=True,
        streaming=False,
        message="Streaming stopped" if stopped else "Streaming was not active",
    )


@router.get("/snapshot")
async def get_snapshot(quality: int = 90):
    """Get a single JPEG snapshot from the camera."""
    executor = get_executor()

    if not executor.is_ready():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera not connected",
        )

    jpeg_data = executor.get_snapshot_jpeg(quality=min(100, max(1, quality)))

    if jpeg_data is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No frame available",
        )

    return Response(
        content=jpeg_data,
        media_type="image/jpeg",
        headers={"Content-Disposition": "inline; filename=snapshot.jpg"},
    )


@router.post("/capture", response_model=CaptureResponse)
async def capture_snapshot(request: CaptureRequest):
    """Capture image and store dataset metadata with robot pose context."""
    executor = get_executor()

    if not executor.is_ready():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera not connected",
        )

    quality = min(100, max(1, request.quality))
    jpeg_data = executor.get_snapshot_jpeg(quality=quality)
    if jpeg_data is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No frame available",
        )

    record = get_capture_store().save_capture(
        jpeg_data,
        quality=quality,
        robot_state=get_robot_state_snapshot(),
        calibration=load_camera_calibration(),
        notes=request.notes,
    )
    return CaptureResponse(success=True, capture=record)


@router.get("/state", response_model=CameraStateResponse)
async def get_camera_state():
    """Get current camera state."""
    executor = get_executor()
    state = executor.get_state_summary()
    state["stream_enabled"] = bool(state.get("connected"))
    return state
