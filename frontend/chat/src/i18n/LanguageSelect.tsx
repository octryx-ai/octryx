import type { ChangeEvent } from "react";
import { isLocale, setLocale, text, useLocale } from "./index";
import "./languageSelect.css";

export function LanguageSelect({ className }: { className?: string }) {
  const locale = useLocale();
  const choose = (event: ChangeEvent<HTMLSelectElement>) => {
    if (isLocale(event.target.value)) setLocale(event.target.value);
  };
  return (
    <label className={className ? `language-select ${className}` : "language-select"}>
      <span className="language-select__label">{text(locale, "Language", "Sprache")}</span>
      <select className="language-select__control" value={locale} onChange={choose}>
        {/* Each language is named in itself, so it can be found from the other one. */}
        <option value="en" lang="en">English</option>
        <option value="de" lang="de">Deutsch</option>
      </select>
    </label>
  );
}
