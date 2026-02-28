import { Bot, Cpu } from "lucide-react";
import type { NodeCreatorState } from "@/types";

// ── Executor icon mapping (used in flow nodes) ──────────────

export const EXECUTOR_ICONS: Record<string, React.ComponentType<{ size?: number; className?: string }>> = {
  robot: Bot,
  io_robot: Cpu,
  io_machine: Cpu,
};

// ── Node creator config ─────────────────────────────────────

export const NODE_TYPES = [
  { value: "robot_action", label: "Robot Action" },
  { value: "sensors", label: "Sensors" },
] as const;

export const TASKS = [
  { value: "motion", label: "Motion" },
  { value: "io", label: "I/O" },
  { value: "monitoring", label: "Monitoring" },
] as const;

export const EMPTY_CREATOR: NodeCreatorState = { nodeType: null, task: null, label: "" };
