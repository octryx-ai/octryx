import { useState } from "react";
import type { KnowledgePackage } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { TableFrame } from "../../../foundry/TableFrame";
import { useLocale } from "../../../i18n/index";
import { packagesCopy, packageWord } from "./KnowledgePackagesCopy";
import { packageButtonId, openReviews, packageStates, sortPackages } from "./packageListModel";

export function KnowledgePackagesTable({ packages, selectedId, onOpen }: {
  packages: KnowledgePackage[]; selectedId: string | null; onOpen: (id: string) => void;
}) {
  const locale = useLocale();
  const copy = packagesCopy(locale).table;
  const [choice, setChoice] = useState("");
  const states = packageStates(packages);
  const state = states.includes(choice) ? choice : "";
  const rows = sortPackages(packages).filter((pkg) => !state || pkg.state === state);
  const headings = [
    { id: "package", label: copy.package }, { id: "product", label: copy.product }, { id: "review", label: copy.review },
    { id: "sources", label: copy.sources }, { id: "state", label: copy.state },
  ];
  return (
    <div className="admin-panel__stack">
      <label className="admin-panel__field">
        <span>{copy.state}</span>
        <select className="admin-panel__input phase20-sources__filter" value={state} data-testid="packages-state-filter"
          onChange={(event) => setChoice(event.target.value)}>
          <option value="">{copy.allStates}</option>
          {states.map((entry) => <option key={entry} value={entry}>{packageWord(locale, entry)}</option>)}
        </select>
      </label>
      <div className="admin-panel__table-wrap phase20-sources__stack" data-testid="packages-table">
        <TableFrame caption={copy.caption} headings={headings}
          tableClass="admin-panel__table phase20-sources__table" hiddenClass="ds-visually-hidden">
          <tbody role="rowgroup">
            {rows.map((pkg) => (
              <tr key={pkg.id} role="row" aria-current={pkg.id === selectedId ? "true" : undefined}>
                <td role="cell" data-label={copy.package}>
                  <button type="button" id={packageButtonId(pkg.id)} className="ds-link-button" onClick={() => onOpen(pkg.id)}>
                    {pkg.title}<span className="ds-visually-hidden"> · {packageWord(locale, pkg.state)}</span>
                  </button>
                </td>
                <td role="cell" data-label={copy.product}>{[pkg.product, pkg.versions.join(", ")].filter(Boolean).join(" ") || "—"}</td>
                <td role="cell" data-label={copy.review}>{openReviews(pkg)}</td>
                <td role="cell" data-label={copy.sources}>{pkg.documents.length}</td>
                <td role="cell" data-label={copy.state}>{packageWord(locale, pkg.state)}</td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      </div>
    </div>
  );
}
