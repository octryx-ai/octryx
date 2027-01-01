import { useState } from "react";

import "./automation/automationPages.css";
import "../../features/settingsKit/adminChannels.css";
import { text, useLocale } from "../../i18n/index";
import { SegmentedTabs } from "../../layout/SegmentedTabs";
import { InboundWebhooksPage } from "./inboundWebhooks/InboundWebhooksPage";
import { AdminOutboundDeliverySection } from "./AdminOutboundDeliverySection";
import { AdminOutboundWebhooksSection } from "./AdminOutboundWebhooksSection";
import type { AdminWebhooksTabProps } from "./webhookTypes";
import { readWebhooksView, writeWebhooksView, type WebhooksView } from "./webhooksView";

type AdminWebhooksTabWrapperProps = {
  ctx: Record<string, unknown>;
};

// The Outbound view: the webhooks that receive events, and their deliveries.
function OutboundWebhooksView({ tab }: { tab: AdminWebhooksTabProps }) {
  return (
    <>
      <AdminOutboundWebhooksSection
        projects={tab.projects}
        outboundWebhooks={tab.outboundWebhooks}
        showCreateOutboundWebhook={tab.showCreateOutboundWebhook}
        setShowCreateOutboundWebhook={tab.setShowCreateOutboundWebhook}
        editingOutboundWebhookId={tab.editingOutboundWebhookId}
        setEditingOutboundWebhookId={tab.setEditingOutboundWebhookId}
        outboundWebhookFormName={tab.outboundWebhookFormName}
        setOutboundWebhookFormName={tab.setOutboundWebhookFormName}
        outboundWebhookFormUrl={tab.outboundWebhookFormUrl}
        setOutboundWebhookFormUrl={tab.setOutboundWebhookFormUrl}
        outboundWebhookFormProjectId={tab.outboundWebhookFormProjectId}
        setOutboundWebhookFormProjectId={tab.setOutboundWebhookFormProjectId}
        outboundWebhookFormEvents={tab.outboundWebhookFormEvents}
        setOutboundWebhookFormEvents={tab.setOutboundWebhookFormEvents}
        outboundWebhookFormLoading={tab.outboundWebhookFormLoading}
        setOutboundWebhookFormLoading={tab.setOutboundWebhookFormLoading}
        outboundWebhookFormError={tab.outboundWebhookFormError}
        setOutboundWebhookFormError={tab.setOutboundWebhookFormError}
        createdOutboundSigningSecret={tab.createdOutboundSigningSecret}
        setCreatedOutboundSigningSecret={tab.setCreatedOutboundSigningSecret}
        outboundWebhookEventOptions={tab.outboundWebhookEventOptions}
        readJson={tab.readJson}
        reloadWebhooksTab={tab.reloadWebhooksTab}
      />

      <AdminOutboundDeliverySection
        totalCount={tab.outboundWebhookDeliveries.length}
        visible={tab.showOutboundDeliveries}
        setVisible={tab.setShowOutboundDeliveries}
        search={tab.outboundWebhookDeliverySearch}
        setSearch={tab.setOutboundWebhookDeliverySearch}
        deliveries={tab.outboundWebhookDeliveries}
        filteredDeliveries={tab.filteredOutboundWebhookDeliveries}
        formatDateTime={tab.formatDateTime}
      />
    </>
  );
}

export function AdminWebhooksTab({ ctx }: AdminWebhooksTabWrapperProps) {
  const locale = useLocale();
  const props = ctx as AdminWebhooksTabProps;
  const [view, setView] = useState<WebhooksView>(readWebhooksView);
  const chooseView = (next: WebhooksView) => {
    setView(next);
    writeWebhooksView(next);
  };

  // Inbound (an alert starts an analysis) and Outbound (send events) as two views of one page, in the
  // one segmented tab style.
  return (
    <div className="automation-page">
      <SegmentedTabs
        label={text(locale, "Webhook direction", "Webhook-Richtung")}
        size="small"
        idPrefix="webhooks-direction"
        testId="webhooks-direction"
        value={view}
        onChange={(key) => chooseView(key as WebhooksView)}
        tabs={[
          { key: "inbound", label: text(locale, "Inbound", "Eingehend") },
          { key: "outbound", label: text(locale, "Outbound", "Ausgehend") },
        ]}
      />
      {view === "inbound" ? (
        <InboundWebhooksPage
          projects={props.projects}
          readJson={props.readJson}
        />
      ) : null}
      {view === "outbound" ? <OutboundWebhooksView tab={props} /> : null}
    </div>
  );
}
