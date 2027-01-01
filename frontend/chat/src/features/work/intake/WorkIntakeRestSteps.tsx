import { Field } from "../../restApis/restApisParts";
import { neutralLabel } from "../syncNames";
import { RestDryRun } from "./RestIntakeDryRun";
import type { IntakeDiscovery, IntakeDraft } from "./workIntakeDraft";
import { DOT_PATH_HINT, FIELD_LABELS, OPTIONAL_FIELDS, REQUIRED_FIELDS, emptyRestForm } from "./restIntakeForm";
import { mappingProblems, parseBodyTemplate, roleRule, statusRowProblems } from "./restIntakeModel";
import { useRestIntakeText } from "./restIntakeText";
import type { Pair, RestOperationInfo, RestSourceForm } from "./restIntakeForm";
import "../../restApis/restApis.css";

// The What and How panes of a Custom REST Work source (backend): the list operation and the role it reads as;
// the field mapping (dot paths), the status mapping, the write-back and the dry run. The drawer around them is shared
// with the other intake types (`WorkIntakeSetupDrawer`).

type Update = (patch: Partial<IntakeDraft>) => void;
type SetForm = (patch: Partial<RestSourceForm>) => void;
export type FieldErrors = Record<string, string>;

const formOf = (draft: IntakeDraft) => draft.rest ?? emptyRestForm();
const operationLabel = (operation: RestOperationInfo) => `${operation.name} · ${operation.method} ${operation.path}`;

// Shared with the Custom REST Knowledge source (Knowledge › Sources).
export function PairsEditor({ label, pairs, onChange, hint }: { label: string; pairs: Pair[]; onChange: (next: Pair[]) => void; hint?: string }) {
  const { t } = useRestIntakeText();
  const set = (index: number, patch: Partial<Pair>) => onChange(pairs.map((pair, at) => (at === index ? { ...pair, ...patch } : pair)));
  return (
    <div className="admin-panel__field rst-field" role="group" aria-label={label}>
      <span>{label}</span>
      {pairs.map((pair, index) => (
        <div key={index} className="work-intake__pair">
          <input className="admin-panel__input work-mono" aria-label={`${label}: ${t("name", "Name")} ${index + 1}`} placeholder={t("name", "Name")} value={pair.name}
            onChange={(event) => set(index, { name: event.target.value })} />
          <input className="admin-panel__input work-mono" aria-label={`${label}: ${t("value", "Wert")} ${index + 1}`} placeholder={t("value", "Wert")} value={pair.value}
            onChange={(event) => set(index, { value: event.target.value })} />
          <button type="button" className="admin-panel__action-btn" aria-label={t(`Remove ${pair.name || "row"}`, `${pair.name || "Zeile"} entfernen`)}
            onClick={() => onChange(pairs.filter((_, at) => at !== index))}>{t("Remove", "Entfernen")}</button>
        </div>
      ))}
      <div><button type="button" className="admin-panel__action-btn" onClick={() => onChange([...pairs, { name: "", value: "" }])}>{t("+ Add", "+ Hinzufügen")}</button></div>
      {hint ? <small className="rst-hint">{hint}</small> : null}
    </div>
  );
}

export function RestWhatStep({ draft, found, update, errors }: {
  draft: IntakeDraft; found: IntakeDiscovery | null; update: Update; errors: FieldErrors;
}) {
  const { t, say } = useRestIntakeText();
  const form = formOf(draft);
  const set: SetForm = (patch) => update({ rest: { ...form, ...patch } });
  const operations = found?.list_operations ?? [];
  const operation = operations.find((entry) => entry.op_key === form.operation);
  if (!found) return <p className="admin-panel__hint">{t("Reading the API's operations…", "Operationen der API werden gelesen…")}</p>;
  const paged = operation?.paginated ? t("Reads page by page.", "Liest Seite für Seite.") : "";
  return (
    <>
      <p className="admin-panel__hint">{t("Items come from one read operation of", "Einträge kommen aus einer Leseoperation von")} <b>{found.name ?? draft.connection_id}</b>
        {t(". Only its enabled read operations are offered.", ". Nur aktivierte Leseoperationen stehen zur Auswahl.")}</p>
      <Field label={t("List operation", "Listenoperation")} error={say(errors["what.operation"])} testId="rest-intake-operation"
        hint={operation ? [operation.summary, paged].filter(Boolean).join(". ") || undefined : undefined}>
        <select className="admin-panel__input" value={form.operation} onChange={(event) => {
          const next = operations.find((entry) => entry.op_key === event.target.value);
          set({ operation: event.target.value, role: next && next.roles.length === 1 ? next.roles[0] : "" });
        }}>
          <option value="">{t("Pick an operation", "Operation wählen")}</option>
          {operations.map((entry) => <option key={entry.op_key} value={entry.op_key}>{operationLabel(entry)}</option>)}
        </select>
      </Field>
      {!operations.length ? <p className="work-intake__muted">{t("This API has no enabled read operation. Enable one in Connections › REST APIs.",
        "Diese API hat keine aktivierte Leseoperation. Aktiviere eine unter Verbindungen › REST-APIs.")}</p> : null}
      {operation ? <OperationAccess form={form} set={set} operation={operation} errors={errors} /> : null}
    </>
  );
}

