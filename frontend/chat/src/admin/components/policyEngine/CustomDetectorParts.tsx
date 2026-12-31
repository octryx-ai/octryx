// The parts of the custom detector drawer: the definition fields, the live test, the save refusals and the footer.
import {
  CHECKS, CONTEXT_WINDOW, CUSTOM_MASK_STYLES, CUSTOM_PREFIX, MAX_PATTERN_CHARS, categoryLabel, detectorConfidence, parseContextWords,
} from "./detectorsModel";
import type { CustomDetector, DetectorCatalog, DetectorIssue, PreviewResult } from "./detectorsModel";
import { NEW_CATEGORY } from "./customDetectorPreview";
import { policyText } from "../../../features/policyEngine/policyGerman";
import { text as t, useLocale } from "../../../i18n/index";

// High with a check or keywords, else medium.
function DetectorConfidence({ detector }: { detector: CustomDetector }) {
  const locale = useLocale();
  const confidence = detectorConfidence(detector);
  return (
    <div className="admin-panel__field"><span>{t(locale, "Confidence", "Zuverlässigkeit")}</span>
      <div data-testid="detector-confidence"><span className={`work-badge work-badge--${confidence === "high" ? "active" : "neutral"}`}>{policyText(locale, confidence)}</span>{" "}
        <span className="policies__sub">{confidence === "high" ? t(locale, "pattern + check or keyword", "Muster + Prüfung oder Schlüsselwort")
          : t(locale, "pattern only — add a check or keywords for high", "nur Muster – für „hoch“ eine Prüfung oder Schlüsselwörter ergänzen")}</span></div></div>
  );
}

function NewCategoryField({ category, onName }: { category: { id: string; label: string }; onName: (label: string) => void }) {
  const locale = useLocale();
  return (
    <label className="admin-panel__field detectors__wide"><span>{t(locale, "New category name", "Name der neuen Kategorie")}{category.id ? ` · ${t(locale, "id", "ID")} ${category.id}` : ""}</span>
      <input value={category.label} maxLength={60} placeholder={t(locale, "A name for the new category", "Ein Name für die neue Kategorie")} data-testid="detector-new-category"
        onChange={(event) => onName(event.target.value)} /></label>
  );
}

