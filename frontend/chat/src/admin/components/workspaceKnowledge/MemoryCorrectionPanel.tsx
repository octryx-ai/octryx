import { text as localized, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import type { MemoryItem } from "./memoryApi";
import { KnowledgeNotice } from "./KnowledgeNotice";
import type { Notice } from "./KnowledgeNotice";

export type Correction = { item: MemoryItem; text: string };

export function MemoryCorrectionPanel({ correction, busy, notice, onChange, onSave, onClose }: {
  correction: Correction;
  busy: boolean;
  notice: Notice | null;
  onChange: (text: string) => void;
  onSave: () => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const { item, text } = correction;
  const next = text.trim();
  return (
    <SidePanel title={localized(locale, "Correct memory", "Erinnerung korrigieren")} onClose={onClose} testId="memory-correction"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{localized(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={busy || !next || next === (item.text ?? "").trim()} onClick={onSave}>{localized(locale, "Save", "Speichern")}</button>
        </>
      )}>
      <div className="admin-panel__stack">
        {notice?.error ? <KnowledgeNotice notice={notice} /> : null}
        <div className="admin-panel__field">
          <span>{localized(locale, "Current text", "Aktueller Text")}</span>
          <p className="phase20-sources__quote">{item.text ?? localized(locale, "The text was erased.", "Der Text wurde gelöscht.")}</p>
        </div>
        <label className="admin-panel__field">
          <span>{localized(locale, "New text", "Neuer Text")}</span>
          <textarea className="admin-panel__textarea" rows={6} value={text} onChange={(event) => onChange(event.target.value)} />
        </label>
        <p className="admin-panel__note">
          {localized(locale,
            "Sessions recall the new text from now on. The current text stays in the history, shown as superseded, until you forget it.",
            "Sitzungen rufen ab jetzt den neuen Text ab. Der aktuelle Text bleibt als ersetzt im Verlauf, bis er vergessen wird.")}
        </p>
      </div>
    </SidePanel>
  );
}
