/** Maximum items per container displayed in the station map. */
export const CONTAINER_CAPACITY = 25;

/** Flow ID that triggers QC-mode zone labels. */
export const QC_FLOW_ID = "pick_and_place_qc";

/** Zone display labels for the standard pick-and-place flow. */
export const ZONE_LABELS_V2: Record<string, string> = {
  Zone_A: "MXP-30",
  Zone_B: "MXP Speed",
  Zone_C: "MXP Torque",
};

/** Zone display labels for the quality-control flow. */
export const ZONE_LABELS_QC: Record<string, string> = {
  Zone_A: "MXP-30",
  Zone_B: "Scrap",
  Zone_C: "MXP Torque",
};
