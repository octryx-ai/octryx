import type { ChangeEvent } from "react";

import { useLocale } from "../../i18n/index";
import type { WorkItem } from "../work/workItemTypes";
import type { WorkRepositoryProfile } from "../work/workCodingPipelineTypes";
import {
  CodingStartActions,
  CodingStartChips,
  CodingStartField,
  CodingStartHeader,
  CodingStartItems,
  CodingStartSource,
} from "./CodingSessionStartParts";
import { startText } from "./codingStartGerman";
import { submitStartForm, useCodingSessionStartForm, type CodingSessionStartForm } from "./useCodingSessionStartForm";

type CodingSessionStartDialogProps = {
  open: boolean;
  items: WorkItem[];
  repositoryProfiles: WorkRepositoryProfile[];
  onClose: () => void;
  onCreated: (workItemId: string) => void;
};

type TextEvent = ChangeEvent<HTMLInputElement | HTMLTextAreaElement>;
const typed = (setter: (value: string) => void) => (event: TextEvent) => setter(event.target.value);

// The form controls sit directly under the dialog's root, which skins them.
export function CodingSessionStartDialog({ open, items, repositoryProfiles, onClose, onCreated }: CodingSessionStartDialogProps) {
  const locale = useLocale();
  const form = useCodingSessionStartForm(open, items);
  const { sortedItems, saving, error } = form;
  if (!open) return null;

  return (
    <div className="coding-start" role="dialog" aria-modal="true" aria-labelledby="coding-start-title">
      <div className="coding-start__panel">
        <CodingStartHeader onClose={onClose} />
        <div className="coding-start__body">
          <section className="coding-start__picker" aria-label={startText(locale, "Work Item selection")}>
            <label>
              <span>{startText(locale, "Work item")}</span>
              <input value={form.search} onChange={typed(form.setSearch)}
                placeholder={startText(locale, "Search key, title, label, release...")} disabled={sortedItems.length === 0} />
            </label>
            <CodingStartItems form={form} />
          </section>

          <section className="coding-start__form" aria-label={startText(locale, "Coding Session scope")}>
            <CodingStartSource form={form} />
            <StartScopeFields form={form} repositoryProfiles={repositoryProfiles} />
            {error ? <div className="work-area__error">{startText(locale, error)}</div> : null}
            <CodingStartActions saving={saving} canSubmit={sortedItems.length > 0} onClose={onClose}
              onSubmit={() => submitStartForm(form, onCreated)} />
          </section>
        </div>
      </div>
    </div>
  );
}

function StartScopeFields({ form, repositoryProfiles }: { form: CodingSessionStartForm; repositoryProfiles: WorkRepositoryProfile[] }) {
  const locale = useLocale();
  const t = (english: string) => startText(locale, english);
  return (
    <>
      <CodingStartField label={t("Request")}
        hint={t("What the change plan should achieve. Prefilled from the work item; edit it to narrow the scope.")}>
        <textarea className="admin-panel__input" rows={5} value={form.intent}
          onChange={(event) => { form.setIntentTouched(true); form.setIntent(event.target.value); }} />
      </CodingStartField>
      <div className="coding-start__grid">
        <div className="coding-start__stack">
          <CodingStartField label={<>{t("Repositories")}<b className="coding-start__required" aria-hidden="true"> *</b></>}
            hint={t("One repository per line, named as in the Workspace's repositories.")}>
            <textarea className="admin-panel__input" rows={4} value={form.repositoryInput} onChange={typed(form.setRepositoryInput)}
              placeholder={repositoryProfiles[0]?.name || t("one repository per line")} />
          </CodingStartField>
          <CodingStartChips form={form} repositoryProfiles={repositoryProfiles} />
        </div>
        <CodingStartField label={t("Branch hints")} hint={t("Optional. One branch per line, in the same order as the repositories.")}>
          <textarea className="admin-panel__input" rows={4} value={form.branchInput} onChange={typed(form.setBranchInput)}
            placeholder={t("optional, one branch per repository")} />
        </CodingStartField>
      </div>
      <div className="coding-start__grid">
        <CodingStartField label={t("Planned files or paths")}
          hint={t("Optional. Files or folders the change is expected to touch; used to check the scope.")}>
          <textarea className="admin-panel__input" rows={4} value={form.plannedFilesInput} onChange={typed(form.setPlannedFilesInput)}
            placeholder={t("optional, one path per line")} />
        </CodingStartField>
        <CodingStartField label={t("Validation commands")}
          hint={t("Commands that prove the change works, e.g. the test command. They become the plan's validation steps.")}>
          <textarea className="admin-panel__input" rows={4} value={form.validationInput} onChange={typed(form.setValidationInput)} placeholder={t("one command per line")} />
        </CodingStartField>
      </div>
      <CodingStartField label={t("Rollback plan")} hint={t("Optional. How to undo the change; leave empty to generate a default.")}>
        <input className="admin-panel__input" value={form.rollbackPlan} onChange={typed(form.setRollbackPlan)} placeholder={t("optional; default rollback is generated")} />
      </CodingStartField>
    </>
  );
}
