import { providerCatalog } from "../../../providers/presentation";
// Connector catalog presentation. The catalog payload has no
// category field, so entries are listed alphabetically; the credential line is
// read from each preset's own `secret_fields`, never inferred from tool names.
import { text as t, type Locale } from "../../../i18n/index";
import { germanFieldWord } from "./connectorFieldWords";

type ConnectorTemplateLike = {
  tool_name: string;
  label: string;
  secret_fields?: string[] | null;
  tools?: unknown[] | null;
};

export function sortConnectorCatalog<T extends ConnectorTemplateLike>(
  connectors: ReadonlyArray<T>,
): T[] {
  return [...connectors].sort((left, right) =>
    (left.label || left.tool_name).localeCompare(right.label || right.tool_name, "en", {
      sensitivity: "base",
    }),
  );
}

function secretFieldLabel(toolName: string, field: string, locale: Locale): string {
  const prefix = `${toolName}_`;
  const bare = field.startsWith(prefix) ? field.slice(prefix.length) : field;
  const german = locale === "de" ? germanFieldWord(bare) : null;
  return german ?? (bare.replace(/_/g, " ").trim() || field);
}

/** "Secrets: token, password" from the preset's secret fields. */
export function connectorCredentialSummary(connector: ConnectorTemplateLike, locale: Locale = "en"): string {
  const fields = (connector.secret_fields || []).filter((field) => String(field || "").trim());
  if (fields.length === 0) return t(locale, "No stored secret", "Keine gespeicherten Zugangsdaten");
  const labels = Array.from(new Set(fields.map((field) => secretFieldLabel(connector.tool_name, field, locale))));
  return `${t(locale, "Secrets", "Zugangsdaten")}: ${labels.join(", ")}`;
}

export function toolCountText(count: number, locale: Locale = "en"): string {
  return t(locale, `${count} tool${count === 1 ? "" : "s"}`, `${count} ${count === 1 ? "Werkzeug" : "Werkzeuge"}`);
}

export function connectorToolCount(connector: ConnectorTemplateLike, locale: Locale = "en"): string {
  return toolCountText((connector.tools || []).length, locale);
}

