"""FastAPI application factory."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from camera_capture_store import CameraCaptureStore
from .routes import flows_router, skills_router, camera_router
from .routes.flows import set_flow_manager
from .routes.camera import set_camera_executor, set_capture_store, set_robot_state_provider
from .websocket import WebSocketManager

if TYPE_CHECKING:
    from executors.camera_executor import CameraExecutor
    from executors.io_executor import IOExecutor
    from flow.manager import FlowManager
    from nodes.ur_node import RobotNode

logger = logging.getLogger(__name__)


def create_app(
    flow_manager: "FlowManager",
    ws_manager: WebSocketManager,
    robot_node: "RobotNode",
    camera_executor: "CameraExecutor" = None,
    io_robot_executor: "IOExecutor" = None,
) -> FastAPI:
    """
    Create and configure the FastAPI application.

    Args:
        flow_manager: FlowManager instance for flow operations.
        ws_manager: WebSocketManager instance for real-time events.
        robot_node: RobotNode for robot state queries.
        camera_executor: CameraExecutor for camera operations (optional).

    Returns:
        Configured FastAPI application.
    """
    reset_do4_on_connect = os.environ.get("ABB_RESET_DO4_ON_WS_CONNECT", "1").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }
    try:
        reset_do4_delay_s = max(0.0, float(os.environ.get("ABB_RESET_DO4_DELAY_SEC", "0.25")))
    except ValueError:
        reset_do4_delay_s = 0.25

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Application lifespan context manager."""
        logger.info("FastAPI application starting")
        # Inject flow manager into routes
        set_flow_manager(flow_manager)
        # Inject camera executor if available
        if camera_executor:
            set_camera_executor(camera_executor)
            set_robot_state_provider(robot_node.get_state_summary)
            set_capture_store(
                CameraCaptureStore(base_dir=os.environ.get("CAMERA_DATA_DIR", "/app/data/camera"))
            )
        yield
        logger.info("FastAPI application shutting down")

    app = FastAPI(
        title="Flow Execution System",
        description="REST API and WebSocket for industrial robot automation flows",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(flows_router)
    app.include_router(skills_router)
    app.include_router(camera_router)

    # WebSocket endpoint
    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        """WebSocket endpoint for real-time flow telemetry."""
        await ws_manager.connect(websocket)

        async def _reset_conveyor_do4_best_effort() -> None:
            if reset_do4_delay_s > 0:
                await asyncio.sleep(reset_do4_delay_s)
            if not io_robot_executor or not io_robot_executor.is_ready():
                return
            try:
                await io_robot_executor.set_digital_output(4, False)
                logger.info("Reset conveyor DO[4] to False on client connect")
            except Exception as e:
                logger.warning(f"Failed to reset DO[4] on connect: {e}")

        # Reset conveyor IO on frontend connect in background to avoid blocking startup.
        if reset_do4_on_connect:
            asyncio.create_task(_reset_conveyor_do4_best_effort())
        else:
            logger.info("Skipping DO[4] reset on connect (ABB_RESET_DO4_ON_WS_CONNECT disabled)")

        try:
            while True:
                # Wait for messages (ping/pong or custom commands)
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_text('{"type":"pong"}')
        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.warning(f"WebSocket error: {e}")
        finally:
            await ws_manager.disconnect(websocket)

    # Health check endpoint
    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        robot_connected = robot_node.get_joint_positions() is not None
        return {
            "status": "healthy",
            "robot_connected": robot_connected,
            "websocket_connections": ws_manager.connection_count(),
        }

    # Robot state endpoint
    @app.get("/api/robot/state")
    async def get_robot_state():
        """Get current robot state."""
        return robot_node.get_state_summary()

    @app.post("/api/robot/test-move")
    async def execute_robot_test_move():
        """
        Execute ABB test move through flow engine.
        """
        success, message = await flow_manager.start_flow("abb_test_move_flow")
        return {
            "success": bool(success),
            "message": message,
        }

    return app
