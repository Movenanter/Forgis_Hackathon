"""Robot executor wrapping RobotNode/ABBNode for motion control."""

import asyncio
import logging
from typing import TYPE_CHECKING, Optional

from .base import Executor

if TYPE_CHECKING:
    from nodes.ur_node import RobotNode

logger = logging.getLogger(__name__)


class RobotExecutor(Executor):
    """
    Executor for robot motion commands.

    Wraps robot nodes and provides async interface for skills.
    Supports ABB RAPID execution when available, with UR-style fallback behavior.
    """

    executor_type = "robot"

    def __init__(self, robot_node: "RobotNode"):
        self._robot = robot_node
        self._motion_poll_interval = 0.1  # seconds
        self._rapid_call_seq = 0

    async def initialize(self) -> None:
        """Wait for robot connection and set TCP."""
        logger.info("RobotExecutor initializing...")
        timeout = 6.0
        elapsed = 0.0
        while elapsed < timeout:
            try:
                if self._robot.get_joint_positions() is not None:
                    self._robot.set_tcp()
                    logger.info("RobotExecutor ready (TCP configured)")
                    return
            except Exception:
                pass
            await asyncio.sleep(3.0)
            elapsed += 3.0
        logger.warning("Robot joint positions not available after timeout — continuing without robot")

    async def shutdown(self) -> None:
        """No cleanup needed - RobotNode lifecycle managed elsewhere."""
        pass

    def is_ready(self) -> bool:
        """Check if robot is connected (has joint positions)."""
        return self._robot.get_joint_positions() is not None

    @staticmethod
    def _default_external_axes(task_name: str) -> list[float]:
        """
        Return arm-specific external axes for ABB targets.

        T_ROB_R typically uses negative rail values, T_ROB_L positive values.
        Unknown task names fall back to all unset axes.
        """
        if task_name == "T_ROB_R":
            return [-135.0, 9e9, 9e9, 9e9, 9e9, 9e9]
        if task_name == "T_ROB_L":
            return [135.0, 9e9, 9e9, 9e9, 9e9, 9e9]
        return [9e9, 9e9, 9e9, 9e9, 9e9, 9e9]

    def _next_rapid_call_seq(self) -> int:
        self._rapid_call_seq += 1
        return self._rapid_call_seq

    def _resolve_rapid_entrypoint(
        self,
        task_name: str,
        module_name: str,
        proc_name: str,
    ) -> tuple[str, str]:
        """
        Keep left/right RAPID entrypoints distinct by default.

        If callers explicitly pass custom names, preserve them.
        """
        if module_name == "MyModule" and proc_name == "my_proc":
            seq = self._next_rapid_call_seq()
            if task_name == "T_ROB_L":
                return f"MyModule_L_{seq}", f"my_proc_l_{seq}"
            if task_name == "T_ROB_R":
                return f"MyModule_R_{seq}", f"my_proc_r_{seq}"
        return module_name, proc_name

    def _resolve_gripper_entrypoint(
        self,
        task_name: str,
        module_name: str,
        proc_name: str,
        proc_base: str,
    ) -> tuple[str, str]:
        """
        Resolve dedicated RAPID module/proc names for gripper commands.

        Gripper commands intentionally avoid the generic MyModule/my_proc naming
        used by motion skills to prevent accidental execution of stale motion
        procedures when RAPID modules are reused.
        """
        if (
            (module_name == "MyModule" and proc_name == "my_proc")
            or (module_name == "GripperModule" and proc_name == proc_base)
        ):
            seq = self._next_rapid_call_seq()
            if task_name == "T_ROB_L":
                return f"GripperModule_L_{seq}", f"{proc_base}_l_{seq}"
            if task_name == "T_ROB_R":
                return f"GripperModule_R_{seq}", f"{proc_base}_r_{seq}"
            return f"GripperModule_{seq}", f"{proc_base}_{seq}"
        return module_name, proc_name

    @staticmethod
    def _opposite_task(task_name: str) -> Optional[str]:
        if task_name == "T_ROB_R":
            return "T_ROB_L"
        if task_name == "T_ROB_L":
            return "T_ROB_R"
        return None

    @staticmethod
    def _is_reachability_or_configuration_error(error_message: Optional[str]) -> bool:
        if not error_message:
            return False
        text = error_message.lower()
        indicators = [
            "not possible to reach",
            "given robot configuration",
            "robot configuration",
            "unreachable",
            "singular",
            "configuration",
        ]
        return any(token in text for token in indicators)

    def _get_last_rapid_error_message(self) -> Optional[str]:
        getter = getattr(self._robot, "get_last_rapid_error", None)
        if callable(getter):
            try:
                value = getter()
                if isinstance(value, str):
                    return value
            except Exception:  # noqa: BLE001
                return None
        return None

    async def _execute_gripper_with_fallback(
        self,
        *,
        command_name: str,
        node_method_name: str,
        task_name: str,
        module_name: str,
        proc_name: str,
        proc_base: str,
        stop_before: bool,
        unload_after: bool,
        command_kwargs: dict,
    ) -> tuple[bool, dict]:
        method = getattr(self._robot, node_method_name, None)
        if not callable(method):
            logger.error(f"RobotExecutor: Robot node does not support {node_method_name}")
            return False, {
                "requested_task": task_name,
                "executed_task": None,
                "fallback_used": False,
                "error_message": f"Robot node does not support {node_method_name}",
                "attempted_tasks": [],
            }

        attempted_tasks: list[str] = []
        fallback_used = False

        def _attempt(run_task: str) -> tuple[bool, str, str, Optional[str]]:
            attempted_tasks.append(run_task)
            resolved_module_name, resolved_proc_name = self._resolve_gripper_entrypoint(
                run_task,
                module_name,
                proc_name,
                proc_base,
            )
            logger.info(
                "RobotExecutor: executing %s on task=%s module=%s proc=%s",
                command_name,
                run_task,
                resolved_module_name,
                resolved_proc_name,
            )
            ok = bool(
                method(
                    task_name=run_task,
                    module_name=resolved_module_name,
                    proc_name=resolved_proc_name,
                    stop_before=stop_before,
                    unload_after=unload_after,
                    **command_kwargs,
                )
            )
            return (
                ok,
                resolved_module_name,
                resolved_proc_name,
                self._get_last_rapid_error_message(),
            )

        ok, used_module_name, used_proc_name, error_message = _attempt(task_name)
        executed_task = task_name if ok else None

        if (
            not ok
            and self._is_reachability_or_configuration_error(error_message)
        ):
            alternative_task = self._opposite_task(task_name)
            if alternative_task:
                logger.warning(
                    "RobotExecutor: %s failed on %s (%s). Retrying on %s.",
                    command_name,
                    task_name,
                    error_message,
                    alternative_task,
                )
                fallback_used = True
                ok, used_module_name, used_proc_name, error_message = _attempt(alternative_task)
                if ok:
                    executed_task = alternative_task

        return ok, {
            "requested_task": task_name,
            "executed_task": executed_task,
            "fallback_used": fallback_used,
            "attempted_tasks": attempted_tasks,
            "error_message": error_message,
            "module_name": used_module_name,
            "proc_name": used_proc_name,
        }

    async def move_joint(
        self,
        target_rad: Optional[list[float]] = None,
        acceleration: float = 1.4,
        velocity: float = 1.05,
        tolerance_rad: float = 0.02,
        timeout: float = 60.0,
        *,
        target_deg: Optional[list[float]] = None,
        task_name: str = "T_ROB_L",
        speed: str = "v400",
        zone: str = "fine",
        tool: str = "tool0",
        wobj: str = "wobj0",
        module_name: str = "MyModule",
        proc_name: str = "my_proc",
        external_axes: Optional[list[float]] = None,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        """
        Execute a movej command and wait for completion.

        Args:
            target_rad: Target joint positions in radians.
            acceleration: Joint acceleration in rad/s².
            velocity: Joint velocity in rad/s.
            tolerance_rad: Position tolerance in radians.
            timeout: Maximum time to wait for motion completion.

        Returns:
            True if motion completed successfully, False otherwise.
        """
        # ABB path: execute RAPID MoveAbsJ directly.
        if hasattr(self._robot, "move_abs_j"):
            joints_deg = target_deg
            if joints_deg is None and target_rad is not None:
                joints_deg = [value * 180.0 / 3.141592653589793 for value in target_rad]
            if joints_deg is None:
                logger.error("RobotExecutor: Missing target joints for ABB MoveAbsJ")
                return False
            resolved_external_axes = external_axes or self._default_external_axes(task_name)
            resolved_module_name, resolved_proc_name = self._resolve_rapid_entrypoint(
                task_name, module_name, proc_name
            )
            logger.info(f"RobotExecutor: Starting ABB MoveAbsJ to {joints_deg}")
            return bool(
                self._robot.move_abs_j(  # type: ignore[attr-defined]
                    joints_deg=joints_deg,
                    task_name=task_name,
                    speed=speed,
                    zone=zone,
                    tool=tool,
                    wobj=wobj,
                    module_name=resolved_module_name,
                    proc_name=resolved_proc_name,
                    external_axes=resolved_external_axes,
                    stop_before=stop_before,
                    unload_after=unload_after,
                )
            )

        if target_rad is None:
            logger.error("RobotExecutor: target_rad is required for non-ABB move_joint")
            return False

        logger.info(f"RobotExecutor: Starting movej to {target_rad}")

        # Send the motion command (interrupts External Control)
        self._robot.send_movej(target_rad, accel=acceleration, vel=velocity)

        # Poll until target reached or timeout
        elapsed = 0.0
        while elapsed < timeout:
            if self._robot.joints_at_target(target_rad, tolerance=tolerance_rad):
                logger.info("RobotExecutor: Target reached")
                # Restore External Control
                await asyncio.sleep(0.2)  # Brief delay before resend
                self._robot.resend_robot_program()
                return True
            await asyncio.sleep(self._motion_poll_interval)
            elapsed += self._motion_poll_interval

        logger.error(f"RobotExecutor: Motion timeout after {timeout}s")
        self._robot.resend_robot_program()
        return False

    async def move_linear(
        self,
        pose: Optional[list[float]] = None,
        acceleration: float = 1.2,
        velocity: float = 0.25,
        timeout: float = 60.0,
        *,
        position_mm: Optional[list[float]] = None,
        orientation_quat: Optional[list[float]] = None,
        confdata: Optional[list[float]] = None,
        external_axes: Optional[list[float]] = None,
        task_name: str = "T_ROB_L",
        speed: str = "v200",
        zone: str = "fine",
        tool: str = "tool0",
        wobj: str = "wobj0",
        module_name: str = "MyModule",
        proc_name: str = "my_proc",
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        """
        Execute a movel command and wait for completion.

        Args:
            pose: Target pose [x, y, z, rx, ry, rz] in meters and radians.
            acceleration: Tool acceleration in m/s².
            velocity: Tool velocity in m/s.
            timeout: Maximum time to wait for motion completion.

        Returns:
            True if motion completed successfully, False otherwise.
        """
        # ABB path: execute RAPID MoveL directly.
        if hasattr(self._robot, "move_l"):
            if position_mm is None or orientation_quat is None:
                logger.error(
                    "RobotExecutor: position_mm and orientation_quat are required for ABB MoveL"
                )
                return False
            resolved_external_axes = external_axes or self._default_external_axes(task_name)
            resolved_module_name, resolved_proc_name = self._resolve_rapid_entrypoint(
                task_name, module_name, proc_name
            )
            logger.info(
                f"RobotExecutor: Starting ABB MoveL to position={position_mm}, quat={orientation_quat}"
            )
            return bool(
                self._robot.move_l(  # type: ignore[attr-defined]
                    position_mm=position_mm,
                    orientation_quat=orientation_quat,
                    task_name=task_name,
                    speed=speed,
                    zone=zone,
                    tool=tool,
                    wobj=wobj,
                    module_name=resolved_module_name,
                    proc_name=resolved_proc_name,
                    confdata=confdata,
                    external_axes=resolved_external_axes,
                    stop_before=stop_before,
                    unload_after=unload_after,
                )
            )

        if pose is None:
            logger.error("RobotExecutor: pose is required for non-ABB move_linear")
            return False

        logger.info(f"RobotExecutor: Starting movel to {pose}")

        self._robot.send_movel(pose, accel=acceleration, vel=velocity)

        # Wait for motion to complete by detecting when joints stop moving
        elapsed = 0.0
        prev_joints = None
        stable_count = 0
        stable_threshold = 3  # Number of consecutive stable readings

        while elapsed < timeout:
            await asyncio.sleep(self._motion_poll_interval)
            elapsed += self._motion_poll_interval

            current_joints = self._robot.get_joint_positions()
            if current_joints is None:
                continue

            if prev_joints is not None:
                # Check if joints have stopped moving (all within tolerance)
                max_diff = max(abs(c - p) for c, p in zip(current_joints, prev_joints))
                if max_diff < 0.001:  # Less than ~0.06 degrees movement
                    stable_count += 1
                    if stable_count >= stable_threshold:
                        logger.info(f"RobotExecutor: Motion complete (stable for {stable_count} polls)")
                        await asyncio.sleep(0.2)  # Brief delay before resend
                        self._robot.resend_robot_program()
                        return True
                else:
                    stable_count = 0

            prev_joints = current_joints

        logger.error(f"RobotExecutor: Motion timeout after {timeout}s")
        self._robot.resend_robot_program()
        return False

    async def set_digital_output(self, pin: int, value: bool) -> None:
        """
        Set a digital output pin.

        Uses secondary script so it doesn't interrupt motion.
        """
        logger.info(f"RobotExecutor: Setting DO[{pin}] = {value}")
        self._robot.set_digital_output(pin, value)
        await asyncio.sleep(0.05)  # Brief delay for I/O propagation

    async def gripper_init(
        self,
        *,
        task_name: str = "T_ROB_R",
        max_speed: float = 10.0,
        hold_force: float = 10.0,
        module_name: str = "MyModule",
        proc_name: str = "my_proc",
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> tuple[bool, dict]:
        """Execute ABB g_init command via generated RAPID."""
        return await self._execute_gripper_with_fallback(
            command_name="g_init",
            node_method_name="gripper_init",
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            proc_base="g_init_proc",
            stop_before=stop_before,
            unload_after=unload_after,
            command_kwargs={
                "max_speed": max_speed,
                "hold_force": hold_force,
            },
        )

    async def gripper_move_to(
        self,
        *,
        position: float,
        task_name: str = "T_ROB_R",
        module_name: str = "MyModule",
        proc_name: str = "my_proc",
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> tuple[bool, dict]:
        """Execute ABB g_MoveTo command via generated RAPID."""
        return await self._execute_gripper_with_fallback(
            command_name="g_MoveTo",
            node_method_name="gripper_move_to",
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            proc_base="g_move_to_proc",
            stop_before=stop_before,
            unload_after=unload_after,
            command_kwargs={
                "position": position,
            },
        )

    async def gripper_grip_in(
        self,
        *,
        task_name: str = "T_ROB_R",
        hold_force: float = 10.0,
        module_name: str = "MyModule",
        proc_name: str = "my_proc",
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> tuple[bool, dict]:
        """Execute ABB g_GripIn command via generated RAPID."""
        return await self._execute_gripper_with_fallback(
            command_name="g_GripIn",
            node_method_name="gripper_grip_in",
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            proc_base="g_grip_in_proc",
            stop_before=stop_before,
            unload_after=unload_after,
            command_kwargs={
                "hold_force": hold_force,
            },
        )

    async def gripper_grip_out(
        self,
        *,
        task_name: str = "T_ROB_R",
        module_name: str = "MyModule",
        proc_name: str = "my_proc",
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> tuple[bool, dict]:
        """Execute ABB g_GripOut command via generated RAPID."""
        return await self._execute_gripper_with_fallback(
            command_name="g_GripOut",
            node_method_name="gripper_grip_out",
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            proc_base="g_grip_out_proc",
            stop_before=stop_before,
            unload_after=unload_after,
            command_kwargs={},
        )

    def get_joint_positions_deg(self) -> Optional[list[float]]:
        """Get current joint positions in degrees."""
        return self._robot.get_joint_positions_deg()

    def get_state_summary(self) -> dict:
        """Get robot state summary."""
        return self._robot.get_state_summary()

    async def test_skill(self) -> tuple[bool, str]:
        """Execute ABB dual-arm test skill."""
        if not hasattr(self._robot, "test_skill"):
            return False, "Robot node does not support test_skill"
        ok = self._robot.test_skill()  # type: ignore[attr-defined]
        return bool(ok), "Test skill executed" if ok else "Failed to execute test skill"

    async def right_move(self) -> tuple[bool, str]:
        """Execute ABB right-arm move skill."""
        if not hasattr(self._robot, "right_move"):
            return False, "Robot node does not support right_move"
        ok = self._robot.right_move()  # type: ignore[attr-defined]
        return bool(ok), "Right move executed" if ok else "Failed to execute right move"

    async def left_move(self) -> tuple[bool, str]:
        """Execute ABB left-arm move skill."""
        if not hasattr(self._robot, "left_move"):
            return False, "Robot node does not support left_move"
        ok = self._robot.left_move()  # type: ignore[attr-defined]
        return bool(ok), "Left move executed" if ok else "Failed to execute left move"

    # Backward-compatible aliases
    async def execute_test_move(self) -> tuple[bool, str]:
        return await self.test_skill()

    async def execute_right_move(
        self,
        target_xyz: list[float],  # noqa: ARG002
        approach_offset_mm: float = 55.0,  # noqa: ARG002
    ) -> tuple[bool, str]:
        return await self.right_move()

    async def execute_left_move(
        self,
        target_xyz: list[float],  # noqa: ARG002
        approach_offset_mm: float = 55.0,  # noqa: ARG002
    ) -> tuple[bool, str]:
        return await self.left_move()
