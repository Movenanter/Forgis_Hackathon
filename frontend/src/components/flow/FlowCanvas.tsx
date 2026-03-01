import { useCallback, useEffect, useState } from "react";
import {
  ReactFlow,
  useNodesState,
  useEdgesState,
  Background,
  BackgroundVariant,
  addEdge,
  type Connection,
  type Edge,
  type EdgeChange,
  type NodeMouseHandler,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Plus } from "lucide-react";
import { ContentPanel } from "@/components/layout/ContentPanel";
import { FlowControls } from "./FlowControls";
import { FlowAutoFit } from "./FlowAutoFit";
import { FlowAutoFollow } from "./FlowAutoFollow";
import { NodeContextMenu } from "./NodeContextMenu";
import { nodeTypes } from "./ExecutionNode";
import type {
  Flow as FlowType,
  FlowStep,
  FlowExecStatus,
  NodeExecState,
} from "@/types";
import {
  toReactFlowNodes,
  toReactFlowEdges,
  updateEdgeStyles,
  type ExecNode,
} from "@/services/flowTransformService";

interface ContextMenuState {
  nodeId: string;
  x: number;
  y: number;
}

interface FlowCanvasProps {
  flow: FlowType | null;
  flowStatus: FlowExecStatus;
  nodeStates: Record<string, NodeExecState>;
  cameraConnected: boolean;
  cameraStreaming: boolean;
  cameraBusy: boolean;
  lastCaptureId?: string | null;
  latestFrameDataUrl?: string | null;
  latestFrameSize?: { width: number; height: number } | null;
  onStartCamera: () => void;
  onStopCamera: () => void;
  onCaptureSnapshot: () => void;
  onStart: () => void;
  onPause: () => void;
  onResume: () => void;
  onFinish: () => void;
  finishing: boolean;
  onReset: () => void;
  onSelectStep?: (nodeId: string, step: FlowStep) => void;
  onDeleteNode?: (nodeId: string) => void;
  onDuplicateNode?: (nodeId: string) => void;
  onRenameNode?: (nodeId: string, label: string) => void;
  onAddNode?: () => void;
  onDropSkill?: (skill: string, executor: string, targetNodeId?: string) => void;
  onDropBoundary?: (boundaryType: "start" | "end") => void;
  onMoveStep?: (sourceNodeId: string, targetNodeId: string, stepId: string, targetIndex?: number) => void;
  onConnectNodes?: (source: string, target: string) => void;
  onRemoveEdge?: (edgeId: string) => void;
  onNodePositionChange?: (nodeId: string, position: { x: number; y: number }) => void;
}

