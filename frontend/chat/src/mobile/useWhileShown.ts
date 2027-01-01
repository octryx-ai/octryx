// A chat that starts after its page was left must not replace the page the person is on; it is in the chat list.

import { useEffect, useRef } from "react";

export function useWhileShown<Args extends unknown[]>(run: ((...args: Args) => void) | undefined) {
  const shown = useRef(true);
  useEffect(() => {
    shown.current = true;
    return () => {
      shown.current = false;
    };
  }, []);
  return (...args: Args) => {
    if (shown.current) run?.(...args);
  };
}
