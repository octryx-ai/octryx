import { adminLabel } from "../../features/navigation/adminLabels";
import { text, useLocale } from "../../i18n/index";
import { createElement, useSyncExternalStore, type ChangeEvent } from "react";
import { SegmentedTabs, type SegmentedTabsProps } from "../../layout/SegmentedTabs";
import { isAdminTabRefEnabled, listAdminAreaTabRefs, type AdminPlatformFeatures } from "../../features/navigation/adminPanelAreas";
import { locateAdminPage, type AdminEntryView, type AdminViewPointer } from "../../features/navigation/adminEntries";
import { requestAdminSection } from "../config/adminPageSection";
import type { AdminTab } from "../../features/governance/adminPanelTypes.governance";

// The views of an Admin entry as segments at the top of its page; a view with several pages gets a
// second, small row (never a third). External views (Repositories, source write-back) open their
// component through `onExternal`.
// Plain .ts with createElement so the unit-test loaders can import it.

export type AdminEntryTabsProps = {
  tab: AdminTab;
  setTab: (tab: AdminTab) => void;
  isAdmin?: boolean;
  features?: AdminPlatformFeatures;
  onExternal?: (key: string) => void;
  // External keys the shell can open; an external view without one is left out.
  externalKeys?: string[];
};

function visiblePages(view: AdminEntryView, allowed: Set<AdminTab>) {
  return (view.pages ?? []).filter((page) => allowed.has(page.tab));
}

export function AdminEntryTabs({ tab, setTab, isAdmin = true, features = {}, onExternal, externalKeys = [] }: AdminEntryTabsProps) {
  const locale = useLocale();
  const location = locateAdminPage(tab);
  if (!location || location.entry.views.length === 0) return null;
  const allowed = new Set(
    listAdminAreaTabRefs("admin", isAdmin).filter((ref) => isAdminTabRefEnabled(ref, features)).map((ref) => ref.id),
  );
  const views = location.entry.views.filter((view) =>
    view.external ? externalKeys.includes(view.external) : visiblePages(view, allowed).length > 0,
  );
  const current = location.view;
  const subPages = current ? visiblePages(current, allowed) : [];
  const openView = (key: string) => {
    const target = views.find((view) => view.key === key);
    if (!target) return;
    if (target.external) onExternal?.(target.external);
    else {
      const first = visiblePages(target, allowed)[0];
      if (first) setTab(first.tab);
    }
  };
  return createElement(
    "div",
    { className: "admin-entry-tabs", "data-testid": "admin-entry-tabs" },
    createElement(
      "div",
      { className: "admin-entry-tabs__row" },
      views.length > 1
        ? createElement(EntryChooser, {
          tabs: views.map((view) => ({ key: view.key, label: adminLabel(locale, view.label) })),
          value: current?.key ?? "",
          onChange: openView,
          label: text(locale, `${location.entry.label} views`, `Ansichten für ${adminLabel(locale, location.entry.label)}`),
          idPrefix: `admin-entry-${location.entry.key}`,
          testId: "admin-entry-views",
        })
        : null,
    ),
    subPages.length > 1
      ? createElement(EntryChooser, {
        tabs: subPages.map((page) => ({ key: page.tab, label: adminLabel(locale, page.label) })),
        value: location.page?.tab ?? "",
        onChange: (key: string) => setTab(key as AdminTab),
        label: text(locale, `${current?.label ?? ""} pages`, `Seiten für ${adminLabel(locale, current?.label ?? "")}`),
        idPrefix: `admin-entry-${location.entry.key}-${current?.key ?? ""}`,
        size: "small",
        testId: "admin-entry-pages",
      })
      : null,
    current?.pointers?.length
      ? createElement(
        "div",
        { className: "admin-entry-tabs__row", "data-testid": "admin-entry-pointers" },
        current.pointers.map((pointer) => createElement(PointerLink, { key: pointer.label, pointer, setTab })),
      )
      : null,
  );
}

// A setting that lives in another entry: the link opens its home (and its register), the setting is not repeated.
function PointerLink({ pointer, setTab }: { pointer: AdminViewPointer; setTab: (tab: AdminTab) => void }) {
  const locale = useLocale();
  const open = () => {
    if (pointer.section) requestAdminSection(pointer.tab, pointer.section);
    setTab(pointer.tab);
  };
  return createElement(
    "button",
    { type: "button", className: "admin-panel__action-btn", onClick: open, "data-testid": "admin-entry-pointer" },
    adminLabel(locale, pointer.label),
  );
}

function compactMenu() {
  return typeof window === "undefined" ? undefined : window.matchMedia?.("(max-width: 42rem)");
}

function subscribeSize(refresh: () => void) {
  const query = compactMenu();
  query?.addEventListener?.("change", refresh);
  return () => query?.removeEventListener?.("change", refresh);
}

const isCompact = () => compactMenu()?.matches ?? false;

// Show one navigation control at a time. Both keep the current selection when the window changes size.
function EntryChooser(props: SegmentedTabsProps) {
  const compact = useSyncExternalStore(subscribeSize, isCompact, () => false);
  if (!compact) return createElement(SegmentedTabs, props);
  const { tabs, value, label, onChange, testId } = props;
  const selected = tabs.some((tab) => tab.key === value);
  return createElement("select", {
    className: "admin-entry-tabs__select", "aria-label": label, "data-testid": `${testId}-select`,
    value: selected ? value : "",
    onChange: (event: ChangeEvent<HTMLSelectElement>) => onChange(event.currentTarget.value),
  }, !selected ? createElement("option", { value: "", disabled: true }, label) : null,
  tabs.map((tab) => createElement("option", { key: tab.key, value: tab.key, disabled: tab.disabled }, tab.label)));
}
