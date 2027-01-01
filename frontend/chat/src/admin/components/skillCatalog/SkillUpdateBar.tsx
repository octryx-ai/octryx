import { useLocale } from "../../../i18n/index";
import { shortCommit, trustLabel } from "./skillCatalogModel";
import { skillCatalogWords } from "./skillCatalogText";
import type { SkillRow } from "./skillCatalogTypes";
import type { DetailTab } from "./useSkillDetail";

/** One entry with an upstream update: where it comes from, the commits, and the way to its versions and the review. */
export function SkillUpdateBar({ row, onOpen, onReviewUpdate }: {
  row: SkillRow;
  onOpen: (skillId: string, sub?: DetailTab) => void;
  onReviewUpdate: (skillId: string) => void;
}) {
  const locale = useLocale();
  const words = skillCatalogWords(locale);
  const status = row.upstream_status;
  const notes = [status?.checked_at ? words.checked(status.checked_at.slice(0, 10)) : "", status?.path_moved ? words.folderMoved : ""].filter(Boolean);
  const live = !row.published ? "" : locale === "de"
    ? ` Ihre veröffentlichte v${row.published.version} bleibt aktiv, bis das Update geprüft ist.`
    : ` Your published v${row.published.version} stays live until the update is reviewed.`;
  return (
    <div className="skills__bar" data-testid={`skills-update-bar-${row.name}`}>
      <span>
        <strong>{words.updateAvailable}:</strong> <span className="skills__mono">{row.name}</span>{" "}
        {row.source ? <span className={`work-badge ${row.source.trust === "official" ? "work-badge--running" : "work-badge--neutral"}`}>{trustLabel(row.source, locale)} · {row.source.label}</span> : null}
        {" "}— upstream <span className="skills__mono">{shortCommit(status?.current_commit)} → {shortCommit(status?.latest_commit)}</span>
        {notes.length ? ` (${notes.join(", ")})` : ""}.
        {live}
      </span>
      <span className="policies__row">
        <button type="button" className="admin-panel__action-btn" onClick={() => onOpen(row.id, "versions")}>{words.versions}</button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="skills-update-review"
          onClick={() => onReviewUpdate(row.id)}>{words.reviewUpdate}</button>
      </span>
    </div>
  );
}
