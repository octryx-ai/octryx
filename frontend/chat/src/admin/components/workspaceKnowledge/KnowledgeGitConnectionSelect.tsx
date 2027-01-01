import { useEffect, useState } from "react";
import { KnowledgeFormField } from "./KnowledgeFormField";
import { connectionHint, connectionLabel, connectionOptions, preselectConnection } from "./gitConnectionModel";
import type { GitConnectionCandidate } from "./gitConnectionModel";

// "Read through connection": the candidates plus "None (public repository)". Until the person picks, the one
// candidate is preselected; an edited source keeps its stored connection. A linked source offers no None: the server
// keeps a link a save does not name, so None would not unlink it.
export function KnowledgeGitConnectionSelect({ candidates, connectionId, onChange, editing, linked }: {
  candidates: GitConnectionCandidate[];
  connectionId: string;
  onChange: (connectionId: string) => void;
  editing: boolean;
  linked: boolean;
}) {
  const [picked, setPicked] = useState(editing);
  const preselected = preselectConnection(candidates);
  useEffect(() => {
    if (!picked && preselected !== connectionId) onChange(preselected);
  }, [picked, preselected, connectionId, onChange]);
  const options = connectionOptions(candidates, connectionId);
  return (
    <>
      <KnowledgeFormField label="Read through connection">
        <select className="admin-panel__input" aria-label="Read through connection" data-testid="git-connection-select"
          value={connectionId}
          onChange={(event) => { setPicked(true); onChange(event.target.value); }}>
          {linked ? null : <option value="">None (public repository)</option>}
          {options.map((option) => <option key={option.id} value={option.id}>{connectionLabel(option)}</option>)}
        </select>
      </KnowledgeFormField>
      <div className="admin-panel__hint" style={{ margin: 0 }} data-testid="git-connection-hint">
        {connectionHint(candidates, connectionId)}
      </div>
    </>
  );
}
