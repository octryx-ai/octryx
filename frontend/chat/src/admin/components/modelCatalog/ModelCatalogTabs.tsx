import { formatLocaleNumber, text as t, useLocale } from "../../../i18n/index";
import type { ContentCategory } from "../providerTab/litellmGatewayApprovedCategories";
import { CatalogSwitch } from "./CatalogSwitch";
import {
  CAPABILITY_KEYS,
  capabilityLabel,
  COST_SOURCES,
  COST_SOURCE_LABELS,
  TEMPERATURE_CHOICES,
  issueText,
  levelLabel,
  priceText,
} from "./modelCatalogContract";
import type { CatalogRow, CostSource, ModelDraft } from "./modelCatalogContract";

// The four tabs of the model drawer (mock: General · Data · Generation · Cost).

type TabProps = { row: CatalogRow; draft: ModelDraft; onDraft: (patch: Partial<ModelDraft>) => void };

const COST_SOURCE_LABELS_DE: Record<CostSource, string> = {
  catalog_pricing: "Preisliste", gateway_reported: "Vom Gateway gemeldet", governed_free: "Kostenlos (geregelt)",
};
// Only the choices with words; plain numbers read the same in both languages.
const TEMPERATURE_LABELS_DE: Record<string, string> = {
  "Provider default": "Standard des Anbieters", "0 (most consistent)": "0 (am konsistentesten)",
};

