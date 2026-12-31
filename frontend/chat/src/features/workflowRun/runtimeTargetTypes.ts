// auto is resolved by the server at start; the run then carries the concrete target.
export type RuntimeTarget =
  | { kind: "auto" }
  | { kind: "server" }
  | { kind: "terminal" }
  | { kind: "device"; device_id: string; folder: string; profile: string; model?: string };

export type RuntimeTargetOption = { key: string; label: string; target: RuntimeTarget; online?: boolean; help?: string };

export type RunRuntimeTarget = {
  kind: string;
  label: string;
  device_id?: string;
  device_name?: string;
  folder?: string;
  profile?: string;
  model?: string;
  online?: boolean;
  // A run on the server runners: its device id names one runner, but the thread sends to the pool.
  pool?: boolean;
  resolved_from?: string;
  reason?: string;
};

export type RuntimeTargetChoices = { options: RuntimeTargetOption[]; default: string };