// As whom the picked operation is read, and the arguments sent with it.
function OperationAccess({ form, set, operation, errors }: {
  form: RestSourceForm; set: SetForm; operation: RestOperationInfo; errors: FieldErrors;
}) {
  const { t, say } = useRestIntakeText();
  const rule = roleRule(operation, form.role);
  return (
    <>
      {rule.required ? (
        <div className="work-note" role="note" data-testid="rest-intake-role-required">
          <b>{t("A role is required.", "Eine Rolle ist erforderlich.")}</b>{" "}
          {t("This operation's grants have a scope (for example a group or a customer). The sync reads as the role you pick, and its scope is enforced as that role, so the intake only sees what that role may see.",
            "Die Berechtigungen dieser Operation haben einen Geltungsbereich (zum Beispiel eine Gruppe oder einen Kunden). Die Synchronisierung liest mit der gewählten Rolle, und deren Geltungsbereich wird durchgesetzt. Der Eingang sieht also nur, was diese Rolle sehen darf.")}
        </div>
      ) : null}
      <Field label={t("Read as role", "Lesen als Rolle")} error={say(errors["what.role"] ?? (form.role ? rule.problem : null))} testId="rest-intake-role"
        hint={rule.required ? t("Required: the roles below hold a grant of this operation.", "Erforderlich: Die Rollen unten sind für diese Operation berechtigt.")
          : t("Optional: without scoped grants the sync reads as a granted role.", "Optional: Ohne eingeschränkte Berechtigungen liest die Synchronisierung mit einer berechtigten Rolle.")}>
        <select className="admin-panel__input" value={form.role} onChange={(event) => set({ role: event.target.value })}>
          <option value="">{rule.required ? t("Pick a role", "Rolle wählen") : t("Any granted role", "Beliebige berechtigte Rolle")}</option>
          {rule.roles.map((role) => (
            <option key={role} value={role}>{operation.scoped_roles.includes(role) ? `${role} ${t("(scoped)", "(eingeschränkt)")}` : role}</option>
          ))}
        </select>
      </Field>
      <PairsEditor label={t("Fixed arguments", "Feste Argumente")} pairs={form.arguments} onChange={(next) => set({ arguments: next })}
        hint={t("Sent with every call, for example state = open. The role's scope is added last and always wins.",
          "Werden mit jedem Aufruf gesendet, zum Beispiel state = open. Der Geltungsbereich der Rolle kommt zuletzt hinzu und hat immer Vorrang.")} />
    </>
  );
}

