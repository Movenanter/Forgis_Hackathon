from typing import List, Optional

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

    def __init__(self) -> None:
        super().__init__("abb_node")
        self._last_rapid_error: Optional[str] = None

        # Connection parameters (similar to yumi_control.py)
        self.declare_parameter("robot_ip", "192.168.125.1")
        self.declare_parameter("robot_port", 80)
        self.declare_parameter("robot_user", "xelerit")
        self.declare_parameter("robot_password", "robotics")
        # Service entry-point for local ROS testing.
        self._exec_srv = self.create_service(
            Trigger,
            "abb_test_skill",
            self._handle_test_skill,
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

    def set_digital_output(self, pin: int, value: bool) -> None:  # noqa: ARG002
        pass

    def resend_robot_program(self) -> bool:
        return False

    def joints_at_target(self, target_rad: List[float], tolerance: float = 0.02) -> bool:  # noqa: ARG002
        return False

    def get_joint_positions(self) -> Optional[List[float]]:
        return None

    def get_joint_positions_deg(self) -> Optional[List[float]]:
        return None

    def get_digital_input(self, pin: int) -> Optional[bool]:  # noqa: ARG002
        return None

    def get_digital_output(self, pin: int) -> Optional[bool]:  # noqa: ARG002
        return None

    def get_state_summary(self) -> dict:
        return {}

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
        try:
            logger.info(
                f"[ABB_SKILL] Running {cmd_label} "
                f"(task={task_name}, module={module_name}, proc={proc_name}, "
                f"stop_before={stop_before}, unload_after={unload_after})"
            )
            with self._open_rws() as rws:
                if stop_before:
                    rws.rapid_stop_execution()
                ok = rws.execute_rapid_program(
                    program,
                    module_name=module_name,
                    proc_name=proc_name,
                    unload_after=unload_after,
                    task_name=task_name,
                )
            if not ok:
                self._last_rapid_error = (
                    f"{cmd_label} execution returned False for "
                    f"task={task_name}, module={module_name}, proc={proc_name}"
                )
                logger.error(f"[ABB_SKILL] {self._last_rapid_error}")
                return False
            logger.info(
                "[ABB_SKILL] RAPID execution succeeded "
                f"(task={task_name}, module={module_name}, proc={proc_name})"
            )
            return True
        except Exception as e:
            self._last_rapid_error = (
                f"{cmd_label} failed for task={task_name}, module={module_name}, "
                f"proc={proc_name}: {e}"
            )
            logger.error(f"[ABB_SKILL] {self._last_rapid_error}")
            return False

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

    # ----------------- RWS / RAPID integration -----------------

    def _get_connection_params(self) -> tuple[str, int, str, str]:
        """Read current RWS connection settings from node parameters."""
        ip = self.get_parameter("robot_ip").get_parameter_value().string_value
        port = self.get_parameter("robot_port").get_parameter_value().integer_value
        user = self.get_parameter("robot_user").get_parameter_value().string_value
        password = self.get_parameter("robot_password").get_parameter_value().string_value
        return ip, port, user, password

    def _open_rws(self) -> RWSPy:
        ip, port, user, password = self._get_connection_params()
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
