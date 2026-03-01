import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  deleteFlow,
  generateFlow,
  getFlow,
  listFlows,
  saveFlow,
  type BackendFlowSchema,
} from "@/api/flowApi";
import { layoutFlow } from "@/services/flowLayoutService";
import { canonicalizeSkillName } from "@/services/skillSchemaService";
import type {
  ChatMessage,
  Flow,
  FlowListItem,
  FlowSelectionId,
  FlowSelectionSource,
  FlowSource,
  NodeCreatorState,
} from "@/types";

const EXECUTOR_MAP: Record<string, string> = {
  robot_action: "robot",
  sensors: "io_robot",
};

type TemporaryFlowEntry = {
  flow: Flow;
  baseFlowId: string;
};

function normalizeFlowSkills(flow: Flow): Flow {
  return {
    ...flow,
    nodes: flow.nodes.map((node) => ({
      ...node,
      steps: node.steps?.map((step) => ({
        ...step,
        skill: canonicalizeSkillName(step.skill),
      })),
    })),
  };
}

function sanitizeParamValue(value: unknown): unknown {
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : undefined;
  }
  if (Array.isArray(value)) {
    return value
      .map((entry) => sanitizeParamValue(entry))
      .filter((entry) => entry !== undefined);
  }
  if (value && typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>)
      .map(([k, v]) => [k, sanitizeParamValue(v)] as const)
      .filter(([, v]) => v !== undefined);
    return Object.fromEntries(entries);
  }
  return value;
}

function sanitizeParams(params: Record<string, unknown>): Record<string, unknown> {
  const entries = Object.entries(params)
    .map(([k, v]) => [k, sanitizeParamValue(v)] as const)
    .filter(([, v]) => v !== undefined);
  return Object.fromEntries(entries);
}

function sanitizeFlowId(value: string): string {
  return (
    value
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9_\-\s]/g, "")
      .replace(/\s+/g, "_")
      .replace(/_+/g, "_")
      .replace(/^_+|_+$/g, "") || `custom_${Date.now()}`
  );
}

function createEdgeId(source: string, target: string): string {
  return `edge_${source}_${target}_${crypto.randomUUID().slice(0, 6)}`;
}

function createEmptyTemporaryFlow(tempId: string): Flow {
  return {
    id: tempId,
    name: "Untitled Temporary Flow",
    loop: false,
    manualLayout: false,
    nodes: [
      { id: "start", type: "start", label: "Start", position: { x: 0, y: 0 } },
      { id: "end", type: "end", label: "End", position: { x: 0, y: 160 } },
    ],
    edges: [],
  };
}

function getNextManualPosition(flow: Flow, yGap = 220): { x: number; y: number } {
  if (!flow.nodes.length) return { x: 0, y: 0 };
  const anchor = flow.nodes.reduce((max, node) => (node.position.y > max.position.y ? node : max), flow.nodes[0]);
  return { x: anchor.position.x, y: anchor.position.y + yGap };
}

function remapBoundaryNodeId(edges: Flow["edges"], oldId: string, newId: string): Flow["edges"] {
  return edges.map((edge) => ({
    ...edge,
    source: edge.source === oldId ? newId : edge.source,
    target: edge.target === oldId ? newId : edge.target,
  }));
}

function dedupeEdges(edges: Flow["edges"]): Flow["edges"] {
  const byId = new Set<string>();
  const byTopology = new Set<string>();
  const result: Flow["edges"] = [];

  for (const edge of edges) {
    const topologyKey = `${edge.source}->${edge.target}:${JSON.stringify(edge.data ?? {})}`;
    if (byTopology.has(topologyKey)) continue;
    byTopology.add(topologyKey);

    let nextId = edge.id;
    if (byId.has(nextId)) {
      nextId = createEdgeId(edge.source, edge.target);
    }
    byId.add(nextId);
    result.push({ ...edge, id: nextId });
  }

  return result;
}

