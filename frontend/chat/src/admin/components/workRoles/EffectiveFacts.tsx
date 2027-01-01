import { text as t, useLocale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import { functionNames, viaText, writeConnectionsText } from "./workRolesModel";
import { RoleChip } from "./WorkRolesParts";
import type { EffectivePermission, WorkFunction } from "./workRolesTypes";

// The facts of one member's effective permission: roles, functions, write connections, tools, command rules, chat writes.
export function EffectiveFacts({ effective, functions, connections }: {
  effective: EffectivePermission;
  functions: WorkFunction[];
  connections: Array<{ id: string; name: string }>;
}) {
  const locale = useLocale();
  return (
    <dl className="wr-facts">
      <div>
        <dt>{t(locale, "Roles", "Rollen")}</dt>
        <dd>
          {effective.roles.length ? effective.roles.map((role) => (
            <div key={role.id} className="wr-role-line">
              <span className="wr-chips"><RoleChip name={role.name} trusted={role.trusted} /></span>
              <span className="wr-name__sub">{role.via.map((via) => viaText(via, locale)).join(" · ")}</span>
            </div>
          )) : <span className="wr-muted">{t(locale, "No role", "Keine Rolle")}</span>}
        </dd>
      </div>
      <div>
        <dt>{t(locale, "Functions", "Funktionen")}</dt>
        <dd>{effective.functions.length ? functionNames(effective.functions, functions).join(", ") : <span className="wr-muted">{t(locale, "None", "Keine")}</span>}</dd>
      </div>
      <div>
        <dt>{t(locale, "May write through", "Darf schreiben über")}</dt>
        <dd>{writeConnectionsText(effective.write_connections, connections, locale)}</dd>
      </div>
      <div>
        <dt>{t(locale, "Tools", "Werkzeuge")}</dt>
        <dd>{effective.tools.length} {effective.tools.length === 1 ? t(locale, "tool", "Werkzeug") : t(locale, "tools", "Werkzeuge")}</dd>
      </div>
      <CommandRules policy={effective.command_policy} />
      <div>
        <dt>{t(locale, "Chat writes", "Schreibvorgänge aus dem Chat")}</dt>
        <dd>{effective.trusted ? <StatusLabel label={t(locale, "No plan confirmation", "Keine Planbestätigung")} tone="attention" />
          : t(locale, "After the write plan is confirmed", "Nach Bestätigung des Schreibplans")}</dd>
      </div>
    </dl>
  );
}

function CommandRules({ policy }: { policy: EffectivePermission["command_policy"] }) {
  const locale = useLocale();
  if (!policy || !(policy.allow.length || policy.deny.length)) return null;
  return (
    <div>
      <dt>{t(locale, "Command rules", "Befehlsregeln")}</dt>
      <dd>
        {policy.allow.length ? <div>{t(locale, "Allow:", "Erlaubt:")} {policy.allow.map((p) => <code key={p} className="wr-code">{p}</code>)}</div> : null}
        {policy.deny.length ? <div>{t(locale, "Deny:", "Verboten:")} {policy.deny.map((p) => <code key={p} className="wr-code">{p}</code>)}</div> : null}
      </dd>
    </div>
  );
}
