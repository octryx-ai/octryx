import { useContext, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { AdminHeaderSlotContext } from "../shell/adminHeaderSlotContext";

// Without a shell (tests, embedded use) they render in place.
export function AdminHeaderActions({ children }: { children: ReactNode }) {
  const slot = useContext(AdminHeaderSlotContext);
  return slot ? createPortal(children, slot) : <>{children}</>;
}
