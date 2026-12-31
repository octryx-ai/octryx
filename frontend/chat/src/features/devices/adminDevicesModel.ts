// Admin › Platform › Devices: every user's devices from GET /api/v1/admin/devices, without their folders.
// Pure reading and labels, so the page and its tests share them.

import { text, type Locale } from "../../i18n/index";

export type AdminDevice = {
  id: string;
  name: string;
  os: string;
  status: string;
  ownerName: string;
  connected: boolean;
  paused: boolean;
  lastSeenAt: string | null;
  createdAt: string | null;
  revokedAt: string | null;
  clientVersion: string | null;
  serviceKind: string | null;
  profiles: string[];
  folderCount: number;
  runningJobs: number;
  maxParallelJobs: number;
};

const str = (value: unknown): string | null => (typeof value === "string" && value ? value : null);
const num = (value: unknown): number => (typeof value === "number" && Number.isFinite(value) ? value : 0);

export function readAdminDevices(raw: unknown): AdminDevice[] {
  const items = (raw as { items?: unknown } | null)?.items;
  if (!Array.isArray(items)) return [];
  return items.flatMap((entry) => {
    const item = (entry ?? {}) as Record<string, unknown>;
    if (typeof item.id !== "string" || typeof item.name !== "string") return [];
    return [{
      id: item.id,
      name: item.name,
      os: String(item.os ?? ""),
      status: String(item.status ?? ""),
      ownerName: str(item.owner_name) ?? "unknown user",
      connected: item.connected === true,
      paused: item.paused === true,
      lastSeenAt: str(item.last_seen_at),
      createdAt: str(item.created_at),
      revokedAt: str(item.revoked_at),
      clientVersion: str(item.client_version),
      serviceKind: str(item.service_kind),
      profiles: Array.isArray(item.profiles) ? item.profiles.filter((p): p is string => typeof p === "string") : [],
      folderCount: num(item.folder_count),
      runningJobs: num(item.running_jobs),
      maxParallelJobs: num(item.max_parallel_jobs),
    }];
  });
}

/** One state word per device; only revoked and offline carry colour (attention), online is neutral. */
export function adminDeviceState(
  device: AdminDevice, locale: Locale = "en",
): { label: string; tone: "neutral" | "attention" | "info" } {
  if (device.status !== "active") return { label: text(locale, "Revoked", "Widerrufen"), tone: "neutral" };
  if (device.paused) return { label: text(locale, "Paused", "Pausiert"), tone: "attention" };
  if (device.connected) {
    return device.runningJobs > 0 ? { label: text(locale, "Working", "Arbeitet"), tone: "info" } : { label: "Online", tone: "neutral" };
  }
  return { label: "Offline", tone: "neutral" };
}

export const isRevocable = (device: AdminDevice) => device.status === "active";

export type DeviceStateFilter = "all" | "connected" | "offline" | "paused" | "revoked";

function inState(device: AdminDevice, state: DeviceStateFilter): boolean {
  if (state === "all") return true;
  if (device.status !== "active") return state === "revoked";
  if (state === "paused") return device.paused;
  if (state === "connected") return device.connected;
  return state === "offline" && !device.connected;
}

/** Devices whose name or owner contains the query, in the chosen state. */
export function filterDevices(devices: AdminDevice[], query: string, state: DeviceStateFilter): AdminDevice[] {
  const wanted = query.trim().toLowerCase();
  return devices.filter((device) => inState(device, state)
    && (!wanted || device.name.toLowerCase().includes(wanted) || device.ownerName.toLowerCase().includes(wanted)));
}

const lastActivity = (device: AdminDevice): number => {
  if (device.connected) return Infinity;
  const seen = device.lastSeenAt ? Date.parse(device.lastSeenAt) : NaN;
  return Number.isNaN(seen) ? -Infinity : seen;
};

/** Connected devices first, then the most recently seen; one never seen comes last. */
export function sortDevices(devices: AdminDevice[]): AdminDevice[] {
  return [...devices].sort((a, b) => {
    const left = lastActivity(a);
    const right = lastActivity(b);
    return left === right ? 0 : left > right ? -1 : 1;
  });
}
