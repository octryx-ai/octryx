import { useId, useState } from "react";

import { text as t, useLocale } from "../../i18n/index";
import "./localizedFileInput.css";

// A file input whose button and "nothing chosen" words follow the app's language; the browser's own control always
// speaks the browser's. The real input stays focusable and covers the row, so click, keyboard and drop keep working.
// Place it inside the field's <label>.
export function LocalizedFileInput({ label, accept, disabled, required, testId, onFile }: {
  // The accessible name of the field.
  label: string;
  accept?: string;
  disabled?: boolean;
  required?: boolean;
  testId?: string;
  onFile: (file: File | null) => void;
}) {
  const locale = useLocale();
  const nameId = useId();
  const [fileName, setFileName] = useState("");
  return (
    <span className="file-input">
      <input
        type="file"
        className="file-input__control"
        data-testid={testId}
        aria-label={label}
        aria-describedby={nameId}
        aria-required={required || undefined}
        accept={accept}
        disabled={disabled || undefined}
        onChange={(event) => {
          const file = event.target.files?.[0] ?? null;
          setFileName(file?.name ?? "");
          onFile(file);
        }}
      />
      <span className="file-input__button" aria-hidden="true">{t(locale, "Choose file", "Datei auswählen")}</span>
      <span className="file-input__name" id={nameId}>{fileName || t(locale, "No file chosen", "Keine Datei ausgewählt")}</span>
    </span>
  );
}
