// The models a device profile offers in a Workspace, and whether the platform refused the lookup to this person.
import { useEffect, useState } from "react";

import { loadDeviceRunModels } from "../../features/devices/devicesApi";
import { isNotOwnerRefusal, type modelLookupDevice } from "./deviceAccess";
import { readDeviceModels, type DeviceModels } from "./deviceModelsModel";

/** `lookup` is the device to ask, as `modelLookupDevice` answers it; null asks nothing. */
export function useDeviceModelRows(projectId: string, profile: string, lookup: ReturnType<typeof modelLookupDevice>) {
  const [rows, setRows] = useState<DeviceModels | null>(null);
  const [refused, setRefused] = useState(false);

  useEffect(() => {
    setRefused(false);
    if (!projectId || lookup === null) {
      setRows(null);
      return undefined;
    }
    let current = true;
    loadDeviceRunModels(projectId, profile, lookup)
      .then((raw) => { if (current) setRows(readDeviceModels(raw)); })
      .catch((error) => {
        if (!current) return;
        setRows(null);
        setRefused(isNotOwnerRefusal(error));
      });
    return () => { current = false; };
  }, [projectId, profile, lookup]);

  return { rows, refused };
}
