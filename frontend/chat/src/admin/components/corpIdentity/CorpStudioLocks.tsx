import { useEffect, useState } from "react";

import { LOCK_GROUPS, toggleLock } from "../../../features/corpIdentity/corpStudioLocksModel";
import { text as t, useLocale } from "../../../i18n/index";

// German names of the shared lock groups and values; a name without an entry stays as the model words it.
const GERMAN: Record<string, string> = {
  "Light colours": "Helle Farben", "Dark colours": "Dunkle Farben", "Type and shape": "Schrift und Form",
  Background: "Hintergrund", Cards: "Karten", Text: "Text", "Muted text": "Gedämpfter Text", "Main action": "Hauptaktion",
  OK: "OK", Warning: "Warnung", Error: "Fehler", "Heading font": "Überschriftenschrift", "Text font": "Textschrift",
  Corners: "Ecken", Logo: "Logo", Icons: "Icons",
};

// Corporate identity › profile › "Spec Studio locks": the values of
// this profile a spec may not change. Unlocked values may differ with a reason the product owner gives in the Studio.

export function CorpStudioLocks({ profileId, locks: initial }: { profileId: string; locks: string[] }) {
  const locale = useLocale();
  const [locks, setLocks] = useState(initial);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => setLocks(initial), [initial]);

  const save = async (next: string[]) => {
    setBusy(true);
    setFailed(false);
    try {
      const response = await fetch(`/admin/chat/api/panel/corp-identities/${encodeURIComponent(profileId)}/studio-locks`, {
        method: "PUT", credentials: "same-origin",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({ paths: next }),
      });
      if (!response.ok) throw new Error(String(response.status));
      setLocks(((await response.json()) as { studio_locks: string[] }).studio_locks);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="user-edit-panel__section" data-testid="corp-studio-locks">
      <p className="user-edit-panel__section-label">{t(locale, "Spec Studio locks", "Sperren im Spec Studio")}</p>
      <p className="admin-panel__hint">{t(locale,
        "Locked values are read-only in the Spec Studio. Everything else may differ, with a reason that goes into the spec.",
        "Gesperrte Werte sind im Spec Studio schreibgeschützt. Alles andere darf abweichen, mit einer Begründung, die in die Spezifikation übernommen wird.")}</p>
      {failed ? <p className="sk-err" role="alert">{t(locale, "The locks could not be saved.", "Die Sperren konnten nicht gespeichert werden.")}</p> : null}
      {LOCK_GROUPS.map((group) => (
        <fieldset key={group.title} className="corp-locks">
          <legend className="corp-muted">{t(locale, group.title, GERMAN[group.title] ?? group.title)}</legend>
          {group.paths.map(({ path, label }) => (
            <label key={path} className="admin-panel__checkbox corp-locks__item">
              <input type="checkbox" checked={locks.includes(path)} disabled={busy}
                onChange={(event) => void save(toggleLock(locks, path, event.target.checked))} />
              <span>{t(locale, label, GERMAN[label] ?? label)}</span>
            </label>
          ))}
        </fieldset>
      ))}
    </section>
  );
}