// Name, id, category (or a new one), scope, pattern, check, keywords, mask and the resulting confidence.
export function DetectorDefinition({ detector, frozen, catalog, workspaces, newCategory, keywords, setKeywords, rename, editId,
  pickCategory, nameCategory, patch }: {
  detector: CustomDetector;
  frozen: boolean;
  catalog: DetectorCatalog;
  workspaces: { id: string; name: string }[];
  newCategory: { id: string; label: string } | null;
  keywords: string;
  setKeywords: (keywords: string) => void;
  rename: (label: string) => void;
  editId: (id: string) => void;
  pickCategory: (value: string) => void;
  nameCategory: (label: string) => void;
  patch: (next: Partial<CustomDetector>) => void;
}) {
  const locale = useLocale();
  return (
    <fieldset className="detectors__fieldset work-detail__section" disabled={frozen}>
      <h3>Definition</h3>
      <div className="admin-panel__form-grid">
        <label className="admin-panel__field"><span>Name</span>
          <input value={detector.label} maxLength={80} placeholder={t(locale, "A name admins recognise", "Ein für Admins erkennbarer Name")} data-testid="detector-name" onChange={(event) => rename(event.target.value)} /></label>
        <label className="admin-panel__field"><span>{t(locale, "Id (used in policies)", "ID (in Richtlinien verwendet)")}</span>
          <input className="admin-policy-inline-code" value={detector.id} maxLength={47} placeholder={`${CUSTOM_PREFIX}…`} data-testid="detector-id"
            onChange={(event) => editId(event.target.value)} /></label>
        <label className="admin-panel__field"><span>{t(locale, "Category", "Kategorie")}</span>
          <select value={newCategory ? NEW_CATEGORY : detector.category} data-testid="detector-category" onChange={(event) => pickCategory(event.target.value)}>
            <option value="">{t(locale, "Pick a category", "Kategorie wählen")}</option>
            {catalog.categories.map((item) => <option key={item.id} value={item.id}>{categoryLabel(catalog.categories, item.id)}</option>)}
            <option value={NEW_CATEGORY}>{t(locale, "+ New category…", "+ Neue Kategorie…")}</option>
          </select></label>
        <label className="admin-panel__field"><span>{t(locale, "Scope", "Bereich")}</span>
          <select value={detector.workspaceId} data-testid="detector-scope" onChange={(event) => patch({ workspaceId: event.target.value })}>
            <option value="">{t(locale, "All Workspaces", "Alle Workspaces")}</option>
            {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            {detector.workspaceId && !workspaces.some((item) => item.id === detector.workspaceId) ? <option value={detector.workspaceId}>{t(locale, "Unknown Workspace", "Unbekannter Workspace")} {detector.workspaceId}</option> : null}
          </select></label>
        {newCategory ? <NewCategoryField category={newCategory} onName={nameCategory} /> : null}
        <label className="admin-panel__field detectors__wide"><span>{t(locale, "Pattern", "Muster")} (RE2, ≤ {MAX_PATTERN_CHARS} {t(locale, "characters", "Zeichen")} · {detector.pattern.length})</span>
          <input className="admin-policy-inline-code" value={detector.pattern} maxLength={MAX_PATTERN_CHARS} placeholder={t(locale, "An RE2 regular expression", "Ein regulärer RE2-Ausdruck")} data-testid="detector-pattern"
            onChange={(event) => patch({ pattern: event.target.value })} /></label>
        <label className="admin-panel__field"><span>{t(locale, "Check", "Prüfung")}</span>
          <select value={detector.check} data-testid="detector-check" onChange={(event) => patch({ check: event.target.value })}>
            {CHECKS.map(([value, label]) => <option key={value} value={value}>{policyText(locale, label)}</option>)}
          </select></label>
        <label className="admin-panel__field"><span>{t(locale, `Only near keywords (optional, ±${CONTEXT_WINDOW} chars)`, `Nur in der Nähe von Schlüsselwörtern (optional, ±${CONTEXT_WINDOW} Zeichen)`)}</span>
          <input value={keywords} placeholder={t(locale, "Comma-separated, optional", "Durch Kommas getrennt, optional")} data-testid="detector-keywords"
            onChange={(event) => { setKeywords(event.target.value); patch({ contextWords: parseContextWords(event.target.value) }); }} /></label>
        <label className="admin-panel__field"><span>{t(locale, "Mask as", "Maskieren als")}</span>
          <select value={detector.maskStyle} data-testid="detector-mask" onChange={(event) => patch({ maskStyle: event.target.value })}>
            {CUSTOM_MASK_STYLES.map(([value, label]) => <option key={value} value={value}>{policyText(locale, label)}</option>)}
          </select></label>
        <DetectorConfidence detector={detector} />
      </div>
    </fieldset>
  );
}

// A sample text, tested against the unsaved definition; the matches and the masked text appear below.
export function DetectorTest({ detector, test, setTest, preview, previewIssue, previewId }: {
  detector: CustomDetector;
  test: string;
  setTest: (test: string) => void;
  preview: PreviewResult | null;
  previewIssue: string | null;
  previewId: string;
}) {
  const locale = useLocale();
  const matches = preview?.counts[previewId] ?? 0;
  return (
    <section className="work-detail__section">
      <h3>Test</h3>
      <label className="admin-panel__field"><span>{t(locale, "Sample text", "Beispieltext")}</span>
        <textarea rows={4} value={test} placeholder={t(locale, "Type or paste synthetic sample text", "Synthetischen Beispieltext eingeben oder einfügen")} data-testid="detector-test" onChange={(event) => setTest(event.target.value)} /></label>
      {previewIssue ? <p className="workspace-classification__message" role="alert" data-testid="detector-test-problem">{previewIssue}</p> : null}
      {preview ? (
        <div data-testid="detector-test-result">
          <p data-testid="detector-test-counts">{detector.label.trim() || t(locale, "This detector", "Dieser Detektor")}: <b>{matches}</b> {matches === 1 ? t(locale, "match", "Treffer") : t(locale, "matches", "Treffer")}
            {Object.entries(preview.counts).filter(([id]) => id !== previewId).map(([id, count]) => ` · ${id} ×${count}`).join("")}</p>
          <pre className="policies__code" data-testid="detector-test-masked">{preview.maskedText}</pre>
        </div>
      ) : null}
      <div className="policies__note">{t(locale, "Synthetic data only — the test text is never stored.", "Nur synthetische Daten – der Testtext wird nie gespeichert.")}</div>
    </section>
  );
}

export function DetectorRefusals({ problem, issues }: { problem: string | null; issues: DetectorIssue[] }) {
  return (
    <>
      {problem ? <p className="workspace-classification__message" role="alert" data-testid="detector-problem">{problem}</p> : null}
      {issues.length ? (
        <ul className="workspace-classification__message" role="alert" data-testid="detector-issues">
          {issues.map((issue) => <li key={`${issue.detectorId}-${issue.code}`}>{issue.detectorId ? <span className="admin-policy-inline-code">{issue.detectorId}</span> : null} {issue.message || issue.code}</li>)}
        </ul>
      ) : null}
    </>
  );
}

export function DetectorFooter({ original, frozen, busy, usedBy, confirmDelete, blocked, onDelete, onClose, onSave }: {
  original: CustomDetector | null;
  frozen: boolean;
  busy: boolean;
  usedBy: string[];
  confirmDelete: boolean;
  blocked: string | null;
  onDelete: () => void;
  onClose: () => void;
  onSave: () => void;
}) {
  const locale = useLocale();
  return (
  <>
    {original ? (
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" data-testid="detector-delete"
        disabled={frozen || busy || usedBy.length > 0} title={usedBy.length ? `${t(locale, "Used by", "Verwendet von")} ${usedBy.join(", ")}` : undefined}
        onClick={onDelete}>{confirmDelete ? t(locale, "Confirm delete", "Löschen bestätigen") : t(locale, "Delete", "Löschen")}</button>
    ) : null}
    <span className="policies__spacer" />
    <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
    <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="detector-save"
      disabled={busy || Boolean(blocked)} title={blocked ?? undefined} onClick={onSave}>{t(locale, "Save to draft", "Im Entwurf speichern")}</button>
  </>
  );
}
