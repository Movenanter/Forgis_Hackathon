import asyncio
import logging
import os
import threading

import rclpy
import uvicorn
from rclpy.executors import MultiThreadedExecutor

from api.app import create_app
from api.websocket import WebSocketManager
from executors import IOExecutor, RobotExecutor
from flow.manager import FlowManager
from nodes.abb_node import ABBNode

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
        debug_event_sink=ws_manager.emit_abb_controller_log,
    )

    # Executors for skill execution
    robot_executor = RobotExecutor(robot)
    io_robot_executor = IOExecutor(robot, executor_type="io_robot") if hasattr(robot, "_io_states") else None
    executors = {"robot": robot_executor}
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
    app = create_app(flow_manager, ws_manager, robot, io_robot_executor=io_robot_executor)

    # ROS 2 executor with nodes
    ros_executor = MultiThreadedExecutor()
    ros_executor.add_node(robot)

    # Run ROS 2 executor in background thread
    ros_thread = threading.Thread(target=run_ros_executor, args=(ros_executor,), daemon=True)
    ros_thread.start()
    logger.info("ROS 2 executor started in background thread")

    # Initialize executors asynchronously
    async def init_executors():
        await robot_executor.initialize()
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
        ros_executor.shutdown()
        robot.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
