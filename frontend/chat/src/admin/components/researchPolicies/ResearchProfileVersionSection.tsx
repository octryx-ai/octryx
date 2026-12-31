// Research profile panel: version selector with diagnostics status, publish button, errors and warnings.
import { FormSection } from "../../../layout/FormSection";
import type { useAdminResearchPolicies } from "../../hooks/useAdminResearchPolicies";
import type { ResearchPolicyDiagnostics } from "../../types/researchPolicyTypes";

function statusClass(status: string) {
  return status === "valid" || status === "published" || status === "active"
    ? "admin-panel__badge admin-panel__badge--active"
    : "admin-panel__badge";
}

type DiagnosticsColors = { border: string; background: string; color: string };

const ERROR_COLORS: DiagnosticsColors = {
  border: "1px solid rgba(248,113,113,0.32)",
  background: "rgba(127,29,29,0.15)",
  color: "#fca5a5",
};
const WARNING_COLORS: DiagnosticsColors = {
  border: "1px solid rgba(245,158,11,0.32)",
  background: "rgba(254,243,199,0.1)",
  color: "#fbbf24",
};

function DiagnosticsBox({ items, colors }: { items: ResearchPolicyDiagnostics["errors"]; colors: DiagnosticsColors }) {
  return (
    <div
      style={{
        marginTop: "0.55rem",
        padding: "0.55rem",
        border: colors.border,
        borderRadius: "var(--ds-radius-md)",
        background: colors.background,
        fontSize: "var(--ds-text-xs)",
        color: colors.color,
      }}
    >
      {items.map((item) => (
        <div key={`${item.field}-${item.message}`}>
          <strong>{item.field}:</strong> {item.message}
        </div>
      ))}
    </div>
  );
}

type ResearchProfileVersionSectionProps = {
  state: ReturnType<typeof useAdminResearchPolicies>;
};

export function ResearchProfileVersionSection({ state }: ResearchProfileVersionSectionProps) {
  return (
    <FormSection title="Version">
      <div className="user-edit-panel__row">
        <select
          className="admin-panel__input"
          value={state.selectedVersion?.id || ""}
          onChange={(e) => state.setSelectedVersionId(e.target.value)}
        >
          {(state.selectedProfile?.versions || []).map((version) => (
            <option key={version.id} value={version.id}>
              v{version.version} · {version.status} ·{" "}
              {version.diagnostics.status}
            </option>
          ))}
        </select>
        <span
          className={statusClass(
            state.selectedVersion?.diagnostics.status || "invalid",
          )}
        >
          {state.selectedVersion?.diagnostics.status || "invalid"}
        </span>
        {state.selectedVersion?.status === "draft" ? (
          <button
            type="button"
            className="admin-panel__action-btn"
            disabled={state.saving}
            onClick={() => void state.publishSelectedVersion()}
          >
            Publish
          </button>
        ) : null}
      </div>

      {/* Diagnostics */}
      {state.selectedVersion?.diagnostics.errors.length ? (
        <DiagnosticsBox items={state.selectedVersion.diagnostics.errors} colors={ERROR_COLORS} />
      ) : null}
      {state.selectedVersion?.diagnostics.warnings.length ? (
        <DiagnosticsBox items={state.selectedVersion.diagnostics.warnings} colors={WARNING_COLORS} />
      ) : null}
    </FormSection>
  );
}
