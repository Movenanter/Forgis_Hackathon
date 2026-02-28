import { useState } from "react";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import type { Device, NodeCreatorState, SelectedStep, SkillInfo, StepIdentityChangeHandler } from "@/types";
import { DEFAULT_DEVICES } from "@/constants/deviceConfig";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useResizablePanel } from "@/hooks/useResizablePanel";
import { DeviceList } from "./DeviceList";
import { AddDeviceDialog } from "./AddDeviceDialog";
import { NodeCreatorDialog } from "./NodeCreatorDialog";
import { ParameterEditor } from "./ParameterEditor";

interface DevicesSidebarProps {
  selectedStep?: SelectedStep | null;
  selectedSkillInfo?: SkillInfo;
  skills?: SkillInfo[];
  skillsError?: string | null;
  onDeselectStep?: () => void;
  onParamsChange?: (nodeId: string, stepId: string, params: Record<string, unknown>) => void;
  onStepIdentityChange?: StepIdentityChangeHandler;
  onRetrySkills?: () => void;
  nodeCreatorOpen?: boolean;
  onCloseNodeCreator?: () => void;
  onAddNode?: (creator: NodeCreatorState) => void;
}

export function DevicesSidebar({
  selectedStep,
  selectedSkillInfo,
  skills,
  skillsError,
  onDeselectStep,
  onParamsChange,
  onStepIdentityChange,
  onRetrySkills,
  nodeCreatorOpen,
  onCloseNodeCreator,
  onAddNode,
}: DevicesSidebarProps) {
  const [devices, setDevices] = useState<Device[]>(DEFAULT_DEVICES);
  const [collapsed, setCollapsed] = useState(false);
  const { size, onResizeStart } = useResizablePanel({
    storageKey: "panel.devices.width",
    defaultSize: 256,
    minSize: 200,
    maxSize: 520,
    axis: "x",
    direction: 1,
  });

  return (
    <div
      className={cn(
        "relative shrink-0 flex flex-col bg-card border-r border-border transition-[width] duration-250 ease-in-out overflow-hidden",
        collapsed ? "w-9" : "w-64"
      )}
      style={!collapsed ? { width: `${size}px` } : undefined}
    >
      {/* Toggle */}
      <button
        className="absolute top-2 right-1 z-10 flex items-center justify-center w-7 h-7 rounded bg-transparent text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer border-none"
        onClick={() => setCollapsed((c) => !c)}
      >
        {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
      </button>

      {!collapsed && (
        <div className="flex flex-col pt-10 px-3 pb-2 h-full min-h-0">
          {/* Header */}
          <div className="flex items-center justify-between mb-3">
            <h2 className="forgis-text-title font-normal uppercase text-[var(--gunmetal-50)] leading-none font-forgis-digit">
              Devices
            </h2>
            <AddDeviceDialog
              trigger={
                <Button variant="outline" size="sm" className="h-6 gap-1 px-1.5 forgis-text-detail">
                  <Plus className="w-3 h-3" />
                  Add
                </Button>
              }
              onAdd={(device) => setDevices((prev) => [...prev, device])}
            />
          </div>

          {/* Device list */}
          <div className={cn("overflow-y-auto -mx-3", selectedStep ? "shrink-0 max-h-[28%]" : "flex-1")}>
            <DeviceList devices={devices} compact />
          </div>

          {/* Node creator dialog */}
          <NodeCreatorDialog
            open={!!nodeCreatorOpen}
            onClose={() => onCloseNodeCreator?.()}
            onAdd={onAddNode}
            skills={skills}
          />

          {/* Parameter editor (inline) */}
          {selectedStep && (
            <ParameterEditor
              selectedStep={selectedStep}
              skillInfo={selectedSkillInfo}
              skills={skills}
              skillsError={skillsError}
              onDeselectStep={onDeselectStep}
              onParamsChange={onParamsChange}
              onStepIdentityChange={onStepIdentityChange}
              onRetrySkills={onRetrySkills}
            />
          )}
        </div>
      )}
      {!collapsed && (
        <div
          className="panel-resize-handle panel-resize-handle-horizontal absolute top-0 right-0 h-full z-20"
          onPointerDown={onResizeStart}
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize devices sidebar"
        />
      )}
    </div>
  );
}
