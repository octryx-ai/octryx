import { useFlowText } from "../../work/flows/flowText";
import { toggled } from "../../../features/work/intake/workIntakeDraft";
import { csv, distinct, listOf } from "../../work/intake/intakeValues";
import { AddChip, Chips, IntakeMore, ListField } from "../../work/intake/intakeParts";
import { pendingRunText } from "../../work/intake/intakeRunText";
import type { IntakeHowProps, IntakeWhatProps, IntakePreviewProps } from "../workTypes";
import { jqlPreview } from "../../../providers/jira/intakeRules";

export function JiraWhat({ what, found, set, count }: IntakeWhatProps) {
  const { t } = useFlowText();
  const chosen = listOf(what.project_keys);
  const offered = found?.projects ?? chosen.map((key) => ({ key, name: key }));
  const nameOf = (key: string) => {
    const name = offered.find((project) => project.key === key)?.name;
    return name && name !== key ? `${key} · ${name}` : key;
  };
  const types = listOf(what.issue_types);
  const typeValue = types.join(", ");
  const typeOptions = distinct([...(found?.issue_types ?? []), ...(types.length > 1 ? [typeValue] : types)]);
  const include = listOf(what.labels_include);
  const exclude = listOf(what.labels_exclude);
  const components = listOf(what.components_include);
  const jql = typeof what.jql === "string" ? what.jql : "";
  const projects = t("Projects", "Projekte");
  return (
    <>
      <div className="admin-panel__field"><span>{projects}</span></div>
      <Chips label={projects} values={offered.map((project) => project.key)} selected={chosen} nameOf={nameOf}
        onToggle={(key) => set({ project_keys: toggled(chosen, key) })} />
      <p className="work-intake__muted">{t("Only projects the connection may reach are offered.", "Angeboten werden nur Projekte, die die Verbindung erreichen darf.")}</p>
      <label className="admin-panel__field"><span>{t("Issue types", "Vorgangstypen")}</span>
        <select value={typeValue} onChange={(event) => set({ issue_types: csv(event.target.value) })}>
          <option value="">{t("All", "Alle")}</option>
          {typeOptions.map((option) => <option key={option} value={option}>{option}</option>)}
        </select></label>
      {count !== null ? (
        <div className="work-note" role="status" data-testid="intake-match-count">
          ≈ <b>{t(`${count} items`, `${count} Einträge`)}</b> {t("match right now.", "passen gerade.")}
        </div>
      ) : null}
      <IntakeMore title={t("More filters", "Weitere Filter")} testId="intake-more-filters"
        suggested={include.length + exclude.length + components.length > 0}>
        <div className="admin-panel__form-grid">
          <ListField label={t("Only with label", "Nur mit Label")} values={include} onChange={(values) => set({ labels_include: values })} />
          <ListField label={t("Skip items with label", "Einträge mit Label überspringen")} values={exclude}
            onChange={(values) => set({ labels_exclude: values })} />
          <ListField label={t("Components", "Komponenten")} values={components} onChange={(values) => set({ components_include: values })} />
        </div>
        <p className="work-intake__muted">{t("Separate several values with commas.", "Trenne mehrere Werte mit Kommas.")}</p>
      </IntakeMore>
      <IntakeMore title={t("Advanced: JQL", "Erweitert: JQL")} suggested={Boolean(jql)}>
        <label className="admin-panel__field"><span>{t("Additional JQL", "Zusätzliche JQL")}</span>
          <input className="work-mono" value={jql} onChange={(event) => set({ jql: event.target.value })} /></label>
        <pre className="work-intake__code">
          <span className="work-intake__code-comment">{t("-- what is sent (the connection's projects always wrap your JQL)",
            "-- was gesendet wird (die Projekte der Verbindung umschließen deine JQL immer)")}</span>{"\n"}{jqlPreview(what)}
        </pre>
      </IntakeMore>
    </>
  );
}

export function AutomationLabels({ how, setHow }: Omit<IntakeHowProps, "found">) {
  const { t } = useFlowText();
  const title = t("Automation label", "Automations-Label");
  return (
    <>
      <div className="admin-panel__field"><span>{title}</span></div>
      <div className="work-intake__chips" role="group" aria-label={title}>
        {how.automation_labels.map((label) => <button key={label} type="button" className="work-intake__chip is-on"
          aria-label={t(`Remove label ${label}`, `Label ${label} entfernen`)} title={t("Remove", "Entfernen")}
          onClick={() => setHow({ automation_labels: how.automation_labels.filter((entry) => entry !== label) })}>{label}</button>)}
        <AddChip onAdd={(label) => setHow({ automation_labels: distinct([...how.automation_labels, label]) })} />
      </div>
    </>
  );
}

export function FieldMap({ how, found, setHow }: IntakeHowProps) {
  const { t } = useFlowText();
  return (
    <div className="work-intake__map">
      {(Array.isArray(found?.fields) ? found.fields : []).map((role) => {
        const mapped = Boolean(how.field_mapping[role.role]);
        const toggle = () => {
          const next = { ...how.field_mapping };
          if (mapped) delete next[role.role]; else if (role.field) next[role.role] = role.field.id;
          setHow({ field_mapping: next });
        };
        return (
          <div key={role.role} data-testid={`intake-field-${role.role}`}>
            <span>{role.label}</span><span className="work-intake__arrow" aria-hidden="true">→</span>
            {role.field ? <span><abbr title={t(`Jira field id ${role.field.id}`, `Jira-Feld-ID ${role.field.id}`)}>{role.field.name}</abbr></span>
              : <span className="work-intake__off">{t("not found", "nicht gefunden")}</span>}
            <button type="button" className={`work-badge ${mapped ? "work-badge--active" : "work-badge--neutral"}`} aria-pressed={mapped}
              disabled={!role.field} onClick={toggle}>{mapped ? t("mapped", "zugeordnet") : t("off", "aus")}</button>
          </div>
        );
      })}
    </div>
  );
}

export function PendingPreview({ facts, summary }: IntakePreviewProps) {
  const { t, locale } = useFlowText();
  return <div><b>{t("Pending next run", "Offen für den nächsten Lauf")}</b>{pendingRunText(summary, facts.pending, locale)}</div>;
}
