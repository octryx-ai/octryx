import { WORKFLOW_RUNS_PATH } from "./workflowRunRequests";
import { POOL_DEVICE_ID, type ExecutionTarget } from "../devices/executionTarget";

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

export function runtimeTargetsPath(projectId: string | null | undefined): string {
  const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  return `${WORKFLOW_RUNS_PATH}/runtime-targets${query}`;
}

const isTarget = (value: unknown): value is RuntimeTarget => {
  if (!value || typeof value !== "object") return false;
  const target = value as Record<string, unknown>;
  if (target.kind === "auto" || target.kind === "server" || target.kind === "terminal") return true;
  return target.kind === "device" && typeof target.device_id === "string" && typeof target.folder === "string";
};

export function readRuntimeTargetChoices(raw: unknown): RuntimeTargetChoices {
  const payload = (raw ?? {}) as { options?: unknown; default?: unknown };
  const options = Array.isArray(payload.options)
    ? payload.options.filter((item): item is RuntimeTargetOption => {
        const option = item as Partial<RuntimeTargetOption> | null;
        return !!option && typeof option.key === "string" && typeof option.label === "string" && isTarget(option.target);
      })
    : [];
  const fallback = options[0]?.key ?? "server";
  const chosen = typeof payload.default === "string" && options.some((option) => option.key === payload.default)
    ? payload.default
    : fallback;
  return { options, default: chosen };
}

export function runtimeTargetText(target: RunRuntimeTarget | null | undefined): string | null {
  if (!target) return null;
  if (target.kind !== "device") return `Runs on ${target.label}`;
  return `Runs on ${target.label}${target.online === false ? " · offline" : ""}`;
}

export function runtimeTargetReason(target: RunRuntimeTarget | null | undefined): string | null {
  if (!target) return null;
  if (target.resolved_from !== "auto") return "Chosen when started";
  const reason = typeof target.reason === "string" ? target.reason.trim() : "";
  return reason ? `Chosen automatically: ${reason}` : "Chosen automatically";
}

// The server refuses anything else.
export function composerTargetOf(target: RunRuntimeTarget | null | undefined): ExecutionTarget | null {
  if (!target || target.kind !== "device" || !target.device_id || !target.folder) return null;
  // A pool run's thread names no runner and no folder: the pool keeps it on the run's runner and its folder.
  if (target.pool) return { kind: "device", deviceId: POOL_DEVICE_ID, folder: "",
    profile: target.profile === "seat" ? "seat" : "governed", model: target.model ?? "" };
  return { kind: "device", deviceId: target.device_id, folder: target.folder,
    profile: target.profile === "seat" ? "seat" : "governed", model: target.model ?? "" };
}
