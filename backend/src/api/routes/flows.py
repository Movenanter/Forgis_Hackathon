"""REST endpoints for flow management."""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

from fastapi import APIRouter, HTTPException, status
from pydantic import AliasChoices, BaseModel, Field

from flow import FlowSchema, FlowStatusResponse, StateSchema, StepSchema, TransitionSchema

router = APIRouter(prefix="/api/flows", tags=["flows"])

# FlowManager will be injected via app state
_flow_manager = None


def set_flow_manager(manager) -> None:
    """Set the flow manager instance (called during app initialization)."""
    global _flow_manager
    _flow_manager = manager


def get_manager():
    """Get the flow manager, raising if not initialized."""
    if _flow_manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Flow manager not initialized",
        )
    return _flow_manager


# --- Request/Response Models ---


class FlowListResponse(BaseModel):
    """Response for listing flows."""

    flows: list[str]


class FlowCreateResponse(BaseModel):
    """Response for creating/updating a flow."""

    success: bool
    message: str
    flow_id: Optional[str] = None


class FlowStartResponse(BaseModel):
    """Response for starting a flow."""

    success: bool
    message: str


class FlowAbortResponse(BaseModel):
    """Response for aborting a flow."""

    success: bool
    message: str


class FlowGenerateRequest(BaseModel):
    """Request for generating a flow from prompt."""

    prompt: str
    flow_id: Optional[str] = None


class FlowStep(BaseModel):
    """Step within a state (aligned with backend naming)."""

    id: str
    skill: str
    executor: str
    params: Optional[dict[str, Any]] = None


class FlowNode(BaseModel):
    """Node in the frontend flow format (aligned with backend naming)."""

    id: str
    type: str  # "state", "start", "end"
    label: str
    steps: Optional[list[FlowStep]] = None  # For state nodes
    position: dict[str, float]
    style: Optional[dict[str, Any]] = None  # For sizing


class FlowEdge(BaseModel):
    """Edge in the frontend flow format."""

    id: str
    source: str
    target: str
    type: str = "transitionEdge"
    data: Optional[dict[str, Any]] = None


class FlowGenerateResponse(BaseModel):
    """Response with frontend-compatible flow format."""

    id: str
    name: str
    loop: bool = False
    nodes: list[FlowNode]
    edges: list[FlowEdge]
    active_start_node_id: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("active_start_node_id", "activeStartNodeId"),
        serialization_alias="activeStartNodeId",
    )
    active_end_node_id: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("active_end_node_id", "activeEndNodeId"),
        serialization_alias="activeEndNodeId",
    )


class FlowStartRequest(BaseModel):
    """Optional request body for starting a flow with frontend overrides."""

    flow: Optional[FlowGenerateResponse] = None
    expected_first_skills: Optional[list[str]] = None
    debug_gripper_only: bool = False


def _extract_first_skill_from_frontend(flow: FlowGenerateResponse) -> Optional[str]:
    state_nodes = [node for node in flow.nodes if node.type == "state"]
    state_ids = {node.id for node in state_nodes}
    if not state_nodes:
        return None

    start_node_id = flow.active_start_node_id or "start"
    initial_edges = [
        edge
        for edge in flow.edges
        if edge.source == start_node_id and edge.target in state_ids
    ]
    initial_state_id = initial_edges[0].target if initial_edges else state_nodes[0].id
    initial_state = next((node for node in state_nodes if node.id == initial_state_id), None)
    if initial_state is None or not initial_state.steps:
        return None
    return initial_state.steps[0].skill


def _extract_first_skill_from_backend(flow: FlowSchema) -> Optional[str]:
    initial_state = next((state for state in flow.states if state.name == flow.initial_state), None)
    if initial_state is None:
        initial_state = flow.states[0] if flow.states else None
    if initial_state is None or not initial_state.steps:
        return None
    return initial_state.steps[0].skill


