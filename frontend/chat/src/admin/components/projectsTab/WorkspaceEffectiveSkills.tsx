import { SURFACES, SURFACE_LABELS } from "../skillCatalog/skillCatalogTypes";
import { categoryLabels } from "../skillCatalog/skillCatalogModel";
import type { Assignment } from "../skillCatalog/skillDeliveryTypes";
import { effectiveCount } from "../skillCatalog/workspaceSkillsModel";
import { DeliveredSkillsTable, WithheldSkillsTable } from "./WorkspaceSkillTables";

// "Effective skills" of a Workspace (WP 2.7): what the server delivers per surface, how each skill is
// assigned and its readiness against the Workspace tool policy and the platform policies, then what is withheld and
// why. The set is computed by the server; with unsaved edits only the assigned preview count is local.
export function WorkspaceEffectiveSkills({ view, dirty, preview }: {
  view: Assignment;
  dirty: boolean;
  preview: number;
}) {
  const labels = categoryLabels(view.categories);

  return (
    <div className="admin-panel__card" data-testid="ws-effective">
      <div className="admin-panel__section-header">
        Effective skills <span className="work-badge work-badge--neutral" data-testid="ws-effective-count">{dirty ? preview : effectiveCount(view)}</span>
      </div>
      {dirty ? (
        <p className="policies__note" role="status" data-testid="ws-preview">Unsaved changes: {preview} skill{preview === 1 ? "" : "s"} assigned
          before the surface and readiness checks. Save to see the effective set.</p>
      ) : null}
      {SURFACES.map((surface) => {
        const rows = view.effective[surface] ?? [];
        const withheld = view.withheld[surface] ?? [];
        return (
          <div key={surface} data-testid={`ws-effective-${surface}`}>
            <h4 className="skill-tabs__surface">{SURFACE_LABELS[surface]} · {rows.length}</h4>
            {rows.length ? <DeliveredSkillsTable rows={rows} labels={labels} />
              : <div className="admin-panel__empty-state">No catalog skills on this surface.</div>}
            {withheld.length ? <WithheldSkillsTable rows={withheld} /> : null}
          </div>
        );
      })}
      <p className="skills__hint">Readiness compares each skill&apos;s required tools with this Workspace&apos;s tool policy and the platform
        policies. A skill whose tools are blocked is still delivered, but the blocked steps are refused. Assignment never changes a policy.</p>
    </div>
  );
}
