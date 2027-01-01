import { providerFacts } from "./installedFacts";

const owners = providerFacts.filter((pack) => pack.writeback);
if (owners.length > 1) throw new Error("Only one pack can own the Work write-back page.");
export const writeback = owners[0]?.writeback ? { ...owners[0].writeback, key: owners[0].key } : null;
export const intakeNames = providerFacts.flatMap((pack) => pack.intake ? [pack.intake.label] : []);
