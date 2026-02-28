import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  FLOW_TEMPLATE_OPTIONS,
  deleteFlow,
  generateFlow,
  getFlow,
  listFlows,
  saveFlow,
  type BackendFlowSchema,
  type FlowTemplateId,
} from "@/api/flowApi";
import { layoutFlow } from "@/services/flowLayoutService";
import type { ChatMessage, Flow, FlowListItem, FlowSource, NodeCreatorState } from "@/types";

const EXECUTOR_MAP: Record<string, string> = {
  robot_action: "robot",
  sensors: "io_robot",
};

const TEMPLATE_IDS = new Set(FLOW_TEMPLATE_OPTIONS.map((t) => t.id));

type TemporaryFlowEntry = {
  flow: Flow;
  baseFlowId: string;
};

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

function insertStateBeforeEnd(flow: Flow, label: string, skill: string, executor: string): Flow {
  const nodeId = `node_${crypto.randomUUID().slice(0, 8)}`;
  const newNode = {
    id: nodeId,
    type: "state",
    label,
    position: { x: 0, y: 0 },
    steps: [
      {
        id: `${nodeId}_step0`,
        skill,
        executor,
        params: {},
      },
    ],
  };

  const endNodeId = flow.nodes.find((n) => n.type === "end")?.id;
  let newEdges = [...flow.edges];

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

  return layoutFlow({
    ...flow,
    nodes: [...flow.nodes, newNode],
    edges: newEdges,
  });
}

