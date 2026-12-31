import { useEffect, useState } from "react";

import { useLocale } from "../../../i18n/index";
import { lessonsText } from "./lessonsGerman";
import { APPROVER_CHOICES, loadApprovers, saveApprovers, type ApproverPermission } from "./proposedChecksModel";

// Who approves lessons and checks in this Workspace; only the current approvers change it.
export function ApproverSetting({ workspaceId, mayChange, onChanged }: {
  workspaceId: string; mayChange: boolean; onChanged: () => void;
}) {
  const locale = useLocale();
  const [value, setValue] = useState<ApproverPermission | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    loadApprovers(workspaceId).then((found) => { if (live) setValue(found); },
      (failure: Error) => { if (live) setError(failure.message); });
    return () => { live = false; };
  }, [workspaceId]);

  async function change(next: ApproverPermission) {
    setBusy(true);
    try { setValue((await saveApprovers(workspaceId, next)).approver_permission.value); setError(null); onChanged(); }
    catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  if (value === null) {
    return error ? <p role="alert" className="work-problems-line work-problems-line--problem">{lessonsText(locale, error)}</p> : null;
  }
  return <label className="coding-rules__approvers">
    {lessonsText(locale, "Approvers")}
    <select className="admin-panel__input" value={value} disabled={!mayChange || busy} data-testid="proposed-checks-approvers"
      title={mayChange ? undefined : lessonsText(locale, "Only the current approvers change who approves.")}
      onChange={(event) => void change(event.target.value as ApproverPermission)}>
      {APPROVER_CHOICES.map((choice) => <option key={choice.value} value={choice.value}>{lessonsText(locale, choice.label)}</option>)}
    </select>
    {error ? <span role="alert" className="work-problems-line work-problems-line--problem">{lessonsText(locale, error)}</span> : null}
  </label>;
}
