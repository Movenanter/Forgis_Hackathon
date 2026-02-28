"""Flow manager - orchestration layer for flow execution."""

import asyncio
import logging
from typing import TYPE_CHECKING, Optional

from skills import get_skill, list_skills

from .executor import FlowExecutor, FlowExecutionResult
from .loader import FlowLoader
from .schemas import FlowExecutionStatus, FlowSchema, FlowStatusResponse

if TYPE_CHECKING:
    from api.websocket.manager import WebSocketManager
    from executors import Executor

logger = logging.getLogger(__name__)


def _normalize_skill_token(value: str) -> str:
    return value.strip().lower().replace(" ", "_").replace("-", "_")


class FlowManager:
    """
    Orchestration layer for flow execution.

    - Enforces single flow execution (rejects new requests while busy)
    - Manages flow loading/saving
    - Creates executors and FlowExecutor instances
    - Provides status queries
    """

    def __init__(
        self,
        executors: dict[str, "Executor"],
        ws_manager: "WebSocketManager",
        flows_dir: str = "/app/flows",
    ):
        self._executors = executors
        self._ws_manager = ws_manager
        self._loader = FlowLoader(flows_dir)

        self._current_executor: Optional[FlowExecutor] = None
        self._current_task: Optional[asyncio.Task] = None
        self._last_result: Optional[FlowExecutionResult] = None
        self._lock = asyncio.Lock()

    # --- Flow CRUD ---

    def list_flows(self) -> list[str]:
        """List all available flow IDs."""
        return self._loader.list_flows()

    def get_flow(self, flow_id: str) -> Optional[FlowSchema]:
        """Get a flow by ID."""
        return self._loader.load(flow_id)

    def save_flow(self, flow: FlowSchema) -> tuple[bool, Optional[str]]:
        """
        Save a flow.

        Returns:
            Tuple of (success, error_message).
        """
        # Validate flow structure
        valid, error = flow.validate_flow()
        if not valid:
            return False, error

        if self._loader.save(flow):
            return True, None
        return False, "Failed to save flow"

    async def validate_flow_contract(self, flow: FlowSchema) -> tuple[bool, Optional[str]]:
        """
        Validate skill/executor contracts for all steps in a flow.

        Checks:
        - Skill exists in registry
        - Step executor matches the skill executor type
        - Requested executor exists in the current runtime
        - Skill params can be parsed and validated
        """
        for state in flow.states:
            for step in state.steps:
                try:
                    skill = get_skill(step.skill)
                except KeyError:
                    available_skills = [entry["name"] for entry in list_skills()]
                    normalized_requested = _normalize_skill_token(step.skill)
                    suggestion = next(
                        (
                            name
                            for name in available_skills
                            if _normalize_skill_token(name) == normalized_requested
                        ),
                        None,
                    )
                    remediation = (
                        f" Did you mean '{suggestion}'?"
                        if suggestion
                        else " Use canonical skill IDs from /api/skills (for example gripper_init)."
                    )
                    return (
                        False,
                        (
                            f"Step '{step.id}' in state '{state.name}' references unknown skill "
                            f"'{step.skill}'.{remediation}"
                        ),
                    )

                if step.executor != skill.executor_type:
                    return (
                        False,
                        (
                            f"Step '{step.id}' in state '{state.name}' uses executor '{step.executor}', "
                            f"but skill '{step.skill}' requires '{skill.executor_type}'"
                        ),
                    )

                if step.executor not in self._executors:
                    return (
                        False,
                        (
                            f"Step '{step.id}' in state '{state.name}' requires executor '{step.executor}', "
                            "but it is not available in this runtime"
                        ),
                    )

                try:
                    parsed = skill.parse_params(step.params)
                except Exception as e:
                    return (
                        False,
                        (
                            f"Invalid params for step '{step.id}' in state '{state.name}' "
                            f"(skill '{step.skill}'): {e}"
                        ),
                    )

                is_valid, validation_error = await skill.validate(parsed)
                if not is_valid:
                    return (
                        False,
                        (
                            f"Validation failed for step '{step.id}' in state '{state.name}' "
                            f"(skill '{step.skill}'): {validation_error}"
                        ),
                    )

        return True, None

    def delete_flow(self, flow_id: str) -> bool:
        """Delete a flow."""
        return self._loader.delete(flow_id)

    # --- Execution Control ---

    async def start_flow(self, flow_id: str) -> tuple[bool, str]:
        """
        Start executing a flow.

        Returns:
            Tuple of (started, message).
        """
        flow = self._loader.load(flow_id)
        if flow is None:
            return False, f"Flow '{flow_id}' not found"
        return await self.start_flow_definition(flow)

    async def start_flow_definition(self, flow: FlowSchema) -> tuple[bool, str]:
        """
        Start executing a provided flow definition.

        The flow is executed as provided and is not persisted to disk.
        """
        async with self._lock:
            # Check if already running
            if self._is_running_locked():
                return False, "A flow is already running"

            # Validate
            valid, error = flow.validate_flow()
            if not valid:
                return False, f"Flow validation failed: {error}"
            contract_ok, contract_error = await self.validate_flow_contract(flow)
            if not contract_ok:
                return False, f"Flow contract validation failed: {contract_error}"

            # Create executor
            self._current_executor = FlowExecutor(
                flow=flow,
                executors=self._executors,
                on_event=self._ws_manager.create_event_callback(),
            )

            # Start execution task
            self._current_task = asyncio.create_task(self._run_flow())
            initial_state = next((state for state in flow.states if state.name == flow.initial_state), None)
            if initial_state is None and flow.states:
                initial_state = flow.states[0]
            first_step_skill = initial_state.steps[0].skill if initial_state and initial_state.steps else None
            logger.info(
                "Started flow: %s (initial_state=%s, first_skill=%s)",
                flow.id,
                flow.initial_state,
                first_step_skill,
            )
            return True, f"Flow '{flow.id}' started"

    async def _run_flow(self) -> None:
        """Execute the flow and store result."""
        if self._current_executor is None:
            return

        try:
            self._last_result = await self._current_executor.execute()
        except Exception as e:
            logger.exception(f"Flow execution error: {e}")
            self._last_result = FlowExecutionResult(
                flow_id=self._current_executor._flow.id,
                status=FlowExecutionStatus.ERROR,
                error_message=str(e),
            )
        finally:
            async with self._lock:
                self._current_executor = None
                self._current_task = None

    async def abort_flow(self) -> tuple[bool, str]:
        """
        Abort the currently running flow.

        Returns:
            Tuple of (aborted, message).
        """
        async with self._lock:
            if not self._is_running_locked():
                return False, "No flow is currently running"

            if self._current_executor:
                self._current_executor.request_abort()
                logger.info("Abort requested")
                return True, "Abort requested"

            return False, "No executor to abort"

    async def finish_flow(self) -> tuple[bool, str]:
        """
        Request graceful finish — complete current loop cycle then stop.

        Returns:
            Tuple of (success, message).
        """
        async with self._lock:
            if not self._is_running_locked():
                return False, "No flow is currently running"

            if self._current_executor:
                self._current_executor.request_finish()
                logger.info("Finish requested")
                return True, "Finish requested — flow will stop after current cycle"

            return False, "No executor to finish"

    async def pause_flow(self) -> tuple[bool, str]:
        """
        Pause the currently running flow.

        Returns:
            Tuple of (paused, message).
        """
        async with self._lock:
            if not self._is_running_locked():
                return False, "No flow is currently running"

            if self._current_executor:
                if self._current_executor.is_paused():
                    return False, "Flow is already paused"
                self._current_executor.request_pause()
                logger.info("Pause requested")
                return True, "Flow paused"

            return False, "No executor to pause"

    async def resume_flow(self) -> tuple[bool, str]:
        """
        Resume a paused flow.

        Returns:
            Tuple of (resumed, message).
        """
        async with self._lock:
            if not self._is_running_locked():
                return False, "No flow is currently running"

            if self._current_executor:
                if not self._current_executor.is_paused():
                    return False, "Flow is not paused"
                self._current_executor.request_resume()
                logger.info("Resume requested")
                return True, "Flow resumed"

            return False, "No executor to resume"

    def _is_running_locked(self) -> bool:
        """Check if a flow is running (must hold lock)."""
        return (
            self._current_task is not None
            and not self._current_task.done()
        )

    # --- Status ---

    def get_status(self) -> FlowStatusResponse:
        """Get current execution status."""
        if self._current_executor is not None and self._current_task is not None:
            if not self._current_task.done():
                status, state, step = self._current_executor.get_status()
                return FlowStatusResponse(
                    status=status,
                    flow_id=self._current_executor._flow.id,
                    current_state=state,
                    current_step=step,
                )

        # Not running - return last result status or idle
        if self._last_result is not None:
            return FlowStatusResponse(
                status=self._last_result.status,
                flow_id=self._last_result.flow_id,
                error_message=self._last_result.error_message,
            )

        return FlowStatusResponse(status=FlowExecutionStatus.IDLE)

    def get_last_result(self) -> Optional[FlowExecutionResult]:
        """Get the result of the last flow execution."""
        return self._last_result

    def is_running(self) -> bool:
        """Check if a flow is currently running."""
        return (
            self._current_task is not None
            and not self._current_task.done()
        )
