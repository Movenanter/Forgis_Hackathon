import { useState } from "react";
import { TopBar } from "@/components/layout/Topbar";
import { CoderSidebar } from "@/components/chat/CoderSidebar";
import { FlowCanvas } from "@/components/flow/FlowCanvas";
import { FlowPicker } from "@/components/flow/FlowPicker";
import { SkillPalette } from "@/components/flow/SkillPalette";
import { ParameterEditor } from "@/components/devices/ParameterEditor";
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
import { useSkills } from "@/hooks/useSkills";
import { canonicalizeSkillName, collectDefaultParams } from "@/services/skillSchemaService";
import type { SelectedStep } from "@/types";

export function RobotControlPage() {
  const {
    flow,
    messages,
    loading,
    sendMessage,
    updateStepParams,
    updateStepIdentity,
    updateNodePosition,
    addSkillNode,
    addSkillToNode,
    addBoundaryNode,
    moveStep,
    deleteNode,
    duplicateNode,
    renameNode,
    setActiveStartNodeId,
    setActiveEndNodeId,
    addEdgeToFlow,
    removeEdgeFromFlow,
    validateForExecutionOrSave,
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
  const { skills, skillsByName, skillsError, refreshSkills } = useSkills();

  const [selectedStep, setSelectedStep] = useState<SelectedStep | null>(null);
  const knownSkillNames = skills.map((entry) => entry.name);
  const selectedSkillInfo = selectedStep
    ? skillsByName[canonicalizeSkillName(selectedStep.step.skill, knownSkillNames)] ??
      skillsByName[selectedStep.step.skill] ??
      skills.find((entry) => entry.name.trim().toLowerCase() === selectedStep.step.skill.trim().toLowerCase())
    : undefined;
  const startNodes = flow?.nodes.filter((node) => node.type === "start").map((node) => ({ id: node.id, label: node.label })) ?? [];
  const endNodes = flow?.nodes.filter((node) => node.type === "end").map((node) => ({ id: node.id, label: node.label })) ?? [];

  // Enable with: localStorage.setItem("debugSkillParams","1")
  if (typeof window !== "undefined" && window.localStorage.getItem("debugSkillParams") === "1" && selectedStep) {
    console.log("[selected-step-debug]", {
      nodeId: selectedStep.nodeId,
      stepId: selectedStep.step.id,
      stepSkill: selectedStep.step.skill,
      stepExecutor: selectedStep.step.executor,
      hasSelectedSkillInfo: Boolean(selectedSkillInfo),
    });
  }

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
        {selectedStep && (
          <div className="w-[360px] shrink-0 border-r border-border bg-card min-h-0 overflow-hidden flex flex-col">
            <ParameterEditor
              selectedStep={selectedStep}
              skillInfo={selectedSkillInfo}
              skills={skills}
              skillsError={skillsError}
              onRetrySkills={() => {
                void refreshSkills();
              }}
              onDeselectStep={() => setSelectedStep(null)}
              onParamsChange={(nodeId, stepId, params) => {
                updateStepParams(nodeId, stepId, params);
                setSelectedStep((prev) =>
                  prev
                    ? { ...prev, step: { ...prev.step, params } }
                    : prev
                );
              }}
              onStepIdentityChange={(nodeId, stepId, skill, executor, params) => {
                updateStepIdentity(nodeId, stepId, skill, executor);
                if (params) {
                  updateStepParams(nodeId, stepId, params);
                }
                setSelectedStep((prev) =>
                  prev
                    ? {
                        ...prev,
                        step: {
                          ...prev.step,
                          skill,
                          executor,
                          params: params ?? prev.step.params,
                        },
                      }
                    : prev,
                );
              }}
            />
          </div>
        )}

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
              const validationError = validateForExecutionOrSave();
              if (validationError) {
                window.alert(validationError);
                return;
              }
              const proposed = flow?.name?.replace(/\s+\(Temporary\)$/i, "") || "custom_flow";
              const name = window.prompt("Save flow as", proposed);
              if (!name) return;
              void saveCurrentFlow(name);
            }}
            onDeleteSaved={(flowId) => {
              if (!window.confirm(`Delete saved flow \"${flowId}\"?`)) return;
              void deleteSavedFlow(flowId);
            }}
            startNodes={startNodes}
            endNodes={endNodes}
            activeStartNodeId={flow?.activeStartNodeId}
            activeEndNodeId={flow?.activeEndNodeId}
            onSelectActiveStart={setActiveStartNodeId}
            onSelectActiveEnd={setActiveEndNodeId}
          />
          <div className="flex-1 min-h-0 min-w-0 p-5 pb-0">
            <FlowCanvas
              flow={flow}
              flowStatus={flowStatus}
              nodeStates={nodeStates}
              onStart={() => {
                const validationError = validateForExecutionOrSave();
                if (validationError) {
                  window.alert(validationError);
                  return;
                }
                void startFlow();
              }}
              onPause={pauseFlow}
              onResume={resumeFlow}
              onFinish={finishFlow}
              finishing={finishing}
              onReset={resetFlow}
              onSelectStep={(nodeId, step) => {
                setSelectedStep({ nodeId, step });
              }}
              onDeleteNode={deleteNode}
              onDuplicateNode={duplicateNode}
              onRenameNode={renameNode}
              onMoveStep={moveStep}
              onConnectNodes={addEdgeToFlow}
              onRemoveEdge={removeEdgeFromFlow}
              onNodePositionChange={updateNodePosition}
              onAddNode={() => {
                setSelectedStep(null);
              }}
              onDropSkill={(skill, executor, targetNodeId) => {
                const defaults = collectDefaultParams(skillsByName[skill]?.params_schema);
                if (targetNodeId) {
                  addSkillToNode(targetNodeId, skill, executor, defaults);
                  return;
                }
                addSkillNode(skill, executor, defaults);
              }}
              onDropBoundary={addBoundaryNode}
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
