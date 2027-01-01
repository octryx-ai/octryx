import { text, useLocale } from "../../i18n/index";
import { sourceTabLabel } from "./incident/workSourceModel";
import { safeHttpUrl } from "./workItemDetailModel";
import type { WorkItem } from "./workItemTypes";

/** Opens the item where it comes from, without opening the row or card around it; nothing without a safe link. */
export function WorkSourceLink({ item }: { item: WorkItem }) {
  const locale = useLocale();
  const url = safeHttpUrl(item.source_url);
  if (!url) return null;
  const source = sourceTabLabel(item.source_type);
  const label = source === "Source"
    ? text(locale, `Open ${item.source_key} at its source`, `${item.source_key} an der Quelle öffnen`)
    : text(locale, `Open ${item.source_key} in ${source}`, `${item.source_key} in ${source} öffnen`);
  return (
    <a className="work-source-link" href={url} target="_blank" rel="noopener noreferrer" aria-label={label} title={label}
      data-testid="work-source-link" onClick={(event) => event.stopPropagation()}>
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <path d="M8 5H5v10h10v-3" />
        <path d="M11 4h5v5" />
        <path d="M16 4l-7 7" />
      </svg>
    </a>
  );
}
