import { providerFacts } from "./installedFacts";
import { providerNames } from "./presentation";

export const identityPack = providerFacts.find((pack) => pack.identity);
export const issuePack = providerFacts.find((pack) => pack.issue);
export const incidentPack = providerFacts.find((pack) => pack.incidents);
export const triageFlows = ["ticket-intake-triage", ...providerFacts.flatMap((pack) => pack.identity ? [pack.identity.triage] : [])];
export const identityName = identityPack ? providerNames[identityPack.key] : "the source";
export const issueName = issuePack ? providerNames[issuePack.key] : "Source";
export const incidentName = incidentPack ? providerNames[incidentPack.key] : "the source";
export const accountCloud = identityPack?.identity?.cloud ?? "Cloud";

export function issueField(record: object, key = issuePack?.key): unknown {
  return key && Object.hasOwn(record, key) ? Reflect.get(record, key) : undefined;
}
