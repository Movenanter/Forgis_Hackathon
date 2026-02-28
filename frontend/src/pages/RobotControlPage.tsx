import { useState } from "react";
import { TopBar } from "@/components/layout/Topbar";
import { CoderSidebar } from "@/components/chat/CoderSidebar";
import { FlowCanvas } from "@/components/flow/FlowCanvas";
import { FlowPicker } from "@/components/flow/FlowPicker";
import { SkillPalette } from "@/components/flow/SkillPalette";
import { DevicesSidebar } from "@/components/devices/DevicesSidebar";
import {
  Breadcrumb,
  BreadcrumbList,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbSeparator,
  BreadcrumbPage,
} from "@/components/ui/breadcrumb";
import { useFlowGeneration } from "@/hooks/useFlowGeneration";
import { useFlowExecution } from "@/hooks/useFlowExecution";
import type { SelectedStep } from "@/types";

export function RobotControlPage() {
  const {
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
    selectedTemplateId,
    selectedFlowSource,
    flowLibrary,
    loadFlow,
    createTemporaryFlow,
    saveCurrentFlow,
    deleteSavedFlow,
    executionFlowId,
    setSelectedFlowId,
  } = useFlowGeneration();
  const { flowStatus, nodeStates, finishing, startFlow, pauseFlow, resumeFlow, finishFlow, resetFlow } = useFlowExecution(flow, executionFlowId);

  const [selectedStep, setSelectedStep] = useState<SelectedStep | null>(null);
  const [nodeCreatorOpen, setNodeCreatorOpen] = useState(false);

  return (
    <div className="flex flex-col h-screen overflow-hidden bg-background">
      <TopBar />
      <div className="flex items-center px-4 py-1.5 border-b border-border bg-card/80 backdrop-blur-panel">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink href="/" className="forgis-text-label font-forgis-body text-[var(--gunmetal-50)] no-underline">
                Forgis Factory
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink href="/" className="forgis-text-label font-forgis-body text-[var(--gunmetal-50)] no-underline">
                Line 1
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage className="forgis-text-label font-forgis-body text-[var(--gunmetal-50)]">
                Labelling and Sorting
              </BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
      </div>
      <div className="flex flex-1 overflow-hidden">
        <DevicesSidebar
          selectedStep={selectedStep}
          onDeselectStep={() => setSelectedStep(null)}
          onParamChange={(nodeId, stepId, key, value) => {
            updateStepParams(nodeId, stepId, {
              ...selectedStep?.step.params,
              [key]: value,
            });
            setSelectedStep((prev) =>
              prev
                ? { ...prev, step: { ...prev.step, params: { ...prev.step.params, [key]: value } } }
                : prev
            );
          }}
          nodeCreatorOpen={nodeCreatorOpen}
          onCloseNodeCreator={() => setNodeCreatorOpen(false)}
          onAddNode={addNode}
        />

        {/* Main content area - Flow canvas + skill palette stacked */}
        <div className="flex flex-col flex-1 min-h-0 overflow-hidden bg-[var(--panel)]">
          <FlowPicker
            items={flowLibrary}
            selectedFlowId={selectedFlowId}
            selectedFlowSource={selectedFlowSource}
            running={flowStatus !== "idle"}
            onSelect={(flowId, source) => {
              if (
                selectedFlowSource === "temporary" &&
                (flowId !== selectedFlowId || source !== selectedFlowSource) &&
                !window.confirm("Discard current unsaved temporary flow changes?")
              ) {
                return;
              }
              setSelectedStep(null);
              void loadFlow(flowId, source);
            }}
            onCreateTemporary={createTemporaryFlow}
            onSaveCurrent={() => {
              const proposed = flow?.name?.replace(/\s+\(Temporary\)$/i, "") || "custom_flow";
              const name = window.prompt("Save flow as", proposed);
              if (!name) return;
              void saveCurrentFlow(name);
            }}
            onDeleteSaved={(flowId) => {
              if (!window.confirm(`Delete saved flow \"${flowId}\"?`)) return;
              void deleteSavedFlow(flowId);
            }}
          />
          <div className="flex-1 min-h-0 min-w-0 p-5 pb-0">
            <FlowCanvas
              flow={flow}
              flowStatus={flowStatus}
              nodeStates={nodeStates}
              onStart={startFlow}
              onPause={pauseFlow}
              onResume={resumeFlow}
              onFinish={finishFlow}
              finishing={finishing}
              onReset={resetFlow}
              onSelectStep={(nodeId, step) => {
                setNodeCreatorOpen(false);
                setSelectedStep({ nodeId, step });
              }}
              onDeleteNode={deleteNode}
              onRenameNode={renameNode}
              onAddNode={() => {
                setSelectedStep(null);
                setNodeCreatorOpen(true);
              }}
              onDropSkill={addSkillNode}
            />
          </div>
          <SkillPalette />
        </div>

        {/* Right sidebar - Coder (hidden while flow is active) */}
        {flowStatus === "idle" && (
          <CoderSidebar
            messages={messages}
            loading={loading}
            onSend={sendMessage}
            selectedFlowId={selectedTemplateId}
            onFlowChoiceChange={setSelectedFlowId}
          />
        )}
      </div>
    </div>
  );
}
