import { useCallback, useEffect, useState } from "react";

import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { DataTable } from "../../../layout/DataTable";
import { StatusLabel } from "../../../layout/StatusLabel";
import { ToolSetPanel } from "./ToolSetPanel";
import { listFunctions, listRoles } from "./workRolesApi";
import { errorView, originText, type ErrorView } from "./workRolesModel";
import { Card, ErrorLine } from "./WorkRolesParts";
import type { WorkFunction, WorkRole } from "./workRolesTypes";
import "./workRoles.css";

function useFunctionList() {
  const [functions, setFunctions] = useState<WorkFunction[] | null>(null);
  const [roles, setRoles] = useState<WorkRole[]>([]);
  const [error, setError] = useState<ErrorView | null>(null);

  const load = useCallback(async () => {
    try {
      const [nextFunctions, nextRoles] = await Promise.all([listFunctions(), listRoles()]);
      setFunctions(nextFunctions);
      setRoles(nextRoles);
      setError(null);
    } catch (failure) {
      const spoken = getLocale();
      setFunctions([]);
      setError(errorView(failure, t(spoken, "The functions could not be loaded.", "Die Funktionen konnten nicht geladen werden."), spoken));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  return { functions, roles, error, load };
}

// Admin › People & sign-in › Roles & functions › Functions: what each function lets a person do and its tool set.
export function WorkFunctionsPage({ isAdmin }: { isAdmin: boolean }) {
  const locale = useLocale();
  const [open, setOpen] = useState<WorkFunction | null>(null);
  const { functions, roles, error, load } = useFunctionList();
  const roleNames = (fn: WorkFunction) =>
    roles.filter((role) => role.function_keys.includes(fn.key) || fn.role_keys.includes(role.key)).map((role) => role.name);
  const title = t(locale, "Functions", "Funktionen");

  return (
    <div className="wr-page" data-testid="work-functions-page">
      <ErrorLine error={error} />
      <Card title={title} testId="function-list"
        meta={t(locale, "The platform brings the functions; each carries the tools a person with it may use. With Role-based tools on, a person gets the tools of all functions of their roles.",
          "Die Plattform bringt die Funktionen mit; jede enthält die Werkzeuge, die eine Person mit ihr nutzen darf. Sind rollenbasierte Werkzeuge eingeschaltet, erhält eine Person die Werkzeuge aller Funktionen ihrer Rollen.")}>
        <DataTable<WorkFunction>
          label={title} rows={functions ?? []} loading={functions === null} rowKey={(fn) => fn.id}
          onOpen={setOpen} selectedKey={open?.id ?? null}
          // Functions come with the platform and cannot be created here, so the next step is to read them again.
          empty={{
            text: error
              ? t(locale, "The functions are not known yet.", "Die Funktionen sind noch nicht bekannt.")
              : t(locale, "No functions yet. They come with the platform: load them again, and ask your platform operator if the list stays empty.",
                "Noch keine Funktionen. Sie kommen mit der Plattform: Laden Sie sie erneut und fragen Sie den Plattformbetrieb, wenn die Liste leer bleibt."),
            action: { label: t(locale, "Try again", "Erneut versuchen"), onClick: () => void load() },
          }}
          columns={[
            { key: "name", header: t(locale, "Function", "Funktion"), grow: true, minWidth: "18rem", render: (fn) => (
              <span className="wr-name">
                <span className="wr-name__line"><span className="wr-name__title">{fn.name}</span>
                  <StatusLabel label={originText(fn.built_in, locale)} tone="neutral" /></span>
                <span className="wr-name__sub">{fn.description}</span>
              </span>
            ) },
            { key: "tools", header: t(locale, "Tool set", "Werkzeuge"), nowrap: true, render: (fn) => t(locale,
              `${fn.tools.length} ${fn.tools.length === 1 ? "entry" : "entries"}`, `${fn.tools.length} ${fn.tools.length === 1 ? "Eintrag" : "Einträge"}`) },
            { key: "roles", header: t(locale, "In roles", "In Rollen"), clip: "22rem", render: (fn) => {
              const names = roleNames(fn);
              return <span title={names.join(", ")} className={names.length ? undefined : "wr-muted"}>{names.length ? names.join(", ") : t(locale, "No role", "Keine Rolle")}</span>;
            } },
          ]}
        />
      </Card>
      {open ? (
        <ToolSetPanel key={open.id} fn={open} roleNames={roleNames(open)} canEdit={isAdmin}
          onClose={() => setOpen(null)} onSaved={() => void load()} />
      ) : null}
    </div>
  );
}
