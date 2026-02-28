import { Save, Trash2 } from "lucide-react";
import type { FlowListItem, FlowSelectionId, FlowSelectionSource, FlowSource } from "@/types";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface FlowPickerProps {
  items: FlowListItem[];
  selectedFlowId: FlowSelectionId;
  selectedFlowSource: FlowSelectionSource;
  running: boolean;
  onSelect: (flowId: string, source: FlowSource) => void;
  onCreateTemporary: () => void;
  onSaveCurrent: () => void;
  onDeleteSaved: (flowId: string) => void;
  startNodes?: Array<{ id: string; label: string }>;
  endNodes?: Array<{ id: string; label: string }>;
  activeStartNodeId?: string;
  activeEndNodeId?: string;
  onSelectActiveStart?: (nodeId: string) => void;
  onSelectActiveEnd?: (nodeId: string) => void;
}

function itemKey(item: FlowListItem): string {
  return `${item.source}:${item.id}`;
}

export function FlowPicker({
  items,
  selectedFlowId,
  selectedFlowSource,
  running,
  onSelect,
  onCreateTemporary,
  onSaveCurrent,
  onDeleteSaved,
  startNodes = [],
  endNodes = [],
  activeStartNodeId,
  activeEndNodeId,
  onSelectActiveStart,
  onSelectActiveEnd,
}: FlowPickerProps) {
  const templateItems = items.filter((i) => i.source === "template");
  const temporaryItems = items.filter((i) => i.source === "temporary");
  const savedItems = items.filter((i) => i.source === "saved");
  const selectedValue = selectedFlowSource && selectedFlowId ? `${selectedFlowSource}:${selectedFlowId}` : undefined;
  const canDeleteSelected = selectedFlowSource === "saved" && !!selectedFlowId;
  const isTemporary = selectedFlowSource === "temporary";

  return (
    <div className="border-b border-border bg-card/80 backdrop-blur-panel px-4 py-2 flex items-center gap-2">
      <div className="min-w-[260px]">
        <Select
          value={selectedValue}
          onValueChange={(value) => {
            const idx = value.indexOf(":");
            if (idx === -1) return;
            const source = value.slice(0, idx) as FlowSource;
            const flowId = value.slice(idx + 1);
            onSelect(flowId, source);
          }}
        >
          <SelectTrigger className="h-8 forgis-text-detail text-[var(--gunmetal-50)]">
            <SelectValue placeholder="Select flow" />
          </SelectTrigger>
          <SelectContent>
            <div className="px-2 py-1 forgis-text-caption text-muted-foreground uppercase tracking-wide">Templates</div>
            {templateItems.map((item) => (
              <SelectItem key={itemKey(item)} value={itemKey(item)}>
                {item.name}
              </SelectItem>
            ))}

            <div className="px-2 py-1 mt-1 forgis-text-caption text-muted-foreground uppercase tracking-wide">Temporary</div>
            {temporaryItems.length === 0 && (
              <div className="px-2 py-1.5 forgis-text-caption text-muted-foreground">No temporary flows</div>
            )}
            {temporaryItems.map((item) => (
              <SelectItem key={itemKey(item)} value={itemKey(item)}>
                {item.name}
              </SelectItem>
            ))}

            <div className="px-2 py-1 mt-1 forgis-text-caption text-muted-foreground uppercase tracking-wide">Saved</div>
            {savedItems.length === 0 && (
              <div className="px-2 py-1.5 forgis-text-caption text-muted-foreground">No saved flows</div>
            )}
            {savedItems.map((item) => (
              <SelectItem key={itemKey(item)} value={itemKey(item)}>
                {item.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <Button
        variant="outline"
        size="sm"
        className="h-8"
        onClick={onCreateTemporary}
        disabled={running}
      >
        New Temporary
      </Button>

      <Button
        variant="outline"
        size="sm"
        className="h-8 gap-1"
        onClick={onSaveCurrent}
        disabled={running}
      >
        <Save className="w-3.5 h-3.5" />
        Save
      </Button>

      <Button
        variant="outline"
        size="sm"
        className="h-8 gap-1"
        onClick={() => {
          if (!selectedFlowId) return;
          onDeleteSaved(selectedFlowId);
        }}
        disabled={running || !canDeleteSelected}
      >
        <Trash2 className="w-3.5 h-3.5" />
        Delete
      </Button>

      {isTemporary && (
        <span className="forgis-text-caption text-amber-500 uppercase tracking-wide">Unsaved temporary flow</span>
      )}

      <div className="ml-auto flex items-center gap-2">
        <span className="forgis-text-caption text-muted-foreground uppercase tracking-wide">Active Start</span>
        <div className="min-w-[170px]">
          <Select
            value={activeStartNodeId}
            onValueChange={(value) => onSelectActiveStart?.(value)}
          >
            <SelectTrigger className="h-8 forgis-text-detail text-[var(--gunmetal-50)]">
              <SelectValue placeholder="Pick start" />
            </SelectTrigger>
            <SelectContent>
              {startNodes.map((node) => (
                <SelectItem key={node.id} value={node.id}>
                  {node.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <span className="forgis-text-caption text-muted-foreground uppercase tracking-wide">Active End</span>
        <div className="min-w-[170px]">
          <Select
            value={activeEndNodeId}
            onValueChange={(value) => onSelectActiveEnd?.(value)}
          >
            <SelectTrigger className="h-8 forgis-text-detail text-[var(--gunmetal-50)]">
              <SelectValue placeholder="Pick end" />
            </SelectTrigger>
            <SelectContent>
              {endNodes.map((node) => (
                <SelectItem key={node.id} value={node.id}>
                  {node.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
    </div>
  );
}
