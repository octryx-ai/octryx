import { useState, type ReactNode } from "react";
import { useCanManageWork } from "./workAccess";

import { getLocale, text, useLocale } from "../../i18n/index";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { useConfirmAction } from "../../features/confirm/useConfirmAction";
import { safeHttpUrl } from "./workItemDetailModel";
import { closeWorkItem, isClosedItem, type WorkItemCloseResult } from "./workItemClose";
import { closeRefusal, closeResult, closeWhere } from "./WorkItemCloseText";
import { sourceTabLabel } from "./incident/workSourceModel";
import type { WorkItem } from "./workItemTypes";

// The Work Item header's actions: open the item at its source when it has a link there, the panel's own actions
// (`children`, e.g. the primary "Start workflow") and the "⋯" menu. Closing the item there or here is in the menu,
// not a button beside ✕.
export function WorkItemHeaderActions({ item, onClosed, children }: { item: WorkItem; onClosed?: () => void; children?: ReactNode }) {
  const locale = useLocale();
  const confirm = useConfirmAction();
  const canManage = useCanManageWork();
  const [result, setResult] = useState<{ item: WorkItem; outcome: WorkItemCloseResult } | null>(null);
  const url = safeHttpUrl(item.source_url);
  const source = sourceTabLabel(item.source_type);

  const askClose = () => {
    setResult(null);
    confirm.ask({
      title: text(locale, `Close ${item.source_key}?`, `${item.source_key} schließen?`),
      body: <CloseWhere item={item} />,
      confirmLabel: text(locale, `Close ${item.source_key}`, `${item.source_key} schließen`),
      tone: "neutral",
      field: {
        label: text(locale, "Reason", "Grund"),
        placeholder: text(locale, "e.g. Done in the release 4.2", "z. B. Mit Release 4.2 erledigt"), required: false,
      },
      done: "",
      run: async (reason) => {
        try {
          const outcome = await closeWorkItem(item.id, reason);
          setResult({ item, outcome });
          onClosed?.();
        } catch (failure) {
          throw new Error(closeRefusal(getLocale(), failure, item.source_type));
        }
      },
    });
  };

  return (
    <div className="work-detail__header-actions" data-testid="work-item-header-actions">
      {url ? (
        <a className="admin-panel__action-btn" href={url} target="_blank" rel="noopener noreferrer"
          data-testid="work-item-source-link">
          {source === "Source" ? text(locale, "Open source", "Quelle öffnen") : text(locale, `Open in ${source}`, `In ${source} öffnen`)}
        </a>
      ) : null}
      {children}
      {isClosedItem(item) || !canManage ? null : (
        <ActionMenu row={{ objectName: item.source_key }}
          items={[{ label: text(locale, "Close item", "Vorgang schließen"), onSelect: askClose, testId: "work-item-close" }]} />
      )}
      {result ? (
        <p className="work-detail__result" role="status" data-testid="work-item-close-result">
          {closeResult(locale, result.item, result.outcome)}
        </p>
      ) : null}
      {canManage ? confirm.dialog : null}
    </div>
  );
}

function CloseWhere({ item }: { item: WorkItem }) {
  return <p>{closeWhere(useLocale(), item)}</p>;
}
