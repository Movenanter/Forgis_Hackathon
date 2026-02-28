import { deleteJson, postJson, getJson } from "./httpClient";
import type { Flow, SkillInfo } from "@/types";

export type FlowTemplateId =
  | "abb_test_move_flow"
  | "abb_right_move_flow"
  | "abb_left_move_flow"
  | "abb_gripper_skill_test_flow";

export const FLOW_TEMPLATE_OPTIONS: Array<{ id: FlowTemplateId; name: string }> = [
  { id: "abb_test_move_flow", name: "ABB Joint + Linear Both Arms" },
  { id: "abb_right_move_flow", name: "ABB Right Arm Joint + Linear" },
  { id: "abb_left_move_flow", name: "ABB Left Arm Joint + Linear" },
  { id: "abb_gripper_skill_test_flow", name: "ABB Gripper Skills Test" },
];

export async function generateFlow(prompt: string, flowId?: FlowTemplateId): Promise<Flow> {
  return postJson<Flow>("/flows/generate", { prompt, flow_id: flowId });
}

export interface StartFlowOptions {
  expectedFirstSkills?: string[];
  debugGripperOnly?: boolean;
}

export async function startFlow(flow: Flow, flowIdOverride?: string, options?: StartFlowOptions): Promise<void> {
  await postJson(`/flows/${flowIdOverride ?? flow.id}/start`, {
    flow,
    expected_first_skills: options?.expectedFirstSkills,
    debug_gripper_only: options?.debugGripperOnly ?? false,
  });
}

export async function pauseFlow(): Promise<void> {
  await postJson("/flows/pause");
}

export async function resumeFlow(): Promise<void> {
  await postJson("/flows/resume");
}

export async function abortFlow(): Promise<void> {
  await postJson("/flows/abort");
}

export async function finishFlow(): Promise<void> {
  await postJson("/flows/finish");
}

export async function fetchSkills(): Promise<SkillInfo[]> {
  const res = await getJson<{ skills: SkillInfo[] }>("/skills");
  return res.skills;
}

export async function fetchSkillByName(skillName: string): Promise<SkillInfo> {
  return getJson<SkillInfo>(`/skills/${encodeURIComponent(skillName)}`);
}

export interface BackendFlowStep {
  id: string;
  skill: string;
  executor: "robot" | "camera" | "io_robot" | "io_machine";
  params?: Record<string, unknown>;
  store_result?: string | null;
  error_handling?: {
    strategy: "stop" | "retry" | "skip" | "fallback";
    max_retries: number;
    retry_delay_ms: number;
    fallback_skill?: string | null;
  };
  timeout_ms?: number;
}

export interface BackendFlowState {
  name: string;
  steps: BackendFlowStep[];
}

export interface BackendFlowTransition {
  type: "sequential" | "conditional";
  from_state: string;
  to_state: string;
  condition?: string | null;
}

export interface BackendFlowSchema {
  id: string;
  name: string;
  initial_state: string;
  loop?: boolean;
  variables?: Record<string, unknown>;
  states: BackendFlowState[];
  transitions: BackendFlowTransition[];
}

export async function listFlows(): Promise<string[]> {
  const res = await getJson<{ flows: string[] }>("/flows");
  return res.flows;
}

export async function getFlow(flowId: string): Promise<Flow> {
  return getJson<Flow>(`/flows/${flowId}/graph`);
}

export async function saveFlow(flow: BackendFlowSchema): Promise<void> {
  await postJson("/flows", flow);
}

export async function deleteFlow(flowId: string): Promise<void> {
  await deleteJson(`/flows/${flowId}`);
}
