import { createElement, useId, useState, type ReactNode, type Ref } from "react";

import { text, useLocale } from "../i18n/index";
import { openPageHelp } from "../help/usePageHelp";

// Plain .ts with createElement (no JSX, no CSS import) so every page and its unit-test loader can require it.

export type PageHeaderProps = {
  eyebrow: string;
  title: string;
  purpose?: string | null;
  workspace?: ReactNode;
  secondary?: ReactNode;
  primary?: ReactNode;
  // Admin pages portal their own controls into this container (AdminHeaderActions).
  actionsRef?: Ref<HTMLDivElement>;
  trailing?: ReactNode;
  testIds?: { eyebrow?: string; purpose?: string };
};

const HELP_ICON = [
  createElement("circle", { key: "c", cx: 12, cy: 12, r: 9 }),
  createElement("path", { key: "q", d: "M9.7 9a2.4 2.4 0 0 1 4.6.9c0 1.7-2.3 2.1-2.3 3.6" }),
  createElement("path", { key: "d", d: "M12 17h.01" }),
];

const INFO_ICON = [
  createElement("circle", { key: "c", cx: 12, cy: 12, r: 9 }),
  createElement("path", { key: "i", d: "M12 11v5.5" }),
  createElement("path", { key: "d", d: "M12 7.5h.01" }),
];

// Shows or hides the page's purpose; closed, the sentence is still the button's accessible description.
function PurposeToggle({ purposeId, open, onToggle }: { purposeId: string; open: boolean; onToggle: () => void }) {
  const label = text(useLocale(), "About this page", "Über diese Seite");
  return createElement(
    "button",
    {
      type: "button", className: "page-header__info", onClick: onToggle, "aria-label": label, title: label,
      "aria-expanded": open, "aria-controls": purposeId, "aria-describedby": purposeId,
    },
    createElement("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, ...INFO_ICON),
  );
}

export function PageHelpButton() {
  const label = text(useLocale(), "Help for this page", "Hilfe zu dieser Seite");
  return createElement(
    "button",
    { type: "button", className: "page-help-button", onClick: openPageHelp, "aria-label": label, title: label },
    createElement("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, ...HELP_ICON),
  );
}

export function openedFromSetup(search: string | undefined = globalThis.location?.search): boolean {
  try {
    return new URLSearchParams(search ?? "").get("from") === "setup";
  } catch {
    return false;
  }
}

export function PageHeader({ eyebrow, title, purpose, workspace, secondary, primary, actionsRef, trailing, testIds }: PageHeaderProps) {
  const purposeId = useId();
  const locale = useLocale();
  const returnId = openedFromSetup() ? new URLSearchParams(globalThis.location?.search).get("workspace_id") : null;
  // Remembered per title: the admin shell keeps this header while its pages change.
  const [openTitle, setOpenTitle] = useState<string | null>(null);
  const purposeOpen = openTitle === title;
  const heading = createElement("h1", { className: "page-header__title" }, title);
  return createElement(
    "header",
    { className: "page-header", "data-testid": "page-header" },
    createElement(
      "div",
      { className: "page-header__copy" },
      openedFromSetup()
        ? createElement("a", { className: "page-header__back", href: "/chat?area=help&tab=setup" + (returnId ? "&workspace_id=" + encodeURIComponent(returnId) : ""), "data-testid": "back-to-setup" },
          text(locale, "← Back to setup guide", "← Zurück zur Einrichtung"))
        : null,
      createElement("div", { className: "page-header__eyebrow", "data-testid": testIds?.eyebrow }, eyebrow),
      purpose
        ? createElement("div", { className: "page-header__title-row" }, heading, createElement(PurposeToggle, {
          purposeId, open: purposeOpen, onToggle: () => setOpenTitle(purposeOpen ? null : title),
        }))
        : heading,
      purpose
        ? createElement("p", { id: purposeId, className: "page-header__purpose", hidden: !purposeOpen, "data-testid": testIds?.purpose }, purpose)
        : null,
    ),
    createElement(
      "div",
      { className: "page-header__actions", ref: actionsRef },
      workspace ?? null,
      secondary ?? null,
      primary ?? null,
    ),
    createElement(PageHelpButton),
    trailing ?? null,
  );
}
