import { policyText } from "../../../features/policyEngine/policyGerman";
import { text as t, useLocale } from "../../../i18n/index";
import { GroupLabel } from "./BuilderChips";
import type { PaneProps } from "./BuilderPanes";
import { approvedAliases, categoriesOf, contentAction, masks, outcomeRefusal, readOutcomeKind, routes, withOutcome } from "../../../features/policyEngine/builderContentModel";
import type { DetectorCatalog } from "../../../features/policyEngine/builderContentModel";

type Outcome = PaneProps["model"]["outcome"];
type SetOutcome = (patch: Partial<Outcome>) => void;

function RouteTargets({ outcome, set, aliases, categoryText, targetRequired }: {
  outcome: Outcome; set: SetOutcome; aliases: ReturnType<typeof approvedAliases>; categoryText: string; targetRequired: boolean;
}) {
  const locale = useLocale();
  return (
    <>
      <GroupLabel>{t(locale, "Approved model", "Freigegebenes Modell")}</GroupLabel>
      <div className="policies__chips" data-testid="builder-route-targets">
        {aliases.map((item) => {
          const selected = outcome.reroute_to === item.alias;
          return (
            <button key={item.alias} type="button" disabled={!item.approved} aria-pressed={selected} data-testid="builder-route-target" data-value={item.alias}
              title={item.approved ? `${t(locale, "approved for", "freigegeben für")} ${item.approvedFor.join(", ")}` : `${t(locale, "not approved for", "nicht freigegeben für")} ${categoryText}`}
              className={`admin-policy-chip${selected ? "" : " admin-policy-chip--secondary"}${item.approved ? "" : " policies__chip-off"}${targetRequired && !outcome.reroute_to ? " policies__chip--required" : ""}`}
              onClick={() => set({ reroute_to: selected ? "" : item.alias })}>
              {item.alias}{item.dataPolicyClass ? ` · ${item.dataPolicyClass}` : ""}{item.approved ? "" : t(locale, " — not approved", " – nicht freigegeben")}
            </button>
          );
        })}
      </div>
      {!aliases.length ? <div className="policies__sub">{t(locale, "No model gateway alias is configured yet.", "Noch ist kein Alias des Modell-Gateways konfiguriert.")}</div> : null}
      <p className="admin-panel__hint">{t(locale, "Only aliases approved for ", "Angeboten werden nur Aliasse, die für ")}<b>{categoryText}</b>
        {t(locale, " are offered (Settings → Model gateway aliases → Approved for sensitive data).",
          " freigegeben sind (Einstellungen → Aliasse des Modell-Gateways → Für sensible Daten freigegeben).")}</p>
      <div className="policies__note" data-testid="builder-route-note">
        {t(locale, "A routed seat request is served on the governed route with the platform's credentials (the seat token is not forwarded) and counts against the Workspace budget. It is ",
          "Eine weitergeleitete Seat-Anfrage läuft über die gesteuerte Route mit den Zugangsdaten der Plattform (das Seat-Token wird nicht weitergegeben) und zulasten des Workspace-Budgets. Sie wird ")}
        <b>{t(locale, "blocked instead", "stattdessen gesperrt")}</b>
        {t(locale, " when the approved model is not admitted in the Workspace, lacks tool support, has a smaller context than the request, or the budget is exhausted — never sent to the seat.",
          ", wenn das freigegebene Modell im Workspace nicht zugelassen ist, keine Tools unterstützt, sein Kontext für die Anfrage zu klein oder das Budget aufgebraucht ist – sie geht nie an den Seat.")}
      </div>
    </>
  );
}

