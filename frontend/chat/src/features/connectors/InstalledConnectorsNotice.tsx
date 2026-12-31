import { text, useLocale } from "../../i18n/index";
import { EmptyLine } from "../../layout/EmptyLine";
import type { InstalledConnectorsState } from "./installedConnectors";

/** Says why connectors are missing or the selection cannot be saved: failed (with a retry), loading, not installed, none. */
export function InstalledConnectorsNotice({ installed, blocked = false, none = false }: {
  installed: InstalledConnectorsState;
  // The current selection is not offered, so the form cannot be saved.
  blocked?: boolean;
  // The form has no installed connector to offer.
  none?: boolean;
}) {
  const locale = useLocale();
  if (installed.status === "unavailable") {
    return (
      <EmptyLine text={text(locale, "The installed connectors could not be loaded.", "Die installierten Connectors konnten nicht geladen werden.")}
        action={{ label: text(locale, "Try again", "Erneut versuchen"), onClick: installed.retry }} testId="installed-connectors-unavailable" />
    );
  }
  if (installed.status === "loading") {
    return blocked ? <EmptyLine text={text(locale, "Checking the installed connectors…", "Installierte Connectors werden geprüft…")}
      testId="installed-connectors-loading" /> : null;
  }
  if (blocked) {
    return <EmptyLine text={text(locale, "The selected connector is not installed. Choose another one to save.",
      "Der gewählte Connector ist nicht installiert. Zum Speichern einen anderen wählen.")} testId="installed-connectors-blocked" />;
  }
  return none ? <EmptyLine text={text(locale, "No matching connector is installed.", "Kein passender Connector ist installiert.")}
    testId="installed-connectors-none" /> : null;
}
