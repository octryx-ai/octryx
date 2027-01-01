import { text as t, useLocale } from "../../../i18n/index";
import { policyText } from "../../../features/policyEngine/policyGerman";
import { ChipSet, FreeList, GroupLabel } from "./BuilderChips";
import { contentAction, isContentPolicy } from "../../../features/policyEngine/builderContentModel";
import { actionsWithoutUser, blockState, slug, toggle, usesWho, withField } from "../../../features/policyEngine/policyBuilderModel";
import type { BuilderModel } from "../../../features/policyEngine/policyBuilderModel";
import type { Catalog, PickerEntities } from "../../../features/policyEngine/policyCatalogModel";

export type PaneProps = { model: BuilderModel; onChange: (next: BuilderModel) => void; catalog: Catalog; entities: PickerEntities; required: string[] };

const WHO_MODES: { id: BuilderModel["who"]["mode"]; title: string; text: string }[] = [
  { id: "everyone", title: "Everyone", text: "Every user and agent session" },
  { id: "roles", title: "Roles", text: "Members of platform roles" },
  { id: "groups", title: "Groups", text: "Members of identity groups" },
  { id: "users", title: "Specific users", text: "Named people" },
];

const actionLabels = (catalog: Catalog, actions: string[]) => actions.map((id) => catalog.actions.find((item) => item.id === id)?.label ?? id).join(", ");

// Step 1: name, description, and the @id under Advanced (derived from the name until it is edited).
export function BasicsPane({ model, onChange, idLocked, onIdEdited }: PaneProps & { idLocked: boolean; onIdEdited: () => void }) {
  const locale = useLocale();
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-basics">
      <div className="admin-panel__section-header"><span>{t(locale, "Basics", "Grundlagen")}</span></div>
      <label className="admin-panel__field"><span>Name</span>
        <input value={model.name} maxLength={120} data-testid="builder-name"
          onChange={(event) => onChange({ ...model, name: event.target.value, id: idLocked ? model.id : slug(event.target.value) })} /></label>
      <label className="admin-panel__field"><span>{t(locale, "Description", "Beschreibung")}</span>
        <textarea rows={2} value={model.description} maxLength={500} data-testid="builder-description" onChange={(event) => onChange({ ...model, description: event.target.value })} /></label>
      <details className="policies__advanced">
        <summary>{t(locale, "Advanced", "Erweitert")}</summary>
        <label className="admin-panel__field"><span>{t(locale, "Policy id (@id)", "Richtlinien-ID (@id)")}</span>
          <input value={model.id} maxLength={120} data-testid="builder-id" className="admin-policy-inline-code"
            onChange={(event) => { onIdEdited(); onChange({ ...model, id: event.target.value.trim() }); }} /></label>
      </details>
    </section>
  );
}

