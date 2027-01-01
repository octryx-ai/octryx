// The authenticated shell advertises installed SDKs. Backend routes enforce the same boundary.
export const officeAvailable = typeof document !== "undefined"
  && document.querySelector?.('meta[name="octryx-office"]')?.getAttribute("content") === "enabled";
export const officeRenderAvailable = officeAvailable
  && document.querySelector?.('meta[name="octryx-office-render"]')?.getAttribute("content") === "enabled";
