// Notices that an open approval was decided elsewhere: on opening, on coming back to the app, on a pull and while it shows.

import { useEffect, useRef } from "react";
import { loadDecidableApprovals } from "./mobileApi";
import { readDecidable } from "./phoneApprovals";
import { REFRESH_EVENT } from "./pullToRefresh";

const POLL_MS = 15000;

export function useApprovalWatch(approvalId: string, waiting: boolean, onGone: () => void) {
  const gone = useRef(onGone);
  gone.current = onGone;
  useEffect(() => {
    if (!waiting) return;
    let alive = true;
    const check = async () => {
      if (document.hidden) return;
      try {
        const answer = (await loadDecidableApprovals()) as { items?: unknown } | null;
        if (!alive || !Array.isArray(answer?.items)) return;
        if (!readDecidable(answer).some((item) => item.id === approvalId)) gone.current();
      } catch {
        // Not reachable: the buttons stay, the server still refuses what no longer waits.
      }
    };
    const run = () => void check();
    run();
    const timer = window.setInterval?.(run, POLL_MS);
    document.addEventListener("visibilitychange", run);
    window.addEventListener?.(REFRESH_EVENT, run);
    return () => {
      alive = false;
      if (timer) window.clearInterval(timer);
      document.removeEventListener("visibilitychange", run);
      window.removeEventListener?.(REFRESH_EVENT, run);
    };
  }, [approvalId, waiting]);
}
