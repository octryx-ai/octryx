import { useCallback, useEffect, useState } from "react";

import { loadMyPhones, revokePhone } from "../../features/devices/devicesApi";
import { formatLocaleDate, localTimeZone, text, useLocale } from "../../i18n/index";
import { deviceTimeText } from "./devicesText";
import { readPhones, type Phone } from "./myPhonesModel";

// My settings › Devices: the person's paired phones (Octryx Mobile) with last use and when the
// login ends; revoking signs the phone out on its next request.

export function MyPhonesSection() {
  const locale = useLocale();
  const [phones, setPhones] = useState<Phone[] | null>(null);
  const [problem, setProblem] = useState<"load" | "revoke" | null>(null);

  const load = useCallback(async () => {
    try {
      setPhones(readPhones(await loadMyPhones()));
      setProblem(null);
    } catch {
      setProblem("load");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const revoke = async (id: string) => {
    try {
      await revokePhone(id);
      await load();
    } catch {
      setProblem("revoke");
    }
  };

  if (phones === null && !problem) return null;
  return (
    <section data-testid="my-phones">
      <div className="admin-panel__section-header">
        <span>{text(locale, "Phones", "Telefone")}</span>
      </div>
      {problem ? (
        <p className="work-area__error" role="alert">
          {problem === "load"
            ? text(locale, "Your phones could not be loaded.", "Ihre Telefone konnten nicht geladen werden.")
            : text(locale, "The phone was not revoked. Try again.",
              "Der Zugriff des Telefons wurde nicht widerrufen. Versuchen Sie es erneut.")}
        </p>
      ) : null}
      {phones && phones.length === 0 ? (
        <p className="admin-panel__hint">
          {text(locale, "No phone is connected. On your Mac: octryx mobile pair.",
            "Kein Telefon ist verbunden. Auf Ihrem Mac: octryx mobile pair.")}
        </p>
      ) : null}
      {phones && phones.length > 0 ? <PhoneTable phones={phones} onRevoke={(id) => void revoke(id)} /> : null}
    </section>
  );
}

function PhoneTable({ phones, onRevoke }: { phones: Phone[]; onRevoke: (id: string) => void }) {
  const locale = useLocale();
  const day = (iso: string) => formatLocaleDate(locale, iso, localTimeZone());
  const headers = {
    phone: text(locale, "Phone", "Telefon"),
    paired: text(locale, "Paired", "Gekoppelt"),
    used: text(locale, "Last used", "Zuletzt verwendet"),
    until: text(locale, "Valid until", "Gültig bis"),
  };
  return (
    <table className="admin-panel__table">
      <thead>
        <tr>
          <th>{headers.phone}</th>
          <th>{headers.paired}</th>
          <th>{headers.used}</th>
          <th>{headers.until}</th>
          <th scope="col"><span className="ds-visually-hidden">{text(locale, "Actions", "Aktionen")}</span></th>
        </tr>
      </thead>
      <tbody>
        {phones.map((phone) => (
          <tr key={phone.id}>
            <td data-label={headers.phone}>
              {phone.name}
              {phone.current ? text(locale, " (this phone)", " (dieses Telefon)") : ""}
            </td>
            <td data-label={headers.paired} className="admin-panel__cell--muted">{day(phone.createdAt)}</td>
            <td data-label={headers.used} className="admin-panel__cell--muted">{deviceTimeText(locale, phone.lastSeenAt)}</td>
            <td data-label={headers.until}>{day(phone.expiresAt)}</td>
            <td>
              <button type="button" className="admin-panel__action-btn" onClick={() => onRevoke(phone.id)}>
                {text(locale, "Revoke", "Widerrufen")}
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
