import { useEffect, useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { ToggleRow } from "../../../features/settingsKit/SettingsKit";
import { saveSignInRestriction, signInEffectiveLabel } from "./signInRestriction";

type SaveState = "idle" | "saving" | "saved" | "unconfirmed" | "unknown";

function SsoOnlyConfirm({ providersUnread, onCancel, onConfirm }: { providersUnread: boolean; onCancel: () => void; onConfirm: () => void }) {
  const locale = useLocale();
  return (
    <div className="sk-warn" role="alertdialog" aria-label={t(locale, "Confirm SSO only", "Nur SSO bestätigen")} data-testid="sso-only-confirm">
      <p className="sk-hint">
        {providersUnread
          ? t(locale, "The active SSO providers could not be confirmed.", "Die aktiven SSO-Anbieter konnten nicht bestätigt werden.")
          : t(locale, "No active SSO provider is configured.", "Es ist kein aktiver SSO-Anbieter eingerichtet.")}{" "}
        {t(locale, "Turning this on blocks every password sign-in, including administrators.",
          "Das Einschalten sperrt jede Passwort-Anmeldung, auch für Administratoren.")}
      </p>
      <div className="sk-row">
        <button type="button" className="admin-panel__action-btn" onClick={onCancel}>{t(locale, "Cancel", "Abbrechen")}</button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={onConfirm}>
          {t(locale, "Turn on anyway", "Trotzdem einschalten")}
        </button>
      </div>
    </div>
  );
}

function SaveOutcome({ state }: { state: SaveState }) {
  const locale = useLocale();
  return (
    <>
      {state === "saved" ? <p className="admin-panel__success" role="status">{t(locale, "Saved.", "Gespeichert.")}</p> : null}
      {state === "unconfirmed" ? (
        <p className="sk-err" role="alert">{t(locale, "The save could not be confirmed. The setting read back from the server is shown above.",
          "Das Speichern konnte nicht bestätigt werden. Oben steht die vom Server gelesene Einstellung.")}</p>
      ) : null}
      {state === "unknown" ? (
        <p className="sk-err" role="alert">{t(locale, "The save could not be confirmed and the current setting could not be read. Reload this page.",
          "Das Speichern konnte nicht bestätigt und die aktuelle Einstellung nicht gelesen werden. Laden Sie die Seite neu.")}</p>
      ) : null}
    </>
  );
}

// Settings → Identity → Sign-in & SSO, card "Password sign-in". One switch, `agent.auth_login_mode`; the server refuses every password login path while it is on
// (web sign-in and POST /api/v1/auth/login). There is no password exemption for any account.
export function SignInPasswordCard({ activeSsoProviders }: { activeSsoProviders: number | null }) {
  const locale = useLocale();
  const [saved, setSaved] = useState<boolean | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [saveState, setSaveState] = useState<SaveState>("idle");

  useEffect(() => {
    let cancelled = false;
    readJson<{ auth_oidc_only?: boolean }>("/admin/chat/api/panel/runtime-settings")
      .then((settings) => { if (!cancelled) setSaved(Boolean(settings?.auth_oidc_only)); })
      .catch(() => { if (!cancelled) setLoadFailed(true); });
    return () => { cancelled = true; };
  }, []);

  const save = async (next: boolean) => {
    setConfirming(false);
    setSaveState("saving");
    const outcome = await saveSignInRestriction(readJson, next);
    if (outcome.state !== "unknown") setSaved(outcome.effective);
    setSaveState(outcome.state);
  };
  const request = (next: boolean) => {
    // An unread provider list is no proof of a working SSO sign-in, so it asks like an empty one.
    if (next && !activeSsoProviders) { setConfirming(true); return; }
    void save(next);
  };

  const title = t(locale, "Password sign-in", "Passwort-Anmeldung");
  return (
    <section className="admin-panel__card" aria-label={title} data-testid="sign-in-password-card">
      <div className="admin-panel__section-header"><span>{title}</span></div>
      {loadFailed ? <p className="sk-err" role="alert">{t(locale, "The sign-in setting could not be read. Reload the page.",
        "Die Anmeldeeinstellung konnte nicht gelesen werden. Laden Sie die Seite neu.")}</p> : null}
      {saved === null && !loadFailed ? <p className="sk-hint" role="status">{t(locale, "Loading…", "Wird geladen…")}</p> : null}
      {saved !== null ? (
        <>
          <ToggleRow title={t(locale, "Allow sign-in only through SSO", "Anmeldung nur über SSO erlauben")} on={saved}
            disabled={saveState === "saving"} testId="sso-only-toggle"
            sub={<>{t(locale, "Applies to the web sign-in", "Gilt für die Web-Anmeldung")} <b>{t(locale, "and", "und")}</b>{" "}
              {t(locale, "the API", "die API")} (<span className="admin-policy-inline-code">/api/v1/auth/login</span>).{" "}
              {t(locale, "No account keeps a password while this is on.",
                "Solange dies eingeschaltet ist, kann sich kein Konto mit einem Passwort anmelden.")}</>}
            onChange={request} />
          <p className="sk-hint" data-testid="sso-only-effective">
            {t(locale, "Effective now:", "Aktuell wirksam:")} <b>{signInEffectiveLabel(saveState, saved, locale).text}</b>.{" "}
            {t(locale, "Active SSO providers:", "Aktive SSO-Anbieter:")}{" "}
            <b>{activeSsoProviders === null ? t(locale, "unknown", "unbekannt") : activeSsoProviders}</b>.
          </p>
        </>
      ) : null}
      {confirming ? (
        <SsoOnlyConfirm providersUnread={activeSsoProviders === null} onCancel={() => setConfirming(false)} onConfirm={() => void save(true)} />
      ) : null}
      <SaveOutcome state={saveState} />
    </section>
  );
}
