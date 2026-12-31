import { presentation } from "./presentation";
import { intake } from "./intakeRules";
import type { ProviderFacts } from "../types";

const servicenow: ProviderFacts = {
  intake,
  genericGlyph: true,
  incidents: { autoAnalyze: "servicenow_new_incidents", alreadyPosted: "servicenow_worknote_already_posted" },
  worknoteReasons: {
    servicenow_worknote_disabled: ["work notes to ServiceNow are switched off for this connector",
      "Work Notes an ServiceNow sind für diesen Connector ausgeschaltet"],
    servicenow_worknote_not_configured: ["the work-note settings of the ServiceNow connector are incomplete",
      "die Work-Note-Einstellungen des ServiceNow-Connectors sind unvollständig"],
    servicenow_worknote_not_a_servicenow_item: ["only ServiceNow items take work notes", "nur ServiceNow-Vorgänge nehmen Work Notes an"],
    servicenow_worknote_no_analysis_note: ["there is no analysis to send yet", "es gibt noch keine Analyse zum Senden"],
    servicenow_worknote_already_posted: ["this analysis was already sent as a work note", "diese Analyse wurde bereits als Work Note gesendet"],
    servicenow_worknote_secret_detected: ["the summary contains secret material and is never sent",
      "die Zusammenfassung enthält geheime Daten und wird nie gesendet"],
    servicenow_worknote_failed: ["ServiceNow did not accept the work note", "ServiceNow hat die Work Note nicht angenommen"],
  },
  key: "servicenow", presentation,
  polledSource: { source: "servicenow_change", queryLabel: "Which incidents (encoded query)" },
};

export default servicenow;