function normalizeBoundaryNodes(flow: Flow): Flow {
  const startNodes = flow.nodes.filter((n) => n.type === "start");
  const endNodes = flow.nodes.filter((n) => n.type === "end");

  const canonicalStart = startNodes.find((n) => n.id === "start") ?? startNodes[0];
  const canonicalEnd = endNodes.find((n) => n.id === "end") ?? endNodes[0];

  let nodes = [...flow.nodes];
  let edges = [...flow.edges];

  const stateNodes = nodes.filter((n) => n.type === "state");
  const fallbackStartPosition = stateNodes.length
    ? { x: stateNodes[0].position.x, y: stateNodes[0].position.y - 160 }
    : { x: 0, y: 0 };
  const fallbackEndPosition = stateNodes.length
    ? {
        x: stateNodes[stateNodes.length - 1].position.x,
        y: stateNodes[stateNodes.length - 1].position.y + 220,
      }
    : { x: 0, y: 160 };

  if (!canonicalStart) {
    nodes.push({ id: "start", type: "start", label: "Start", position: fallbackStartPosition });
  } else if (canonicalStart.id !== "start") {
    edges = remapBoundaryNodeId(edges, canonicalStart.id, "start");
    nodes = nodes.map((node) =>
      node.id === canonicalStart.id ? { ...node, id: "start", label: "Start" } : node,
    );
  } else {
    nodes = nodes.map((node) => (node.id === "start" ? { ...node, label: "Start" } : node));
  }

  if (!canonicalEnd) {
    nodes.push({ id: "end", type: "end", label: "End", position: fallbackEndPosition });
  } else if (canonicalEnd.id !== "end") {
    edges = remapBoundaryNodeId(edges, canonicalEnd.id, "end");
    nodes = nodes.map((node) =>
      node.id === canonicalEnd.id ? { ...node, id: "end", label: "End" } : node,
    );
  } else {
    nodes = nodes.map((node) => (node.id === "end" ? { ...node, label: "End" } : node));
  }

  const startExtras = nodes.filter((n) => n.type === "start" && n.id !== "start").map((n) => n.id);
  for (const id of startExtras) {
    edges = remapBoundaryNodeId(edges, id, "start");
  }
  const endExtras = nodes.filter((n) => n.type === "end" && n.id !== "end").map((n) => n.id);
  for (const id of endExtras) {
    edges = remapBoundaryNodeId(edges, id, "end");
  }

  nodes = nodes.filter((n) => (n.type !== "start" || n.id === "start") && (n.type !== "end" || n.id === "end"));
  edges = dedupeEdges(edges);

  return { ...flow, nodes, edges };
}

function validateActiveBoundaries(flow: Flow): string | null {
  const normalized = normalizeBoundaryNodes(flow);
  const startNode = normalized.nodes.find((n) => n.id === "start" && n.type === "start");
  const endNode = normalized.nodes.find((n) => n.id === "end" && n.type === "end");
  const stateNodes = normalized.nodes.filter((n) => n.type === "state");
  if (!stateNodes.length) return "Flow must contain at least one state node.";

  if (!startNode) return "Flow must contain exactly one Start block.";
  if (!endNode) return "Flow must contain exactly one End block.";

  const stateIds = new Set(stateNodes.map((n) => n.id));
  const initialStates = normalized.edges
    .filter((e) => e.source === startNode.id && stateIds.has(e.target))
    .map((e) => e.target);
  if (!initialStates.length) return "Start block must connect to at least one state node.";

  const adjacency = new Map<string, string[]>();
  for (const edge of normalized.edges) {
    if (!stateIds.has(edge.source) || !stateIds.has(edge.target)) continue;
    const next = adjacency.get(edge.source) ?? [];
    next.push(edge.target);
    adjacency.set(edge.source, next);
  }

  const reachableStates = new Set<string>();
  const queue = [...initialStates];
  while (queue.length) {
    const current = queue.shift();
    if (!current || reachableStates.has(current)) continue;
    reachableStates.add(current);
    for (const next of adjacency.get(current) ?? []) {
      if (!reachableStates.has(next)) queue.push(next);
    }
  }

  const reachesEnd = normalized.edges.some(
    (e) => stateIds.has(e.source) && reachableStates.has(e.source) && e.target === endNode.id,
  );
  if (!reachesEnd) return "At least one reachable state must connect to the End block.";

  return null;
}

