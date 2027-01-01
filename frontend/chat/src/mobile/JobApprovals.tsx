// A Mac job's pending tool approvals in a mobile chat: allow once, deny, or allow edits for the job.

import type { DeviceJob } from "../chat/devices/api";
import { text, useLocale } from "../i18n/index";
import { decide } from "./mobileApi";

export function JobApprovals({ job, pending, refresh }: {
  job: DeviceJob;
  pending: DeviceJob["approvals"];
  refresh: () => Promise<void>;
}) {
  const locale = useLocale();
  return (
    <>
      {pending.map((approval) => (
        <section key={approval.id} className="m-approval">
          <b>{text(locale, "Claude wants to run", "Claude möchte ausführen")}</b>
          <code>{approval.inputPreview || approval.tool}</code>
          <div className="m-buttons">
            <button
              type="button"
              className="m-primary"
              onClick={() =>
                void decide(job.id, approval.id, "allow_once").then(refresh)
              }
            >
              {text(locale, "Allow once", "Einmal erlauben")}
            </button>
            <button
              type="button"
              onClick={() =>
                void decide(job.id, approval.id, "deny").then(refresh)
              }
            >
              {text(locale, "Deny", "Ablehnen")}
            </button>
            {approval.canAllowJobEdits && (
              <button
                type="button"
                className="m-wide"
                onClick={() =>
                  void decide(job.id, approval.id, "allow_job_edits").then(
                    refresh,
                  )
                }
              >
                {text(locale, "Allow for this job", "Für diesen Auftrag erlauben")}
              </button>
            )}
          </div>
        </section>
      ))}
    </>
  );
}
