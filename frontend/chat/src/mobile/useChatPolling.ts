// Polls the mobile chat: every second while a turn runs, every two while the Server answers, else slower.

import { useEffect, useState } from "react";
import type { MobileError } from "./mobileSession";

/** Why the last poll failed, "" once one succeeds; kept apart from the page's send error, which a poll never clears. */
export function useChatPolling(
  refresh: () => Promise<void>,
  live: boolean,
  waitingOnServer: boolean,
): string {
  const [loadError, setLoadError] = useState("");
  useEffect(() => {
    let stopped = false;
    let timer = 0;
    const settle = (error: string) => {
      if (!stopped) setLoadError(error);
    };
    const tick = () => {
      refresh()
        .then(
          () => settle(""),
          (reason: MobileError) =>
            settle(
              reason.code
                ? reason.code.replace(/_/g, " ")
                : "Could not load the chat.",
            ),
        )
        .finally(() => {
          if (!stopped)
            timer = window.setTimeout(
              tick,
              document.hidden
                ? 15000
                : live
                  ? 1000
                  : waitingOnServer
                    ? 2000
                    : 8000,
            );
        });
    };
    tick();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [refresh, live, waitingOnServer]);
  return loadError;
}
