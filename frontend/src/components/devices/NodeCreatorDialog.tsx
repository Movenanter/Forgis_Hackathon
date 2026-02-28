import { useEffect, useMemo, useState } from "react";
import type { NodeCreatorState, SkillInfo } from "@/types";
import { NODE_TYPES, TASKS, EMPTY_CREATOR } from "@/constants/executorConfig";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface NodeCreatorDialogProps {
  open: boolean;
  onClose: () => void;
  onAdd?: (creator: NodeCreatorState) => void;
  skills?: SkillInfo[];
}

const EXECUTOR_BY_NODE_TYPE: Record<string, string> = {
  robot_action: "robot",
  sensors: "io_robot",
};

function prettifySkillName(skillName: string): string {
  return skillName.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

export function NodeCreatorDialog({ open, onClose, onAdd, skills }: NodeCreatorDialogProps) {
  const [creator, setCreator] = useState<NodeCreatorState>(EMPTY_CREATOR);
  const taskOptions = useMemo(() => {
    const expectedExecutor = creator.nodeType ? EXECUTOR_BY_NODE_TYPE[creator.nodeType] : null;
    if (!expectedExecutor) return TASKS;
    const liveOptions = (skills ?? [])
      .filter((skill) => skill.executor_type === expectedExecutor)
      .map((skill) => ({ value: skill.name, label: prettifySkillName(skill.name) }));
    return liveOptions.length > 0 ? liveOptions : TASKS;
  }, [creator.nodeType, skills]);

  // Reset creator form when panel opens
  useEffect(() => {
    if (open) setCreator(EMPTY_CREATOR);
  }, [open]);

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>New Node</DialogTitle>
          <DialogDescription>
            Configure a new node to add to the flow.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-col gap-4 py-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="node-type">Node Type</Label>
            <Select
              value={creator.nodeType ?? ""}
              onValueChange={(v) => setCreator({ nodeType: v, task: null, label: "" })}
            >
              <SelectTrigger id="node-type">
                <SelectValue placeholder="Select type..." />
              </SelectTrigger>
              <SelectContent>
                {NODE_TYPES.map((nt) => (
                  <SelectItem key={nt.value} value={nt.value}>{nt.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {creator.nodeType && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="node-task">Skill</Label>
              <Select
                value={creator.task ?? ""}
                onValueChange={(v) => setCreator((prev) => ({ ...prev, task: v, label: "" }))}
              >
                <SelectTrigger id="node-task">
                  <SelectValue placeholder="Select skill..." />
                </SelectTrigger>
                <SelectContent>
                  {taskOptions.map((t) => (
                    <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          {creator.task && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="node-label">Label</Label>
              <Input
                id="node-label"
                placeholder="Enter node label..."
                value={creator.label}
                onChange={(e) => setCreator((prev) => ({ ...prev, label: e.target.value }))}
              />
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!creator.label.trim()}
            onClick={() => { onAdd?.(creator); onClose(); }}
            className="bg-primary text-primary-foreground hover:bg-primary/80"
          >
            Create Node
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
