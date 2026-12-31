export const START_SECTION_ID = "work-detail-start";
export const PLAN_SECTION_ID = "work-detail-plan";

export function scrollToStartSection() {
  setTimeout(() => {
    if (typeof document === "undefined") return;
    document.getElementById(START_SECTION_ID)?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, 0);
}

/** Moves the keyboard to the plan as well, so Tab continues at its decision. */
export function scrollToPlanSection() {
  const section = typeof document === "undefined" ? null : document.getElementById(PLAN_SECTION_ID);
  if (!section) return;
  section.tabIndex = -1;
  section.focus({ preventScroll: true });
  section.scrollIntoView?.({ block: "start", behavior: "smooth" });
}