export function FlowCanvas({
  flow,
  flowStatus,
  nodeStates,
  cameraConnected,
  cameraStreaming,
  cameraBusy,
  lastCaptureId,
  latestFrameDataUrl,
  latestFrameSize,
  onStartCamera,
  onStopCamera,
  onCaptureSnapshot,
  onStart,
  onPause,
  onResume,
  onFinish,
  finishing,
  onReset,
  onSelectStep,
  onDeleteNode,
  onDuplicateNode,
  onRenameNode,
  onAddNode,
  onDropSkill,
  onDropBoundary,
  onMoveStep,
  onConnectNodes,
  onRemoveEdge,
  onNodePositionChange,
}: FlowCanvasProps) {
  const [nodes, setNodes, onNodesChange] = useNodesState<ExecNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [contextMenu, setContextMenu] = useState<ContextMenuState | null>(null);
  const [renamingNodeId, setRenamingNodeId] = useState<string | null>(null);

  // Sync flow data → React Flow state (only when flow changes)
  useEffect(() => {
    if (!flow) {
      setNodes([
        {
          id: "welcome",
          type: "execution" as const,
          position: { x: 0, y: 0 },
          draggable: false,
          selectable: false,
          data: {
            label: "Welcome",
            nodeType: "default",
            nodeId: "welcome",
            message: "Start by dragging skills here, or use chat to generate a flow.",
            execState: undefined,
            flowStatus: "idle" as const,
          },
        },
      ]);
      setEdges([]);
      return;
    }

    setNodes(
      toReactFlowNodes(
        flow,
        nodeStates,
        flowStatus,
        onSelectStep,
        onDeleteNode,
        onRenameNode,
        (nodeId, skill, executor) => onDropSkill?.(skill, executor, nodeId),
        onMoveStep,
      ),
    );
    setEdges(toReactFlowEdges(flow));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flow]);

  // Trigger inline rename via context menu
  useEffect(() => {
    if (!renamingNodeId) return;
    setNodes((nds) =>
      nds.map((n) =>
        n.id === renamingNodeId
          ? { ...n, data: { ...n.data, triggerRename: true } }
          : n,
      ),
    );
    setRenamingNodeId(null);
  }, [renamingNodeId, setNodes]);

  const onDragOver = useCallback((e: React.DragEvent) => {
    if (
      e.dataTransfer.types.includes("application/forgis-skill") ||
      e.dataTransfer.types.includes("application/forgis-block")
    ) {
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
    }
  }, []);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      const raw =
        e.dataTransfer.getData("application/forgis-block") ||
        e.dataTransfer.getData("application/forgis-skill");
      if (!raw) return;
      e.preventDefault();
      try {
        const { skill, executor_type, block_type } = JSON.parse(raw) as {
          skill?: string;
          executor_type?: string;
          block_type?: "start" | "end";
        };
        if (block_type === "start" || block_type === "end") {
          onDropBoundary?.(block_type);
          return;
        }
        if (!onDropSkill || !skill || !executor_type) return;
        onDropSkill(skill, executor_type);
      } catch {
        /* malformed payload – ignore */
      }
    },
    [onDropBoundary, onDropSkill],
  );

  const onNodeContextMenu: NodeMouseHandler<ExecNode> = useCallback(
    (event, node) => {
      if (flowStatus !== "idle") return;
      event.preventDefault();
      setContextMenu({ nodeId: node.id, x: event.clientX, y: event.clientY });
    },
    [flowStatus],
  );

  // Update execution state on nodes + edge styling
  useEffect(() => {
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        data: {
          ...n.data,
          execState: nodeStates[n.id],
          flowStatus,
        },
      })),
    );
    setEdges((eds) => updateEdgeStyles(eds, nodeStates, flowStatus));
  }, [nodeStates, flowStatus, setNodes, setEdges]);

  const handleEdgesChange = useCallback(
    (changes: EdgeChange<Edge>[]) => {
      onEdgesChange(changes);
      if (!onRemoveEdge) return;
      changes.forEach((change) => {
        if (change.type === "remove") {
          onRemoveEdge(change.id);
        }
      });
    },
    [onEdgesChange, onRemoveEdge],
  );

  const handleConnect = useCallback(
    (connection: Connection) => {
      if (!connection.source || !connection.target) return;
      setEdges((eds) =>
        addEdge(
          {
            ...connection,
            id: `edge_${connection.source}_${connection.target}_${crypto.randomUUID().slice(0, 6)}`,
            type: "smoothstep",
          },
          eds,
        ),
      );
      onConnectNodes?.(connection.source, connection.target);
    },
    [onConnectNodes, setEdges],
  );

  return (
    <ContentPanel
      title="Flow"
      className="h-full"
      contentClassName="p-0"
      scrollable={false}
      centerActions={
        flow ? (
          <FlowControls
            flowStatus={flowStatus}
            finishing={finishing}
            cameraConnected={cameraConnected}
            cameraStreaming={cameraStreaming}
            cameraBusy={cameraBusy}
            onStartCamera={onStartCamera}
            onStopCamera={onStopCamera}
            onCaptureSnapshot={onCaptureSnapshot}
            lastCaptureId={lastCaptureId}
            onStart={onStart}
            onPause={onPause}
            onResume={onResume}
            onFinish={onFinish}
            onReset={onReset}
          />
        ) : undefined
      }
      actions={
        flow ? (
          <button
            onClick={onAddNode}
            className="flex items-center justify-center w-7 h-7 rounded-md border border-border forgis-text-label font-normal text-foreground cursor-pointer hover:bg-muted/60 transition-colors"
            title="Add node"
          >
            <Plus size={14} />
          </button>
        ) : undefined
      }
    >
      <div
        className="relative w-full h-full"
        onDragOver={onDragOver}
        onDrop={onDrop}
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={handleEdgesChange}
          onNodeDragStop={(_, node) => {
            onNodePositionChange?.(node.id, node.position);
          }}
          onConnect={handleConnect}
          onNodeContextMenu={onNodeContextMenu}
          onPaneClick={() => setContextMenu(null)}
          nodeTypes={nodeTypes}
          defaultEdgeOptions={{ type: "smoothstep" }}
          fitView
          fitViewOptions={{ padding: 0.3, maxZoom: 0.85 }}
          minZoom={0.2}
          maxZoom={2}
          proOptions={{ hideAttribution: true }}
        >
          <Background
            variant={BackgroundVariant.Dots}
            gap={16}
            size={1}
            color="var(--dot-grid-color)"
          />
          <FlowAutoFit flowId={flow?.id} />
          <FlowAutoFollow nodeStates={nodeStates} flowStatus={flowStatus} />
        </ReactFlow>

        {contextMenu && (
          <NodeContextMenu
            nodeId={contextMenu.nodeId}
            position={{ x: contextMenu.x, y: contextMenu.y }}
            onRename={(id) => setRenamingNodeId(id)}
            onDuplicate={(id) => onDuplicateNode?.(id)}
            onDelete={(id) => onDeleteNode?.(id)}
            onClose={() => setContextMenu(null)}
          />
        )}

        {latestFrameDataUrl && (
          <div className="absolute right-3 bottom-3 z-20 bg-card/90 border border-border rounded-md p-2 shadow-lg">
            <div className="forgis-text-caption text-muted-foreground mb-1">
              Camera preview
              {latestFrameSize ? ` (${latestFrameSize.width}x${latestFrameSize.height})` : ""}
            </div>
            <img
              src={latestFrameDataUrl}
              alt="Camera preview"
              className="w-56 h-40 object-cover rounded-sm border border-border"
            />
          </div>
        )}
      </div>
    </ContentPanel>
  );
}
