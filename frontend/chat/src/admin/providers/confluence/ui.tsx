import { DocumentationTargetCard } from "./DocumentationTargetCard";
import { ConfluenceConnectorSetupFields } from "../../components/connectorsTab/ConfluenceConnectorSetupFields";
import type { ProviderUi } from "../types";
import { SignInFields, LimitFields } from "./Fields";

const confluence: ProviderUi = { key: "confluence", DocumentationTarget: DocumentationTargetCard, SetupFields: ConfluenceConnectorSetupFields, SignInFields, limitKeys: ["confluence_allowed_spaces", "confluence_allowed_pages"], LimitFields };

export default confluence;
