import { text } from "../../../i18n/index";
import { authOwnedFields } from "../../components/connectorsTab/atlassianAuthModes";
import { atlassianSignIn } from "../atlassian/signIn";
import type { ProviderModel } from "../types";

const signIn = atlassianSignIn("confluence");

const confluence: ProviderModel = {
  key: "confluence",
  setup: {
    view: signIn.view,
    hasErrors: (view) => Object.keys(view.errors).length > 0,
    testNote: (locale) => text(locale, "Checks the saved URL and account only, not unsaved changes and not access to the listed spaces.", "Prüft nur die gespeicherte URL und das Konto. Ungespeicherte Änderungen und der Zugriff auf Bereiche werden nicht geprüft."),
  },
  save: { fields: signIn.saveFields, owned: () => authOwnedFields("confluence") },
  signIn,
  workspaceConnection: true,
};

export default confluence;
