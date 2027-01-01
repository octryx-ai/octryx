import { useCallback, useEffect, useState } from "react";

import { CustomDetectorDrawer } from "./CustomDetectorDrawer";
import { loadDetectorCatalog } from "./detectorsApi";
import { filterDetectors, maskLabel, readDetectorCatalog, sourceLabel } from "./detectorsModel";
import type { DetectorCatalog, DetectorRow } from "./detectorsModel";
import type { EditTarget } from "../../../features/policyEngine/policyCatalogModel";
import { refusalText } from "../../../features/policyEngine/policyEngineVersions";
import { policyText } from "../../../features/policyEngine/policyGerman";
import { text as t, useLocale } from "../../../i18n/index";
import "./detectors.css";

type Drawer = { row: DetectorRow | null } | null;

function DetectorsToolbar({ query, onQuery, category, onCategory, categories, frozen, onNew, onEditElsewhere }: {
  query: string;
  onQuery: (next: string) => void;
  category: string;
  onCategory: (next: string) => void;
  categories: DetectorCatalog["categories"];
  frozen: boolean;
  onNew: () => void;
  onEditElsewhere?: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="policies__toolbar">
      <input className="admin-users__toolbar-input" placeholder={t(locale, "Search detectors …", "Detektoren suchen …")} value={query} data-testid="detectors-search" onChange={(event) => onQuery(event.target.value)} />
      <select className="admin-users__toolbar-select" value={category} data-testid="detectors-filter-category" onChange={(event) => onCategory(event.target.value)}>
        <option value="">{t(locale, "All categories", "Alle Kategorien")}</option>
        {categories.map((item) => <option key={item.id} value={item.id}>{item.label} ({item.id})</option>)}
      </select>
      <span className="policies__spacer" />
      {onEditElsewhere ? (
        <button type="button" className="admin-panel__action-btn" data-testid="detectors-edit-elsewhere" onClick={onEditElsewhere}>
          {t(locale, "Edit in Content security", "In Inhaltssicherheit bearbeiten")}
        </button>
      ) : (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="detectors-new"
          disabled={frozen} title={frozen ? policyText(locale, "The draft is in review and frozen.") : undefined} onClick={onNew}>{t(locale, "+ Custom detector", "+ Eigener Detektor")}</button>
      )}
    </div>
  );
}

// One detector; a row with `onOpen` (custom and editable here) opens the drawer.
function DetectorTableRow({ row, categoryName, source, onOpen }: { row: DetectorRow; categoryName: string; source: string; onOpen?: () => void }) {
  const locale = useLocale();
  return (
    <tr data-testid="detector-row" className={onOpen ? "policies__table-row" : undefined} onClick={onOpen}>
      <td><div className="policies__name">{row.label}</div><div className="policies__sub"><span className="admin-policy-inline-code">{row.id}</span></div></td>
      <td>{categoryName}</td>
      <td className="policies__summary">{row.method}</td>
      <td><span className={`work-badge work-badge--${row.confidence.startsWith("high") ? "active" : "neutral"}`} title={row.confidence}>{policyText(locale, row.confidence.split(":")[0])}</span></td>
      <td className="admin-panel__cell--muted">{row.maskStyles.length ? maskLabel(row.maskStyles[0], locale) : "—"}</td>
      <td className="admin-panel__cell--muted" title={row.usedBy.join(", ") || undefined}>{row.usedBy.length} {row.usedBy.length === 1 ? t(locale, "policy", "Richtlinie") : t(locale, "policies", "Richtlinien")}</td>
      <td>{row.custom ? <span className="work-badge work-badge--attention">{source}</span> : <span className="policies__src">{t(locale, "Built-in", "Integriert")}</span>}</td>
    </tr>
  );
}