function FieldMapping({ form, set, errors }: { form: RestSourceForm; set: SetForm; errors: FieldErrors }) {
  const { t, say } = useRestIntakeText();
  const problems = mappingProblems(form.fields);
  const title = t("Field mapping", "Feldzuordnung");
  const row = (name: string) => {
    const touched = name in form.fields;
    const error = errors[`how.field_mapping.${name}`] ?? (touched ? problems[name] : undefined);
    return (
      <Field key={name} label={`${say(FIELD_LABELS[name] ?? name)}${(REQUIRED_FIELDS as readonly string[]).includes(name) ? " *" : ""}`} error={say(error)}>
        <input className="admin-panel__input work-mono" value={form.fields[name] ?? ""} placeholder={name === "key" ? "number" : name === "status" ? "state.name" : ""}
          onChange={(event) => set({ fields: { ...form.fields, [name]: event.target.value } })} />
      </Field>
    );
  };
  return (
    <section className="work-intake__section" aria-label={title} data-testid="rest-intake-mapping">
      <div className="admin-panel__section-header work-intake__subhead"><span>{title}</span></div>
      <p className="work-intake__muted">{say(DOT_PATH_HINT)} {t("Key, title and status are required.", "Schlüssel, Titel und Status sind erforderlich.")}</p>
      {errors["how.field_mapping"] ? <p className="rst-field__error" role="alert">{say(errors["how.field_mapping"])}</p> : null}
      <div className="admin-panel__form-grid">{[...REQUIRED_FIELDS, "id", "description"].map(row)}</div>
      <details className="work-intake__adv"><summary>{t("More fields", "Weitere Felder")}</summary>
        <div className="admin-panel__form-grid">{OPTIONAL_FIELDS.filter((name) => name !== "id" && name !== "description").map(row)}</div>
        <p className="work-intake__muted">{t("Reporter and assignee are kept only as identifiers (login, e-mail, id); a display name is dropped. Links must be http(s).",
          "Meldende und zugewiesene Personen werden nur als Kennung gespeichert (Login, E-Mail, ID); ein Anzeigename wird verworfen. Links müssen http(s) sein.")}</p>
      </details>
    </section>
  );
}

function StatusMapping({ form, set, states, errors }: {
  form: RestSourceForm; set: SetForm; states: Array<{ key: string; label: string }>; errors: FieldErrors;
}) {
  const { t, say } = useRestIntakeText();
  const sourceStatus = t(neutralLabel("source_status"), "Status in der Quelle");
  const problems = statusRowProblems(form.statusRows);
  const setRow = (index: number, patch: Partial<RestSourceForm["statusRows"][number]>) =>
    set({ statusRows: form.statusRows.map((row, at) => (at === index ? { ...row, ...patch } : row)) });
  return (
    <section className="work-intake__section" aria-label={t("Status mapping", "Statuszuordnung")} data-testid="rest-intake-status">
      <div className="admin-panel__section-header work-intake__subhead"><span>{sourceStatus} → {t("Octryx state", "Octryx-Status")}</span></div>
      <p className="work-intake__muted">{t("Matched without regard to case. A status that is not listed lands in Intake.",
        "Gross- und Kleinschreibung spielt keine Rolle. Ein nicht aufgeführter Status landet im Eingang.")}</p>
      {errors["how.status_mapping"] ? <p className="rst-field__error" role="alert">{say(errors["how.status_mapping"])}</p> : null}
      {form.statusRows.length ? (
        <div className="work-intake__map">
          {form.statusRows.map((row, index) => (
            <div key={index}>
              <input className="admin-panel__input" aria-label={`${sourceStatus} ${index + 1}`} value={row.status}
                placeholder={t("e.g. Working", "z. B. In Arbeit")} onChange={(event) => setRow(index, { status: event.target.value })} />
              <span className="work-intake__arrow">→</span>
              <select className="admin-panel__input" value={row.state} onChange={(event) => setRow(index, { state: event.target.value })}
                aria-label={t(`Octryx state for ${row.status || `row ${index + 1}`}`, `Octryx-Status für ${row.status || `Zeile ${index + 1}`}`)}>
                <option value="">{t("Pick a state", "Status wählen")}</option>
                {states.map((state) => <option key={state.key} value={state.key}>{state.label}</option>)}
              </select>
              <button type="button" className="admin-panel__action-btn" onClick={() => set({ statusRows: form.statusRows.filter((_, at) => at !== index) })}>{t("Remove", "Entfernen")}</button>
              {problems[index] ? <small className="rst-field__error work-intake__row-error" role="alert">{say(problems[index])}</small> : null}
            </div>
          ))}
        </div>
      ) : null}
      <div><button type="button" className="admin-panel__action-btn" onClick={() => set({ statusRows: [...form.statusRows, { status: "", state: "" }] })}>{t("+ Add status", "+ Status hinzufügen")}</button></div>
      <Field label={t("Closed statuses", "Abgeschlossene Status")} error={say(errors["how.closed_statuses"])}
        hint={t("A record in one of these closes its Work item. Separate with commas.", "Ein Datensatz in einem dieser Status schliesst seinen Vorgang. Mit Kommas trennen.")}>
        <input className="admin-panel__input" value={form.closedStatuses.join(", ")} onChange={(event) => set({ closedStatuses: event.target.value.split(",").map((entry) => entry.trimStart()) })} />
      </Field>
    </section>
  );
}

