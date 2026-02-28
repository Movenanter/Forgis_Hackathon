import { Activity, Bot, Cpu } from "lucide-react";
import type { DeviceType, DeviceStatus, Device } from "@/types";

// ── Icon mapping ─────────────────────────────────────────────

export const DEVICE_ICONS: Record<DeviceType, React.ComponentType<{ className?: string }>> = {
  robot: Bot,
  plc: Cpu,
  sensor: Activity,
};

// ── Status display ───────────────────────────────────────────

export const STATUS_COLOR: Record<DeviceStatus, string> = {
  connected: "var(--status-healthy)",
  warning: "var(--orange)",
  disconnected: "var(--status-critical)",
};

export const STATUS_LABEL: Record<DeviceStatus, string> = {
  connected: "Connected",
  warning: "Warning",
  disconnected: "Offline",
};

// ── Vendor brands per device type ────────────────────────────

export const BRANDS: Record<DeviceType, string[]> = {
  robot: ["Universal Robots", "ABB", "KUKA", "Fanuc", "Yaskawa", "Doosan"],
  plc: ["Siemens", "Rockwell Allen-Bradley", "Beckhoff", "Schneider Electric", "Omron"],
  sensor: ["Sick", "Pepperl+Fuchs", "Banner Engineering", "ifm", "Balluff"],
};

// ── Default devices (pre-populated) ─────────────────────────

export const DEFAULT_DEVICES: Device[] = [
  {
    id: "plc-default",
    name: "S7-1200",
    vendor: "Siemens",
    type: "plc",
    status: "connected",
    ip: "192.168.1.100",
  },
  {
    id: "plc-labelling",
    name: "SPR210 Labelling",
    vendor: "Siemens",
    type: "plc",
    status: "connected",
    ip: "192.168.1.101",
  },
];

// ── Add-device form state ────────────────────────────────────

export interface DeviceFormData {
  type: DeviceType | "";
  brand: string;
  robotModel: string;
  name: string;
  apiEndpoint: string;
}

export const EMPTY_FORM: DeviceFormData = {
  type: "",
  brand: "",
  robotModel: "",
  name: "",
  apiEndpoint: "",
};
