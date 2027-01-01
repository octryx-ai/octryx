import { useMemo } from "react";
import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { promptAreaText, subGroupText } from "./promptAreaText";
import { TOOL_KEYED_AREAS, groupPromptItems, searchPromptItems, type PromptGroup } from "./promptCatalogSearch";
import { isOverridden, subGroupsOf } from "./promptCatalogModel";
import type { PromptListItem } from "./promptCatalogTypes";

type Props = { items: PromptListItem[]; query: string; onOpen: (key: string) => void };

// Every key is reviewed; the risk only says how much a change can break.
export function RiskBadge({ risk }: { risk: string }) {
  const locale = useLocale();
  return (
    <span className={`admin-panel__badge admin-panel__badge--${risk === "high" ? "warning" : "inactive"}`}>
      {risk === "high" ? t(locale, "high risk", "hohes Risiko") : t(locale, "standard", "normal")}
    </span>
  );
}

function publishedLabel(item: PromptListItem, locale: Locale): string {
  const shipped = t(locale, "Shipped", "Mitgeliefert");
  if (!item.published) return shipped;
  return `${isOverridden(item) ? t(locale, "Override", "Eigener Text") : shipped} v${item.published.version}`;
}

// An area whose keys carry a sub-group (run texts: continuation, pipeline, ...) shows one titled block per
// sub-group, in the server's order; the group names come from the key spec, never from this file.
function sectionsOf(items: PromptListItem[]): Array<{ label: string | null; items: PromptListItem[] }> {
  if (!items.some((item) => item.group)) return [{ label: null, items }];
  return subGroupsOf(items);
}

function PromptKeyRow({ item, onOpen }: { item: PromptListItem; onOpen: Props["onOpen"] }) {
  const locale = useLocale();
  return (
    <tr>
      <td>
        <code className="ws-mono pc-key">{item.key}</code>
      </td>
      <td>{item.title}</td>
      <td>
        <RiskBadge risk={item.risk} />
      </td>
      <td className="admin-panel__cell--muted" data-label={t(locale, "Published", "Veröffentlicht")}>{publishedLabel(item, locale)}</td>
      <td data-label={t(locale, "Open", "Offen")}>{item.open_versions || "—"}</td>
      <td>
        <button type="button" className="admin-panel__action-btn pc-open" onClick={() => onOpen(item.key)}>
          {t(locale, "Open", "Öffnen")}
        </button>
      </td>
    </tr>
  );
}

function PromptGroupTable({ group, onOpen }: { group: PromptGroup; onOpen: Props["onOpen"] }) {
  const locale = useLocale();
  return (
    <table className="admin-panel__table pc-table" data-testid={`pc-area-${group.id}`}>
      <thead>
        <tr>
          <th>{t(locale, "Key", "Schlüssel")}</th>
          <th>{t(locale, "Title", "Titel")}</th>
          <th>{t(locale, "Risk", "Risiko")}</th>
          <th>{t(locale, "Published", "Veröffentlicht")}</th>
          <th>{t(locale, "Open", "Offen")}</th>
          <th aria-label={t(locale, "Actions", "Aktionen")} />
        </tr>
      </thead>
      {sectionsOf(group.items).map((section) => (
        <tbody key={section.label ?? "all"}>
          {section.label ? (
            <tr className="pc-subgroup">
              <th colSpan={6} scope="rowgroup">{subGroupText(section.label, locale)}</th>
            </tr>
          ) : null}
          {section.items.map((item) => <PromptKeyRow key={item.key} item={item} onOpen={onOpen} />)}
        </tbody>
      ))}
    </table>
  );
}

// The area's readable name with its technical key and what its texts are for; a tool's group is named by the tool.
function PromptGroupSummary({ group }: { group: PromptGroup }) {
  const locale = useLocale();
  const { area } = group.items[0];
  const words = TOOL_KEYED_AREAS.has(area) ? null : promptAreaText(area, locale);
  const count = group.items.length;
  return (
    <summary className="pc-group__summary">
      <span className="pc-group__label">{words?.name ?? group.label}</span>
      {words ? <code className="ws-mono pc-group__key">{group.label}</code> : null}
      <span className="ws-muted">
        {count} {count === 1 ? t(locale, "key", "Schlüssel") : t(locale, "keys", "Schlüssel")}
        {group.openVersions ? ` · ${group.openVersions} ${t(locale, "open", "offen")}` : ""}
      </span>
      {words ? <span className="ws-muted pc-group__about">{words.about}</span> : null}
    </summary>
  );
}

// The registered keys matching the search, grouped by area (prompts) or by tool (tool and MCP
// descriptions). Groups are collapsed until opened; a search opens every matching group.
export function PromptCatalogList({ items, query, onOpen }: Props) {
  const locale = useLocale();
  const groups = useMemo(() => groupPromptItems(searchPromptItems(items, query)), [items, query]);
  const searching = Boolean(query.trim());
  if (!items.length) return <div className="admin-panel__empty-state">{t(locale, "No prompt keys are registered.", "Keine Prompt-Schlüssel vorhanden.")}</div>;
  if (!groups.length) return <div className="admin-panel__empty-state">{t(locale, "No key matches this search.", "Kein Schlüssel passt zu dieser Suche.")}</div>;
  const keys = groups.reduce((sum, group) => sum + group.items.length, 0);
  return (
    <div className="pc-list">
      <span className="ws-muted">
        {t(locale,
          `${keys} keys in ${groups.length} groups. “Shipped” is the text the platform ships with; an override replaces it after a second person's review.`,
          `${keys} Schlüssel in ${groups.length} ${groups.length === 1 ? "Gruppe" : "Gruppen"}. „Mitgeliefert“ ist der Text, der mit der Plattform kommt. Ein eigener Text ersetzt ihn, sobald eine zweite Person ihn geprüft hat.`)}
      </span>
      {groups.map((group) => (
        <details className="pc-group" key={`${group.id}:${searching}`} open={searching || groups.length === 1 || undefined}>
          <PromptGroupSummary group={group} />
          <PromptGroupTable group={group} onOpen={onOpen} />
        </details>
      ))}
    </div>
  );
}