def convert_backend_to_frontend(flow: FlowSchema) -> FlowGenerateResponse:
    """
    Convert backend flow format to frontend node/edge format.

    Backend: states with steps, transitions between states
    Frontend: start node, state nodes (containing steps), end node, edges

    Uses actual transitions from the flow definition.
    """
    nodes: list[FlowNode] = []
    edges: list[FlowEdge] = []

    # Positions are set to (0,0) — the frontend's layoutFlow() computes real positions.

    # Add start node
    start_node_id = "start"
    nodes.append(FlowNode(
        id=start_node_id,
        type="start",
        label="Start",
        position={"x": 0, "y": 0},
    ))

    # Convert each state to a node with steps inside
    for state in flow.states:
        node_id = state.name

        steps = [
            FlowStep(
                id=step.id,
                skill=step.skill,
                executor=step.executor,
                params=step.params,
            )
            for step in state.steps
        ]

        nodes.append(FlowNode(
            id=node_id,
            type="state",
            label=state.name,
            steps=steps,
            position={"x": 0, "y": 0},
        ))

    # Add end node
    end_node_id = "end"
    nodes.append(FlowNode(
        id=end_node_id,
        type="end",
        label="End",
        position={"x": 0, "y": 0},
    ))

    # Edge from start to initial state
    edges.append(FlowEdge(
        id=f"e_{start_node_id}_{flow.initial_state}",
        source=start_node_id,
        target=flow.initial_state,
    ))

    # Convert actual transitions to edges
    for i, t in enumerate(flow.transitions):
        edge_data: dict[str, Any] = {"transitionType": t.type}
        if t.condition:
            edge_data["condition"] = t.condition

        edges.append(FlowEdge(
            id=f"e_{t.from_state}_{t.to_state}_{i}",
            source=t.from_state,
            target=t.to_state,
            data=edge_data,
        ))

    # Find terminal states (no outgoing transitions)
    states_with_outgoing = {t.from_state for t in flow.transitions}
    terminal_states = [s.name for s in flow.states if s.name not in states_with_outgoing]

    # Add loop-back and/or end edges for terminal states
    for state_name in terminal_states:
        if flow.loop:
            edges.append(FlowEdge(
                id=f"e_loop_{state_name}_{flow.initial_state}",
                source=state_name,
                target=flow.initial_state,
                data={"isLoop": True},
            ))
        edges.append(FlowEdge(
            id=f"e_{state_name}_{end_node_id}",
            source=state_name,
            target=end_node_id,
        ))

    return FlowGenerateResponse(
        id=flow.id,
        name=flow.name,
        loop=flow.loop,
        nodes=nodes,
        edges=edges,
        active_start_node_id=start_node_id,
        active_end_node_id=end_node_id,
    )


def convert_frontend_to_backend(
    frontend_flow: FlowGenerateResponse,
    *,
    flow_id: str,
    fallback_name: Optional[str] = None,
    fallback_variables: Optional[dict[str, Any]] = None,
) -> FlowSchema:
    """
    Convert frontend graph format into backend FlowSchema.

    This enables executing temporary/edited graphs exactly as represented in UI.
    """
    state_nodes = [node for node in frontend_flow.nodes if node.type == "state"]
    state_ids = {node.id for node in state_nodes}

    if not state_nodes:
        raise ValueError("Flow must contain at least one state node")

    start_edges = [
        edge
        for edge in frontend_flow.edges
        if edge.source == (frontend_flow.active_start_node_id or "start")
        and edge.target in state_ids
    ]
    initial_state = start_edges[0].target if start_edges else state_nodes[0].id
    active_end_id = frontend_flow.active_end_node_id or "end"
    terminal_sources = {
        edge.source
        for edge in frontend_flow.edges
        if edge.source in state_ids and edge.target == active_end_id
    }

    states: list[StateSchema] = []
    for node in state_nodes:
        steps = [
            StepSchema(
                id=step.id,
                skill=step.skill,
                executor=step.executor,
                params=step.params or {},
            )
            for step in (node.steps or [])
        ]
        states.append(StateSchema(name=node.id, steps=steps))

    transitions: list[TransitionSchema] = []
    for edge in frontend_flow.edges:
        if edge.source in terminal_sources:
            continue
        if edge.source not in state_ids or edge.target not in state_ids:
            continue
        transition_type = (
            "conditional"
            if isinstance(edge.data, dict) and edge.data.get("transitionType") == "conditional"
            else "sequential"
        )
        condition = edge.data.get("condition") if isinstance(edge.data, dict) else None
        transitions.append(
            TransitionSchema(
                type=transition_type,
                from_state=edge.source,
                to_state=edge.target,
                condition=condition if isinstance(condition, str) else None,
            )
        )

    return FlowSchema(
        id=flow_id,
        name=frontend_flow.name or fallback_name or flow_id,
        initial_state=initial_state,
        loop=bool(frontend_flow.loop),
        variables=fallback_variables or {},
        states=states,
        transitions=transitions,
    )


# --- Endpoints ---


@router.get("", response_model=FlowListResponse)
async def list_flows():
    """List all available flows."""
    manager = get_manager()
    return FlowListResponse(flows=manager.list_flows())


@router.get("/status", response_model=FlowStatusResponse)
async def get_status():
    """Get current execution status."""
    manager = get_manager()
    return manager.get_status()


@router.get("/{flow_id}", response_model=FlowSchema)
async def get_flow(flow_id: str):
    """Get a flow definition by ID."""
    manager = get_manager()
    flow = manager.get_flow(flow_id)
    if flow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flow '{flow_id}' not found",
        )
    return flow


@router.get("/{flow_id}/graph", response_model=FlowGenerateResponse)
async def get_flow_graph(flow_id: str):
    """Get a flow converted to frontend node/edge graph format."""
    manager = get_manager()
    flow = manager.get_flow(flow_id)
    if flow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flow '{flow_id}' not found",
        )
    return convert_backend_to_frontend(flow)


@router.post("", response_model=FlowCreateResponse)
async def create_flow(flow: FlowSchema):
    """Create or update a flow."""
    manager = get_manager()
    contract_ok, contract_error = await manager.validate_flow_contract(flow)
    if not contract_ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=contract_error or "Flow contract validation failed",
        )
    success, error = manager.save_flow(flow)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error or "Failed to save flow",
        )
    return FlowCreateResponse(
        success=True,
        message=f"Flow '{flow.id}' saved",
        flow_id=flow.id,
    )


