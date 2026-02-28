import { useCallback, useEffect, useState } from "react";
import { generateFlow } from "@/api/flowApi";
import { layoutFlow } from "@/services/flowLayoutService";
import type { ChatMessage, Flow, NodeCreatorState } from "@/types";
import type { FlowTemplateId } from "@/api/flowApi";

const EXECUTOR_MAP: Record<string, string> = {
  robot_action: "robot",
  sensors: "io_robot",
};

export function useFlowGeneration() {
  const [flow, setFlow] = useState<Flow | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedFlowId, setSelectedFlowId] = useState<FlowTemplateId>("abb_test_move_flow");

  const sendMessage = useCallback(async (content: string) => {
    const userMsg: ChatMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content,
      timestamp: Date.now(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    try {
      const result = await generateFlow(content, selectedFlowId);
      setFlow(layoutFlow(result));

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
  }, [selectedFlowId]);

  const updateStepParams = useCallback(
    (nodeId: string, stepId: string, params: Record<string, unknown>) => {
      setFlow((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          nodes: prev.nodes.map((node) =>
            node.id === nodeId
              ? {
                  ...node,
                  steps: node.steps?.map((s) =>
                    s.id === stepId ? { ...s, params } : s
                  ),
                }
              : node
          ),
        };
      });
    },
    []
  );

  const addNode = useCallback(
    (creator: NodeCreatorState) => {
      setFlow((prev) => {
        if (!prev) return prev;

        const nodeId = `node_${crypto.randomUUID().slice(0, 8)}`;
        const executor = EXECUTOR_MAP[creator.nodeType ?? ""] ?? "robot";
        const skill = creator.task ?? "motion";

        const newNode = {
          id: nodeId,
          type: "state",
          label: creator.label,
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

        const endNodeId = prev.nodes.find((n) => n.type === "end")?.id;
        let newEdges = [...prev.edges];

        if (endNodeId) {
          let edgeToEndIdx = -1;
          for (let i = newEdges.length - 1; i >= 0; i--) {
            if (newEdges[i].target === endNodeId) { edgeToEndIdx = i; break; }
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
          ...prev,
          nodes: [...prev.nodes, newNode],
          edges: newEdges,
        });
      });
    },
    []
  );

  const deleteNode = useCallback(
    (nodeId: string) => {
      setFlow((prev) => {
        if (!prev) return prev;
        const node = prev.nodes.find((n) => n.id === nodeId);
        if (!node || node.type === "start" || node.type === "end") return prev;

        const incoming = prev.edges.filter((e) => e.target === nodeId);
        const outgoing = prev.edges.filter((e) => e.source === nodeId);
        const outTarget = outgoing.length === 1 ? outgoing[0].target : null;

        let bridgedEdges = prev.edges.filter(
          (e) => e.source !== nodeId && e.target !== nodeId
        );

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
    []
  );

  const renameNode = useCallback(
    (nodeId: string, label: string) => {
      setFlow((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          nodes: prev.nodes.map((n) =>
            n.id === nodeId ? { ...n, label } : n
          ),
        };
      });
    },
    []
  );

  useEffect(() => {
    const loadDefaultFlow = async () => {
      setLoading(true);
      try {
        const result = await generateFlow("load default flow", selectedFlowId);
        setFlow(layoutFlow(result));
      } catch (err) {
        const errorMsg: ChatMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          content: `Error loading default flow: ${err instanceof Error ? err.message : "Unknown error"}`,
          timestamp: Date.now(),
        };
        setMessages((prev) => [...prev, errorMsg]);
      } finally {
        setLoading(false);
      }
    };

    loadDefaultFlow();
  }, [selectedFlowId]);

  return {
    flow,
    messages,
    loading,
    sendMessage,
    updateStepParams,
    addNode,
    deleteNode,
    renameNode,
    selectedFlowId,
    setSelectedFlowId,
  };
}
