// More: who is signed in on this phone, its language and notifications, the person's Macs and signing the phone out.

import { useState, type ReactNode } from "react";
import { workspaceInitials } from "../chat/workspace/api";
import { formatLocaleDate, localTimeZone, text, useLocale } from "../i18n/index";
import { LanguageSelect } from "../i18n/LanguageSelect";
import { BottomSheet } from "./BottomSheet";
import { Icon, type IconName } from "./icons";
import type { PhoneSession } from "./mobileSession";
import { TabHeader } from "./PageHeader";
import { PushSettings } from "./PushSettings";

export type MoreLink = { key: string; label: string; detail: string; icon: IconName; onOpen: () => void };

export function MorePage({
  session,
  links,
  onSignOut,
}: {
  session: PhoneSession;
  links: MoreLink[];
  onSignOut: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const locale = useLocale();
  const signedInUntil = formatLocaleDate(locale, session.device.login_expires_at, localTimeZone(), "");
  return (
    <>
      <TabHeader title={text(locale, "More", "Mehr")} />
      <main className="m-body">
        <section className="m-account" aria-label={text(locale, "Signed in", "Angemeldet")}>
          <span className="m-avatar" aria-hidden="true">
            {workspaceInitials(session.user.name)}
          </span>
          <span className="m-account-text">
            <b>{session.user.name}</b>
            <span>
              {session.device.name} · {text(locale, "signed in until", "angemeldet bis")} {signedInUntil}
            </span>
          </span>
        </section>
        {links.length > 0 && (
          <ul className="m-rows m-group">
            {links.map((link) => (
              <li key={link.key}>
                <MoreRow icon={link.icon} label={link.label} detail={link.detail} onClick={link.onOpen} />
              </li>
            ))}
          </ul>
        )}
        <LanguageSelect />
        <PushSettings />
        <button type="button" className="m-danger m-full" aria-haspopup="dialog" onClick={() => setAsking(true)}>
          <Icon name="signOut" size={20} />
          {text(locale, "Sign out this phone", "Dieses Telefon abmelden")}
        </button>
        {asking && <SignOutSheet onClose={() => setAsking(false)} onSignOut={onSignOut} />}
      </main>
    </>
  );
}

function SignOutSheet({ onClose, onSignOut }: { onClose: () => void; onSignOut: () => void }) {
  const locale = useLocale();
  return (
    <BottomSheet title={text(locale, "Sign out this phone?", "Dieses Telefon abmelden?")} onClose={onClose}>
      <p className="m-sheet-hint">
        {text(locale,
          "Unsent drafts on this phone are lost. To use Octryx here again, pair the phone from your Mac.",
          "Nicht gesendete Entwürfe auf diesem Telefon gehen verloren. Um Octryx hier wieder zu nutzen, koppeln Sie das Telefon über Ihren Mac.")}
      </p>
      <div className="m-buttons">
        <button type="button" onClick={onClose}>
          {text(locale, "Stay signed in", "Angemeldet bleiben")}
        </button>
        <button type="button" className="m-danger" onClick={onSignOut}>
          {text(locale, "Sign out", "Abmelden")}
        </button>
      </div>
    </BottomSheet>
  );
}

function MoreRow({ icon, label, detail, onClick }: { icon: IconName; label: string; detail: ReactNode; onClick: () => void }) {
  return (
    <button type="button" className="m-row m-row-icon" onClick={onClick}>
      <span className="m-row-glyph" aria-hidden="true">
        <Icon name={icon} size={20} />
      </span>
      <span className="m-row-text">
        <b>{label}</b>
        <span>{detail}</span>
      </span>
      <Icon name="chevronRight" size={18} className="m-row-chevron" />
    </button>
  );
}
