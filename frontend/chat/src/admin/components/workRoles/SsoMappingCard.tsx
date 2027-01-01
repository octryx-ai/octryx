import { useEffect, useState } from "react";

import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { listSsoProviders, loadMyClaims, saveSsoMapping } from "./workRolesApi";
import { errorView, type ErrorView } from "./workRolesModel";
import { Card, ErrorLine } from "./WorkRolesParts";
import type { MyClaims, SsoProvider } from "./workRolesTypes";

// SSO mapping (board 8, contract §3.4): per identity provider, which claim carries the groups and which the roles,
// "Test with my sign-in", and how many values sign-ins have brought so far.
export function SsoMappingCards({ canEdit }: { canEdit: boolean }) {
  const locale = useLocale();
  const [providers, setProviders] = useState<SsoProvider[] | null>(null);
  const [error, setError] = useState<ErrorView | null>(null);
  useEffect(() => {
    listSsoProviders().then(setProviders).catch((failure) => {
      const spoken = getLocale();
      setProviders([]);
      setError(errorView(failure, t(spoken, "The SSO mapping could not be loaded.", "Die SSO-Zuordnung konnte nicht geladen werden."), spoken));
    });
  }, []);
  const title = t(locale, "SSO mapping", "SSO-Zuordnung");
  if (providers === null) {
    return <Card title={title}><p className="wr-hint" role="status">{t(locale, "Loading the identity providers…", "Identitätsanbieter werden geladen…")}</p></Card>;
  }
  if (!providers.length) {
    return (
      <Card title={title} testId="sso-mapping">
        <ErrorLine error={error} />
        {error ? null : <p className="ds-empty">{t(locale, "No identity provider is set up. Add one under Sign-in to assign SSO groups and roles.",
          "Kein Identitätsanbieter eingerichtet. Fügen Sie unter Anmeldung einen hinzu, um SSO-Gruppen und -Rollen zuzuweisen.")}</p>}
      </Card>
    );
  }
  return <>{providers.map((provider) => <SsoProviderCard key={provider.id} provider={provider} canEdit={canEdit} />)}</>;
}

// The claim names being edited, the saved mapping, the claims of the admin's last sign-in, and save and test.
function useSsoProvider(initial: SsoProvider) {
  const [provider, setProvider] = useState(initial);
  const [groupsClaim, setGroupsClaim] = useState(initial.groups_claim);
  const [rolesClaim, setRolesClaim] = useState(initial.roles_claim);
  const [claims, setClaims] = useState<MyClaims | null>(null);
  const [error, setError] = useState<ErrorView | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const changed = groupsClaim.trim() !== provider.groups_claim || rolesClaim.trim() !== provider.roles_claim;

  const save = async () => {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const next = await saveSsoMapping(provider.id, groupsClaim.trim(), rolesClaim.trim());
      setProvider(next);
      setGroupsClaim(next.groups_claim);
      setRolesClaim(next.roles_claim);
      setSaved(true);
    } catch (failure) {
      setError(errorView(failure, undefined, getLocale()));
    } finally {
      setBusy(false);
    }
  };
  const test = async () => {
    setBusy(true);
    setError(null);
    try {
      setClaims(await loadMyClaims(provider.id));
    } catch (failure) {
      const spoken = getLocale();
      setError(errorView(failure, t(spoken, "Your last sign-in could not be read.", "Ihre letzte Anmeldung konnte nicht gelesen werden."), spoken));
    } finally {
      setBusy(false);
    }
  };

  return { provider, groupsClaim, setGroupsClaim, rolesClaim, setRolesClaim, claims, error, busy, saved, changed, save, test };
}

function SsoProviderCard({ provider: initial, canEdit }: { provider: SsoProvider; canEdit: boolean }) {
  const locale = useLocale();
  const { provider, groupsClaim, setGroupsClaim, rolesClaim, setRolesClaim, claims, error, busy, saved, changed, save, test } =
    useSsoProvider(initial);

  const claimLine = (values: string[] | undefined) =>
    !claims ? null : values && values.length
      ? <p className="wr-sso__claims">{t(locale, "Your last sign-in:", "Ihre letzte Anmeldung:")} {values.map((value, i) => <span key={value}>{i ? ", " : ""}<code>{value}</code></span>)}</p>
      : <p className="wr-sso__claims">{t(locale, "Your last sign-in carried no value here.", "Ihre letzte Anmeldung enthielt hier keinen Wert.")}</p>;
  const groups = provider.known_groups.length;
  const roles = provider.known_roles.length;

  return (
    <Card title={`${t(locale, "SSO mapping", "SSO-Zuordnung")} · ${provider.name}`} testId={`sso-mapping-${provider.id}`}
      meta={<>{t(locale, "Set once per identity provider. Nested names such as", "Einmal pro Identitätsanbieter festlegen. Verschachtelte Namen wie")} <span className="wr-code">realm_access.roles</span> {t(locale,
        "work. Changes apply at each person's next sign-in.", "sind möglich. Änderungen gelten ab der nächsten Anmeldung jeder Person.")}</>}
      actions={(
        <>
          <button type="button" className="ds-btn" disabled={busy} data-testid="sso-test" onClick={() => void test()}>{t(locale, "Test with my sign-in", "Mit meiner Anmeldung testen")}</button>
          {canEdit ? (
            <button type="button" className="ds-btn" disabled={busy || !changed || !groupsClaim.trim() || !rolesClaim.trim()}
              data-testid="sso-save" onClick={() => void save()}>{t(locale, "Save claims", "Claims speichern")}</button>
          ) : null}
        </>
      )}>
      <ErrorLine error={error} />
      <div className="wr-sso">
        <div className="wr-sso__col">
          <label className="wr-field">
            <span>{t(locale, "Claim with the SSO groups", "Claim mit den SSO-Gruppen")}</span>
            <input className="wr-mono" value={groupsClaim} disabled={!canEdit} onChange={(event) => setGroupsClaim(event.target.value)} />
          </label>
          {claimLine(claims?.groups)}
        </div>
        <div className="wr-sso__col">
          <label className="wr-field">
            <span>{t(locale, "Claim with the SSO roles", "Claim mit den SSO-Rollen")}</span>
            <input className="wr-mono" value={rolesClaim} disabled={!canEdit} onChange={(event) => setRolesClaim(event.target.value)} />
          </label>
          {claimLine(claims?.roles)}
        </div>
        <div className="wr-sso__col">
          <span className="wr-sso__label">{t(locale, "Known from sign-ins", "Aus Anmeldungen bekannt")}</span>
          <span className="wr-sso__value" data-testid="sso-known">
            {t(locale, `${groups} SSO ${groups === 1 ? "group" : "groups"} · ${roles} SSO ${roles === 1 ? "role" : "roles"}`,
              `${groups} ${groups === 1 ? "SSO-Gruppe" : "SSO-Gruppen"} · ${roles} ${roles === 1 ? "SSO-Rolle" : "SSO-Rollen"}`)}
          </span>
          <span className="wr-sso__claims">{t(locale, "Offered when you assign roles in a Workspace; a name nobody has signed in with yet can be typed.",
            "Werden beim Zuweisen von Rollen in einem Arbeitsbereich angeboten; ein Name, mit dem sich noch niemand angemeldet hat, kann eingegeben werden.")}</span>
        </div>
      </div>
      {saved ? <p className="wr-hint" role="status">{t(locale, "Saved. Each person's groups and roles are read again at their next sign-in.",
        "Gespeichert. Gruppen und Rollen jeder Person werden bei der nächsten Anmeldung neu gelesen.")}</p> : null}
    </Card>
  );
}
