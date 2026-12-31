import { text as t, useLocale } from "../../../i18n/index";
import { FormSection } from "../../../layout/FormSection";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { ToggleSwitch } from "../../../features/settingsKit/SettingsKit";
import { commandLayeringText, trustedBadge } from "./workRolesModel";
import { slugify, trustedConfirmText } from "./workRoleDraft";
import { CheckRow } from "./WorkRolesParts";
import type { WorkFunction, WorkRole } from "./workRolesTypes";
import type { RoleEditor } from "./useRoleEditor";

type Workspace = { id: string; name: string };
type Part = { editor: RoleEditor; readOnly: boolean };

export function RoleEditorFooter({ editor, readOnly, onClose }: Part & { onClose: () => void }) {
  const locale = useLocale();
  const { role, busy, problems, creating } = editor;
  if (readOnly) return <button type="button" className="ds-btn" onClick={onClose}>{t(locale, "Close", "Schließen")}</button>;
  return (
    <div className="wr-footer">
      {role && !role.built_in ? (
        <button type="button" className="ds-btn ds-btn--danger" data-testid="role-delete" disabled={busy}
          onClick={() => { editor.setDeleteError(null); editor.setConfirmDelete(true); }}>{t(locale, "Delete role", "Rolle löschen")}</button>
      ) : null}
      <span className="wr-footer__spacer" />
      <button type="button" className="ds-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
      <button type="button" className="ds-btn ds-btn--primary" data-testid="role-save" disabled={busy || problems.length > 0}
        title={problems[0]} onClick={() => void editor.save()}>
        {busy ? t(locale, "Saving…", "Wird gespeichert…") : creating ? t(locale, "Create role", "Rolle anlegen") : t(locale, "Save", "Speichern")}
      </button>
    </div>
  );
}

export function RoleBasicsSection({ editor, readOnly, workspaces }: Part & { workspaces: Workspace[] }) {
  const locale = useLocale();
  const { draft, set, creating, keyTouched } = editor;
  const key = t(locale, "Key", "Schlüssel");
  return (
    <FormSection title={t(locale, "Role", "Rolle")}>
      <label className="wr-field">
        <span>Name</span>
        <input value={draft.name} disabled={readOnly} data-testid="role-name"
          onChange={(event) => set({ name: event.target.value, ...(creating && !keyTouched ? { key: slugify(event.target.value) } : {}) })} />
      </label>
      {creating ? (
        <div className="wr-grid-2">
          <label className="wr-field">
            <span>{key}</span>
            <input className="wr-mono" value={draft.key} data-testid="role-key"
              onChange={(event) => { editor.setKeyTouched(true); set({ key: event.target.value.trim() }); }} />
          </label>
          <label className="wr-field">
            <span>{t(locale, "Available in", "Verfügbar in")}</span>
            <select value={draft.workspace_id ?? ""} onChange={(event) => set({ workspace_id: event.target.value || null })}>
              <option value="">{t(locale, "All Workspaces", "Alle Arbeitsbereiche")}</option>
              {workspaces.map((ws) => <option key={ws.id} value={ws.id}>{t(locale, "Only", "Nur")} {ws.name}</option>)}
            </select>
          </label>
        </div>
      ) : (
        <div className="wr-field"><span>{key}</span><span className="wr-field__key">{editor.role!.key}</span></div>
      )}
      <label className="wr-field">
        <span>{t(locale, "Description", "Beschreibung")}</span>
        <textarea value={draft.description} disabled={readOnly} rows={2} onChange={(event) => set({ description: event.target.value })} />
      </label>
    </FormSection>
  );
}

export function RoleFunctionsSection({ editor, readOnly, functions }: Part & { functions: WorkFunction[] }) {
  const locale = useLocale();
  return (
    <FormSection title={t(locale, "Functions", "Funktionen")}>
      <p className="wr-hint">{t(locale, "A person gets every function of every role assigned to them in a Workspace.",
        "Eine Person erhält jede Funktion jeder Rolle, die ihr in einem Arbeitsbereich zugewiesen ist.")}</p>
      <div className="wr-checks">
        {functions.map((fn) => {
          const locked = editor.kept.includes(fn.key);
          return (
            <CheckRow key={fn.id} checked={editor.draft.function_keys.includes(fn.key)} disabled={readOnly || locked}
              testId={`role-function-${fn.key}`} onChange={(on) => editor.toggleFunction(fn.key, on)}
              title={fn.name} sub={locked
                ? `${fn.description} ${t(locale, "Kept by this built-in role.", "Diese eingebaute Rolle behält sie.")}` : fn.description} />
          );
        })}
      </div>
    </FormSection>
  );
}

function ConnectionChoices({ editor, readOnly }: Part) {
  const locale = useLocale();
  const { connections, draft } = editor;
  if (connections === null) return <p className="wr-hint" role="status">{t(locale, "Loading connections…", "Verbindungen werden geladen…")}</p>;
  if (connections.length === 0) return <p className="wr-hint">{t(locale, "No named connection exists yet.", "Es gibt noch keine benannte Verbindung.")}</p>;
  return (
    <div className="wr-checks">
      {connections.map((c) => (
        <CheckRow key={c.id} checked={draft.connection_ids.includes(c.id)} disabled={readOnly} title={c.name}
          onChange={(on) => editor.toggleConnection(c.id, on)} />
      ))}
    </div>
  );
}

