import { useCallback, useEffect, useRef, useState } from "react";
import {
  startFlow as apiStartFlow,
  abortFlow as apiAbortFlow,
  pauseFlow as apiPauseFlow,
  resumeFlow as apiResumeFlow,
  finishFlow as apiFinishFlow,
} from "@/api/flowApi";
import { createFlowSocket } from "@/api/flowSocket";
import { findStateForStep } from "@/services/flowTransformService";
import type {
  Flow,
  FlowExecStatus,
  NodeExecState,
  ServerMessage,
  StepExecState,
} from "@/types";

export interface StepEvent {
  stepId: string;
  skill: string;
  status: "success" | "failure";
  result?: Record<string, unknown>;
  error?: string;
}

export function useFlowExecution(
  flow: Flow | null,
  executionFlowId?: string,
  onStepEvent?: (event: StepEvent) => void,
) {
  const [flowStatus, setFlowStatus] = useState<FlowExecStatus>("idle");
  const [nodeStates, setNodeStates] = useState<Record<string, NodeExecState>>({});
  const [finishing, setFinishing] = useState(false);

  const socketRef = useRef<{ close: () => void } | null>(null);
  const handleMessageRef = useRef<(msg: ServerMessage) => void>(() => {});
  const onStepEventRef = useRef(onStepEvent);
  onStepEventRef.current = onStepEvent;
  const stepSkillByIdRef = useRef<Record<string, string>>({});

  // ── WebSocket Event Handling ────────────────────────────────

  const handleMessage = useCallback(
    (msg: ServerMessage) => {
      switch (msg.type) {
        case "connected":
          break;

        case "flow_started":
          setFlowStatus("running");
          break;

        case "flow_completed":
          setFlowStatus("completed");
          setFinishing(false);
          break;

        case "flow_aborted":
          setFlowStatus("idle");
          setFinishing(false);
          break;

        case "flow_paused":
          setFlowStatus("paused");
          break;

        case "flow_resumed":
          setFlowStatus("running");
          break;

        case "flow_error":
          setFlowStatus("error");
          console.error("[ws] Flow error:", msg.error);
          break;

        case "loop_restart":
          if (flow) {
            const reset: Record<string, NodeExecState> = {};
            for (const node of flow.nodes) {
              reset[node.id] = { status: "idle", stepStates: {} };
            }
            setNodeStates(reset);
          }
          break;

        case "state_entered":
          setNodeStates((prev) => ({
            ...prev,
            [msg.state]: {
              ...prev[msg.state],
              status: "running",
            },
          }));
          break;

        case "state_completed":
          setNodeStates((prev) => ({
            ...prev,
            [msg.state]: {
              ...prev[msg.state],
              status: "success",
            },
          }));
          break;

        case "waiting_condition":
          break;

        case "step_started": {
          if (!flow) break;
          stepSkillByIdRef.current[msg.step_id] = msg.skill;
          const stateId = findStateForStep(flow, msg.step_id);
          if (stateId) {
            setNodeStates((prev) => {
              const nodeState = prev[stateId] || { status: "running", stepStates: {} };
              const stepStates: Record<string, StepExecState> = {
                ...(nodeState.stepStates || {}),
                [msg.step_id]: { status: "running" },
              };
              return {
                ...prev,
                [stateId]: {
                  ...nodeState,
                  status: "running",
                  currentStep: msg.step_id,
                  stepStates,
                },
              };
            });
          }
          break;
        }

        case "step_completed": {
          if (!flow) break;
          const stateId = findStateForStep(flow, msg.step_id);
          if (stateId) {
            setNodeStates((prev) => {
              const nodeState = prev[stateId] || { status: "running", stepStates: {} };
              const stepStates: Record<string, StepExecState> = {
                ...(nodeState.stepStates || {}),
                [msg.step_id]: { status: "success", retries: msg.retries, result: msg.result },
              };
              return {
                ...prev,
                [stateId]: {
                  ...nodeState,
                  stepStates,
                },
              };
            });
          }
          onStepEventRef.current?.({
            stepId: msg.step_id,
            skill: stepSkillByIdRef.current[msg.step_id] ?? "unknown",
            status: "success",
            result: msg.result,
          });
          break;
        }

        case "step_error": {
          if (!flow) break;
          const stateId = findStateForStep(flow, msg.step_id);
          if (stateId) {
            setNodeStates((prev) => {
              const nodeState = prev[stateId] || { status: "running", stepStates: {} };
              const stepStates: Record<string, StepExecState> = {
                ...(nodeState.stepStates || {}),
                [msg.step_id]: { status: "failure", error: msg.error },
              };
              return {
                ...prev,
                [stateId]: {
                  ...nodeState,
                  status: "failure",
                  stepStates,
                },
              };
            });
          }
          onStepEventRef.current?.({
            stepId: msg.step_id,
            skill: stepSkillByIdRef.current[msg.step_id] ?? "unknown",
            status: "failure",
            error: msg.error,
          });
          break;
        }

        case "step_retry":
          break;

        case "step_skipped":
          onStepEventRef.current?.({
            stepId: msg.step_id,
            skill: stepSkillByIdRef.current[msg.step_id] ?? "unknown",
            status: "failure",
            error: msg.error,
          });
          break;

      }
    },
    [flow]
  );

  // Keep ref updated with latest handleMessage to avoid stale closures in WebSocket
  useEffect(() => {
    handleMessageRef.current = handleMessage;
  }, [handleMessage]);

  // ── WebSocket connection ────────────────────────────────────

  const connectWebSocket = useCallback(async () => {
    if (socketRef.current) return;
    socketRef.current = await createFlowSocket(
      (msg) => handleMessageRef.current(msg),
      () => { socketRef.current = null; }
    );
  }, []);

  const disconnectWebSocket = useCallback(() => {
    socketRef.current?.close();
    socketRef.current = null;
  }, []);

  // ── Reset execution state when a new flow is generated ──────

  useEffect(() => {
    socketRef.current?.close();
    socketRef.current = null;
    stepSkillByIdRef.current = {};

    if (flow) {
      const initial: Record<string, NodeExecState> = {};
      for (const node of flow.nodes) {
        initial[node.id] = { status: "idle", stepStates: {} };
      }
      setNodeStates(initial);
    } else {
      setNodeStates({});
    }
    setFlowStatus("idle");
  }, [flow]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      disconnectWebSocket();
    };
  }, [disconnectWebSocket]);

  // ── Flow control functions ──────────────────────────────────

  const startFlow = useCallback(async () => {
    if (!flow) return;
    stepSkillByIdRef.current = {};

    const initial: Record<string, NodeExecState> = {};
    for (const node of flow.nodes) {
      initial[node.id] = { status: "idle", stepStates: {} };
    }
    setNodeStates(initial);
    setFinishing(false);

    const allSkills = flow.nodes
      .filter((node) => node.type === "state")
      .flatMap((node) => node.steps ?? [])
      .map((step) => step.skill);
    const gripperSkillSet = new Set(["gripper_init", "gripper_move_to", "gripper_grip_in"]);
    const gripperOnlyFlow = allSkills.length > 0 && allSkills.every((skill) => gripperSkillSet.has(skill));

    await connectWebSocket();
    await apiStartFlow(flow, executionFlowId, {
      expectedFirstSkills: gripperOnlyFlow ? Array.from(gripperSkillSet) : undefined,
      debugGripperOnly: gripperOnlyFlow,
    });
  }, [flow, connectWebSocket, executionFlowId]);

  const pauseFlow = useCallback(async () => {
    try {
      await apiPauseFlow();
    } catch (err) {
      console.error("Failed to pause flow:", err);
    }
  }, []);

  const resumeFlow = useCallback(async () => {
    try {
      await apiResumeFlow();
    } catch (err) {
      console.error("Failed to resume flow:", err);
    }
  }, []);

  const abortFlow = useCallback(async () => {
    try {
      await apiAbortFlow();
    } catch (err) {
      console.error("Failed to abort flow:", err);
    }
    setFlowStatus("idle");
  }, []);

  const finishFlow = useCallback(async () => {
    setFinishing(true);
    try {
      await apiFinishFlow();
    } catch (err) {
      console.error("Failed to finish flow:", err);
    }
  }, []);

  const resetFlow = useCallback(async () => {
    setFinishing(false);
    disconnectWebSocket();
    stepSkillByIdRef.current = {};

    if (flow) {
      const initial: Record<string, NodeExecState> = {};
      for (const node of flow.nodes) {
        initial[node.id] = { status: "idle", stepStates: {} };
      }
      setNodeStates(initial);
    }
    setFlowStatus("idle");
  }, [disconnectWebSocket, flow]);

  return {
    flowStatus,
    nodeStates,
    finishing,
    startFlow,
    pauseFlow,
    resumeFlow,
    abortFlow,
    finishFlow,
    resetFlow,
    ensureSocketConnected: connectWebSocket,
    disconnectSocket: disconnectWebSocket,
  };
}
