import asyncio
import logging
import os
import threading

import rclpy
import uvicorn
from rclpy.executors import MultiThreadedExecutor

from api.app import create_app
from api.websocket import WebSocketManager
from executors import CameraExecutor, IOExecutor, RobotExecutor
from flow.manager import FlowManager
from nodes.abb_node import ABBNode
from nodes.camera_bridge_node import CameraBridgeNode
from nodes.camera_node import CameraNode

# Import skill packages to register all available skills
import skills.camera  # noqa: F401
import skills.io  # noqa: F401
import skills.robot  # noqa: F401

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def _env_flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def run_ros_executor(ros_executor: MultiThreadedExecutor) -> None:
    """Run the ROS 2 executor in a separate thread."""
    try:
        ros_executor.spin()
    except Exception as e:
        logger.error(f"ROS executor error: {e}")


def main():
    rclpy.init()

    # WebSocket manager for real-time events
    ws_manager = WebSocketManager()

    # ROS 2 nodes
    robot = ABBNode(
        robot_ip=os.environ.get("ROBOT_IP"),
        robot_port=int(os.environ["ROBOT_PORT"]) if os.environ.get("ROBOT_PORT") else None,
        robot_user=os.environ.get("ROBOT_USER"),
        robot_password=os.environ.get("ROBOT_PASSWORD"),
    )
    camera_node = CameraNode()
    camera_bridge = CameraBridgeNode()

    # Executors for skill execution
    robot_executor = RobotExecutor(robot)
    io_robot_executor = IOExecutor(robot, executor_type="io_robot") if hasattr(robot, "_io_states") else None
    camera_executor = CameraExecutor(camera_node, ws_manager)
    executors = {"robot": robot_executor, "camera": camera_executor}
    if io_robot_executor is not None:
        executors["io_robot"] = io_robot_executor
    else:
        logger.warning("IO executor disabled: current robot node has no _io_states support")

    # Flow manager for orchestration
    flows_dir = os.environ.get("FLOWS_DIR", "/app/flows")
    flow_manager = FlowManager(
        executors=executors,
        ws_manager=ws_manager,
        flows_dir=flows_dir,
    )

    # FastAPI application
    app = create_app(
        flow_manager,
        ws_manager,
        robot,
        camera_executor=camera_executor,
        io_robot_executor=io_robot_executor,
    )

    # ROS 2 executor with nodes
    ros_executor = MultiThreadedExecutor()
    ros_executor.add_node(robot)
    ros_executor.add_node(camera_bridge)
    ros_executor.add_node(camera_node)

    # Run ROS 2 executor in background thread
    ros_thread = threading.Thread(target=run_ros_executor, args=(ros_executor,), daemon=True)
    ros_thread.start()
    logger.info("ROS 2 executor started in background thread")

    # Initialize executors asynchronously
    async def init_executors():
        await robot_executor.initialize()
        await camera_executor.initialize()
        require_camera = _env_flag("CAMERA_REQUIRED", default=False)
        if require_camera and not camera_executor.is_ready():
            raise RuntimeError(
                "CAMERA_REQUIRED is enabled but no camera frames are available. "
                "Check USB camera connection and camera bridge server."
            )
        if io_robot_executor is not None:
            await io_robot_executor.initialize()

    asyncio.get_event_loop().run_until_complete(init_executors())
    logger.info("Executors initialized")

    # Run FastAPI server (blocks main thread)
    try:
        logger.info("Starting FastAPI server on port 8000")
        uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
    finally:
        logger.info("Shutting down...")
        asyncio.get_event_loop().run_until_complete(camera_executor.shutdown())
        ros_executor.shutdown()
        camera_bridge.destroy_node()
        camera_node.destroy_node()
        robot.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