function toBackendFlowSchema(flow: Flow, overrideId?: string, overrideName?: string): BackendFlowSchema {
  const stateNodes = flow.nodes.filter((n) => n.type === "state");
  const stateIds = new Set(stateNodes.map((n) => n.id));

  const startEdge = flow.edges.find((e) => e.source === "start" && stateIds.has(e.target));
  const initialState = startEdge?.target ?? stateNodes[0]?.id ?? "state_1";

  const transitions = flow.edges
    .filter((e) => stateIds.has(e.source) && stateIds.has(e.target))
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
      skill: s.skill,
      executor: (s.executor as "robot" | "camera" | "io_robot" | "io_machine") ?? "robot",
      params: s.params ?? {},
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
  const [selectedFlowSource, setSelectedFlowSource] = useState<FlowSource>("template");
  const [selectedFlowId, setSelectedFlowId] = useState<string>("abb_test_move_flow");
  const [selectedTemplateId, setSelectedTemplateId] = useState<FlowTemplateId>("abb_test_move_flow");

  const selectedRef = useRef<{ source: FlowSource; id: string }>({
    source: "template",
    id: "abb_test_move_flow",
  });

  useEffect(() => {
    selectedRef.current = { source: selectedFlowSource, id: selectedFlowId };
  }, [selectedFlowSource, selectedFlowId]);

  const refreshSavedFlows = useCallback(async () => {
    try {
      const ids = await listFlows();
      setSavedFlowIds(ids.filter((id) => !TEMPLATE_IDS.has(id as FlowTemplateId)));
    } catch {
      setSavedFlowIds([]);
    }
  }, []);

  const syncTemporarySnapshot = useCallback((nextFlow: Flow) => {
    const selected = selectedRef.current;
    if (selected.source !== "temporary") return;

    setTemporaryFlows((prev) => {
      const entry = prev[selected.id];
      if (!entry) return prev;
      return {
        ...prev,
        [selected.id]: {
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
        const next = updater(prev);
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
        if (source === "template") {
          const templateId = flowId as FlowTemplateId;
          const generated = await generateFlow("load default flow", templateId);
          setFlow(layoutFlow(generated));
          setSelectedFlowSource("template");
          setSelectedFlowId(templateId);
          setSelectedTemplateId(templateId);
          return;
        }

        if (source === "saved") {
          const saved = await getFlow(flowId);
          setFlow(layoutFlow(saved));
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
    if (!flow) return;

    const tempId = `tmp_${crypto.randomUUID().slice(0, 8)}`;
    const baseFlowId =
      selectedRef.current.source === "temporary"
        ? temporaryFlows[selectedRef.current.id]?.baseFlowId ?? selectedRef.current.id
        : selectedRef.current.id;

    const tempFlow: Flow = {
      ...flow,
      id: tempId,
      name: `${flow.name} (Temporary)`,
      nodes: flow.nodes.map((n) => ({ ...n, steps: n.steps?.map((s) => ({ ...s })) })),
      edges: flow.edges.map((e) => ({ ...e, data: e.data ? { ...e.data } : undefined })),
    };

    setTemporaryFlows((prev) => ({
      ...prev,
      [tempId]: {
        flow: tempFlow,
        baseFlowId,
      },
    }));

    setFlow(tempFlow);
    setSelectedFlowSource("temporary");
    setSelectedFlowId(tempId);
  }, [flow, temporaryFlows]);

  const saveCurrentFlow = useCallback(
    async (name?: string) => {
      if (!flow) return;

      const flowName = name?.trim() || flow.name;
      const newId =
        selectedRef.current.source === "saved"
          ? selectedRef.current.id
          : sanitizeFlowId(flowName || `custom_${Date.now()}`);

      const payload = toBackendFlowSchema(flow, newId, flowName || newId);
      await saveFlow(payload);

      const savedGraph = await getFlow(newId);
      setFlow(layoutFlow(savedGraph));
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
        await loadFlow("abb_test_move_flow", "template");
      }
    },
    [loadFlow, refreshSavedFlows],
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
        const result = await generateFlow(content, selectedTemplateId);
        const laidOut = layoutFlow(result);
        setFlow(laidOut);

        if (selectedRef.current.source === "temporary") {
          syncTemporarySnapshot(laidOut);
        } else {
          setSelectedFlowSource("template");
        }

        const assistantMsg: ChatMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          content: `Flow generated with ${result.nodes.length} nodes and ${result.edges.length} edges.`,
          timestamp: Date.now(),
        };
        setMessages((prev) => [...prev, assistantMsg]);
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
    [selectedTemplateId, syncTemporarySnapshot],
  );

  const updateStepParams = useCallback(
    (nodeId: string, stepId: string, params: Record<string, unknown>) => {
      mutateFlow((prev) => ({
        ...prev,
        nodes: prev.nodes.map((node) =>
          node.id === nodeId
            ? {
                ...node,
                steps: node.steps?.map((s) => (s.id === stepId ? { ...s, params } : s)),
              }
            : node,
        ),
      }));
    },
    [mutateFlow],
  );

  const addNode = useCallback(
    (creator: NodeCreatorState) => {
      const executor = EXECUTOR_MAP[creator.nodeType ?? ""] ?? "robot";
      const skill = creator.task ?? "motion";
      mutateFlow((prev) => insertStateBeforeEnd(prev, creator.label, skill, executor));
    },
    [mutateFlow],
  );

  const addSkillNode = useCallback(
    (skill: string, executor: string) => {
      const label = skill.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
      mutateFlow((prev) => insertStateBeforeEnd(prev, label, skill, executor));
    },
    [mutateFlow],
  );

  const deleteNode = useCallback(
    (nodeId: string) => {
      mutateFlow((prev) => {
        const node = prev.nodes.find((n) => n.id === nodeId);
        if (!node || node.type === "start" || node.type === "end") return prev;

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

        return layoutFlow({
          ...prev,
          nodes: prev.nodes.filter((n) => n.id !== nodeId),
          edges: bridgedEdges,
        });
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

  const selectTemplateFlow = useCallback(
    (flowId: FlowTemplateId) => {
      void loadFlow(flowId, "template");
    },
    [loadFlow],
  );

  useEffect(() => {
    void refreshSavedFlows();
    void loadFlow("abb_test_move_flow", "template");
  }, [loadFlow, refreshSavedFlows]);

  const templateItems: FlowListItem[] = useMemo(
    () => FLOW_TEMPLATE_OPTIONS.map((t) => ({ id: t.id, name: t.name, source: "template" as const })),
    [],
  );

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
    () => [...templateItems, ...temporaryItems, ...savedItems],
    [savedItems, templateItems, temporaryItems],
  );

  const executionFlowId =
    selectedFlowSource === "temporary"
      ? temporaryFlows[selectedFlowId]?.baseFlowId ?? "abb_test_move_flow"
      : selectedFlowId;

  return {
    flow,
    messages,
    loading,
    sendMessage,
    updateStepParams,
    addNode,
    addSkillNode,
    deleteNode,
    renameNode,
    selectedFlowId,
    setSelectedFlowId: selectTemplateFlow,
    selectedTemplateId,
    selectedFlowSource,
    flowLibrary,
    loadFlow,
    createTemporaryFlow,
    saveCurrentFlow,
    deleteSavedFlow: deleteSavedFlowById,
    executionFlowId,
  };
}