// Step 2: who is blocked; who-conditions on checks that do not carry the user are flagged, not hidden.
export function WhoPane({ model, onChange, catalog, entities, required }: PaneProps) {
  const locale = useLocale();
  const who = model.who;
  const set = (patch: Partial<BuilderModel["who"]>) => onChange({ ...model, who: { ...who, ...patch } });
  const blind = actionsWithoutUser(catalog, model.actions);
  const picker = who.mode === "roles" ? { options: entities.roles.map((item) => item.name), label: (name: string) => { const role = entities.roles.find((item) => item.name === name); return role ? `${name} · ${role.memberCount}` : name; } }
    : who.mode === "groups" ? { options: entities.groups.map((item) => item.name), label: (name: string) => { const group = entities.groups.find((item) => item.name === name); return group ? `${name} · ${group.memberCount}` : name; } }
      : who.mode === "users" ? { options: entities.users.map((item) => item.id), label: (id: string) => entities.users.find((item) => item.id === id)?.name ?? t(locale, `unknown user ${id}`, `unbekannter Benutzer ${id}`) }
        : null;
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-who">
      <div className="admin-panel__section-header"><span>{t(locale, "Who is blocked", "Wer gesperrt wird")}</span></div>
      <div className="policies__choice-grid">
        {WHO_MODES.map((mode) => (
          <button key={mode.id} type="button" data-testid={`builder-who-${mode.id}`}
            className={`policies__choice${who.mode === mode.id ? " policies__choice--selected" : ""}`}
            onClick={() => set({ mode: mode.id, items: mode.id === who.mode ? who.items : [] })}>
            <b>{policyText(locale, mode.title)}</b><span>{policyText(locale, mode.text)}</span>
          </button>
        ))}
      </div>
      {picker ? (
        <>
          <GroupLabel>{policyText(locale, WHO_MODES.find((mode) => mode.id === who.mode)?.title ?? "")}</GroupLabel>
          <ChipSet options={picker.options} selected={who.items} label={picker.label} testId="builder-who-items"
            required={required.includes("who.items")} onToggle={(value) => set({ items: toggle(who.items, value) })} />
        </>
      ) : null}
      <label className="policies__row policies__summary">
        <input type="checkbox" checked={who.except_admins} data-testid="builder-except-admins" onChange={(event) => set({ except_admins: event.target.checked })} />
        {t(locale, "Except platform admins", "Ausser Plattform-Admins")}
      </label>
      <details className="policies__advanced">
        <summary>{t(locale, "Agent session", "Agentensitzung")}</summary>
        <div className="admin-panel__form-grid">
          <label className="admin-panel__field"><span>{t(locale, "Session profile", "Sitzungsprofil")}</span>
            <select value={who.session_profile} data-testid="builder-session-profile" onChange={(event) => set({ session_profile: event.target.value })}>
              <option value="">{t(locale, "Any profile", "Jedes Profil")}</option><option value="governed">governed</option><option value="seat">seat</option>
            </select></label>
          <label className="admin-panel__field"><span>{t(locale, "Session client", "Sitzungsclient")}</span>
            <input value={who.session_client} placeholder={t(locale, "any client", "jeder Client")} data-testid="builder-session-client" onChange={(event) => set({ session_client: event.target.value.trim() })} /></label>
        </div>
      </details>
      {usesWho(model) && blind.length ? (
        <div className="policies__warn" data-testid="builder-who-warning">
          {t(locale, "Not effective yet for ", "Noch nicht wirksam für ")}<b>{actionLabels(catalog, blind)}</b>
          {t(locale, ": this check does not carry the user today (it evaluates as User \"unknown\"). Role, group and user conditions apply only to coding-agent actions until the user is threaded through.",
            ": Diese Prüfung kennt den Benutzer derzeit nicht (ausgewertet wird User \"unknown\"). Bedingungen zu Rollen, Gruppen und Benutzern gelten vorerst nur für Aktionen von Coding-Agenten.")}
        </div>
      ) : null}
    </section>
  );
}

