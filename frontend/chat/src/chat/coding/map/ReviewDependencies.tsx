import { useMemo } from "react";

import { text, useLocale } from "../../../i18n/index";
import { reviewDependencies } from "../changes/reviewScope";
import type { WorkspaceImpact } from "./api";
import { distanceWord } from "./codeMapWords";

export function ReviewDependencies({ impact, changed, repositoryName, current, onSelect }: {
  impact: WorkspaceImpact; changed: ReadonlySet<string>; repositoryName: (id: string) => string;
  current: string | null; onSelect: (id: string) => void;
}) {
  const locale = useLocale();
  const items = useMemo(() => reviewDependencies(impact, changed), [impact, changed]);
  if (!items.length) return null;
  const selected = items.find((item) => item.id === current);
  return (
    <label className="code-map__outside">
      <span>{text(locale, "Affected files outside the shown diff", "Betroffene Dateien ausserhalb des angezeigten Diffs")} ({items.length})</span>
      <select className="code-map__input" value={selected?.id ?? ""} onChange={(event) => onSelect(event.target.value)}>
        <option value="" disabled>{text(locale, "Trace a dependency", "Abhängigkeit verfolgen")}</option>
        {items.map(({ id, file, distance }) => (
          <option key={id} value={id}>{repositoryName(file.repository)} · {file.path} · {distanceWord(locale, distance)}</option>
        ))}
      </select>
    </label>
  );
}
