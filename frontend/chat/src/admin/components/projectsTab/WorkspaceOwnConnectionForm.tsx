// The own connection form of a Workspace connector: state, health, sign-in fields, Test and Save.
import { providerUi } from "../../providers/uis";
import type { SignInView } from "../../providers/types";
import type { AdminConnector } from "../../../features/governance/adminPanelTypes.usersProviders";
import { healthText } from "./workspaceConnectionMessages";
import type { ConnectionProduct, WorkspaceConnection } from "./workspaceConnectionTypes";

type Props = {
  product: ConnectionProduct;
  connection: WorkspaceConnection | null;
  storedOwn: boolean;
  asConnector: AdminConnector;
  draft: Record<string, string>;
  view: SignInView | null;
  set: (field: string, value: string) => void;
  attempted: boolean;
  hasErrors: boolean;
  busy: "save" | "test" | "global" | null;
  onTest: () => void;
  onSave: () => void;
};

function ConnectionFormActions({ busy, onTest, onSave }: Pick<Props, "busy" | "onTest" | "onSave">) {
  return (
    <div className="connector-card__actions">
      <button
        type="button"
        className="admin-panel__action-btn"
        disabled={busy !== null}
        onClick={onTest}
      >
        {busy === "test" ? "Testing…" : "Test connection"}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={busy !== null}
        onClick={onSave}
      >
        {busy === "save" ? "Saving…" : "Save connection"}
      </button>
    </div>
  );
}

export function WorkspaceOwnConnectionForm({ product, connection, storedOwn, asConnector, draft, view, set, attempted,
  hasErrors, busy, onTest, onSave }: Props) {
  const SignInFields = providerUi(product)?.SignInFields;
  return (
    <>
      {storedOwn && connection?.stateSummary ? (
        <div
          className="security-field-hint security-field-hint--attention"
          role="note"
          data-testid="workspace-connection-incomplete"
        >
          {connection.stateSummary}
        </div>
      ) : null}
      {storedOwn ? (
        <div
          className="admin-panel__hint"
          data-testid="workspace-connection-health"
        >
          {healthText(connection?.health ?? null)}
        </div>
      ) : null}
      <div className="connector-card__fields">
        {view && SignInFields ? (
          <SignInFields toolName={product} connector={asConnector} draft={draft} view={view} set={set} showAllErrors={attempted} />
        ) : null}
      </div>
      <ConnectionFormActions busy={busy} onTest={onTest} onSave={onSave} />
      <div className="admin-panel__hint">
        Test connection uses what is entered here; a typed secret is used
        for the test only and is not saved. Save connection stores it. Save
        access below changes only enablement and allowlists.
      </div>
      {attempted && hasErrors ? (
        <div className="workspace-connection__message" role="alert">
          Not saved: fix the highlighted fields.
        </div>
      ) : null}
    </>
  );
}
