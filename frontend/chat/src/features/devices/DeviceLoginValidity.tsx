import { useEffect, useState } from "react";

import { FormSection } from "../../layout/FormSection";
import { SidePanel } from "../../layout/SidePanel";
import { loadLoginValidity, saveLoginValidity } from "./devicesApi";
import { text as t, useLocale } from "../../i18n/index";
import { validityError, validityLabel } from "./loginValidity";

// Admin › Platform › Devices: how long a device login stays valid, for Macs and paired phones.
// `<n>h` or `<n>d`, from 1 hour to 365 days; "never" does not exist. The current value is plain text; "Change" next
// to it opens the form in a side panel (design system rule 5).

function useStoredValidity() {
  const [value, setValue] = useState<string | null>(null);
  useEffect(() => {
    loadLoginValidity().then(
      (body) =>
        setValue((body as { validity?: string } | null)?.validity ?? null),
      () => setValue(null),
    );
  }, []);
  return [value, setValue] as const;
}

export function DeviceLoginValidity() {
  const locale = useLocale();
  const [value, setValue] = useStoredValidity();
  const [draft, setDraft] = useState("");
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const save = async () => {
    const problem = validityError(draft, locale);
    setError(problem);
    if (problem) return;
    setSaving(true);
    try {
      const body = (await saveLoginValidity(draft.trim().toLowerCase())) as {
        validity?: string;
      } | null;
      if (!body?.validity) throw new Error("save");
      setValue(body.validity);
      setOpen(false);
    } catch {
      setError(t(locale, "Not saved. Try again.", "Nicht gespeichert. Versuchen Sie es erneut."));
    } finally {
      setSaving(false);
    }
  };

  if (value === null) return null;
  return (
    <>
      <div className="device-login-validity">
        <span>{t(locale, "Device login valid for", "Geräteanmeldung gültig für:")} <b>{validityLabel(value, locale)}</b></span>
        <button
          type="button"
          className="admin-panel__action-btn"
          data-testid="device-login-validity"
          aria-label={t(locale, "Change device login validity", "Gültigkeit der Geräteanmeldung ändern")}
          onClick={() => {
            setDraft(value);
            setError("");
            setOpen(true);
          }}
        >
          {t(locale, "Change", "Ändern")}
        </button>
      </div>
      {open ? (
        <LoginValidityPanel
          draft={draft}
          error={error}
          saving={saving}
          onDraft={setDraft}
          onClose={() => setOpen(false)}
          onSave={() => void save()}
        />
      ) : null}
    </>
  );
}

function LoginValidityPanel({ draft, error, saving, onDraft, onClose, onSave }: {
  draft: string;
  error: string;
  saving: boolean;
  onDraft: (value: string) => void;
  onClose: () => void;
  onSave: () => void;
}) {
  const locale = useLocale();
  return (
    <SidePanel
      title={t(locale, "Device login validity", "Gültigkeit der Geräteanmeldung")}
      size="narrow"
      onClose={onClose}
      testId="device-login-validity-panel"
      footer={
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>
            {t(locale, "Cancel", "Abbrechen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={saving}
            onClick={onSave}
          >
            {t(locale, "Save", "Speichern")}
          </button>
        </>
      }
    >
      <FormSection title={t(locale, "Macs and phones", "Macs und Telefone")}>
        <label htmlFor="device-login-validity-input">
          {t(locale, "Valid for (1h to 365d)", "Gültig für (1h bis 365d; h = Stunden, d = Tage)")}
        </label>
        <input
          id="device-login-validity-input"
          className="admin-panel__input"
          value={draft}
          onChange={(event) => onDraft(event.target.value)}
          placeholder="90d"
        />
        {error ? (
          <p className="work-area__error" role="alert">
            {error}
          </p>
        ) : null}
      </FormSection>
    </SidePanel>
  );
}
