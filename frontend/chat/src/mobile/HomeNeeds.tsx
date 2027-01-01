// Home's "Needs you": the approvals this person may decide first, then the other items that wait for them.

import { useState } from "react";
import type { AttentionItem } from "../features/companion/companionTypes";
import { RedactedText } from "../features/redaction/RedactedText";
import { text, useLocale } from "../i18n/index";
import { Icon } from "./icons";
import { KnownText } from "./KnownText";
import { approvalLineText } from "./mobileChatText";
import type { PhoneApproval } from "./phoneApprovals";

type Props = {
  needs: AttentionItem[];
  approvals: PhoneApproval[];
  workspaces: Record<string, string>;
  onOpenItem: (item: AttentionItem) => void;
  onTakeOver: (item: AttentionItem) => Promise<void>;
  onOpenApproval: (approval: PhoneApproval) => void;
};

export function HomeNeeds({ needs, approvals, workspaces, onOpenItem, onTakeOver, onOpenApproval }: Props) {
  const locale = useLocale();
  return (
    <section aria-labelledby="m-needs">
      <h2 id="m-needs" className="m-section">
        {text(locale, "Needs you", "Braucht dich")} <span className="m-count">{needs.length + approvals.length}</span>
      </h2>
      <ul className="m-cards">
        {approvals.map((approval) => (
          <li key={`approval:${approval.id}`}>
            <button type="button" className="m-need" data-testid="m-approval-row" onClick={() => onOpenApproval(approval)}>
              <span className="m-need-text">
                <b><RedactedText value={approval.title} /></b>
                <span>
                  {approvalLineText(locale, {
                    workspace: approval.workspaceId ? workspaces[approval.workspaceId] ?? "" : "",
                    requestedBy: approval.requestedByName ?? "",
                    createdAt: approval.createdAt,
                  })}
                </span>
              </span>
              <Icon name="chevronRight" size={18} className="m-row-chevron" />
            </button>
          </li>
        ))}
        {needs.map((item) => <NeedRow key={item.key} item={item} onOpenItem={onOpenItem} onTakeOver={onTakeOver} />)}
      </ul>
    </section>
  );
}

// A session handed to the person or waiting in the pool is taken over right here; the server's refusal (someone was
// faster, no device can run it) is shown in its own words.
function NeedRow({ item, onOpenItem, onTakeOver }: { item: AttentionItem } & Pick<Props, "onOpenItem" | "onTakeOver">) {
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const takes = item.kind === "pool" || item.kind === "handover";
  const take = () => {
    setBusy(true);
    setProblem("");
    onTakeOver(item).catch((error: { message?: string }) => setProblem(error?.message || "It could not be taken over."))
      .finally(() => setBusy(false));
  };
  return (
    <li>
      <button type="button" className="m-need" onClick={() => onOpenItem(item)}>
        <span className="m-need-text">
          <b>{item.title}</b>
          <span>{[item.subtitle, item.workspace?.name].filter(Boolean).join(" · ")}</span>
        </span>
        <Icon name="chevronRight" size={18} className="m-row-chevron" />
      </button>
      {takes && (
        <div className="m-buttons">
          <button type="button" className="m-primary m-wide" disabled={busy} data-testid="m-take-over" onClick={take}>
            {busy ? text(locale, "Taking over…", "Wird übernommen…") : text(locale, "Take over", "Übernehmen")}
          </button>
        </div>
      )}
      {problem && <p className="m-error" role="alert"><KnownText value={problem} /></p>}
    </li>
  );
}
