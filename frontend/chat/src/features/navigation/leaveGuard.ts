// A page with unsaved edits holds the app's navigation until the user confirms. The page shows its own dialog; the
// navigation asks here before it changes the address or the shown page.
import { AREA_TAB_EVENT } from "../../areaTabEvent";
import { ACTIVE_WORKSPACE_EVENT } from "../workspace/activeWorkspace";

type Ask = (leave: () => void) => void;
type Guard = { ask: Ask; address: string; active: boolean };

let guard: Guard | null = null;
// Set for the one history step the user has confirmed.
let stepConfirmed = false;

/** Holds navigations while the page has unsaved edits; `ask` gets the held one to run once confirmed. */
export function holdNavigation(ask: Ask): () => void {
  const held: Guard = { ask, address: window.location.href, active: true };
  // The address of the open page can change below it, for example with the active Workspace.
  const follow = () => { held.address = window.location.href; };
  const events = [AREA_TAB_EVENT, ACTIVE_WORKSPACE_EVENT];
  events.forEach((name) => window.addEventListener(name, follow));
  guard = held;
  return () => {
    held.active = false;
    if (guard === held) guard = null;
    events.forEach((name) => window.removeEventListener(name, follow));
  };
}

export function whenMayLeave(leave: () => void) {
  const held = guard;
  if (!held) {
    leave();
    return;
  }
  held.ask(() => {
    guard = null;
    try {
      leave();
    } finally {
      // A navigation cancelled further on keeps the page, so its edits stay guarded.
      if (held.active) guard = held;
    }
  });
}

/** Restore the current address until the user confirms the history step. */
export function holdHistoryStep(event: Event) {
  if (stepConfirmed) {
    stepConfirmed = false;
    return;
  }
  if (!guard) return;
  event.stopImmediatePropagation();
  window.history.pushState(null, "", guard.address);
  guard.ask(() => {
    stepConfirmed = true;
    window.history.back();
  });
}