// Custom descriptions stay as supplied, even for a built-in connector.
const germanDescriptions = new Map<string, string>([
  ...providerCatalog,
  ["AWS account and role configuration for cloud diagnostics and operations.", "AWS-Konten und Rollen für Diagnose und Betrieb einrichten."],
  ["Ansible inventory and playbook execution with inventory/facts access and approval-gated playbook runs.", "Inventar und Systemdaten abrufen und Playbooks nach Freigabe ausführen."],
  ["ArgoCD API endpoint and token for deployment status, sync and rollback operations.", "Deployment-Status prüfen, synchronisieren und frühere Versionen wiederherstellen."],
  ["Azure tenant and subscription access for VM operations, Monitor alerts/metrics, AKS and Cost Management.", "Virtuelle Maschinen, Azure Monitor, AKS und Kosten für Mandanten und Abonnements verwalten."],
  ["Azure DevOps connector for Boards work items and Pipelines logs.", "Aufgaben in Azure Boards und Protokolle von Pipelines abrufen."],
  ["Bitbucket Server/Data Center (username and password, HTTP access token, or OpenID Connect client credentials) or Bitbucket Cloud (bitbucket.org, Atlassian account email and API token): authentication, base URL and explicit repo allowlist.", "Bitbucket Server, Data Center oder Cloud anbinden. Anmeldemethode und zugelassene Repositories festlegen."],
  ["Datadog observability and APM access for metrics, monitors, events, traces and service dependencies.", "Metriken, Monitore, Ereignisse, Traces und Dienstabhängigkeiten abrufen."],
  ["Container registry connector for repository/tag discovery, Harbor vulnerability data and approval-gated tag deletion.", "Repositories, Tags und Schwachstellen in Harbor prüfen. Tags nur nach Freigabe löschen."],
  ["Elasticsearch endpoint and credentials for search, index and cluster troubleshooting.", "Suchabfragen, Indizes und Cluster in Elasticsearch untersuchen."],
  ["Google Cloud project and service account configuration for Compute Engine, Cloud SQL, Cloud Run, Logging, Monitoring and GKE workflows.", "Google-Cloud-Projekt und Dienstkonto für Compute Engine, Cloud SQL, Cloud Run, Logging, Monitoring und GKE einrichten."],
  ["GitHub API access for repositories, pull requests, issues and GitHub Actions workflows, including managed repository creation.", "Repositories, Pull Requests, Issues und GitHub Actions verwalten und neue Repositories anlegen."],
  ["GitLab API access for projects, merge requests, issues and GitLab CI pipelines.", "Projekte, Merge Requests, Issues und GitLab-CI-Pipelines verwalten."],
  ["Grafana alerting and dashboard rendering access.", "Warnmeldungen und Dashboard-Ansichten aus Grafana abrufen."],
  ["Native Helm CLI connector for release inspection, dry-runs and approval-gated upgrades or rollbacks.", "Helm-Releases prüfen und Änderungen simulieren. Aktualisierungen und Rücksetzungen erfordern eine Freigabe."],
  ["Jenkins base URL, credentials and optional job/folder allowlist for CI/CD automation and build inspection.", "Builds prüfen und CI/CD automatisieren. Bei Bedarf den Zugriff auf Jobs und Ordner beschränken."],
  ["Cluster access via kubectl or direct API. kubectl is preferred when kubeconfig/context is available.", "Auf Cluster über kubectl oder die API zugreifen. Wenn eine Konfiguration vorliegt, wird kubectl bevorzugt."],
  ["Directory lookup plus local Octryx user provisioning from LDAP or Active Directory.", "Verzeichnis durchsuchen und lokale Octryx-Benutzer aus LDAP oder Active Directory anlegen."],
  ["Linear issue management via GraphQL for issue discovery and change operations.", "Linear-Tickets über GraphQL suchen und bearbeiten."],
  ["Loki query endpoint.", "Abfragen an Loki senden."],
  ["New Relic observability and APM access for NRQL, alerts and application performance data.", "NRQL-Abfragen, Warnmeldungen und Leistungsdaten von Anwendungen abrufen."],
  ["Notion workspace API token and page/database allowlist for documentation and knowledge retrieval.", "Notion-Seiten und Datenbanken für die Wissenssuche freigeben."],
  ["Microsoft Graph-backed Outlook or Exchange calendar access for free/busy, meetings and absence workflows.", "Verfügbarkeit, Besprechungen und Abwesenheiten über Microsoft Graph abrufen."],
  ["On-call and incident connector for PagerDuty or OpsGenie using the same incident tool set.", "Bereitschaftsdienste und Störungen in PagerDuty oder OpsGenie verwalten."],
  ["PostgreSQL connection settings and schema allowlist for database-focused troubleshooting and reporting workflows.", "PostgreSQL für Fehleranalyse und Berichte anbinden und die zugelassenen Schemas festlegen."],
  ["Prometheus query endpoint.", "Abfragen an Prometheus senden."],
  ["SharePoint or Microsoft Graph access for sites, drives and lists.", "Websites, Laufwerke und Listen über SharePoint oder Microsoft Graph abrufen."],
  ["Snyk API endpoint and token for vulnerability and license findings.", "Schwachstellen und Lizenzprobleme aus Snyk abrufen."],
  ["SonarQube API access for project metrics, issues and quality gates.", "Projektmetriken, Probleme und Qualitätsprüfungen aus SonarQube abrufen."],
  ["Native Splunk connector for SPL searches, saved searches, alerts and index statistics.", "SPL-Abfragen ausführen und gespeicherte Suchen, Warnmeldungen und Indexstatistiken abrufen."],
  ["Atlassian Statuspage connector for incidents and component health.", "Störungen und den Zustand einzelner Komponenten in Atlassian Statuspage prüfen."],
  ["Workspace, shell, filesystem and local execution tools. Use this connector to expose capabilities like bash explicitly.", "Zugriff auf Arbeitsbereich, Shell und Dateisystem einrichten. Lokale Werkzeuge wie Bash ausdrücklich freigeben."],
  ["Local terraform or opentofu execution against an allowed workspace root.", "Terraform oder OpenTofu lokal im zugelassenen Arbeitsverzeichnis ausführen."],
  ["HashiCorp Vault API access for secret reads, policy-scoped listings, lease renewal and token revocation.", "Geheimnisse lesen, zugelassene Einträge auflisten, Laufzeiten verlängern und Token widerrufen."],
]);

export function connectorDescription(description: string, locale: Locale): string {
  return locale === "de" ? germanDescriptions.get(description) ?? description : description;
}
