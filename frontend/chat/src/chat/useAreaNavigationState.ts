import { useEffect, useState } from "react";

import { writeCanonicalArea } from "../features/navigation/areaResolution";
import { holdHistoryStep } from "../features/navigation/leaveGuard";
import { readAreaNavigation, type AreaNavigation } from "./appAreaNavigation";

/** The shown area and its admin tab: one value, so the role check never sees the area of one page with the tab of another. */
export function useAreaNavigationState() {
  const [navigation, setNavigation] = useState<AreaNavigation>(() => readAreaNavigation(window.location.search));

  useEffect(() => {
    const restore = () => {
      writeCanonicalArea();
      setNavigation((previous) => readAreaNavigation(window.location.search, previous.visit + 1));
    };
    writeCanonicalArea();
    // Capturing, so a held step reaches no other popstate listener of the app.
    window.addEventListener("popstate", holdHistoryStep, true);
    window.addEventListener("popstate", restore);
    return () => {
      window.removeEventListener("popstate", holdHistoryStep, true);
      window.removeEventListener("popstate", restore);
    };
  }, []);

  return { navigation, setNavigation };
}
