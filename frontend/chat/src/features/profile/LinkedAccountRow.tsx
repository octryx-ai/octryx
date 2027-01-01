import { accountCloud } from "../../providers/workSources";
// One platform row of the linked accounts panel: the account and its actions, and the editor when it is open.
import { text, useLocale } from "../../i18n/index";
import { canFindByEmail, canVerify, verificationBadge } from "./linkedAccountsModel";
import type { LinkedAccount, LinkedPlatform } from "./linkedAccountsModel";
import { type LinkedAccountsState, saveAccount, unlinkAccount, verifyAccount } from "./linkedAccountsState";
import { identifierText, platformDescriptionText, verificationDetailText, verificationText } from "./linkedAccountsText";

// `offered`: a connector that uses the account is installed; without one a linked account can only be read and removed.
type RowProps = { state: LinkedAccountsState; platform: LinkedPlatform; account: LinkedAccount | null; offered: boolean };

function AccountIdentity({ platform, account }: Pick<RowProps, "platform" | "account">) {
  const locale = useLocale();
  return (
    <div>
      <div className="linked-accounts__platform">{platform.label}</div>
      {account?.identifier ? (
        <div className="linked-accounts__identity">
          <code>{account.identifier}</code>
          {account.displayName ? <span>{account.displayName}</span> : null}
        </div>
      ) : (
        <div className="admin-panel__cell--muted">{platformDescriptionText(locale, platform.description)}</div>
      )}
      {account?.verificationDetail ? (
        <div className="admin-panel__cell--muted">{verificationDetailText(locale, account.verificationDetail)}</div>
      ) : null}
    </div>
  );
}

function AccountActions({ state, platform, account, offered }: RowProps) {
  const locale = useLocale();
  const { busy, editing, confirmUnlink, setEditing, setConfirmUnlink } = state;
  const edit = editing?.platform === platform.platform ? editing : null;
  return (
    <div className="linked-accounts__actions">
      {account && offered ? (
        <span className={`work-badge work-badge--${verificationBadge(account).tone}`}>{verificationText(locale, account)}</span>
      ) : null}
      {offered && account && canVerify(platform.platform) ? (
        <button type="button" className="admin-panel__action-btn" disabled={busy !== null}
          onClick={() => verifyAccount(state, account)}>
          {busy === `verify:${platform.platform}` ? text(locale, "Verifying…", "Wird geprüft…") : text(locale, "Verify", "Prüfen")}
        </button>
      ) : null}
      {offered && !edit ? (
        <button type="button" className="admin-panel__action-btn" disabled={busy !== null}
          onClick={() => setEditing({ platform: platform.platform, mode: "identifier", value: account?.identifier ?? "" })}>
          {account ? text(locale, "Change", "Ändern") : text(locale, "Link", "Verknüpfen")}
        </button>
      ) : null}
      {account && confirmUnlink !== platform.platform ? (
        <button type="button" className="admin-panel__danger-btn" disabled={busy !== null}
          onClick={() => setConfirmUnlink(platform.platform)}>
          {text(locale, "Unlink", "Verknüpfung aufheben")}
        </button>
      ) : null}
      {account && confirmUnlink === platform.platform ? (
        <>
          <button type="button" className="admin-panel__action-btn" onClick={() => setConfirmUnlink(null)}>
            {text(locale, "Cancel", "Abbrechen")}
          </button>
          <button type="button" className="admin-panel__danger-btn" disabled={busy !== null}
            onClick={() => unlinkAccount(state, account)}>
            {text(locale, "Confirm unlink", "Aufheben bestätigen")}
          </button>
        </>
      ) : null}
    </div>
  );
}

function ModeButton({ state, mode, label }: { state: LinkedAccountsState; mode: "identifier" | "email"; label: string }) {
  const edit = state.editing!;
  return (
    <button type="button"
      className={`admin-panel__action-btn ${edit.mode === mode ? "admin-panel__action-btn--primary" : ""}`}
      aria-pressed={edit.mode === mode}
      onClick={() => state.setEditing({ ...edit, mode, value: "" })}>
      {label}
    </button>
  );
}

function AccountEditor({ state, platform, byEmail }: Pick<RowProps, "state" | "platform"> & { byEmail: boolean }) {
  const locale = useLocale();
  const { busy, setEditing } = state;
  const edit = state.editing!;
  return (
    <div className="linked-accounts__edit">
      {byEmail && canFindByEmail(platform.platform) ? (
        <div className="linked-accounts__modes" role="group" aria-label={text(locale, "How to link", "Art der Verknüpfung")}>
          <ModeButton state={state} mode="identifier" label={text(locale, "By account id", "Über Konto-ID")} />
          <ModeButton state={state} mode="email" label={text(locale, "Find by email", "Über E-Mail suchen")} />
        </div>
      ) : null}
      <label className="admin-panel__field">
        <span>
          {edit.mode === "email"
            ? text(locale, "Email of the Atlassian account", "E-Mail-Adresse des Atlassian-Kontos")
            : identifierText(locale, platform.identifierKind)}
        </span>
        <input className="admin-panel__input" type={edit.mode === "email" ? "email" : "text"}
          value={edit.value} autoComplete="off" spellCheck={false}
          onChange={(event) => setEditing({ ...edit, value: event.target.value })}
          onKeyDown={(event) => {
            if (event.key === "Enter") saveAccount(state, platform);
          }} />
      </label>
      <p className="admin-panel__hint">
        {edit.mode === "email"
          ? text(locale,
            `The selected Workspace's ${accountCloud} connection finds the one account that shows exactly this email. The email is not stored.`,
            `Die ${accountCloud}-Verbindung des gewählten Arbeitsbereichs findet das eine Konto, das genau diese E-Mail-Adresse zeigt. Die Adresse wird nicht gespeichert.`)
          : platformDescriptionText(locale, platform.description)}
      </p>
      <div className="linked-accounts__buttons">
        <button type="button" className="admin-panel__action-btn" onClick={() => setEditing(null)}>
          {text(locale, "Cancel", "Abbrechen")}
        </button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy !== null || !edit.value.trim()} onClick={() => saveAccount(state, platform)}>
          {edit.mode === "email" ? text(locale, "Find and link", "Suchen und verknüpfen") : text(locale, "Save", "Speichern")}
        </button>
      </div>
    </div>
  );
}

/** `byEmail`: the connector that finds an account by its email is installed. */
export function LinkedAccountRow({ state, platform, account, offered, byEmail }: RowProps & { byEmail: boolean }) {
  const locale = useLocale();
  const edit = offered && state.editing?.platform === platform.platform ? state.editing : null;
  return (
    <li className="linked-accounts__row" data-testid={`linked-account-${platform.platform}`}>
      <div className="linked-accounts__head">
        <AccountIdentity platform={platform} account={account} />
        <AccountActions state={state} platform={platform} account={account} offered={offered} />
      </div>
      {offered && account && !canVerify(platform.platform) ? (
        <div className="admin-panel__cell--muted">
          {text(locale, `Used as entered: the ${platform.label} connection offers no account lookup.`,
            `Wird wie eingegeben verwendet: Die Verbindung zu ${platform.label} bietet keine Kontosuche.`)}
        </div>
      ) : null}
      {edit ? <AccountEditor state={state} platform={platform} byEmail={byEmail} /> : null}
    </li>
  );
}
