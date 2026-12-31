import { text, useLocale } from "../../i18n/index";

export function AdminActionsHeader() {
  const locale = useLocale();
  return <th scope="col"><span className="ds-visually-hidden">{text(locale, "Actions", "Aktionen")}</span></th>;
}
