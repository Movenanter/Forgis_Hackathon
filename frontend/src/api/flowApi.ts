import { postJson } from "./httpClient";
import type { Flow } from "@/types";

export type FlowTemplateId =
  | "abb_test_move_flow"
  | "abb_right_move_flow"
  | "abb_left_move_flow"
  | "abb_gripper_skill_test_flow";

export async function generateFlow(prompt: string, flowId?: FlowTemplateId): Promise<Flow> {
  return postJson<Flow>("/flows/generate", { prompt, flow_id: flowId });
}

export async function startFlow(flow: Flow): Promise<void> {
  await postJson(`/flows/${flow.id}/start`, { flow });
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