function insertStateBeforeEnd(
  flow: Flow,
  label: string,
  skill: string,
  executor: string,
  params: Record<string, unknown> = {},
  manualLayout = false,
): Flow {
  const normalizedFlow = normalizeBoundaryNodes(flow);
  const nodeId = `node_${crypto.randomUUID().slice(0, 8)}`;
  const newNode = {
    id: nodeId,
    type: "state",
    label,
    position: manualLayout ? getNextManualPosition(flow) : { x: 0, y: 0 },
    steps: [
      {
        id: `${nodeId}_step0`,
        skill,
        executor,
        params,
      },
    ],
  };

  const endNodeId = "end";
  let newEdges = [...normalizedFlow.edges];

  if (endNodeId) {
    let edgeToEndIdx = -1;
    for (let i = newEdges.length - 1; i >= 0; i--) {
      if (newEdges[i].target === endNodeId) {
        edgeToEndIdx = i;
        break;
      }
    }

    if (edgeToEndIdx !== -1) {
      const oldEdge = newEdges[edgeToEndIdx];
      newEdges[edgeToEndIdx] = { ...oldEdge, target: nodeId };
      newEdges.push({
        id: `edge_${nodeId}_${endNodeId}`,
        source: nodeId,
        target: endNodeId,
      });
    } else {
      newEdges.push({
        id: `edge_${nodeId}_${endNodeId}`,
        source: nodeId,
        target: endNodeId,
      });
    }
  }

  const hasStartOutgoing = newEdges.some((e) => e.source === "start");
  if (!hasStartOutgoing) {
    newEdges.push({
      id: `edge_start_${nodeId}`,
      source: "start",
      target: nodeId,
    });
  }

  const nextFlow = {
    ...normalizedFlow,
    manualLayout: normalizedFlow.manualLayout || manualLayout,
    nodes: [...normalizedFlow.nodes, newNode],
    edges: newEdges,
  };
  return manualLayout
    ? normalizeBoundaryNodes(nextFlow)
    : normalizeBoundaryNodes(layoutFlow(normalizeBoundaryNodes(nextFlow)));
}

function insertBoundaryNode(flow: Flow, boundaryType: "start" | "end", manualLayout = false): Flow {
  void boundaryType;
  void manualLayout;
  // Single-boundary model: start/end blocks are fixed and unique.
  return normalizeBoundaryNodes(flow);
}

function toBackendFlowSchema(flow: Flow, overrideId?: string, overrideName?: string): BackendFlowSchema {
  const normalizedFlow = normalizeBoundaryNodes(flow);
  const stateNodes = normalizedFlow.nodes.filter((n) => n.type === "state");
  const stateIds = new Set(stateNodes.map((n) => n.id));

  const startEdge = normalizedFlow.edges.find((e) => e.source === "start" && stateIds.has(e.target));
  const initialState = startEdge?.target ?? stateNodes[0]?.id ?? "state_1";
  const terminalSources = new Set(
    normalizedFlow.edges.filter((e) => stateIds.has(e.source) && e.target === "end").map((e) => e.source),
  );

  const transitions = normalizedFlow.edges
    .filter(
      (e) => stateIds.has(e.source) && stateIds.has(e.target) && !terminalSources.has(e.source),
    )
    .map((e) => ({
      type: (e.data?.transitionType === "conditional" ? "conditional" : "sequential") as
        | "sequential"
        | "conditional",
      from_state: e.source,
      to_state: e.target,
      condition: typeof e.data?.condition === "string" ? e.data.condition : null,
    }));

  const states = stateNodes.map((n) => ({
    name: n.id,
    steps: (n.steps ?? []).map((s) => ({
      id: s.id,
      skill: canonicalizeSkillName(s.skill),
      executor: (s.executor as "robot" | "io_robot" | "io_machine") ?? "robot",
      params: sanitizeParams(s.params ?? {}),
      store_result: s.store_result ?? null,
      error_handling: s.error_handling ?? undefined,
      timeout_ms: s.timeout_ms ?? undefined,
    })),
  }));

  return {
    id: overrideId ?? flow.id,
    name: overrideName ?? flow.name,
    initial_state: initialState,
    loop: !!flow.loop,
    variables: {},
    states,
    transitions,
  };
}

