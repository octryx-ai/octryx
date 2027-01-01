import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { useInstalledConnectors } from "../../../features/connectors/installedConnectors";
import { isInstalled } from "../../config/installedProviders";
import { providerUis } from "../../providers/installedUi";

type CardProps = { projectId: string; isAdmin: boolean };

// The card exists only where its publishing connector is installed; a stored target stays untouched without it.
export function WorkspaceDocumentationTargetCard(props: CardProps) {
  const installed = useInstalledConnectors();
  if (installed.status === "unavailable") return <InstalledConnectorsNotice installed={installed} />;
  return <>{providerUis.map(({ key, DocumentationTarget }) =>
    DocumentationTarget && isInstalled(installed, key) ? <DocumentationTarget key={key} {...props} /> : null,
  )}</>;
}