function WriteBack({ form, set, operations, templateKeys, errors }: {
  form: RestSourceForm; set: SetForm; operations: RestOperationInfo[]; templateKeys: string[]; errors: FieldErrors;
}) {
  const { t, say } = useRestIntakeText();
  const title = t("Write-back", "Zurückschreiben");
  const body = parseBodyTemplate(form.writeBody);
  const placeholders = templateKeys.map((key) => `{${key}}`).join(", ");
  return (
    <section className="work-intake__section" aria-label={title} data-testid="rest-intake-writeback">
      <div className="admin-panel__section-header work-intake__subhead"><span>{title}</span></div>
      <Field label={t(neutralLabel("source_transition"), "Übergang beim Zurückschreiben")} error={say(errors["how.write_back.operation"] ?? errors["how.write_back"])}
        hint={t("A write operation of the same API. Leave it empty to read only.", "Eine Schreiboperation derselben API. Leer lassen, um nur zu lesen.")}>
        <select className="admin-panel__input" value={form.writeOperation} onChange={(event) => set({ writeOperation: event.target.value })}>
          <option value="">{t("None: read only", "Keine: nur lesen")}</option>
          {operations.map((entry) => <option key={entry.op_key} value={entry.op_key}>{operationLabel(entry)}</option>)}
        </select>
      </Field>
      {form.writeOperation ? (
        <>
          <PairsEditor label={t("Arguments", "Argumente")} pairs={form.writeArguments} onChange={(next) => set({ writeArguments: next })}
            hint={t(`Placeholders: ${placeholders}. For example id = {source_key}.`, `Platzhalter: ${placeholders}. Zum Beispiel id = {source_key}.`)} />
          <Field label="Body (JSON)" error={say(errors["how.write_back.body"] ?? body.problem)}>
            <textarea className="admin-panel__textarea rst-code work-intake__template" rows={4} value={form.writeBody} placeholder={'{"status": "{target_status}"}'}
              onChange={(event) => set({ writeBody: event.target.value })} />
          </Field>
          <p className="work-intake__muted" data-testid="rest-intake-approval">
            {t(`Writes need an approval: a person's transition writes as that person, after they confirm its preview. A transition without a person (a run, a sync) only proposes the write. Which status each Octryx state writes is the workflow's “${neutralLabel("source_status")}”.`,
              "Schreiben braucht eine Freigabe: Der Übergang einer Person schreibt in ihrem Namen, nachdem sie die Vorschau bestätigt hat. Ein Übergang ohne Person (ein Lauf, eine Synchronisierung) schlägt das Schreiben nur vor. Welchen Status jeder Octryx-Status schreibt, steht im Workflow unter „Status in der Quelle“.")}
          </p>
        </>
      ) : null}
    </section>
  );
}

export function RestHowStep({ draft, found, workspaceId, update, errors }: {
  draft: IntakeDraft; found: IntakeDiscovery | null; workspaceId: string; update: Update; errors: FieldErrors;
}) {
  const { t } = useRestIntakeText();
  const form = formOf(draft);
  const set: SetForm = (patch) => update({ rest: { ...form, ...patch } });
  return (
    <>
      <FieldMapping form={form} set={set} errors={errors} />
      <StatusMapping form={form} set={set} states={found?.work_states ?? []} errors={errors} />
      <WriteBack form={form} set={set} operations={found?.write_operations ?? []} templateKeys={found?.template_keys ?? []}
        errors={errors} />
      <label className="admin-panel__checkbox" data-testid="rest-intake-auto-analyze">
        <input type="checkbox" checked={form.autoAnalyze} onChange={(event) => set({ autoAnalyze: event.target.checked })} />
        <span>{t("Analyze new items automatically (only items that arrive in Intake; reporter questions are only proposed)",
          "Neue Einträge automatisch analysieren (nur Einträge, die im Eingang landen; Rückfragen an meldende Personen werden nur vorgeschlagen)")}</span>
      </label>
      <RestDryRun draft={draft} found={found} workspaceId={workspaceId} />
    </>
  );
}
