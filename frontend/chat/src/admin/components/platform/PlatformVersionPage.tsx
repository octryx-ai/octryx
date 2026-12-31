import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { useCallback, useEffect, useState } from "react";

import { DataTable } from "../../../layout/DataTable";
import { EmptyLine } from "../../../layout/EmptyLine";
import { StatusLabel } from "../../../layout/StatusLabel";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { loadClientVersion, loadPlatformHealth } from "./platformApi";
import {
  attentionText,
  clientDetails,
  debugLabel,
  forwardedTrustLabel,
  readClientVersion,
  readPlatformVersion,
  secureCookiesLabel,
  securityLabel,
  serverStateLabel,
  type ClientVersion,
  type PlatformVersion,
} from "./platformVersionModel";

// Admin › Platform › Version: what runs on this installation. The component checks themselves live in
// Operations › Health (one place); this page names how many need attention and links there.

type Row = { key: string; part: string; version: string; state: { label: string; tone: "neutral" | "attention" | "problem" }; note: string;
  noteTitle?: string };

function rowsOf(platform: PlatformVersion | null, client: ClientVersion, locale: Locale): Row[] {
  const rows: Row[] = [platform
    ? { key: "server", part: "Octryx server", version: platform.server.version, state: serverStateLabel(platform.server.status, locale), note: "" }
    : { key: "server", part: "Octryx server", version: "—", state: { label: t(locale, "Not available", "Nicht verfügbar"), tone: "attention" }, note: "" }];
  rows.push(client
    ? { key: "client", part: "octryx-claude client", version: client.version, state: { label: t(locale, "Available", "Verfügbar"), tone: "neutral" },
      note: clientDetails(client, locale), noteTitle: client.sha256 ? `SHA-256 ${client.sha256}` : undefined }
    : { key: "client", part: "octryx-claude client", version: "—", state: { label: t(locale, "Not available", "Nicht verfügbar"), tone: "attention" }, note: "" });
  return rows;
}

export function PlatformVersionPage() {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const [platform, setPlatform] = useState<PlatformVersion | null>(null);
  const [client, setClient] = useState<ClientVersion>(null);
  const [problem, setProblem] = useState(false);

  const load = useCallback(async () => {
    setProblem(false);
    setPlatform(null);
    // Each part stands on its own: one that cannot be read never hides the other.
    const [health, clientRaw] = await Promise.allSettled([loadPlatformHealth(), loadClientVersion()]);
    setClient(clientRaw.status === "fulfilled" ? readClientVersion(clientRaw.value) : null);
    if (health.status === "fulfilled") setPlatform(readPlatformVersion(health.value));
    else setProblem(true);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const errorLine = problem ? (
    <EmptyLine text={t(locale, "The version of this installation could not be read.", "Die Version dieser Installation konnte nicht gelesen werden.")} action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: () => void load() }} testId="platform-version-error" />
  ) : null;
  if (problem && !client) return errorLine;
  const attention = platform ? attentionText(platform.server.attention, locale) : "";
  const security = platform?.security ?? null;
  const rows = platform || problem ? rowsOf(platform, client, locale) : [];
  return (
    <section className="platform-page platform-version" data-testid="platform-version">
      {errorLine}
      {attention ? (
        <EmptyLine text={attention} action={{ label: t(locale, "Open Health", "Systemzustand öffnen"), onClick: () => openAdminTab("observabilityHealth") }}
          testId="platform-version-attention" />
      ) : null}
      <InstalledParts locale={locale} rows={rows} onRetry={() => void load()} />
      {security ? (
        <dl className="platform-facts" data-testid="platform-version-security">
          <div><dt>{t(locale, "Security defaults", "Sicherheitsvorgaben")}</dt><dd>
            <StatusLabel label={securityLabel(security.status, locale).label} tone={securityLabel(security.status, locale).tone} />
          </dd></div>
          <div><dt>{t(locale, "Runtime profile", "Laufzeitprofil")}</dt><dd>{security.runtimeProfile}{security.productionLike ? t(locale, " · production-like", " · produktionsnah") : ""}</dd></div>
          <div><dt>Debug</dt><dd><StatusLabel {...debugLabel(security, locale)} testId="platform-version-debug" /></dd></div>
          <div><dt>{t(locale, "Secure sign-in cookies", "Sichere Anmelde-Cookies")}</dt><dd>
            <StatusLabel {...secureCookiesLabel(security, locale)} testId="platform-version-cookies" />
          </dd></div>
          <div><dt>{t(locale, "Forwarded headers", "Weitergeleitete Header")}</dt><dd>{forwardedTrustLabel(security.forwardedHeaderTrust, locale)}</dd></div>
        </dl>
      ) : null}
    </section>
  );
}

function InstalledParts({ locale, rows, onRetry }: { locale: Locale; rows: Row[]; onRetry: () => void }) {
  const parts = t(locale, "Installed parts", "Installierte Komponenten");
  return (
    <>
      <DataTable<Row>
        label={parts}
        testId="platform-version-table"
        loading={!rows.length}
        loadingLabel={t(locale, "version", "Version")}
        onRetry={onRetry}
        rows={rows}
        rowKey={(row) => row.key}
        columns={[
          { key: "part", header: t(locale, "Part", "Komponente"), grow: true, render: (row) => row.part },
          { key: "version", header: "Version", nowrap: true, render: (row) => row.version },
          { key: "state", header: t(locale, "State", "Status"), nowrap: true, render: (row) => <StatusLabel label={row.state.label} tone={row.state.tone} /> },
          // A column with a header, on one line (the checksum was squeezed into a headerless column).
          { key: "note", header: "Details", nowrap: true, render: (row) => <span title={row.noteTitle}>{row.note}</span> },
        ]}
      />
      {rows.length > 0 ? (
        <dl className="platform-version__compact" aria-label={parts}>
          {rows.map((row) => (
            <div key={row.key}>
              <dt>{row.part}</dt>
              <dd>Version {row.version} · <StatusLabel label={row.state.label} tone={row.state.tone} /></dd>
              {row.note ? <dd title={row.noteTitle}>{row.note}</dd> : null}
            </div>
          ))}
        </dl>
      ) : null}
    </>
  );
}
