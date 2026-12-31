export const AREA_TAB_EVENT = "octryx:area-tab";

/** Replaces the address after a page switch inside an area and tells its readers (the page help). */
export function replacePageAddress(href: string) {
  if (href === window.location.href) return;
  window.history.replaceState(window.history.state, "", href);
  window.dispatchEvent(new Event(AREA_TAB_EVENT));
}
