import { useEffect, useRef, useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { GroupLabel } from "./BuilderChips";
import type { PaneProps } from "./BuilderPanes";
import { previewContent } from "./builderContentApi";
import { EMPTY_CONTENT_PREVIEW, contentAction, detectorGroups, previewMark, readContentPreview, routes, toggleDetector } from "../../../features/policyEngine/builderContentModel";
import type { ContentPreview, DetectorCatalog, DetectorInfo } from "../../../features/policyEngine/builderContentModel";
import { refusalText } from "../../../features/policyEngine/policyEngineVersions";

type ContentModel = PaneProps["model"];

// The server's preview of the example, asked once typing pauses; only the newest answer counts.
function useContentPreview(sample: string, { content, outcome }: ContentModel, previewDelay: number) {
  const [preview, setPreview] = useState<ContentPreview>(EMPTY_CONTENT_PREVIEW);
  const [problem, setProblem] = useState<string | null>(null);
  const ticket = useRef(0);

  useEffect(() => {
    const current = ++ticket.current;
    if (!sample.trim()) {
      setPreview(EMPTY_CONTENT_PREVIEW);
      setProblem(null);
      return;
    }
    const timer = setTimeout(() => {
      void previewContent(sample, content.detectors, outcome.mask_style)
        .then((raw) => { if (current === ticket.current) { setPreview(readContentPreview(raw)); setProblem(null); } })
        .catch((error) => { if (current === ticket.current) setProblem(refusalText(error)); });
    }, previewDelay);
    return () => clearTimeout(timer);
  }, [sample, content.detectors, outcome.mask_style, previewDelay]);

  return { preview, problem };
}

// One category's detectors as cards, each with its hits in the example.
function DetectorCards({ items, model, missing, counts, onToggle }: {
  items: DetectorInfo[];
  model: ContentModel;
  missing: boolean;
  counts: ContentPreview["counts"];
  onToggle: (id: string) => void;
}) {
  const locale = useLocale();
  return (
    <div className={`policies__det-grid${missing ? " policies__chip--required" : ""}`}>
      {items.map((item) => {
        const on = model.content.detectors.includes(item.id);
        const count = counts[item.id] ?? 0;
        return (
          <label key={item.id} className={`policies__det${on ? " policies__det--on" : ""}`} data-testid="builder-detector">
            <input type="checkbox" checked={on} data-testid={`builder-detector-${item.id}`} onChange={() => onToggle(item.id)} />
            <b>{item.label} <span className={`policies__count${count ? " policies__count--hit" : ""}`} data-testid={`builder-detector-count-${item.id}`}>{count}</span></b>
            <span>{item.builtin ? item.method : `${t(locale, "Custom", "Eigener")} · ${item.id}`}</span>
          </label>
        );
      })}
    </div>
  );
}

function MarkedPreview({ parts, model }: { parts: ContentPreview["parts"]; model: ContentModel }) {
  return (
    <pre className="policies__masked" data-testid="builder-content-preview">
      {parts.map((part, index) => {
        const { shown, mark } = previewMark(part, model);
        return mark === "none" ? <span key={index}>{shown}</span>
          : <mark key={index} className={mark === "blocked" ? "policies__mark--blocked" : undefined} title={part.detector}>{shown}</mark>;
      })}
    </pre>
  );
}

// Step "Content": what the scan must find. Detector cards grouped by category with their hits in the
// example, "Also when" (the conversation already contained the category — only with a route; the scan could not
// finish), and the example box. The example is synthetic, stays in this pane (never in the model) and is checked
// by the server preview; the browser never detects anything itself.
export function ContentPane({ model, onChange, catalog, entities, required, detectors, previewDelay = 300 }: PaneProps & { detectors: DetectorCatalog; previewDelay?: number }) {
  const locale = useLocale();
  const [sample, setSample] = useState("");
  const { preview, problem } = useContentPreview(sample, model, previewDelay);
  const content = model.content;
  const set = (patch: Partial<typeof content>) => onChange({ ...model, content: { ...content, ...patch } });
  const action = catalog.actions.find((item) => item.id === contentAction(model));
  const canStick = routes(model.outcome.kind);
  const missing = required.includes("content.detectors") && !content.detectors.length;

  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-content">
      <div className="admin-panel__section-header"><span>{t(locale, "When the content contains …", "Wenn der Inhalt Folgendes enthält …")}</span>
        {action ? <span className="work-badge work-badge--neutral">{action.label}</span> : null}</div>
      <p className="admin-panel__hint">{t(locale, "Pick what the scan must find. Detectors in one list are OR-joined; the counts show hits in the example below.",
        "Wählen Sie, was die Prüfung finden muss. Detektoren einer Liste sind mit ODER verknüpft; die Zahlen zeigen Treffer im Beispiel unten.")}</p>
      {detectorGroups(detectors).map(({ category, detectors: items }) => (
        <div key={category.id}>
          <GroupLabel>{`${category.label} · ${category.id}`}</GroupLabel>
          <DetectorCards items={items} model={model} missing={missing} counts={preview.counts}
            onToggle={(id) => onChange(toggleDetector(model, id, detectors, entities.modelAliases))} />
        </div>
      ))}
      {!detectors.detectors.length ? <div className="admin-panel__empty-state">{t(locale, "Loading the detectors …", "Detektoren werden geladen …")}</div> : null}
      <GroupLabel>{t(locale, "Also when", "Auch wenn")}</GroupLabel>
      <label className="policies__row policies__summary" title={canStick ? undefined : t(locale, "Only with a route outcome (step Outcome).", "Nur beim Weiterleiten (Schritt „Ergebnis“).")}>
        <input type="checkbox" checked={content.sticky} disabled={!canStick} data-testid="builder-content-sticky" onChange={(event) => set({ sticky: event.target.checked })} />
        {t(locale, "the conversation already contained this category (keeps a routed conversation on the approved model until it is cleared)",
          "die Unterhaltung diese Kategorie bereits enthielt (eine weitergeleitete Unterhaltung bleibt beim freigegebenen Modell, bis sie geleert wird)")}
      </label>
      <label className="policies__row policies__summary">
        <input type="checkbox" checked={content.incomplete} data-testid="builder-content-incomplete" onChange={(event) => set({ incomplete: event.target.checked })} />
        {t(locale, "the scan could not finish (over the size or time budget, or content that cannot be read, e.g. images)",
          "die Prüfung nicht abgeschlossen werden konnte (Grössen- oder Zeitlimit überschritten oder Inhalt nicht lesbar, z. B. Bilder)")}
      </label>
      <GroupLabel>{t(locale, "Try it with an example (synthetic data only — never stored)", "Mit einem Beispiel ausprobieren (nur synthetische Daten – nie gespeichert)")}</GroupLabel>
      <textarea className="policies__sample" value={sample} data-testid="builder-content-sample" spellCheck={false}
        placeholder={t(locale, "Paste or type synthetic text to see what the detectors find.", "Synthetischen Text eingeben oder einfügen, um die Treffer der Detektoren zu sehen.")} onChange={(event) => setSample(event.target.value)} />
      {problem ? <p className="workspace-classification__message" role="alert">{problem}</p> : null}
      {preview.parts.length ? <MarkedPreview parts={preview.parts} model={model} /> : null}
      <p className="admin-panel__hint">{t(locale, "Highlighted: what this policy acts on, shown as the model would see it.", "Hervorgehoben: worauf diese Richtlinie wirkt, so wie das Modell es sehen würde.")}
        {preview.truncated ? t(locale, " Only the start of the example was checked.", " Nur der Anfang des Beispiels wurde geprüft.") : ""}</p>
    </section>
  );
}