export function GeneralTab({ row, draft, onDraft }: TabProps) {
  const locale = useLocale();
  return (
    <div className="admin-panel__stack">
      {row.issues.length ? (
        <div className="model-catalog__warn" role="status">{row.issues.map((issue) => issueText(issue, locale)).join(". ")}.</div>
      ) : null}
      <div className="model-catalog__bar">
        <span>
          <b>{t(locale, "Enabled", "Aktiviert")}</b>
          <div className="model-catalog__sub">{t(locale, "Workspaces can choose it once it is cleared for their data class.",
            "Workspaces können es wählen, sobald es für ihre Datenklasse freigegeben ist.")}</div>
        </span>
        <CatalogSwitch on={draft.enabled} label={t(locale, "Enabled", "Aktiviert")} testId="catalog-enabled"
          onChange={(enabled) => onDraft({ enabled })} />
      </div>
      <label className="admin-panel__field">
        <span>{t(locale, "Display name", "Anzeigename")}</span>
        <input value={draft.displayName} maxLength={80} data-testid="catalog-display-name"
          onChange={(event) => onDraft({ displayName: event.target.value })} />
      </label>
      <div className="admin-panel__field">
        <span>{t(locale, "Capabilities", "Fähigkeiten")}</span>
        <div className="model-catalog__chips">
          {CAPABILITY_KEYS.map((key) => (
            <label key={key} className="admin-panel__checkbox">
              <input type="checkbox" checked={draft.capabilities[key]} data-testid={`catalog-capability-${key}`}
                onChange={(event) => onDraft({ capabilities: { ...draft.capabilities, [key]: event.target.checked } })} />
              {capabilityLabel(key, locale)}
            </label>
          ))}
        </div>
      </div>
      <p className="model-catalog__sub">
        {t(locale, "Workflows that need coding run only on models with Coding ticked. A model's name never decides this.",
          "Workflows, die Programmierung brauchen, laufen nur auf Modellen mit aktivierter Programmierung. Der Modellname entscheidet das nie.")}
      </p>
      <details className="model-catalog__details">
        <summary className="model-catalog__sub">{t(locale, "Technical details", "Technische Details")}</summary>
        <dl className="work-detail__kv">
          <dt>{t(locale, "Provider id", "Anbieter-ID")}</dt>
          <dd><code className="admin-policy-inline-code">{row.modelId}</code></dd>
          <dt>{t(locale, "Catalog key", "Katalogschlüssel")}</dt>
          <dd><code className="admin-policy-inline-code">{row.catalogKey}</code></dd>
          <dt>{t(locale, "Context", "Kontext")}</dt>
          <dd>{row.contextLength ? `${formatLocaleNumber(locale, row.contextLength)} ${t(locale, "tokens", "Tokens")}` : "—"}</dd>
          {row.issues.filter((issue) => issue.detail).map((issue) => (
            <div key={issue.code}>
              <dt>{t(locale, "Admission code", "Zulassungscode")}</dt>
              <dd><code className="admin-policy-inline-code">{issue.detail}</code></dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  );
}

export function DataTab({ draft, onDraft, levels, categories }: TabProps & { levels: string[]; categories: ContentCategory[] }) {
  const locale = useLocale();
  const options = [
    ...categories,
    ...draft.approvedFor.filter((id) => !categories.some((item) => item.id === id)).map((id) => ({ id, label: id })),
  ];
  const toggle = (id: string, on: boolean) =>
    onDraft({ approvedFor: on ? [...draft.approvedFor, id].sort() : draft.approvedFor.filter((item) => item !== id) });
  return (
    <div className="admin-panel__stack">
      <label className="admin-panel__field">
        <span>{t(locale, "Cleared up to", "Freigegeben bis")}</span>
        <select value={draft.clearedUpTo ?? ""} data-testid="catalog-cleared-up-to"
          onChange={(event) => onDraft({ clearedUpTo: event.target.value || null })}>
          <option value="">{t(locale, "Not cleared", "Nicht freigegeben")}</option>
          {levels.map((level) => <option key={level} value={level}>{levelLabel(level, locale)}</option>)}
        </select>
      </label>
      <p className="model-catalog__sub">
        {t(locale, 'This model may process data up to this class. The Classification policy shows this read-only in its "Company models" column.',
          "Dieses Modell darf Daten bis zu dieser Klasse verarbeiten. Die Klassifizierungsrichtlinie zeigt dies schreibgeschützt in der Spalte „Firmenmodelle“.")}
      </p>
      <div className="admin-panel__field">
        <span>{t(locale, "Approved for special categories", "Zugelassen für besondere Kategorien")}</span>
        <div className="model-catalog__chips">
          {options.length ? options.map((item) => (
            <label key={item.id} className="admin-panel__checkbox">
              <input type="checkbox" checked={draft.approvedFor.includes(item.id)} data-testid={`catalog-approved-${item.id}`}
                onChange={(event) => toggle(item.id, event.target.checked)} />
              {item.label}
            </label>
          )) : <span className="model-catalog__sub">{t(locale, "No content categories are defined.", "Es sind keine Inhaltskategorien definiert.")}</span>}
        </div>
      </div>
      <div className="model-catalog__note">
        {t(locale, "Content policies (Settings → Governance → Policies) re-route messages with these categories only to models approved here.",
          "Inhaltsrichtlinien (Einstellungen → Governance → Richtlinien) leiten Nachrichten mit diesen Kategorien nur an hier zugelassene Modelle um.")}
      </div>
    </div>
  );
}

export function GenerationTab({ row, draft, onDraft }: TabProps) {
  const locale = useLocale();
  const choices = TEMPERATURE_CHOICES.some((choice) => choice.value === draft.temperature)
    ? TEMPERATURE_CHOICES
    : [...TEMPERATURE_CHOICES, { value: draft.temperature, label: String(draft.temperature) }];
  return (
    <div className="admin-panel__stack">
      <div className="admin-panel__form-grid">
        <label className="admin-panel__field">
          <span>{t(locale, "Temperature", "Temperatur")}</span>
          <select value={draft.temperature === null ? "" : String(draft.temperature)} data-testid="catalog-temperature"
            onChange={(event) => onDraft({ temperature: event.target.value === "" ? null : Number(event.target.value) })}>
            {choices.map((choice) => (
              <option key={choice.label} value={choice.value === null ? "" : String(choice.value)}>{t(locale, choice.label, TEMPERATURE_LABELS_DE[choice.label] ?? choice.label)}</option>
            ))}
          </select>
        </label>
        <label className="admin-panel__field">
          <span>{t(locale, "Longest answer (tokens)", "Längste Antwort (Tokens)")}</span>
          <input type="number" min={256} step={1} value={draft.maxOutputTokens} data-testid="catalog-max-output"
            onChange={(event) => onDraft({ maxOutputTokens: event.target.value })} />
        </label>
        <label className="admin-panel__field">
          <span>{t(locale, "Context window (tokens)", "Kontextfenster (Tokens)")}</span>
          <input type="number" min={1000} step={1} value={draft.contextLength} data-testid="catalog-context-length"
            disabled={row.provider.isGateway}
            onChange={(event) => onDraft({ contextLength: event.target.value })} />
        </label>
      </div>
      {row.provider.isGateway ? (
        <p className="model-catalog__sub">{t(locale, "The context window of a gateway model comes from its gateway contract.",
          "Das Kontextfenster eines Gateway-Modells stammt aus seinem Gateway-Vertrag.")}</p>
      ) : (
        <p className="model-catalog__sub">
          {t(locale, "Enter the window from the model's official documentation when the provider listing has none (Bedrock lists none).",
            "Das Fenster aus der offiziellen Modelldokumentation eintragen, wenn die Anbieterliste keines nennt (Bedrock nennt keines).")}
        </p>
      )}
      <p className="model-catalog__sub">
        {t(locale, "Applies wherever this model runs: chat, agents, workflows and the model gateway. Empty uses the platform default.",
          "Gilt überall, wo dieses Modell läuft: Chat, Agenten, Workflows und Modell-Gateway. Leer verwendet den Plattformstandard.")}
      </p>
    </div>
  );
}

const PRICE_FIELDS = [
  ["pricingInput", "Input / 1M (USD)", "Eingabe / 1 Mio. (USD)"],
  ["pricingOutput", "Output / 1M (USD)", "Ausgabe / 1 Mio. (USD)"],
  ["pricingCacheRead", "Cache read / 1M (USD)", "Cache-Lesen / 1 Mio. (USD)"],
  ["pricingCacheWrite", "Cache write / 1M (USD)", "Cache-Schreiben / 1 Mio. (USD)"],
] as const;

export function CostTab({ row, draft, onDraft }: TabProps) {
  const locale = useLocale();
  const costSourceLabel = (source: CostSource) => t(locale, COST_SOURCE_LABELS[source], COST_SOURCE_LABELS_DE[source]);
  const cacheRead = row.cost.pricingCacheRead === null ? "—" : `$${row.cost.pricingCacheRead.toFixed(2)}`;
  const [input, output] = priceText(row, locale).split(" · ");
  const sourceLabel = row.cost.costSource && (COST_SOURCES as readonly string[]).includes(row.cost.costSource)
    ? costSourceLabel(row.cost.costSource as CostSource) : t(locale, "Entered here", "Hier eingetragen");
  const priced = !row.provider.isGateway || draft.costSource === "catalog_pricing";
  return (
    <div className="admin-panel__stack">
      <div className="model-catalog__kv">
        <div><b>{t(locale, "Input / 1M", "Eingabe / 1 Mio.")}</b>{input || "—"}</div>
        <div><b>{t(locale, "Output / 1M", "Ausgabe / 1 Mio.")}</b>{output || "—"}</div>
        <div><b>{t(locale, "Cache read", "Cache-Lesen")}</b>{cacheRead}</div>
        <div><b>{t(locale, "Source", "Quelle")}</b>{sourceLabel}</div>
      </div>
      {row.cost.editable ? (
        <>
          {row.provider.isGateway ? (
            <label className="admin-panel__field">
              <span>{t(locale, "Cost source", "Kostenquelle")}</span>
              <select value={draft.costSource} data-testid="catalog-cost-source"
                onChange={(event) => onDraft({ costSource: event.target.value as CostSource })}>
                {COST_SOURCES.map((source) => <option key={source} value={source}>{costSourceLabel(source)}</option>)}
              </select>
            </label>
          ) : null}
          {priced ? (
            <div className="admin-panel__form-grid">
              {PRICE_FIELDS.map(([key, label, labelDe]) => (
                <label key={key} className="admin-panel__field">
                  <span>{t(locale, label, labelDe)}</span>
                  <input type="number" min={0} step="any" value={draft[key]} data-testid={`catalog-${key}`}
                    onChange={(event) => onDraft({ [key]: event.target.value })} />
                </label>
              ))}
            </div>
          ) : (
            <label className="admin-panel__field">
              <span>{t(locale, "Contract record", "Vertragsnachweis")}</span>
              <input value={draft.contractReference} data-testid="catalog-contract-reference"
                onChange={(event) => onDraft({ contractReference: event.target.value })} />
            </label>
          )}
          <p className="model-catalog__sub">{t(locale, "Cache prices are a pair: set both or neither.",
            "Cache-Preise gehören zusammen: beide oder keinen angeben.")}</p>
        </>
      ) : (
        <p className="model-catalog__sub">
          {t(locale, "Prices from the provider's price list are read-only; the next sync would overwrite an edit.",
            "Preise aus der Preisliste des Anbieters sind schreibgeschützt; der nächste Abgleich würde eine Änderung überschreiben.")}
        </p>
      )}
    </div>
  );
}
