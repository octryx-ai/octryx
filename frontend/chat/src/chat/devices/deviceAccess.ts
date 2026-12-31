import type { MyDevice } from "../../features/devices/devicesModel";
import { runsOnOwnDevice, type ExecutionTarget } from "../../features/devices/executionTarget";

export type DeviceAccess = "pool" | "checking" | "unknown" | "listed" | "unlisted";

/** `readFor`: the target device id ("" for none) that was current when the list was read. */
export type DeviceList = { state: "loading" | "failed" | "ready"; items: MyDevice[]; readFor: string };

export function deviceAccess(target: ExecutionTarget, list: DeviceList): DeviceAccess {
  if (target.kind !== "device" || !runsOnOwnDevice(target)) return "pool";
  if (list.state === "loading") return "checking";
  if (list.state === "failed") return "unknown";
  if (list.items.some((device) => device.id === target.deviceId)) return "listed";
  // A list read for an earlier target cannot rule this device out: it may have been connected since.
  return list.readFor === target.deviceId ? "unlisted" : "checking";
}

/** The device id to ask the models for; null: do not ask. The pool is no device, so its rows are asked without one. */
export function modelLookupDevice(access: DeviceAccess, deviceId: string): string | null {
  if (access === "pool") return "";
  return access === "checking" || access === "unlisted" ? null : deviceId;
}

export function isNotOwnerRefusal(error: unknown): boolean {
  return (error as { code?: unknown } | null)?.code === "device_target_not_owner";
}