function MaskStyle({ outcome, set, styles }: { outcome: Outcome; set: SetOutcome; styles: PaneProps["catalog"]["maskStyles"] }) {
  const locale = useLocale();
  return (
    <>
      <GroupLabel>{t(locale, "Mask style", "Maskierungsart")}</GroupLabel>
      <select className="admin-users__toolbar-select" value={outcome.mask_style || "type_token"} data-testid="builder-mask-style" onChange={(event) => set({ mask_style: event.target.value })}>
        {styles.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
      </select>
      <p className="admin-panel__hint">{t(locale, "Masking is one-way: placeholders are numbered per conversation (the same value gets the same number) but can never be turned back.",
        "Maskieren ist nicht umkehrbar: Platzhalter werden je Unterhaltung nummeriert (gleicher Wert, gleiche Nummer), lassen sich aber nie zurückverwandeln.")}</p>
    </>
  );
}

// Step "Outcome": Block · Mask · Route to an approved model · Mask and route (routing is refused for tool
// results, with the reason). A route offers only the aliases approved for every category the detectors name (the
// others are shown disabled, "not approved"), and states when the request is blocked instead. Masking picks the
// style; Mask on a model request can except the models approved for the categories.
export function OutcomePane({ model, onChange, catalog, entities, required, detectors }: PaneProps & { detectors: DetectorCatalog }) {
  const locale = useLocale();
  const outcome = model.outcome;
  const action = contentAction(model);
  const categories = categoriesOf(model.content.detectors, detectors);
  const categoryText = categories.join(", ") || t(locale, "the chosen detectors' categories", "die Kategorien der gewählten Detektoren");
  const set: SetOutcome = (patch) => onChange({ ...model, outcome: { ...outcome, ...patch } });
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-outcome">
      <div className="admin-panel__section-header"><span>{t(locale, "Then …", "Dann …")}</span></div>
      <div className="policies__choice-grid">
        {catalog.outcomes.map((item) => {
          const kind = readOutcomeKind(item.id);
          const refusal = outcomeRefusal(kind, action);
          return (
            <button key={item.id} type="button" disabled={Boolean(refusal)} data-testid={`builder-outcome-${item.id}`} aria-pressed={outcome.kind === kind}
              className={`policies__choice${outcome.kind === kind ? " policies__choice--selected" : ""}${refusal ? " policies__chip-off" : ""}`}
              onClick={() => onChange(withOutcome(model, kind))}>
              <b>{item.label}</b><span>{item.description}</span>{refusal ? <small>{policyText(locale, refusal)}</small> : null}
            </button>
          );
        })}
      </div>
      {routes(outcome.kind) ? (
        <RouteTargets outcome={outcome} set={set} aliases={approvedAliases(entities.modelAliases, categories)}
          categoryText={categoryText} targetRequired={required.includes("outcome.reroute_to")} />
      ) : null}
      {masks(outcome.kind) ? <MaskStyle outcome={outcome} set={set} styles={catalog.maskStyles} /> : null}
      {outcome.kind === "mask" && action === "call_model" ? (
        <label className="policies__row policies__summary">
          <input type="checkbox" checked={outcome.approved_except} data-testid="builder-approved-except" onChange={(event) => set({ approved_except: event.target.checked })} />
          {t(locale, `Except models approved for ${categoryText} (they receive the data unmasked)`, `Ausser Modelle, die für ${categoryText} freigegeben sind (sie erhalten die Daten unmaskiert)`)}
        </label>
      ) : null}
    </section>
  );
}

// Check & save, for a content policy: the checks the save repeats (schema and obligation annotations, the route
// target approved for the categories). Simulated-scan examples are not generated: the test bench cannot ask with a
// scan result yet.
export function ContentChecks({ model, valid, aliases, detectors }: { model: PaneProps["model"]; valid: boolean; aliases: PaneProps["entities"]["modelAliases"]; detectors: DetectorCatalog }) {
  const locale = useLocale();
  const categories = categoriesOf(model.content.detectors, detectors);
  const target = aliases.find((item) => item.alias === model.outcome.reroute_to);
  const approved = Boolean(target) && categories.every((category) => target?.approvedFor.includes(category));
  const route = !routes(model.outcome.kind) ? <span>{t(locale, "✓ no route target needed", "✓ kein Zielmodell nötig")}</span>
    : !model.outcome.reroute_to ? <span className="policies__check--bad">{t(locale, "✗ pick an approved model", "✗ freigegebenes Modell wählen")}</span>
      : approved ? <span>✓ {model.outcome.reroute_to} {t(locale, "is approved for", "ist freigegeben für")} {categories.join(", ")}</span>
        : <span className="policies__check--bad">✗ {model.outcome.reroute_to} {t(locale, "is not approved for", "ist nicht freigegeben für")} {categories.join(", ")}</span>;
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-content-checks">
      <div className="admin-panel__section-header"><span>{t(locale, "Content checks", "Inhaltsprüfungen")}</span></div>
      <div className="policies__summary">
        {valid ? t(locale, "✓ Validates against the schema · ✓ obligation annotations valid", "✓ Entspricht dem Schema · ✓ Annotationen der Auflagen gültig")
          : <span className="policies__check--bad">{t(locale, "✗ Not valid yet", "✗ Noch nicht gültig")}</span>} · {route}
      </div>
      <p className="admin-panel__hint">{t(locale, "Saving checks them again: the route target must be an alias of an active model gateway approved for every category the policy names.",
        "Beim Speichern wird erneut geprüft: Das Zielmodell muss ein Alias eines aktiven Modell-Gateways sein, der für jede Kategorie der Richtlinie freigegeben ist.")}</p>
    </section>
  );
}
