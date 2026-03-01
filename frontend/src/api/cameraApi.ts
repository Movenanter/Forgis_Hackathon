import { getJson, postJson } from "./httpClient";

export interface CameraStateResponse {
  connected: boolean;
  streaming: boolean;
  stream_enabled: boolean;
  frame_size?: { width: number; height: number } | null;
  last_detection?: {
    x: number;
    y: number;
    width: number;
    height: number;
    confidence: number;
    class_name: string;
  } | null;
}

export interface CameraCaptureResponse {
  success: boolean;
  capture: {
    capture_id: string;
    timestamp: number;
    image_file: string;
    image_path: string;
    jpeg_quality: number;
    robot_state?: Record<string, unknown> | null;
    camera_calibration?: Record<string, unknown> | null;
    notes?: string | null;
  };
}

export async function startCameraStream(fps = 15): Promise<void> {
  await postJson("/camera/stream/start", { fps });
}

export async function stopCameraStream(): Promise<void> {
  await postJson("/camera/stream/stop");
}

export async function getCameraState(): Promise<CameraStateResponse> {
  return getJson("/camera/state");
}

export async function captureCameraSnapshot(
  quality = 90,
  notes?: string,
): Promise<CameraCaptureResponse> {
  return postJson("/camera/capture", { quality, notes });
}
