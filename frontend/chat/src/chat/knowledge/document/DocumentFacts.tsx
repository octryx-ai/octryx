// The facts above every tab of a document: where it came from, its newest revision, whether it was removed.
import { text, useLocale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import { revisionLabel } from "../sourceInventoryModel";
import { removedSourceNote, type SyncedOrigin } from "../syncedSourceModel";
import type { DocumentRevision } from "./DocumentViewTab";

export function DocumentFacts({ synced, newest, removed }: {
  synced: SyncedOrigin | null;
  newest: DocumentRevision | undefined;
  removed: boolean;
}) {
  const locale = useLocale();
  return <div className="document-panel__facts">
    {synced ? <p className="document-view__meta">{text(locale, "Synced from", "Synchronisiert aus")} {synced.sourceName}.
      {synced.url ? <> <a href={synced.url} target="_blank" rel="noopener noreferrer"
        data-testid="source-drawer-origin-link">{text(locale, "Open in", "Öffnen in")} {synced.sourceName}</a></> : null}</p>
      : <p className="document-view__meta">{text(locale, "Uploaded document.", "Hochgeladenes Dokument.")}</p>}
    {newest && !removed ? <p className="document-view__meta" data-testid="document-availability">
      {text(locale, "Newest revision", "Neueste Revision")} #{newest.revision_ordinal}: <StatusLabel label={revisionLabel(newest.state, locale)} /></p> : null}
    {removed ? <p className="document-view__meta" data-testid="source-drawer-removed">{removedSourceNote(synced, locale)}</p> : null}
  </div>;
}
