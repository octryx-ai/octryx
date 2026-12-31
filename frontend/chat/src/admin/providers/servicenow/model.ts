import { text } from "../../../i18n/index";
import {
  endpointResults, serviceNowApiOwnedFields, serviceNowApiSaveFields, serviceNowSetupView,
} from "../../components/connectorsTab/serviceNowApiModel";
import { serviceNowAuthSaveFields, serviceNowAuthView, serviceNowOwnedFields } from "../../components/connectorsTab/serviceNowAuthModel";
import { LIMIT_FIELDS, serviceNowGroupsSaveFields } from "../../components/connectorsTab/serviceNowGroupsModel";
import type { ProviderModel } from "../types";

const servicenow: ProviderModel = {
  key: "servicenow",
  setup: {
    view: serviceNowSetupView,
    hasErrors: (view) => Object.keys(view.errors).length > 0,
    testNote: (locale) => text(locale, "Checks the saved URL and sign-in only, not unsaved changes and not access to the allowed tables.", "Prüft nur die gespeicherte URL und die Anmeldung. Ungespeicherte Änderungen und der Tabellenzugriff werden nicht geprüft."),
  },
  save: {
    fields: (connector, draft) => ({
      ...serviceNowAuthSaveFields(connector, draft),
      ...serviceNowApiSaveFields(connector, draft),
      ...serviceNowGroupsSaveFields(connector, draft),
    }),
    owned: () => [...serviceNowOwnedFields(), ...serviceNowApiOwnedFields(), ...LIMIT_FIELDS],
  },
  signIn: { form: "servicenow_auth", view: serviceNowAuthView, saveFields: serviceNowAuthSaveFields },
  testEndpoints: endpointResults,
};

export default servicenow;
