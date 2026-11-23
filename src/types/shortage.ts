export type SignalKind =
  | "new_shortage"
  | "new_tension"
  | "discontinued"
  | "back_in_stock"
  | "status_change"
  | "removed";

export type Priority = "HIGH" | "MEDIUM" | "LOW";

// One shortage signal, as served by `GET /api/shortages/signals`.
export type Signal = {
  cis: string;
  cip13: string | null;
  // Null when the CIS is missing from the specialties file.
  name: string | null;
  holder: string | null;
  kind: SignalKind;
  status: number;
  label: string;
  updated: string;
  ansmUrl: string;
  isMitm: boolean;
  // Number of available same-substance alternatives.
  alternatives: number;
  priority: Priority;
  synthetic: boolean;
  demoCase: boolean;
  substance: { key: string; label: string };
  // The status this line had in the previous snapshot; present only when it differs.
  previousStatus?: number;
};

export type SignalsResponse = {
  snapshotDate: string;
  sourceUpdated: string | null;
  since: string;
  signals: Signal[];
};
