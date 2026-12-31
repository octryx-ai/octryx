import { useEffect, useState, type ReactNode } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { flowEditorHref } from "../../editorLinks";
import { loadPlugin, type PluginContribution, type PluginInstall, type PluginPermissions } from "../../../features/plugins/pluginsApi";
import { contributionName, kindLabel, pluginErrorView, uiContents } from "./pluginsModel";
import { installedText } from "./pluginWords";
import { PluginEventSecret } from "./PluginEventSecret";
import { PluginMcpToken } from "./PluginMcpToken";
import { PluginSettingsForm } from "./PluginSettingsForm";

function Block({ title, children, testId }: { title: string; children: ReactNode; testId?: string }) {
  return (
    <section className="plg-block" data-testid={testId}>
      <h3 className="plg-block__title">{title}</h3>
      {children}
    </section>
  );
}

function ContributionRow({ item, permissions }: { item: PluginContribution; permissions: PluginPermissions }) {
  const locale = useLocale();
  const label = contributionName(item, permissions);
  const name = item.kind === "workflow" && !item.dropped ? <a href={flowEditorHref(item.id)}>{label}</a> : <span>{label}</span>;
  return (
    <li className={`plg-item plg-item--row${item.dropped ? " plg-item--dropped" : ""}`}
      data-testid={item.dropped ? "plugin-contribution-dropped" : undefined}>
      <span className="plg-item__kind">{kindLabel(item.kind, locale)}</span>
      <span className="plg-item__name">{name}</span>
      {item.dropped ? <span className="plg-item__meta">{t(locale, "No longer in this version", "In dieser Version nicht mehr enthalten")}</span> : null}
    </li>
  );
}

const hasSettings = (install: PluginInstall) => {
  const properties = (install.permissions.settings as { properties?: Record<string, unknown> } | null | undefined)?.properties;
  return Boolean(properties && Object.keys(properties).length);
};

function PluginPages({ pages }: { pages: ReturnType<typeof uiContents> }) {
  const locale = useLocale();
  return (
    <Block title={t(locale, "Pages", "Seiten")} testId="plugin-pages">
      <ul className="plg-list">
        {pages.map((page, index) => (
          <li key={`${page.where}-${index}`} className="plg-item plg-item--row">
            <span className="plg-item__name">{page.title}</span>
            <span className="plg-item__meta">{page.where}</span>
          </li>
        ))}
      </ul>
    </Block>
  );
}

function PluginDetails({ install, canEdit, issuedMcpToken }: {
  install: PluginInstall; canEdit: boolean; issuedMcpToken?: string | null;
}) {
  // Current contributions first, the ones the current version dropped after them.
  const contributions = [...install.contributions].sort((a, b) => Number(Boolean(a.dropped)) - Number(Boolean(b.dropped)));
  const locale = useLocale();
  const pages = uiContents(install.ui ?? install.permissions.ui, locale);
  return (
    <div className="plg-stack">
      {install.description ? <p className="plg-detail__text">{install.description}</p> : null}
      <dl className="plg-facts">
        <dt>{t(locale, "Switched on by", "Eingeschaltet von")}</dt><dd>{installedText(install, locale)}</dd>
        <dt>{t(locale, "Plugin id", "Plugin-ID")}</dt><dd><code className="plg-mono plg-muted">{install.plugin}</code></dd>
      </dl>
      <Block title={t(locale, "What it brought", "Mitgebrachte Inhalte")} testId="plugin-contributions">
        {contributions.length ? (
          <ul className="plg-list">{contributions.map((item) => <ContributionRow key={`${item.kind}-${item.id}`} item={item} permissions={install.permissions} />)}</ul>
        ) : <p className="plg-muted">{t(locale, "Nothing.", "Nichts.")}</p>}
      </Block>
      {pages.length ? <PluginPages pages={pages} /> : null}
      {install.triggers?.length && install.workspace_id ? (
        <Block title={t(locale, "Events for flows", "Ereignisse für Flows")} testId="plugin-events">
          <PluginEventSecret install={install} canEdit={canEdit} />
        </Block>
      ) : null}
      {install.mcp_token_set !== undefined && install.workspace_id ? (
        <Block title={t(locale, "MCP access token", "MCP-Zugriffstoken")} testId="plugin-mcp-token-block">
          <PluginMcpToken install={install} canEdit={canEdit} issued={issuedMcpToken} />
        </Block>
      ) : null}
      {hasSettings(install) ? (
        <Block title={t(locale, "Settings", "Einstellungen")} testId="plugin-settings-block">
          <PluginSettingsForm installId={install.id} canEdit={canEdit} />
        </Block>
      ) : null}
    </div>
  );
}

// One plugin switched on in a Workspace: what it brought there, its pages and its settings (contract §4/§6). On and
// off is the switch in the list; who may switch edits the settings, everyone else reads them.
export function PluginDetailPanel({ installId, canEdit, onClose, issuedMcpToken }: {
  installId: string; canEdit: boolean; onClose: () => void; issuedMcpToken?: string | null;
}) {
  const [install, setInstall] = useState<PluginInstall | null>(null);
  // The refusal itself, so an open message follows the language.
  const [failed, setFailed] = useState<{ failure: unknown } | null>(null);
  const locale = useLocale();
  const error = failed ? pluginErrorView(failed.failure, locale).text : null;
  useEffect(() => {
    let live = true;
    loadPlugin(installId).then(
      (found) => { if (live) setInstall(found); },
      (failure) => { if (live) setFailed({ failure }); },
    );
    return () => { live = false; };
  }, [installId]);

  if (!install) {
    return (
      <SidePanel title="Plugin" onClose={onClose} testId="plugin-detail">
        {error ? <p className="plg-error" role="alert">{error}</p> : <p className="plg-muted">{t(locale, "Loading…", "Wird geladen…")}</p>}
      </SidePanel>
    );
  }
  return (
    <SidePanel title={install.name} subtitle={`${install.version} · ${install.publisher}`} onClose={onClose} testId="plugin-detail">
      <PluginDetails install={install} canEdit={canEdit} issuedMcpToken={issuedMcpToken} />
    </SidePanel>
  );
}
