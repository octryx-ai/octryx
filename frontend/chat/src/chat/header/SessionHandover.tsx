import { useEffect, useRef, useState } from "react";
import type { SelectedSession } from "../../chatThreadTypes";
import { readJson } from "../../features/format/adminPanelHelpers";
import { StandardForm, type FormSpec, type FormValues } from "../../foundry/StandardForm";
import { SidePanel } from "../../layout/SidePanel";
import { loadHandoverCandidates } from "../companion/companionApi";
import { TO_POOL, type HandoverCandidate } from "../companion/companionHandoverModel";
import { HANDOVERS_PATH } from "./useSessionPool";

type Props = { session: SelectedSession; userId: string; onClose: () => void };

function useHandoverCandidates(projectId: SelectedSession["projectId"], userId: string) {
  const [members, setMembers] = useState<HandoverCandidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let live = true;
    loadHandoverCandidates(projectId || "", userId)
      .then((rows) => { if (live) setMembers(rows); })
      .catch(() => { if (live) setUnavailable(true); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [projectId, userId]);

  return { members, loading, unavailable };
}

function handoverForm(members: HandoverCandidate[], loading: boolean, inWorkspace: boolean): FormSpec {
  return {
    title: "Request a handover", submitLabel: "Review handover",
    fields: [
      { id: "recipient", label: "Hand over to", kind: "select", required: true,
        placeholder: loading ? "Loading people…" : "Choose a person or the pool",
        options: [...members.map(({ id, name }) => ({ value: id, label: name })),
          { value: TO_POOL, label: inWorkspace ? "Workspace session pool" : "Session pool" }] },
      { id: "reason", label: "Reason", kind: "text", required: true, multiline: true, maxLength: 500,
        help: "Explain what remains to be done. The recipient will see this message." },
    ],
  };
}

export function SessionHandover({ session, userId, onClose }: Props) {
  const { members, loading, unavailable } = useHandoverCandidates(session.projectId, userId);
  const [values, setValues] = useState<FormValues>({ recipient: "", reason: "" });
  const [stage, setStage] = useState<"edit" | "review" | "sending" | "sent">("edit");
  const [error, setError] = useState("");
  const locked = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const recipient = members.find((member) => member.id === values.recipient);
  const pool = values.recipient === TO_POOL;
  const reason = String(values.reason).trim();

  useEffect(() => { heading.current?.focus(); }, [stage]);

  const send = async () => {
    if (locked.current || stage !== "review" || (!recipient && !pool) || !reason) return;
    locked.current = true;
    setStage("sending");
    try {
      await readJson(HANDOVERS_PATH, {
        method: "POST",
        body: JSON.stringify({ session_id: session.id, to_user_id: recipient?.id, reason }),
      });
      setStage("sent");
    } catch (failure) {
      setError((failure as Error)?.message || "Could not request the handover.");
      locked.current = false;
      setStage("edit");
    }
  };

  return <SidePanel title="Hand over chat" subtitle={session.title} onClose={() => {
    if (stage !== "sending") onClose();
  }} testId="session-handover">
    {stage === "sent" ? <>
      <h3 tabIndex={-1} ref={heading}>Waiting for acceptance</h3>
      <p role="status">The current holder keeps this chat until someone accepts the request.</p>
      <button className="admin-panel__action-btn" type="button" onClick={onClose}>Back to chat</button>
    </> : stage === "edit" ? <>
      {unavailable && <p role="alert">People could not be loaded. You can still choose the session pool.</p>}
      <StandardForm spec={handoverForm(members, loading, Boolean(session.projectId))} values={values} error={error}
        onChange={(next) => { setError(""); setValues(next); }}
        onCancel={onClose} onSubmit={() => { if ((pool || recipient) && reason) setStage("review"); }} />
    </> : <>
      <h3 ref={heading} tabIndex={-1}>Hand over to {pool ? "the session pool" : recipient?.name}?</h3>
      <p>{reason}</p>
      <p>Work continues until acceptance. This request replaces any earlier open request for this chat.</p>
      <div className="sk-row">
        <button type="button" className="admin-panel__action-btn" disabled={locked.current} onClick={() => setStage("edit")}>Edit</button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={send} disabled={locked.current}>{stage === "sending" ? "Sending…" : "Request handover"}</button>
      </div>
    </>}
  </SidePanel>;
}
