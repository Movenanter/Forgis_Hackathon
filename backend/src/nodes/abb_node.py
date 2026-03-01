import math
import os
import threading
import time
from typing import Any, List, Optional

from rclpy.node import Node
from rws_py.rws_config import RWSConfig
from rws_py.rws_py_client import RWSPy
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger
from ur_msgs.msg import IOStates


RAPID_MODULE_NAME = "MyModule"
RAPID_PROC_NAME = "my_proc"

RAPID_ROB_L = (
    "MODULE MyModule \n"
    "    PROC my_proc() \n"
    "        MoveAbsJ [[-15.0, -100.0, 35.0, 0.0, 95.0, 0.0],[52.9,9E+09,9E+09,9E+09,9E+09,9E+09]],v400,fine,tool0\\WObj:=wobj0; \n"
    "    ENDPROC \n"
    "ENDMODULE \n"
)

RAPID_ROB_R = (
    "MODULE MyModule \n"
    "    PROC my_proc() \n"
    "        MoveAbsJ [[0., -130.0, 30.0, 0.0, 40.0, 0.0],[-135,9E+09,9E+09,9E+09,9E+09,9E+09]],v400,fine,tool0\\WObj:=wobj0; \n"
    "        MoveAbsJ [[0., -130.0, 30.0, 0.0, 40.0, 0.0],[-115,9E+09,9E+09,9E+09,9E+09,9E+09]],v400,fine,tool0\\WObj:=wobj0; \n"
    "        MoveAbsJ [[0., -130.0, 30.0, 0.0, 40.0, 0.0],[-135,9E+09,9E+09,9E+09,9E+09,9E+09]],v400,fine,tool0\\WObj:=wobj0; \n"
    "    ENDPROC \n"
    "ENDMODULE \n"
)


