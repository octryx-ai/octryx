// The two tables of one surface in "Effective skills": what the server delivers there, and what it withholds and why.
import { assignedByLabel, readinessBadge, reasonLabel, type categoryLabels } from "../skillCatalog/skillCatalogModel";
import type { EffectiveRow } from "../skillCatalog/skillDeliveryTypes";
import { refusalLines } from "../skillCatalog/workspaceSkillsModel";

function SkillName({ row }: { row: EffectiveRow }) {
  return (
    <>
      <span className="skills__mono">{row.name}</span>
      {row.kind === "mcp_server" ? <> <span className="skills__kind">MCP</span></> : null} <span className="admin-panel__cell--muted">v{row.version}</span>
    </>
  );
}

export function DeliveredSkillsTable({ rows, labels }: { rows: EffectiveRow[]; labels: ReturnType<typeof categoryLabels> }) {
  return (
    <div className="skills__scroll">
      <table className="admin-panel__table">
        <thead><tr><th>Entry</th><th>Via</th><th>Readiness</th></tr></thead>
        <tbody>
          {rows.map((row) => {
            const badge = readinessBadge(row.readiness);
            return (
              <tr key={row.skill_id}>
                <td><SkillName row={row} />
                  {row.category_path.length ? <div className="policies__sub">{row.category_path.join(" / ")}</div> : null}</td>
                <td className="admin-panel__cell--muted">{assignedByLabel(row.assigned_by, labels)}</td>
                <td><span className={badge.className}>{badge.label}</span>
                  {refusalLines(row.readiness).map((line) => <div key={line} className="policies__sub">{line}</div>)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function WithheldSkillsTable({ rows }: { rows: EffectiveRow[] }) {
  return (
    <div className="skills__scroll">
      <table className="admin-panel__table">
        <thead><tr><th>Withheld</th><th>Reason</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.skill_id}>
              <td><SkillName row={row} /></td>
              <td className="admin-panel__cell--muted">{reasonLabel(row.reason ?? "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
