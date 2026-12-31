// The sign-in both Atlassian products share. Only their packs import it.
import { atlassianAuthSaveFields } from "../../components/connectorsTab/atlassianAuthModel";
import { authModeFields } from "../../components/connectorsTab/atlassianAuthModes";
import type { AtlassianProduct } from "../../components/connectorsTab/atlassianAuthModes";
import { atlassianAuthView } from "../../components/connectorsTab/atlassianAuthView";
import type { AtlassianAuthView } from "../../components/connectorsTab/atlassianAuthView";
import type { ProviderModel } from "../types";

export function atlassianSignIn(product: AtlassianProduct): NonNullable<ProviderModel["signIn"]> {
  return {
    form: "atlassian_auth",
    view: (connector, draft) => atlassianAuthView(product, connector, draft),
    saveFields: (connector, draft) => atlassianAuthSaveFields(product, connector, draft),
    secretOf: (view) => {
      const { mode } = view as AtlassianAuthView;
      const chosen = mode ? authModeFields(product, mode) : null;
      return chosen ? { field: chosen.secret, label: chosen.secretLabel } : null;
    },
  };
}