export function RoleConnectionsSection({ editor, readOnly }: Part) {
  const locale = useLocale();
  const { draft, set } = editor;
  const title = t(locale, "Write connections", "Schreibverbindungen");
  return (
    <FormSection title={title}>
      <div className="wr-radios" role="radiogroup" aria-label={title}>
        <label><input type="radio" name="wr-delivery" checked={draft.delivery_connections === "all"} disabled={readOnly}
          onChange={() => set({ delivery_connections: "all" })} />{t(locale, "All connections", "Alle Verbindungen")}</label>
        <label><input type="radio" name="wr-delivery" checked={draft.delivery_connections === "selected"} disabled={readOnly}
          onChange={() => set({ delivery_connections: "selected" })} />{t(locale, "Only these connections", "Nur diese Verbindungen")}</label>
      </div>
      {draft.delivery_connections === "selected" ? <ConnectionChoices editor={editor} readOnly={readOnly} />
        : <p className="wr-hint">{t(locale, "The role may write through every connection its tools reach.",
          "Die Rolle darf über jede Verbindung schreiben, die ihre Werkzeuge erreichen.")}</p>}
    </FormSection>
  );
}

export function RoleCommandRulesSection({ editor, readOnly }: Part) {
  const locale = useLocale();
  const { draft, set } = editor;
  return (
    <FormSection title={t(locale, "Command rules", "Befehlsregeln")}>
      <p className="wr-hint">{commandLayeringText(locale)}</p>
      <div className="wr-grid-2">
        <label className="wr-field">
          <span>{t(locale, "Allow (one pattern per line)", "Erlauben (ein Muster pro Zeile)")}</span>
          <textarea className="wr-mono-input" value={draft.allow} disabled={readOnly} rows={3} placeholder="npm run *"
            onChange={(event) => set({ allow: event.target.value })} />
        </label>
        <label className="wr-field">
          <span>{t(locale, "Deny (one pattern per line)", "Verbieten (ein Muster pro Zeile)")}</span>
          <textarea className="wr-mono-input" value={draft.deny} disabled={readOnly} rows={3} placeholder="terraform *"
            onChange={(event) => set({ deny: event.target.value })} />
        </label>
      </div>
    </FormSection>
  );
}

export function RoleTrustSection({ editor, readOnly, role }: Part & { role: WorkRole }) {
  const locale = useLocale();
  const trusted = t(locale, "Trusted", "Vertrauenswürdig");
  const active = t(locale, "Active", "Aktiv");
  return (
    <FormSection title={t(locale, "Trust and status", "Vertrauen und Status")}>
      <div className="wr-switch-row">
        <div className="wr-switch-row__text">
          <span className="wr-switch-row__title">{trusted}</span>
          <span className="wr-hint">{role.trusted ? trustedBadge(locale) : t(locale, "Off: chat writes wait until a write plan is confirmed.",
            "Aus: Schreibvorgänge aus dem Chat warten, bis ein Schreibplan bestätigt ist.")}</span>
        </div>
        <ToggleSwitch on={role.trusted} label={trusted} disabled={readOnly || editor.busy} testId="role-trusted"
          onChange={(on) => { editor.setTrustedError(null); editor.setTrustedStep({ on, reason: "" }); }} />
      </div>
      <div className="wr-switch-row">
        <div className="wr-switch-row__text">
          <span className="wr-switch-row__title">{active}</span>
          <span className="wr-hint">{t(locale, "An inactive role stays assigned but grants nothing.", "Eine inaktive Rolle bleibt zugewiesen, gewährt aber nichts.")}</span>
        </div>
        <ToggleSwitch on={editor.draft.is_active} label={active} disabled={readOnly} testId="role-active"
          onChange={(on) => editor.set({ is_active: on })} />
      </div>
    </FormSection>
  );
}

export function RoleTrustedDialog({ editor, role }: { editor: RoleEditor; role: WorkRole }) {
  const locale = useLocale();
  const step = editor.trustedStep!;
  return (
    <ConfirmDialog title={step.on
      ? t(locale, `Turn Trusted on for ${role.name}?`, `„Vertrauenswürdig“ für ${role.name} einschalten?`)
      : t(locale, `Turn Trusted off for ${role.name}?`, `„Vertrauenswürdig“ für ${role.name} ausschalten?`)}
      tone={step.on ? "danger" : "neutral"}
      confirmLabel={step.on ? t(locale, "Turn Trusted on", "Einschalten") : t(locale, "Turn Trusted off", "Ausschalten")}
      busy={editor.busy} error={editor.trustedError} confirmDisabled={step.on && !step.reason.trim()}
      onCancel={() => editor.setTrustedStep(null)} onConfirm={() => void editor.applyTrusted()}>
      <p>{trustedConfirmText(step.on, locale)}</p>
      <label className="wr-field">
        <span>{step.on ? t(locale, "Reason (required)", "Begründung (erforderlich)") : t(locale, "Reason (optional)", "Begründung (optional)")}</span>
        <textarea value={step.reason} rows={2} data-testid="role-trusted-reason"
          onChange={(event) => editor.setTrustedStep({ ...step, reason: event.target.value })} />
      </label>
    </ConfirmDialog>
  );
}