// What detectors do and how a custom one is reviewed and limited.
function DetectorsHint() {
  const locale = useLocale();
  return (
    <p className="admin-panel__hint policies__table-hint">
      {t(locale, "Detectors only ", "Detektoren ")}<b>{t(locale, "find", "finden")}</b>
      {t(locale, "; policies decide what happens. Custom detectors are part of the policy set: they are saved into the draft, reviewed by a second admin and published with it. Patterns run on RE2 (linear time) and are capped at 300 characters; try one in the drawer's Test field with synthetic text — the test text is never stored.",
        " nur; Richtlinien entscheiden, was geschieht. Eigene Detektoren gehören zum Richtliniensatz: Sie werden im Entwurf gespeichert, von einem zweiten Admin geprüft und mit ihm veröffentlicht. Muster laufen mit RE2 (lineare Laufzeit) und sind auf 300 Zeichen begrenzt; probieren Sie eines im Testfeld mit synthetischem Text aus – der Testtext wird nie gespeichert.")}
    </p>
  );
}

// Settings → Governance → Policies → Detectors: built-in and custom detectors with their category, how
// they decide, confidence, mask, the policies that use them and where they come from. Custom rows open the
// detector drawer; "+ Custom detector" adds one to the draft (same edit target as a policy edit).
export function AdminDetectors({ target, workspaces, onSaved, previewDelay, onEditElsewhere }: {
  target: EditTarget | null;
  workspaces: { id: string; name: string }[];
  onSaved: (text: string) => Promise<void>;
  previewDelay?: number;
  // The editor lives in Content security; Policies shows the list read-only with this link.
  onEditElsewhere?: () => void;
}) {
  const locale = useLocale();
  const [catalog, setCatalog] = useState<DetectorCatalog | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [drawer, setDrawer] = useState<Drawer>(null);

  const load = useCallback(async () => {
    try {
      setCatalog(readDetectorCatalog(await loadDetectorCatalog()));
      setProblem(null);
    } catch (error) {
      setProblem(refusalText(error));
    }
  }, []);
  // The edit target's digest changes with every draft save, so the "used by" counts follow policy edits too.
  useEffect(() => { void load(); }, [load, target?.digest]);

  if (problem) return <p className="workspace-classification__message" role="alert" data-testid="detectors-error">{problem}</p>;
  if (!catalog) return <p className="admin-panel__hint" role="status">{t(locale, "Loading the detectors…", "Detektoren werden geladen…")}</p>;

  const workspaceName = (id: string) => workspaces.find((item) => item.id === id)?.name ?? id;
  const categoryName = (id: string) => catalog.categories.find((item) => item.id === id)?.label ?? id;
  const rows = filterDetectors(catalog.detectors, query, category);
  const saved = async (text: string) => { setDrawer(null); await onSaved(text); await load(); };

  return (
    <div data-testid="detectors">
      <DetectorsToolbar query={query} onQuery={setQuery} category={category} onCategory={setCategory} categories={catalog.categories}
        frozen={!target} onNew={() => setDrawer({ row: null })} onEditElsewhere={onEditElsewhere} />
      <table className="admin-panel__table" data-testid="detectors-table">
        <thead><tr><th scope="col">{t(locale, "Detector", "Detektor")}</th><th scope="col">{t(locale, "Category", "Kategorie")}</th><th scope="col">{t(locale, "How it decides", "Erkennung")}</th><th scope="col">{t(locale, "Confidence", "Zuverlässigkeit")}</th><th scope="col">{t(locale, "Mask", "Maskierung")}</th><th scope="col">{t(locale, "Used by", "Verwendet von")}</th><th scope="col">{t(locale, "Source", "Quelle")}</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <DetectorTableRow key={row.id} row={row} categoryName={categoryName(row.category)}
              source={sourceLabel(row, catalog.state, workspaceName, locale)}
              onOpen={row.custom && !onEditElsewhere ? () => setDrawer({ row }) : undefined} />
          ))}
          {!rows.length ? <tr><td colSpan={7}><div className="admin-panel__empty-state" data-testid="detectors-empty">{t(locale, "No detectors match. Clear the filters.", "Keine passenden Detektoren. Setzen Sie die Filter zurück.")}</div></td></tr> : null}
        </tbody>
      </table>
      <DetectorsHint />
      {drawer ? (
        <CustomDetectorDrawer row={drawer.row} catalog={catalog} target={target} workspaces={workspaces} previewDelay={previewDelay}
          onClose={() => setDrawer(null)} onSaved={saved} />
      ) : null}
    </div>
  );
}
