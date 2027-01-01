import { SEAT_CARD_LABEL, seatCardHref } from "../../../features/agents/agentsFocus";
import type { KnowledgeBinding } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { TableFrame } from "../../../foundry/TableFrame";
import { useLocale } from "../../../i18n/index";
import { ineffective, isClassificationReason } from "./bindingModel";
import type { BindingDirection } from "./bindingModel";
import { bindingsCopy, effectiveText, reasonText, remedyText } from "./KnowledgeBindingsCopy";

const EFFECTIVE_BADGE: Record<KnowledgeBinding["effective"], string> = {
  active: "admin-panel__badge--active",
  inert: "admin-panel__badge--warning",
  revoked: "admin-panel__badge--inactive",
};
const nameOf = (binding: KnowledgeBinding) => binding.workspace_name || binding.workspace_id;

export function IneffectiveBindings({ rows, direction, workspaceId }: {
  rows: KnowledgeBinding[]; direction: BindingDirection; workspaceId: string;
}) {
  const locale = useLocale();
  const copy = bindingsCopy(locale);
  const found = ineffective(rows);
  if (!found.length) return null;
  return (
    <div className="phase20-sources__callout phase20-sources__callout--attention" data-testid="bindings-ineffective">
      <strong>{copy.ineffective(found.length)}</strong>
      <ul>
        {found.map((binding) => (
          <li key={binding.id}>
            {nameOf(binding)}: {reasonText(locale, binding, direction)}. {remedyText(locale, binding)}
            {isClassificationReason(binding) ? <> <a href={seatCardHref(workspaceId)}>{copy.open(SEAT_CARD_LABEL)}</a></> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function BindingTable({ caption, rows, direction, busy, canRevoke, onRevoke }: {
  caption: string;
  rows: KnowledgeBinding[];
  direction: BindingDirection;
  busy: boolean;
  canRevoke: boolean;
  onRevoke: (binding: KnowledgeBinding) => void;
}) {
  const locale = useLocale();
  const copy = bindingsCopy(locale).table;
  const headings = [
    { id: "workspace", label: copy.workspace }, { id: "products", label: copy.products }, { id: "state", label: copy.state },
    { id: "reason", label: copy.reason }, { id: "actions", label: copy.actions, hidden: true },
  ];
  return (
    <div className="admin-panel__table-wrap phase20-sources__stack">
      <TableFrame caption={caption} headings={headings} tableClass="admin-panel__table phase20-sources__table"
        hiddenClass="ds-visually-hidden">
        <tbody role="rowgroup">
          {rows.map((binding) => (
            <tr key={binding.id} role="row">
              <td role="cell" data-label={copy.workspace}>{nameOf(binding)}</td>
              <td role="cell" data-label={copy.products}>{binding.products.join(", ") || copy.all}</td>
              <td role="cell" data-label={copy.state}>
                <span className={`admin-panel__badge ${EFFECTIVE_BADGE[binding.effective]}`}>{effectiveText(locale, binding.effective)}</span>
                {binding.effective === "inert" ? <div className="admin-panel__muted">{reasonText(locale, binding, direction)}</div> : null}
              </td>
              <td role="cell" data-label={copy.reason} className="admin-panel__muted">{binding.reason || "—"}</td>
              <td role="cell">
                {canRevoke && binding.state === "active" ? (
                  <div className="admin-users__row-actions">
                    <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" disabled={busy}
                      aria-label={copy.revokeOne(nameOf(binding))} onClick={() => onRevoke(binding)}>{copy.revoke}</button>
                  </div>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </TableFrame>
    </div>
  );
}