class ABBNode(Node):
    """ABB robot node with fixed dual-arm RWSPy test routines."""

    def __init__(
        self,
        *,
        robot_ip: Optional[str] = None,
        robot_port: Optional[int] = None,
        robot_user: Optional[str] = None,
        robot_password: Optional[str] = None,
    ) -> None:
        super().__init__("abb_node")
        self._last_rapid_error: Optional[str] = None
        self._last_state_update_ts = 0.0
        self._joint_positions_rad: Optional[List[float]] = None
        self._joint_positions_deg: Optional[List[float]] = None
        self._controller_state: Optional[str] = None
        self._operation_mode: Optional[str] = None
        self._rapid_running: Optional[bool] = None
        self._io_states: dict[str, bool] = {}
        self._rws_lock = threading.RLock()

        env_ip = os.environ.get("ROBOT_IP", "127.0.0.1")
        env_port = int(os.environ.get("ROBOT_PORT", "80"))
        env_user = os.environ.get("ROBOT_USER", "Default User")
        env_password = os.environ.get("ROBOT_PASSWORD", "")
        env_mech_unit = os.environ.get("ROBOT_MECH_UNIT", "ROB_1")
        env_cache_ttl = float(os.environ.get("ABB_STATE_CACHE_TTL_SEC", "0.5"))
        env_di_prefix = os.environ.get("ABB_DI_SIGNAL_PREFIX", "di_")
        env_do_prefix = os.environ.get("ABB_DO_SIGNAL_PREFIX", "do_")

        # Connection parameters (similar to yumi_control.py)
        self.declare_parameter("robot_ip", robot_ip or env_ip)
        self.declare_parameter("robot_port", int(robot_port if robot_port is not None else env_port))
        self.declare_parameter("robot_user", robot_user or env_user)
        self.declare_parameter("robot_password", robot_password or env_password)
        self.declare_parameter("robot_mech_unit", env_mech_unit)
        self.declare_parameter("state_cache_ttl_sec", env_cache_ttl)
        self.declare_parameter("di_signal_prefix", env_di_prefix)
        self.declare_parameter("do_signal_prefix", env_do_prefix)
        # Service entry-point for local ROS testing.
        self._exec_srv = self.create_service(
            Trigger,
            "abb_test_skill",
            self._handle_test_skill,
        )
        self.get_logger().info(
            "ABB node configured "
            f"(ip={self.get_parameter('robot_ip').get_parameter_value().string_value}, "
            f"port={self.get_parameter('robot_port').get_parameter_value().integer_value}, "
            f"user={self.get_parameter('robot_user').get_parameter_value().string_value}, "
            f"mech_unit={self.get_parameter('robot_mech_unit').get_parameter_value().string_value})"
        )

    # ----------------- ROS interfaces (still stubs) -----------------

    def _on_joint_states(self, msg: JointState) -> None:  # noqa: ARG002
        pass

    def _on_io_states(self, msg: IOStates) -> None:  # noqa: ARG002
        pass

    def send_script(self, script: str) -> None:  # noqa: ARG002
        pass

    def send_secondary_script(self, script_body: str) -> None:  # noqa: ARG002
        pass

    def set_tcp(self, tcp: Optional[List[float]] = None) -> None:  # noqa: ARG002
        pass

    def send_movej(
        self,
        target_rad: List[float],  # noqa: ARG002
        accel: float = 1.4,  # noqa: ARG002
        vel: float = 1.05,  # noqa: ARG002
    ) -> None:
        # Kept for compatibility with UR-style executor calls.
        self.get_logger().warning(
            "send_movej uses ABB MoveAbsJ with default RAPID settings; "
            "prefer move_abs_j(...) for full parameter control."
        )
        joints_deg = [rad * 180.0 / 3.141592653589793 for rad in target_rad]
        self.move_abs_j(joints_deg=joints_deg)

    def send_movel(
        self,
        pose: List[float],  # noqa: ARG002
        accel: float = 1.2,  # noqa: ARG002
        vel: float = 0.25,  # noqa: ARG002
    ) -> None:
        # Kept for compatibility with UR-style executor calls.
        # `pose` is interpreted as [x, y, z, q1, q2, q3, q4] in mm + quaternion.
        if len(pose) != 7:
            raise ValueError(
                "ABB send_movel expects 7 values [x_mm, y_mm, z_mm, q1, q2, q3, q4]"
            )
        self.get_logger().warning(
            "send_movel uses ABB MoveL with default RAPID settings; "
            "prefer move_l(...) for full parameter control."
        )
        self.move_l(
            position_mm=pose[:3],
            orientation_quat=pose[3:],
        )

    def set_digital_output(self, pin: int, value: bool) -> None:
        signal_name = self._resolve_signal_name(pin=pin, is_output=True)
        try:
            with self._rws_lock:
                with self._open_rws() as rws:
                    ok = bool(rws.ios_set_signal_value(signal_name, int(value)))
            if not ok:
                self._last_rapid_error = (
                    f"Failed setting DO signal {signal_name} to {int(value)}"
                )
                self.get_logger().error(self._last_rapid_error)
                return
            self._io_states[signal_name] = bool(value)
        except Exception as exc:
            self._last_rapid_error = f"set_digital_output failed for {signal_name}: {exc}"
            self.get_logger().error(self._last_rapid_error)

    def resend_robot_program(self) -> bool:
        # ABB RAPID path here does not require re-sending an external-control program.
        return True

    def joints_at_target(self, target_rad: List[float], tolerance: float = 0.02) -> bool:
        current = self.get_joint_positions()
        if current is None or len(current) != len(target_rad):
            return False
        return all(
            abs(current_val - target_val) <= tolerance
            for current_val, target_val in zip(current, target_rad)
        )

    def get_joint_positions(self) -> Optional[List[float]]:
        self._refresh_state_snapshot()
        return self._joint_positions_rad

    def get_joint_positions_deg(self) -> Optional[List[float]]:
        self._refresh_state_snapshot()
        return self._joint_positions_deg

    def get_digital_input(self, pin: int) -> Optional[bool]:
        signal_name = self._resolve_signal_name(pin=pin, is_output=False)
        return self._read_signal_as_bool(signal_name)

    def get_digital_output(self, pin: int) -> Optional[bool]:
        signal_name = self._resolve_signal_name(pin=pin, is_output=True)
        return self._read_signal_as_bool(signal_name)

    def get_state_summary(self) -> dict:
        self._refresh_state_snapshot(force=True)
        ip, port, user, _ = self._get_connection_params()
        return {
            "timestamp": time.time(),
            "connected": self._joint_positions_rad is not None,
            "rapid_running": self._rapid_running,
            "controller_state": self._controller_state,
            "operation_mode": self._operation_mode,
            "task_mech_unit": self.get_parameter("robot_mech_unit").get_parameter_value().string_value,
            "connection": {
                "robot_ip": ip,
                "robot_port": port,
                "robot_user": user,
            },
            "joints_deg": self._joint_positions_deg,
            "io": {
                "signals": [
                    {"name": signal_name, "state": state}
                    for signal_name, state in sorted(self._io_states.items())
                ]
            },
            "last_error": self._last_rapid_error,
        }

    def _resolve_signal_name(self, *, pin: int, is_output: bool) -> str:
        prefix_param = "do_signal_prefix" if is_output else "di_signal_prefix"
        prefix = self.get_parameter(prefix_param).get_parameter_value().string_value
        return f"{prefix}{pin}"

    @staticmethod
    def _lvalue_to_bool(lvalue: Any) -> Optional[bool]:
        if lvalue is None:
            return None
        text = str(lvalue).strip().lower()
        if text in {"1", "true", "on"}:
            return True
        if text in {"0", "false", "off"}:
            return False
        return None

    def read_signal_value(self, signal_name: str) -> Optional[float]:
        """Read any named IO signal and return its numeric value.

        Works for both analog (e.g. hand_ActualPosition_R) and digital signals.
        """
        try:
            with self._rws_lock:
                with self._open_rws() as rws:
                    raw = rws.ios_get_signal_value(signal_name)
            if raw is None:
                return None
            return float(raw)
        except (ValueError, TypeError):
            self.get_logger().warning(f"Signal {signal_name} returned non-numeric value: {raw}")
            return None
        except Exception as exc:
            self.get_logger().warning(f"Unable to read signal {signal_name}: {exc}")
            return None

    def _read_signal_as_bool(self, signal_name: str) -> Optional[bool]:
        try:
            with self._rws_lock:
                with self._open_rws() as rws:
                    value = rws.ios_get_signal_value(signal_name)
            as_bool = self._lvalue_to_bool(value)
            if as_bool is not None:
                self._io_states[signal_name] = as_bool
            return as_bool
        except Exception as exc:
            self.get_logger().warning(f"Unable to read signal {signal_name}: {exc}")
            return self._io_states.get(signal_name)

    def _refresh_state_snapshot(self, *, force: bool = False) -> None:
        ttl = self.get_parameter("state_cache_ttl_sec").get_parameter_value().double_value
        now = time.monotonic()
        if not force and (now - self._last_state_update_ts) < ttl:
            return

        mech_unit = self.get_parameter("robot_mech_unit").get_parameter_value().string_value
        try:
            with self._rws_lock:
                with self._open_rws() as rws:
                    joints = rws.robot_get_joint_positions(mech_unit=mech_unit)[0]
                    self._joint_positions_deg = [float(v) for v in joints]
                    self._joint_positions_rad = [math.radians(v) for v in self._joint_positions_deg]
                    self._controller_state = (
                        rws.controller_state.name if rws.controller_state is not None else None
                    )
                    self._operation_mode = (
                        rws.controller_operation_mode.name
                        if rws.controller_operation_mode is not None
                        else None
                    )
                    self._rapid_running = bool(rws.is_rapid_running)
                    self._last_state_update_ts = now
        except Exception as exc:
            self._last_rapid_error = f"Failed to refresh ABB state snapshot: {exc}"
            self.get_logger().warning(self._last_rapid_error)

    @staticmethod
    def _fmt_rapid_num(value: float) -> str:
        """Format numeric values for RAPID source text."""
        if abs(value) >= 1e9:
            return "9E+09" if value >= 0 else "-9E+09"
        return f"{value:.6f}".rstrip("0").rstrip(".")

    def _build_move_abs_j_program(
        self,
        joints_deg: List[float],
        external_axes: List[float],
        speed: str,
        zone: str,
        tool: str,
        wobj: str,
        module_name: str,
        proc_name: str,
    ) -> str:
        joints_txt = ",".join(self._fmt_rapid_num(v) for v in joints_deg)
        ext_txt = ",".join(self._fmt_rapid_num(v) for v in external_axes)
        move_line = (
            f"MoveAbsJ [[{joints_txt}],[{ext_txt}]],{speed},{zone},{tool}\\WObj:={wobj};"
        )
        return (
            f"MODULE {module_name} \n"
            f"    PROC {proc_name}() \n"
            f"        {move_line} \n"
            f"    ENDPROC \n"
            f"ENDMODULE \n"
        )

    def _build_move_l_program(
        self,
        position_mm: List[float],
        orientation_quat: List[float],
        confdata: List[float],
        external_axes: List[float],
        speed: str,
        zone: str,
        tool: str,
        wobj: str,
        module_name: str,
        proc_name: str,
    ) -> str:
        pos_txt = ",".join(self._fmt_rapid_num(v) for v in position_mm)
        quat_txt = ",".join(self._fmt_rapid_num(v) for v in orientation_quat)
        conf_txt = ",".join(self._fmt_rapid_num(v) for v in confdata)
        ext_txt = ",".join(self._fmt_rapid_num(v) for v in external_axes)
        move_line = (
            f"MoveL [[{pos_txt}],[{quat_txt}],[{conf_txt}],[{ext_txt}]],"
            f"{speed},{zone},{tool}\\WObj:={wobj};"
        )
        return (
            f"MODULE {module_name} \n"
            f"    PROC {proc_name}() \n"
            f"        {move_line} \n"
            f"    ENDPROC \n"
            f"ENDMODULE \n"
        )

    def _build_single_command_program(
        self,
        command_line: str,
        module_name: str,
        proc_name: str,
    ) -> str:
        return (
            f"MODULE {module_name} \n"
            f"    PROC {proc_name}() \n"
            f"        {command_line} \n"
            f"    ENDPROC \n"
            f"ENDMODULE \n"
        )

    def _run_rapid_program(
        self,
        program: str,
        task_name: str,
        module_name: str,
        proc_name: str,
        command_name: Optional[str] = None,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        logger = self.get_logger()
        cmd_label = command_name or "rapid_command"
        self._last_rapid_error = None
        start_ts = time.monotonic()
        max_attempts = 2
        retry_backoff_s = 0.3
        force_stop_before = False

        for attempt in range(1, max_attempts + 1):
            try:
                should_stop_before = stop_before or force_stop_before
                logger.info(
                    f"[ABB_SKILL] Running {cmd_label} "
                    f"(attempt={attempt}/{max_attempts}, task={task_name}, module={module_name}, proc={proc_name}, "
                    f"stop_before={should_stop_before}, unload_after={unload_after})"
                )
                logger.info(
                    "[ABB_SKILL] RAPID source "
                    f"(task={task_name}, module={module_name}, proc={proc_name}):\n{program}"
                )
                with self._rws_lock:
                    with self._open_rws() as rws:
                        pre_running = bool(rws.is_rapid_running)
                        logger.info(
                            "[ABB_SKILL] Pre-exec state "
                            f"(task={task_name}, module={module_name}, proc={proc_name}, "
                            f"rapid_running={pre_running}, controller_state={getattr(rws.controller_state, 'name', None)}, "
                            f"op_mode={getattr(rws.controller_operation_mode, 'name', None)})"
                        )
                        if should_stop_before:
                            rws.rapid_stop_execution()
                            # Let controller settle before new start to avoid execution-state race.
                            time.sleep(0.15)
                        ok = rws.execute_rapid_program(
                            program,
                            module_name=module_name,
                            proc_name=proc_name,
                            unload_after=unload_after,
                            task_name=task_name,
                        )
                if ok:
                    logger.info(
                        "[ABB_SKILL] RAPID execution succeeded "
                        f"(task={task_name}, module={module_name}, proc={proc_name}, "
                        f"attempt={attempt}/{max_attempts}, unload_after={unload_after}, "
                        f"elapsed={time.monotonic() - start_ts:.2f}s)"
                    )
                    return True

                self._refresh_state_snapshot(force=True)
                error_message = (
                    f"{cmd_label} execution returned False for "
                    f"task={task_name}, module={module_name}, proc={proc_name}; "
                    f"controller_state={self._controller_state}, op_mode={self._operation_mode}, "
                    f"rapid_running={self._rapid_running}"
                )
            except Exception as e:
                self._refresh_state_snapshot(force=True)
                error_message = (
                    f"{cmd_label} failed for task={task_name}, module={module_name}, "
                    f"proc={proc_name}: {e}"
                )

            if attempt < max_attempts and self._should_retry_rapid_start(error_message):
                is_exec_state = self._is_exec_state_error(error_message)
                if is_exec_state:
                    force_stop_before = True
                logger.warning(
                    f"[ABB_SKILL] {error_message}; retrying in {retry_backoff_s:.2f}s "
                    f"({attempt + 1}/{max_attempts}, task={task_name}, module={module_name}, "
                    f"proc={proc_name}, unload_after={unload_after}, force_stop_before={force_stop_before})"
                )
                time.sleep(retry_backoff_s)
                continue

            elog_msg = self._read_latest_controller_elog_summary()
            if elog_msg:
                logger.error(f"[ABB_SKILL] Recent ABB event log: {elog_msg}")
                error_message = f"{error_message}; recent_elog={elog_msg}"

            self._last_rapid_error = error_message
            logger.error(
                f"[ABB_SKILL] {self._last_rapid_error} "
                f"(task={task_name}, module={module_name}, proc={proc_name}, unload_after={unload_after})"
            )
            return False

        return False

    def _should_retry_rapid_start(self, error_message: str) -> bool:
        text = (error_message or "").lower()
        if "timed out on rapid_start_execution" in text:
            return True
        if "execution returned false" in text and "rapid_running=false" in text:
            return True
        if self._is_exec_state_error(error_message):
            return True
        return False

    @staticmethod
    def _is_exec_state_error(error_message: str) -> bool:
        text = (error_message or "").lower()
        return (
            "sys_ctrl_e_exec_state" in text
            or "operation is illegal in current execution state" in text
            or "failed to start rapid execution" in text
        )

    def get_last_rapid_error(self) -> Optional[str]:
        return self._last_rapid_error

    def move_abs_j(
        self,
        joints_deg: List[float],
        task_name: str = "T_ROB_L",
        speed: str = "v400",
        zone: str = "fine",
        tool: str = "tool0",
        wobj: str = "wobj0",
        module_name: str = RAPID_MODULE_NAME,
        proc_name: str = RAPID_PROC_NAME,
        external_axes: Optional[List[float]] = None,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        if external_axes is None:
            external_axes = [9e9, 9e9, 9e9, 9e9, 9e9, 9e9]
        program = self._build_move_abs_j_program(
            joints_deg=joints_deg,
            external_axes=external_axes,
            speed=speed,
            zone=zone,
            tool=tool,
            wobj=wobj,
            module_name=module_name,
            proc_name=proc_name,
        )
        return self._run_rapid_program(
            program=program,
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            stop_before=stop_before,
            unload_after=unload_after,
        )

    def move_l(
        self,
        position_mm: List[float],
        orientation_quat: List[float],
        task_name: str = "T_ROB_L",
        speed: str = "v200",
        zone: str = "fine",
        tool: str = "tool0",
        wobj: str = "wobj0",
        module_name: str = RAPID_MODULE_NAME,
        proc_name: str = RAPID_PROC_NAME,
        confdata: Optional[List[float]] = None,
        external_axes: Optional[List[float]] = None,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        if confdata is None:
            confdata = [0.0, 0.0, 0.0, 0.0]
        if external_axes is None:
            external_axes = [9e9, 9e9, 9e9, 9e9, 9e9, 9e9]
        program = self._build_move_l_program(
            position_mm=position_mm,
            orientation_quat=orientation_quat,
            confdata=confdata,
            external_axes=external_axes,
            speed=speed,
            zone=zone,
            tool=tool,
            wobj=wobj,
            module_name=module_name,
            proc_name=proc_name,
        )
        return self._run_rapid_program(
            program=program,
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            stop_before=stop_before,
            unload_after=unload_after,
        )

    def gripper_init(
        self,
        task_name: str = "T_ROB_R",
        max_speed: float = 10.0,
        hold_force: float = 10.0,
        module_name: str = RAPID_MODULE_NAME,
        proc_name: str = RAPID_PROC_NAME,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        command = (
            f"g_init \\maxSpd:={self._fmt_rapid_num(max_speed)}, "
            f"\\holdForce:={self._fmt_rapid_num(hold_force)};"
        )
        program = self._build_single_command_program(
            command_line=command,
            module_name=module_name,
            proc_name=proc_name,
        )
        return self._run_rapid_program(
            program=program,
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            command_name="g_init",
            stop_before=stop_before,
            unload_after=unload_after,
        )

    def gripper_move_to(
        self,
        position: float,
        task_name: str = "T_ROB_R",
        module_name: str = RAPID_MODULE_NAME,
        proc_name: str = RAPID_PROC_NAME,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        command = f"g_MoveTo {self._fmt_rapid_num(position)};"
        program = self._build_single_command_program(
            command_line=command,
            module_name=module_name,
            proc_name=proc_name,
        )
        return self._run_rapid_program(
            program=program,
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            command_name="g_MoveTo",
            stop_before=stop_before,
            unload_after=unload_after,
        )

    def gripper_grip_in(
        self,
        task_name: str = "T_ROB_R",
        hold_force: float = 10.0,
        module_name: str = RAPID_MODULE_NAME,
        proc_name: str = RAPID_PROC_NAME,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        command = f"g_GripIn \\holdForce:={self._fmt_rapid_num(hold_force)};"
        program = self._build_single_command_program(
            command_line=command,
            module_name=module_name,
            proc_name=proc_name,
        )
        return self._run_rapid_program(
            program=program,
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            command_name="g_GripIn",
            stop_before=stop_before,
            unload_after=unload_after,
        )

    def gripper_grip_out(
        self,
        task_name: str = "T_ROB_R",
        module_name: str = RAPID_MODULE_NAME,
        proc_name: str = RAPID_PROC_NAME,
        stop_before: bool = True,
        unload_after: bool = False,
    ) -> bool:
        command = "g_GripOut;"
        program = self._build_single_command_program(
            command_line=command,
            module_name=module_name,
            proc_name=proc_name,
        )
        return self._run_rapid_program(
            program=program,
            task_name=task_name,
            module_name=module_name,
            proc_name=proc_name,
            command_name="g_GripOut",
            stop_before=stop_before,
            unload_after=unload_after,
        )

    def get_gripper_position(self, task_name: str = "T_ROB_R") -> Optional[float]:
        """Read current gripper jaw opening in mm via RAPID g_GetPos.

        g_GetPos is a PROC (procedure) on YuMi SmartGripper — it writes the
        current jaw position into a PERS output parameter:

            g_GetPos gripper_pos_val;   ! sets gripper_pos_val in mm

        After execution the PERS variable is read back via the RWS symbol API.

        Returns:
            Jaw position in mm, or None if the read failed.
        """
        module_name = "GripperPosReadModule"
        proc_name = "gripper_read_pos_proc"
        var_name = "gripper_pos_val"

        program = (
            f"MODULE {module_name}\n"
            f"    PERS num {var_name} := 0;\n"
            f"    PROC {proc_name}()\n"
            f"        g_GetPos {var_name};\n"
            f"    ENDPROC\n"
            f"ENDMODULE\n"
        )

        logger = self.get_logger()
        try:
            with self._rws_lock:
                with self._open_rws() as rws:
                    rws.rapid_stop_execution()
                    time.sleep(0.1)
                    ok = rws.execute_rapid_program(
                        program,
                        module_name=module_name,
                        proc_name=proc_name,
                        unload_after=False,  # keep loaded so symbol is readable
                        task_name=task_name,
                    )
                    if not ok:
                        logger.warning(
                            f"ABBNode: g_GetPos RAPID execution failed for {task_name}"
                        )
                        return None
                    val_str = rws.rapid_get_symbol(module_name, var_name, task_name)
                    position_mm = float(val_str)
                    logger.info(
                        f"ABBNode: gripper position = {position_mm:.2f} mm ({task_name})"
                    )
                    return position_mm
        except Exception as exc:
            logger.error(f"ABBNode: get_gripper_position failed: {exc}")
            return None

    # ----------------- RWS / RAPID integration -----------------

    def _get_connection_params(self) -> tuple[str, int, str, str]:
        """Read current RWS connection settings from node parameters."""
        ip = self.get_parameter("robot_ip").get_parameter_value().string_value
        port = self.get_parameter("robot_port").get_parameter_value().integer_value
        user = self.get_parameter("robot_user").get_parameter_value().string_value
        password = self.get_parameter("robot_password").get_parameter_value().string_value
        return ip, port, user, password

    @staticmethod
    def _extract_elog_states(resp_data: Any) -> list[dict[str, Any]]:
        if not isinstance(resp_data, dict):
            return []
        if "state" in resp_data and isinstance(resp_data["state"], list):
            return [entry for entry in resp_data["state"] if isinstance(entry, dict)]
        embedded = resp_data.get("_embedded")
        if isinstance(embedded, dict):
            for key in ("_state", "resources"):
                value = embedded.get(key)
                if isinstance(value, list):
                    return [entry for entry in value if isinstance(entry, dict)]
        return []

    def _read_latest_controller_elog_summary(self, domain: str = "0") -> Optional[str]:
        """
        Read latest ABB controller event entry summary.

        Best-effort diagnostics only; never raises.
        """
        try:
            with self._rws_lock:
                with self._open_rws() as rws:
                    resp = rws.client.call_api(f"/rw/elog/{domain}", "GET")
                    if getattr(resp, "status_code", None) != 200:
                        return f"elog_fetch_failed_status_{getattr(resp, 'status_code', 'unknown')}"
                    states = self._extract_elog_states(getattr(resp, "data", {}))
                    if not states:
                        return "elog_empty"
                    latest = states[-1]
                    code = latest.get("code") or latest.get("errno") or "n/a"
                    title = latest.get("title") or latest.get("_title") or "n/a"
                    desc = latest.get("desc") or latest.get("description") or latest.get("msg") or "n/a"
                    ts = latest.get("tstamp") or latest.get("timestamp") or "n/a"
                    return f"code={code}, title={title}, desc={desc}, ts={ts}"
        except Exception as exc:
            return f"elog_fetch_exception={exc}"

    def _open_rws(self) -> RWSPy:
        ip, port, user, password = self._get_connection_params()
        if not user or not password:
            raise ValueError(
                "Missing ABB credentials. Set ROBOT_USER and ROBOT_PASSWORD environment variables."
            )
        try:
            return RWSPy(
                RWSConfig(
                    rw_version=6,
                    ip=ip,
                    port=port,
                    user=user,
                    password=password,
                ),
                debug_mode=True,
            )
        except SystemExit as exc:
            # rws_py currently calls exit() on login failure; convert to regular exception.
            raise RuntimeError("Failed to initialize RWSPy connection.") from exc

    def _handle_test_skill(self, request: Trigger.Request, response: Trigger.Response) -> Trigger.Response:  # noqa: ARG002
        ok = self.test_skill()
        response.success = bool(ok)
        response.message = "ABB test_skill executed" if ok else "Failed to execute ABB test_skill"
        return response

    def test_skill(self) -> bool:
        """
        Execute the dual-arm test sequence exactly as test_abb_dual_arm_rws.py:
        stop -> send left task -> execute right task.
        """
        logger = self.get_logger()
        try:
            logger.info("[ABB_SKILL] test_skill start")
            with self._rws_lock:
                with self._open_rws() as rws:
                    rws.rapid_stop_execution()
                    rws.send_rapid_program(
                        RAPID_ROB_L,
                        module_name=RAPID_MODULE_NAME,
                        proc_name=RAPID_PROC_NAME,
                        task_name="T_ROB_L",
                    )
                    rws.execute_rapid_program(
                        RAPID_ROB_R,
                        module_name=RAPID_MODULE_NAME,
                        proc_name=RAPID_PROC_NAME,
                        unload_after=False,
                        task_name="T_ROB_R",
                    )
            logger.info("[ABB_SKILL] test_skill completed")
            return True
        except Exception as e:
            logger.error(f"[ABB_SKILL] test_skill failed: {e}")
            return False

    def right_move(self) -> bool:
        """Execute the right-arm RAPID routine from test_abb_dual_arm_rws.py."""
        logger = self.get_logger()
        try:
            logger.info("[ABB_SKILL] right_move start")
            with self._rws_lock:
                with self._open_rws() as rws:
                    rws.rapid_stop_execution()
                    rws.send_rapid_program(
                        RAPID_ROB_R,
                        module_name=RAPID_MODULE_NAME,
                        proc_name=RAPID_PROC_NAME,
                        task_name="T_ROB_R",
                    )
                    rws.execute_rapid_program(
                        RAPID_ROB_R,
                        module_name=RAPID_MODULE_NAME,
                        proc_name=RAPID_PROC_NAME,
                        unload_after=False,
                        task_name="T_ROB_R",
                    )
            logger.info("[ABB_SKILL] right_move completed")
            return True
        except Exception as e:
            logger.error(f"[ABB_SKILL] right_move failed: {e}")
            return False

    def left_move(self) -> bool:
        """Execute the left-arm RAPID routine from test_abb_dual_arm_rws.py."""
        logger = self.get_logger()
        try:
            logger.info("[ABB_SKILL] left_move start")
            with self._rws_lock:
                with self._open_rws() as rws:
                    rws.rapid_stop_execution()
                    rws.send_rapid_program(
                        RAPID_ROB_L,
                        module_name=RAPID_MODULE_NAME,
                        proc_name=RAPID_PROC_NAME,
                        task_name="T_ROB_L",
                    )
                    rws.execute_rapid_program(
                        RAPID_ROB_L,
                        module_name=RAPID_MODULE_NAME,
                        proc_name=RAPID_PROC_NAME,
                        unload_after=False,
                        task_name="T_ROB_L",
                    )
            logger.info("[ABB_SKILL] left_move completed")
            return True
        except Exception as e:
            logger.error(f"[ABB_SKILL] left_move failed: {e}")
            return False

    # Backward-compatible aliases for older test scripts.
    def execute_right_move(self, target_xyz: List[float], approach_offset_mm: float = 55.0) -> bool:  # noqa: ARG002
        return self.right_move()

    def execute_left_move(self, target_xyz: List[float], approach_offset_mm: float = 55.0) -> bool:  # noqa: ARG002
        return self.left_move()

    def _handle_execute_test_move(self, request: Trigger.Request, response: Trigger.Response) -> Trigger.Response:  # noqa: ARG002
        return self._handle_test_skill(request, response)
