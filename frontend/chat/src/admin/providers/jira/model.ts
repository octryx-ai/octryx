import { text } from "../../../i18n/index";
import { jiraSaveFields, jiraSetupHasErrors, jiraSetupView } from "../../components/connectorsTab/jiraConnectorSetupModel";
import { atlassianSignIn } from "../atlassian/signIn";
import type { ProviderModel } from "../types";

const jira: ProviderModel = {
  key: "jira",
  connectionLink: {
    href: "/chat?area=work&work_view=writeback&return_to=admin-connections",
    label: (locale) => text(locale, "Jira write-back", "Rückschreiben nach Jira"),
  },
  setup: {
    view: jiraSetupView,
    hasErrors: jiraSetupHasErrors,
    testNote: (locale) => text(locale, "Checks the saved URL and account only, not unsaved changes and not access to the listed projects.", "Prüft nur die gespeicherte URL und das Konto. Ungespeicherte Änderungen und der Projektzugriff werden nicht geprüft."),
  },
  // The guided setup can also send an explicit clear (""), so no field is left to the generic handling.
  save: { fields: jiraSaveFields, owned: () => "all" },
  signIn: atlassianSignIn("jira"),
  workspaceConnection: true,
};

export default jira;