// Step 4: where it applies. Classification blocks are disabled with the reason for checks that lack it.
export function WherePane({ model, onChange, catalog, entities, required }: PaneProps) {
  const locale = useLocale();
  const where = model.where;
  const set = (field: string, value: unknown) => onChange(withField(model, field, value));
  const level = blockState(catalog, "where.classification_at_least", model.actions, locale);
  const connections = blockState(catalog, "where.connection", model.actions);
  const families = model.what.families;
  const usable = entities.namedConnections.filter((item) => !families.length || families.includes(item.connector));
  const workspaceLabel = (id: string) => { const found = entities.workspaces.find((item) => item.id === id); return found ? `${found.name} · ${found.classification || t(locale, "unclassified", "nicht klassifiziert")}` : t(locale, `unknown Workspace ${id}`, `unbekannter Workspace ${id}`); };
  const connectionLabel = (id: string) => {
    if (id === "default") return t(locale, "default · the unnamed default entry", "Standard · der unbenannte Standardeintrag");
    const found = entities.namedConnections.find((item) => item.id === id);
    return found ? `${found.name} · ${found.connector} · ${found.scope === "global" ? "Global" : found.workspaceName}` : t(locale, `unknown connection ${id}`, `unbekannte Verbindung ${id}`);
  };
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-where">
      <div className="admin-panel__section-header"><span>{t(locale, "Where it applies", "Wo sie gilt")}</span></div>
      {!model.actions.length ? <div className="admin-panel__empty-state">{t(locale, "Pick an action first (What).", "Wählen Sie zuerst eine Aktion (Was).")}</div> : null}
      <GroupLabel>{locale === "de" ? "Arbeitsbereiche" : "Workspaces"}</GroupLabel>
      <ChipSet options={entities.workspaces.map((item) => item.id)} selected={where.workspaces} label={workspaceLabel} testId="builder-workspaces"
        onToggle={(value) => set("where.workspaces", toggle(where.workspaces, value))} />
      <div className="policies__sub">{t(locale, "None selected = all Workspaces.", "Keine Auswahl = alle Workspaces.")}</div>
      {level.state !== "hidden" ? (
        <>
          <GroupLabel>{t(locale, "Classification at least", "Klassifizierung mindestens")}</GroupLabel>
          <div className="policies__row">
            <select className="admin-users__toolbar-select" value={where.classification_at_least} disabled={level.state === "disabled"} data-testid="builder-level"
              onChange={(event) => set("where.classification_at_least", event.target.value)}>
              <option value="">{t(locale, "Any classification", "Jede Klassifizierung")}</option>
              {catalog.levels.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </div>
          {level.state === "disabled" ? <div className="policies__warn" data-testid="builder-level-disabled">{level.reason}</div> : (
            <details className="policies__advanced">
              <summary>{t(locale, "More classification conditions", "Weitere Bedingungen zur Klassifizierung")}</summary>
              <GroupLabel>{t(locale, "Classification is", "Klassifizierung ist")}</GroupLabel>
              <ChipSet options={catalog.levels} selected={where.classification_is} testId="builder-level-is"
                onToggle={(value) => set("where.classification_is", toggle(where.classification_is, value))} />
              <label className="policies__row policies__summary">
                <input type="checkbox" checked={where.unclassified} data-testid="builder-unclassified" onChange={(event) => set("where.unclassified", event.target.checked)} />
                {t(locale, "Only Workspaces without a resolved classification", "Nur Workspaces ohne ermittelte Klassifizierung")}
              </label>
            </details>
          )}
        </>
      ) : null}
      {connections.state === "available" ? (
        <>
          <GroupLabel>{t(locale, "Named connections", "Benannte Verbindungen")}</GroupLabel>
          <ChipSet options={["default", ...usable.map((item) => item.id)]} selected={where.connections} label={connectionLabel} testId="builder-connections"
            required={required.includes("where.connections")} onToggle={(value) => set("where.connections", toggle(where.connections, value))} />
          <div className="policies__sub">{t(locale, "Shown by name, stored by id. None selected = every connection.", "Mit Namen angezeigt, mit ID gespeichert. Keine Auswahl = jede Verbindung.")}</div>
        </>
      ) : null}
    </section>
  );
}

