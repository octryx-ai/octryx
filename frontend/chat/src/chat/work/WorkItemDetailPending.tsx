import { text, useLocale } from "../../i18n/index";
import type { WorkItemSelection } from "./useWorkItemSelection";
import { SidePanel } from "../../layout/SidePanel";

// Shown while a selected Work Item that is not in the loaded list is read by id, or when that read
// fails (for example 404 or no workspace access). It never shows a plan summary as the Work Item.
export function WorkItemDetailPending({ selection, onClose }: { selection: WorkItemSelection; onClose: () => void }) {
  const locale = useLocale();
  return (
    <SidePanel title={text(locale, "Work item", "Vorgang")} onClose={onClose} testId="work-item-panel">
      <div className="work-detail" aria-label={text(locale, "Work Item detail", "Vorgangsdetails")} data-testid="work-item-detail">
        <p role={selection.error ? "alert" : "status"}>
          {selection.error
            ? `${text(locale, "The Work Item could not be opened", "Der Vorgang konnte nicht geöffnet werden")}: ${selection.error}`
            : text(locale, "Loading the Work Item…", "Vorgang wird geladen…")}
        </p>
      </div>
    </SidePanel>
  );
}
