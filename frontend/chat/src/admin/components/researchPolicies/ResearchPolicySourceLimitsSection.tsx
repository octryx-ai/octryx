// Source limits section: primary-source, PDF and low-signal toggles.
import { booleanAt } from "./researchPolicySpecHelpers";
import type { ResearchPolicySectionProps } from "./researchPolicyFormShared";

type SourceLimit =
  | "prefer_primary_sources"
  | "prefer_pdf_when_available"
  | "reject_low_signal_sources";

export function ResearchPolicySourceLimitsSection({
  spec,
  setPath,
}: Pick<ResearchPolicySectionProps, "spec" | "setPath">) {
  const isOn = (limit: SourceLimit) =>
    booleanAt(spec, ["source_policy", limit], true);
  const setOn = (limit: SourceLimit, on: boolean) =>
    setPath(["source_policy", limit], on);
  return (
    <section className="research-policy-admin__form-section">
      <div className="research-policy-admin__form-section-title">
        <span>Source limits</span>
        <small>
          Defines which evidence is acceptable before the document is created.
        </small>
      </div>
      <div className="research-policy-admin__toggle-grid">
        <label>
          <input
            type="checkbox"
            checked={isOn("prefer_primary_sources")}
            onChange={(event) =>
              setOn("prefer_primary_sources", event.target.checked)
            }
          />
          Prefer primary sources
        </label>
        <label>
          <input
            type="checkbox"
            checked={isOn("prefer_pdf_when_available")}
            onChange={(event) =>
              setOn("prefer_pdf_when_available", event.target.checked)
            }
          />
          Prefer PDFs/Office
        </label>
        <label>
          <input
            type="checkbox"
            checked={isOn("reject_low_signal_sources")}
            onChange={(event) =>
              setOn("reject_low_signal_sources", event.target.checked)
            }
          />
          Reject low-signal sources
        </label>
      </div>
    </section>
  );
}
