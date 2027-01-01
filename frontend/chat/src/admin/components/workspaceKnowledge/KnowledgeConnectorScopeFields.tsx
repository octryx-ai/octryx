import { providerKnowledgeUis } from "../../providers/installedKnowledgeUi";
import type { ScopeProps as Props } from "../../../features/providers/knowledgeTypes";
export function KnowledgeConnectorScopeFields({ form, set, lockedUrl = false, urlProblem = null }: Props & {
  lockedUrl?: boolean; urlProblem?: string | null;
}) {
  const Fields = providerKnowledgeUis.find((entry) => entry.kind === form.kind)?.Fields;
  return Fields ? <Fields form={form} set={set} lockedUrl={lockedUrl} urlProblem={urlProblem} /> : null;
}