export function useFlowGeneration() {
  const [flow, setFlow] = useState<Flow | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [savedFlowIds, setSavedFlowIds] = useState<string[]>([]);
  const [temporaryFlows, setTemporaryFlows] = useState<Record<string, TemporaryFlowEntry>>({});
  const [selectedFlowSource, setSelectedFlowSource] = useState<FlowSelectionSource>(null);
  const [selectedFlowId, setSelectedFlowId] = useState<FlowSelectionId>(null);
  const hasAutoInitializedRef = useRef(false);

  const selectedRef = useRef<{ source: FlowSelectionSource; id: FlowSelectionId }>({
    source: null,
    id: null,
  });

  useEffect(() => {
    selectedRef.current = { source: selectedFlowSource, id: selectedFlowId };
  }, [selectedFlowSource, selectedFlowId]);

  const refreshSavedFlows = useCallback(async () => {
    try {
      const ids = await listFlows();
      setSavedFlowIds(ids);
    } catch {
      setSavedFlowIds([]);
    }
  }, []);

  const syncTemporarySnapshot = useCallback((nextFlow: Flow) => {
    const selected = selectedRef.current;
    const selectedId = selected.id;
    if (selected.source !== "temporary" || !selectedId) return;

    setTemporaryFlows((prev) => {
      const entry = prev[selectedId];
      if (!entry) return prev;
      return {
        ...prev,
        [selectedId]: {
          ...entry,
          flow: nextFlow,
        },
      };
    });
  }, []);

  const mutateFlow = useCallback(
    (updater: (current: Flow) => Flow) => {
      setFlow((prev) => {
        if (!prev) return prev;
        const next = normalizeBoundaryNodes(normalizeFlowSkills(updater(prev)));
        syncTemporarySnapshot(next);
        return next;
      });
    },
    [syncTemporarySnapshot],
  );

  const loadFlow = useCallback(
    async (flowId: string, source: FlowSource) => {
      setLoading(true);
      try {
        if (source === "saved") {
          const saved = await getFlow(flowId);
          setFlow(normalizeBoundaryNodes(layoutFlow(normalizeBoundaryNodes(normalizeFlowSkills(saved)))));
          setSelectedFlowSource("saved");
          setSelectedFlowId(flowId);
          return;
        }

        const temp = temporaryFlows[flowId];
        if (temp) {
          setFlow(temp.flow);
          setSelectedFlowSource("temporary");
          setSelectedFlowId(flowId);
        }
      } finally {
        setLoading(false);
      }
    },
    [temporaryFlows],
  );

  const createTemporaryFlow = useCallback(() => {
    const tempId = `tmp_${crypto.randomUUID().slice(0, 8)}`;
    const baseFlowId =
      selectedRef.current.source === "temporary" && selectedRef.current.id
        ? temporaryFlows[selectedRef.current.id]?.baseFlowId ?? selectedRef.current.id
        : selectedRef.current.id ?? tempId;

    const tempFlow: Flow = flow
      ? {
          ...flow,
          id: tempId,
          name: `${flow.name} (Temporary)`,
          nodes: flow.nodes.map((n) => ({ ...n, steps: n.steps?.map((s) => ({ ...s })) })),
          edges: flow.edges.map((e) => ({ ...e, data: e.data ? { ...e.data } : undefined })),
        }
      : createEmptyTemporaryFlow(tempId);
    const normalizedTempFlow = flow
      ? normalizeBoundaryNodes(normalizeFlowSkills(tempFlow))
      : normalizeFlowSkills(tempFlow);

    setTemporaryFlows((prev) => ({
      ...prev,
      [tempId]: {
        flow: normalizedTempFlow,
        baseFlowId,
      },
    }));

    setFlow(normalizedTempFlow);
    setSelectedFlowSource("temporary");
    setSelectedFlowId(tempId);
  }, [flow, temporaryFlows]);

  useEffect(() => {
    if (hasAutoInitializedRef.current) return;
    if (flow || selectedFlowSource || selectedFlowId) return;

    hasAutoInitializedRef.current = true;
    createTemporaryFlow();
  }, [createTemporaryFlow, flow, selectedFlowId, selectedFlowSource]);

  const saveCurrentFlow = useCallback(
    async (name?: string) => {
      if (!flow) return;

      const flowName = name?.trim() || flow.name;
      const newId =
        selectedRef.current.source === "saved" && selectedRef.current.id
          ? selectedRef.current.id
          : sanitizeFlowId(flowName || `custom_${Date.now()}`);

      const validationError = validateActiveBoundaries(flow);
      if (validationError) {
        throw new Error(validationError);
      }

      const payload = toBackendFlowSchema(flow, newId, flowName || newId);
      await saveFlow(payload);

      const savedGraph = await getFlow(newId);
      setFlow(normalizeBoundaryNodes(layoutFlow(normalizeBoundaryNodes(normalizeFlowSkills(savedGraph)))));
      setSelectedFlowSource("saved");
      setSelectedFlowId(newId);
      await refreshSavedFlows();
    },
    [flow, refreshSavedFlows],
  );

  const deleteSavedFlowById = useCallback(
    async (flowId: string) => {
      await deleteFlow(flowId);
      await refreshSavedFlows();

      if (selectedRef.current.source === "saved" && selectedRef.current.id === flowId) {
        setFlow(null);
        setSelectedFlowSource(null);
        setSelectedFlowId(null);
      }
    },
    [refreshSavedFlows],
  );

  const sendMessage = useCallback(
    async (content: string) => {
      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        content,
        timestamp: Date.now(),
      };
      setMessages((prev) => [...prev, userMsg]);
      setLoading(true);

      try {
        const result = await generateFlow(content);

        if (result.flow) {
          const laidOut = normalizeBoundaryNodes(layoutFlow(normalizeBoundaryNodes(normalizeFlowSkills(result.flow))));
          setFlow(laidOut);

          if (selectedRef.current.source === "temporary") {
            syncTemporarySnapshot(laidOut);
          } else {
            setSelectedFlowSource("saved");
            setSelectedFlowId(laidOut.id);
          }

          const stateNodes = laidOut.nodes.filter((n) => n.type === "state");
          const stateEdges = laidOut.edges.filter(
            (e) =>
              stateNodes.some((n) => n.id === e.source) ||
              stateNodes.some((n) => n.id === e.target),
          );

          const ordered: typeof stateNodes = [];
          const visited = new Set<string>();
          const startEdge = laidOut.edges.find(
            (e) => laidOut.nodes.find((n) => n.id === e.source)?.type === "start",
          );
          let nextId = startEdge?.target;
          while (nextId && !visited.has(nextId)) {
            visited.add(nextId);
            const node = stateNodes.find((n) => n.id === nextId);
            if (node) ordered.push(node);
            const edge = stateEdges.find((e) => e.source === nextId);
            nextId = edge?.target;
          }
          for (const n of stateNodes) {
            if (!visited.has(n.id)) ordered.push(n);
          }

          let log = `"${content}" translated to:\n\n`;
          ordered.forEach((node, i) => {
            log += `${i + 1}. [${node.label}]`;
            if (node.steps && node.steps.length > 0) {
              const skills = node.steps.map((s) => {
                const paramStr = s.params
                  ? Object.entries(s.params)
                      .filter(([, v]) => v !== undefined && v !== null)
                      .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
                      .join(", ")
                  : "";
                return paramStr ? `${s.skill}(${paramStr})` : s.skill;
              });
              log += `\n   ${skills.join(" → ")}`;
            }
            log += "\n";
          });

          const assistantMsg: ChatMessage = {
            id: crypto.randomUUID(),
            role: "assistant",
            content: log.trimEnd(),
            timestamp: Date.now(),
          };
          setMessages((prev) => [...prev, assistantMsg]);
        } else {
          const assistantMsg: ChatMessage = {
            id: crypto.randomUUID(),
            role: "assistant",
            content: result.message ?? "No flow was generated.",
            timestamp: Date.now(),
          };
          setMessages((prev) => [...prev, assistantMsg]);
        }
      } catch (err) {
        const errorMsg: ChatMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          content: `Error: ${err instanceof Error ? err.message : "Unknown error"}`,
          timestamp: Date.now(),
        };
        setMessages((prev) => [...prev, errorMsg]);
      } finally {
        setLoading(false);
      }
    },
    [syncTemporarySnapshot],
  );

  const updateStepParams = useCallback(
    (nodeId: string, stepId: string, params: Record<string, unknown>) => {
      const sanitized = sanitizeParams(params);
      mutateFlow((prev) => ({
        ...prev,
        nodes: prev.nodes.map((node) =>
          node.id === nodeId
            ? {
                ...node,
                steps: node.steps?.map((s) => (s.id === stepId ? { ...s, params: sanitized } : s)),
              }
            : node,
        ),
      }));
    },
    [mutateFlow],
  );

  const updateStepIdentity = useCallback(
    (nodeId: string, stepId: string, skill: string, executor: string) => {
      mutateFlow((prev) => ({
        ...prev,
        nodes: prev.nodes.map((node) =>
          node.id === nodeId
            ? {
                ...node,
                steps: node.steps?.map((s) => (s.id === stepId ? { ...s, skill, executor } : s)),
              }
            : node,
        ),
      }));
    },
    [mutateFlow],
  );

  const updateNodePosition = useCallback(
    (nodeId: string, position: { x: number; y: number }) => {
      mutateFlow((prev) => ({
        ...prev,
        manualLayout: true,
        nodes: prev.nodes.map((node) => (node.id === nodeId ? { ...node, position } : node)),
      }));
    },
    [mutateFlow],
  );

  const addNode = useCallback(
    (creator: NodeCreatorState) => {
      const executor = EXECUTOR_MAP[creator.nodeType ?? ""] ?? "robot";
      const skill = creator.task?.trim();
      if (!skill) return;
      mutateFlow((prev) => insertStateBeforeEnd(prev, creator.label, skill, executor, {}, !!prev.manualLayout));
    },
    [mutateFlow],
  );

  const addSkillNode = useCallback(
    (skill: string, executor: string, params: Record<string, unknown> = {}) => {
      const label = skill.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
      mutateFlow((prev) => insertStateBeforeEnd(prev, label, skill, executor, params, !!prev.manualLayout));
    },
    [mutateFlow],
  );

  const addBoundaryNode = useCallback(
    (boundaryType: "start" | "end") => {
      mutateFlow((prev) => insertBoundaryNode(prev, boundaryType, !!prev.manualLayout));
    },
    [mutateFlow],
  );

  const addSkillToNode = useCallback(
    (nodeId: string, skill: string, executor: string, params: Record<string, unknown> = {}) => {
      mutateFlow((prev) => ({
        ...prev,
        nodes: prev.nodes.map((node) => {
          if (node.id !== nodeId || node.type !== "state") return node;
          const nextStepId = `${node.id}_step_${crypto.randomUUID().slice(0, 6)}`;
          return {
            ...node,
            steps: [
              ...(node.steps ?? []),
              {
                id: nextStepId,
                skill,
                executor,
                params: sanitizeParams(params),
              },
            ],
          };
        }),
      }));
    },
    [mutateFlow],
  );

  const moveStep = useCallback(
    (sourceNodeId: string, targetNodeId: string, stepId: string, targetIndex?: number) => {
      mutateFlow((prev) => {
        const sourceNode = prev.nodes.find((n) => n.id === sourceNodeId);
        const targetNode = prev.nodes.find((n) => n.id === targetNodeId);
        if (!sourceNode || !targetNode || sourceNode.type !== "state" || targetNode.type !== "state") return prev;

        const sourceSteps = [...(sourceNode.steps ?? [])];
        const movingIndex = sourceSteps.findIndex((s) => s.id === stepId);
        if (movingIndex === -1) return prev;

        const [movingStep] = sourceSteps.splice(movingIndex, 1);
        const targetSteps = sourceNodeId === targetNodeId ? sourceSteps : [...(targetNode.steps ?? [])];
        const boundedIndex = Math.max(0, Math.min(targetIndex ?? targetSteps.length, targetSteps.length));
        targetSteps.splice(boundedIndex, 0, movingStep);

        return {
          ...prev,
          nodes: prev.nodes.map((node) => {
            if (node.id === sourceNodeId && node.id === targetNodeId) {
              return { ...node, steps: targetSteps };
            }
            if (node.id === sourceNodeId) {
              return { ...node, steps: sourceSteps };
            }
            if (node.id === targetNodeId) {
              return { ...node, steps: targetSteps };
            }
            return node;
          }),
        };
      });
    },
    [mutateFlow],
  );

  const addEdgeToFlow = useCallback(
    (source: string, target: string) => {
      mutateFlow((prev) => {
        if (prev.edges.some((e) => e.source === source && e.target === target)) return prev;
        return {
          ...prev,
          edges: [...prev.edges, { id: createEdgeId(source, target), source, target }],
        };
      });
    },
    [mutateFlow],
  );

  const removeEdgeFromFlow = useCallback(
    (edgeId: string) => {
      mutateFlow((prev) => ({
        ...prev,
        edges: prev.edges.filter((edge) => edge.id !== edgeId),
      }));
    },
    [mutateFlow],
  );

  const duplicateNode = useCallback(
    (nodeId: string) => {
      mutateFlow((prev) => {
        const node = prev.nodes.find((n) => n.id === nodeId);
        if (!node) return prev;
        if (node.type === "start" || node.type === "end") return prev;

        const copyId = `${node.type}_${crypto.randomUUID().slice(0, 8)}`;
        const copyNode = {
          ...node,
          id: copyId,
          label: `${node.label} Copy`,
          position: { x: node.position.x + 40, y: node.position.y + 40 },
          steps: node.steps?.map((step) => ({
            ...step,
            id: `${copyId}_step_${crypto.randomUUID().slice(0, 6)}`,
          })),
        };

        const copiedEdges = prev.edges
          .filter((edge) => edge.source === nodeId || edge.target === nodeId)
          .map((edge) => ({
            ...edge,
            id: createEdgeId(edge.source === nodeId ? copyId : edge.source, edge.target === nodeId ? copyId : edge.target),
            source: edge.source === nodeId ? copyId : edge.source,
            target: edge.target === nodeId ? copyId : edge.target,
          }));

        const nextFlow = {
          ...prev,
          nodes: [...prev.nodes, copyNode],
          edges: [...prev.edges, ...copiedEdges],
        };
        return prev.manualLayout ? normalizeBoundaryNodes(nextFlow) : normalizeBoundaryNodes(layoutFlow(normalizeBoundaryNodes(nextFlow)));
      });
    },
    [mutateFlow],
  );

  const deleteNode = useCallback(
    (nodeId: string) => {
      mutateFlow((prev) => {
        const node = prev.nodes.find((n) => n.id === nodeId);
        if (!node) return prev;
        if (node.type === "start" || node.type === "end") return prev;

        const incoming = prev.edges.filter((e) => e.target === nodeId);
        const outgoing = prev.edges.filter((e) => e.source === nodeId);
        const outTarget = outgoing.length === 1 ? outgoing[0].target : null;

        let bridgedEdges = prev.edges.filter((e) => e.source !== nodeId && e.target !== nodeId);

        if (outTarget) {
          for (const inc of incoming) {
            bridgedEdges.push({
              id: `edge_${inc.source}_${outTarget}`,
              source: inc.source,
              target: outTarget,
              data: inc.data,
            });
          }
        }

        const nextFlow = {
          ...prev,
          nodes: prev.nodes.filter((n) => n.id !== nodeId),
          edges: bridgedEdges,
        };
        return prev.manualLayout
          ? normalizeBoundaryNodes(nextFlow)
          : normalizeBoundaryNodes(layoutFlow(normalizeBoundaryNodes(nextFlow)));
      });
    },
    [mutateFlow],
  );

  const renameNode = useCallback(
    (nodeId: string, label: string) => {
      mutateFlow((prev) => ({
        ...prev,
        nodes: prev.nodes.map((n) => (n.id === nodeId ? { ...n, label } : n)),
      }));
    },
    [mutateFlow],
  );

  const validateForExecutionOrSave = useCallback((): string | null => {
    if (!flow) return "No flow loaded.";
    return validateActiveBoundaries(flow);
  }, [flow]);

  const selectFlow = useCallback(
    (flowId: string) => {
      void loadFlow(flowId, "saved");
    },
    [loadFlow],
  );

  useEffect(() => {
    void refreshSavedFlows();
  }, [refreshSavedFlows]);

  const temporaryItems: FlowListItem[] = useMemo(
    () =>
      Object.values(temporaryFlows).map((entry) => ({
        id: entry.flow.id,
        name: entry.flow.name,
        source: "temporary" as const,
      })),
    [temporaryFlows],
  );

  const savedItems: FlowListItem[] = useMemo(
    () => savedFlowIds.map((id) => ({ id, name: id, source: "saved" as const })),
    [savedFlowIds],
  );

  const flowLibrary = useMemo(
    () => [...temporaryItems, ...savedItems],
    [savedItems, temporaryItems],
  );

  const addMessage = useCallback((content: string) => {
    const msg: ChatMessage = {
      id: crypto.randomUUID(),
      role: "assistant",
      content,
      timestamp: Date.now(),
    };
    setMessages((prev) => [...prev, msg]);
  }, []);

  const executionFlowId =
    selectedFlowSource === "temporary" && selectedFlowId
      ? temporaryFlows[selectedFlowId]?.baseFlowId ?? selectedFlowId
      : selectedFlowId ?? undefined;

  return {
    flow,
    messages,
    loading,
    sendMessage,
    updateStepParams,
    updateStepIdentity,
    updateNodePosition,
    addNode,
    addSkillNode,
    addBoundaryNode,
    addSkillToNode,
    moveStep,
    deleteNode,
    duplicateNode,
    renameNode,
    addEdgeToFlow,
    removeEdgeFromFlow,
    validateForExecutionOrSave,
    selectedFlowId,
    setSelectedFlowId: selectFlow,
    selectedFlowSource,
    flowLibrary,
    loadFlow,
    createTemporaryFlow,
    saveCurrentFlow,
    deleteSavedFlow: deleteSavedFlowById,
    executionFlowId,
    addMessage,
  };
}
