// The webhook direction lives in the address: a reload of the tab's data remounts the page, and Outbound must survive it.
export type WebhooksView = "inbound" | "outbound";

const PARAM = "webhooks_view";

export function readWebhooksView(): WebhooksView {
  const search = typeof window === "undefined" ? "" : window.location?.search ?? "";
  return new URLSearchParams(search).get(PARAM) === "outbound" ? "outbound" : "inbound";
}

export function writeWebhooksView(view: WebhooksView): void {
  if (typeof window === "undefined" || !window.history?.replaceState) return;
  const params = new URLSearchParams(window.location.search);
  if (view === "outbound") params.set(PARAM, view);
  else params.delete(PARAM);
  const query = params.toString();
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash ?? ""}`);
}