// Step 5: the exceptions (unless) and the action-specific switches.
export function ExceptionsPane({ model, onChange, catalog, required }: PaneProps) {
  const locale = useLocale();
  const cond = model.conditions;
  const set = (field: string, value: unknown) => onChange(withField(model, field, value));
  const shown = (block: string) => blockState(catalog, block, model.actions).state === "available";
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-exceptions">
      <div className="admin-panel__section-header"><span>{t(locale, "Exceptions & conditions", "Ausnahmen und Bedingungen")}</span></div>
      {shown("cond.option_value_missing") ? (
        <>
          <GroupLabel>{t(locale, "Unless the command has option value", "Ausser der Befehl hat den Optionswert")}</GroupLabel>
          <FreeList values={cond.unless_option_values} placeholder={t(locale, "--context=<context name>", "--context=<Kontextname>")} testId="builder-unless-options"
            required={required.includes("conditions.unless_option_values")} onChange={(next) => set("conditions.unless_option_values", next)} />
          <div className="policies__sub">{t(locale, "Matches both \"--flag=value\" and \"--flag value\".", "Erfasst sowohl „--flag=value“ als auch „--flag value“.")}</div>
        </>
      ) : null}
      {shown("cond.route_is") ? (
        <>
          <GroupLabel>{t(locale, "Route is", "Route ist")}</GroupLabel>
          <select className="admin-users__toolbar-select" value={cond.route} data-testid="builder-route" onChange={(event) => set("conditions.route", event.target.value)}>
            <option value="">{t(locale, "Any route", "Jede Route")}</option><option value="seat">{t(locale, "seat (the user's own subscription)", "seat (eigenes Abonnement)")}</option><option value="governed">{t(locale, "governed (gateway aliases)", "governed (Gateway-Aliasse)")}</option>
          </select>
        </>
      ) : null}
      {shown("cond.admission_unverified") && !isContentPolicy(model) ? (
        <label className="policies__row policies__summary">
          <input type="checkbox" checked={cond.admission_unverified} data-testid="builder-admission" onChange={(event) => set("conditions.admission_unverified", event.target.checked)} />
          {t(locale, "Only when the model admission is not verified", "Nur wenn die Modellzulassung nicht verifiziert ist")}
        </label>
      ) : null}
      {shown("cond.seat_mode") ? (
        <>
          <GroupLabel>{t(locale, "Workspace seat mode is", "Seat-Modus des Workspace ist")}</GroupLabel>
          <select className="admin-users__toolbar-select" value={cond.seat_mode} data-testid="builder-seat-mode" onChange={(event) => set("conditions.seat_mode", event.target.value)}>
            <option value="">{t(locale, "Any seat mode", "Jeder Seat-Modus")}</option><option value="forbidden">{t(locale, "forbidden", "verboten")}</option><option value="allowed">{t(locale, "allowed", "erlaubt")}</option>
          </select>
          <label className="policies__row policies__summary">
            <input type="checkbox" checked={cond.governed_required} data-testid="builder-governed" onChange={(event) => set("conditions.governed_required", event.target.checked)} />
            {t(locale, "Only when the Workspace requires governed routing", "Nur wenn der Workspace gesteuertes Routing verlangt")}
          </label>
        </>
      ) : null}
      {contentAction(model) ? <div className="policies__sub">{t(locale, "The \"approved model\" exception is part of the outcome and written automatically; it is what lets the changed request pass the second check.",
        "Die Ausnahme „Freigegebenes Modell“ gehört zum Ergebnis und wird automatisch geschrieben; dadurch besteht die geänderte Anfrage die zweite Prüfung.")}</div>
        : model.actions.includes("call_model") ? <div className="policies__sub">{t(locale, "Model exceptions are set in \"What\" (Block every model except …).", "Modellausnahmen legen Sie unter „Was“ fest (Jedes Modell sperren ausser …).")}</div> : null}
      <GroupLabel>{t(locale, "People", "Personen")}</GroupLabel>
      <div className="policies__sub">{t(locale, "\"Except platform admins\" is set in \"Who\".", "„Ausser Plattform-Admins“ legen Sie unter „Wer“ fest.")}</div>
      <div className="policies__note">{t(locale, "Need OR across steps or nested logic? Use ", "Benötigen Sie ODER über mehrere Schritte oder verschachtelte Logik? Verwenden Sie ")}<b>{t(locale, "Advanced → Edit as Cedar", "Erweitert → Als Cedar bearbeiten")}</b>
        {t(locale, ". The policy then shows as \"Hand-written\" and is edited in the Cedar editor from then on.", ". Die Richtlinie erscheint dann als „Handgeschrieben“ und wird fortan im Cedar-Editor bearbeitet.")}</div>
    </section>
  );
}