@router.delete("/{flow_id}")
async def delete_flow(flow_id: str):
    """Delete a flow."""
    manager = get_manager()
    if not manager.delete_flow(flow_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flow '{flow_id}' not found",
        )
    return {"success": True, "message": f"Flow '{flow_id}' deleted"}


@router.post("/{flow_id}/start", response_model=FlowStartResponse)
async def start_flow(flow_id: str, request: Optional[FlowStartRequest] = None):
    """Start executing a flow."""
    manager = get_manager()
    if request and request.flow:
        base_flow = manager.get_flow(flow_id)
        if base_flow is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Flow '{flow_id}' not found",
            )
        frontend_first_skill = _extract_first_skill_from_frontend(request.flow)
        if request.flow.id and request.flow.id != flow_id:
            logger.warning(
                "Flow start id mismatch: path flow_id=%s, request.flow.id=%s, request.flow.name=%s",
                flow_id,
                request.flow.id,
                request.flow.name,
            )

        try:
            runtime_flow = convert_frontend_to_backend(
                request.flow,
                flow_id=flow_id,
                fallback_name=base_flow.name,
                fallback_variables=base_flow.variables,
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid frontend flow payload: {e}",
            ) from e
        runtime_first_skill = _extract_first_skill_from_backend(runtime_flow)
        expected_first_skills = request.expected_first_skills
        if request.debug_gripper_only and not expected_first_skills:
            expected_first_skills = ["gripper_init", "gripper_move_to", "gripper_grip_in"]
        if expected_first_skills:
            expected_set = {skill for skill in expected_first_skills if skill}
            if runtime_first_skill not in expected_set:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Flow start guardrail failed: first executable skill "
                        f"'{runtime_first_skill}' does not match expected first skills "
                        f"{sorted(expected_set)}"
                    ),
                )
        logger.info(
            "Starting runtime flow: path flow_id=%s, request.flow.id=%s, request_first_skill=%s, runtime_first_skill=%s",
            flow_id,
            request.flow.id,
            frontend_first_skill,
            runtime_first_skill,
        )
        success, message = await manager.start_flow_definition(runtime_flow)
    else:
        success, message = await manager.start_flow(flow_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT
            if "already running" in message.lower()
            else status.HTTP_400_BAD_REQUEST,
            detail=message,
        )
    return FlowStartResponse(success=True, message=message)


@router.post("/abort", response_model=FlowAbortResponse)
async def abort_flow():
    """Abort the currently running flow."""
    manager = get_manager()
    success, message = await manager.abort_flow()
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )
    return FlowAbortResponse(success=True, message=message)


class FlowFinishResponse(BaseModel):
    """Response for finishing a flow."""

    success: bool
    message: str


class FlowPauseResponse(BaseModel):
    """Response for pausing a flow."""

    success: bool
    message: str


class FlowResumeResponse(BaseModel):
    """Response for resuming a flow."""

    success: bool
    message: str


@router.post("/finish", response_model=FlowFinishResponse)
async def finish_flow():
    """Request graceful finish — complete current loop cycle then stop."""
    manager = get_manager()
    success, message = await manager.finish_flow()
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )
    return FlowFinishResponse(success=True, message=message)


@router.post("/pause", response_model=FlowPauseResponse)
async def pause_flow():
    """Pause the currently running flow."""
    manager = get_manager()
    success, message = await manager.pause_flow()
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )
    return FlowPauseResponse(success=True, message=message)


@router.post("/resume", response_model=FlowResumeResponse)
async def resume_flow():
    """Resume a paused flow."""
    manager = get_manager()
    success, message = await manager.resume_flow()
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )
    return FlowResumeResponse(success=True, message=message)


# Default flow loaded when no AI generation is implemented.
# Hackathon challenge: replace this endpoint with real LLM-based flow generation.
_DEFAULT_FLOW_ID = "abb_test_move_flow"
_AVAILABLE_GENERATED_FLOWS = {
    "abb_test_move_flow",
    "abb_right_move_flow",
    "abb_left_move_flow",
    "abb_gripper_skill_test_flow",
}


@router.post("/generate", response_model=FlowGenerateResponse)
async def generate_flow(request: FlowGenerateRequest):
    """
    Load and return the default flow definition.

    TODO (hackathon): Implement AI-based flow generation from the natural
    language prompt in `request.prompt`. The response must conform to
    FlowGenerateResponse (nodes + edges in frontend format).
    """
    logger.debug("generate_flow called with prompt: %r", request.prompt)
    manager = get_manager()

    selected_flow_id = request.flow_id or _DEFAULT_FLOW_ID
    if selected_flow_id not in _AVAILABLE_GENERATED_FLOWS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported flow_id '{selected_flow_id}'. "
                f"Supported values: {sorted(_AVAILABLE_GENERATED_FLOWS)}"
            ),
        )

    flow = manager.get_flow(selected_flow_id)
    if flow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Flow '{selected_flow_id}' not found",
        )

    return convert_backend_to_frontend(flow)
