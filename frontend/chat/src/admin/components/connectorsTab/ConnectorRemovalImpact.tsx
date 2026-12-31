import { useLocale } from "../../../i18n/index";
export type ConnectorUsage = {
  workspaces: string[];
  named_connections: string[];
  knowledge_sources: number;
  references: number;
};

// The body of the Remove confirmation: what uses the connector, or what removing it means once nothing does.
export function ConnectorRemovalImpact({ usage }: { usage: ConnectorUsage | null }) {
  const locale = useLocale();
  if (!usage) return <p>{locale === "de" ? "Verwendung wird geprüft…" : "Checking where it is used…"}</p>;
  if (usage.references > 0) {
    return (
      <>
        <p>{locale === "de" ? "Noch in Verwendung. Zuerst neu zuweisen oder entfernen:" : "It is still used. Reassign or remove these first:"}</p>
        <ul>
          {usage.workspaces.length ? <li>{locale === "de" ? "Arbeitsbereiche: " : "Workspaces: "}{usage.workspaces.join(", ")}</li> : null}
          {usage.named_connections.length ? <li>{locale === "de" ? "Benannte Verbindungen: " : "Named connections: "}{usage.named_connections.join(", ")}</li> : null}
          {usage.knowledge_sources ? <li>{usage.knowledge_sources} {locale === "de" ? (usage.knowledge_sources === 1 ? "Wissensquelle" : "Wissensquellen") : (usage.knowledge_sources === 1 ? "knowledge source" : "knowledge sources")}</li> : null}
        </ul>
      </>
    );
  }
  return <p>{locale === "de" ? "Die gespeicherten Zugangsdaten werden gelöscht und Agenten verlieren die zugehörigen Werkzeuge. Beim Pausieren bleibt alles erhalten." : "The stored sign-in is deleted and agents lose its tools. Pause keeps everything instead."}</p>;
}
