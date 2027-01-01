// The phone's Workspace switch: a chip under each tab's title names the active Workspace and opens a sheet with every
// Workspace the person can access and "All workspaces". The choice filters chats, runs, Work items and what needs the
// person.

import { useState } from "react";
import { workspaceInitials } from "../chat/workspace/api";
import { text, useLocale, type Locale } from "../i18n/index";
import { Icon } from "./icons";
import { BottomSheet } from "./BottomSheet";
import { KnownText } from "./KnownText";
import { allWorkspacesText, workspaceTitle } from "./mobileChatText";
import { ALL_WORKSPACES, newChatWorkspace, resolveWorkspace, type WorkspaceRef } from "./mobileWorkspace";

type Props = {
  workspace: string;
  workspaces: WorkspaceRef[];
  onChange: (workspaceId: string) => void;
  // What a switch would lose on this page; when set, the person confirms it first.
  confirmText?: string;
};

export function WorkspaceSwitcher({ workspace, workspaces, onChange, confirmText }: Props) {
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState<string | null>(null);
  if (!workspaces.length) return null;
  const close = () => {
    setAsking(null);
    setOpen(false);
  };
  const change = (id: string) => {
    onChange(id);
    close();
  };
  // A page with something to lose shows one Workspace: "All workspaces" means the default one there.
  const choose = (id: string) => {
    if (confirmText && newChatWorkspace(id, workspaces) !== workspace) setAsking(id);
    else change(id);
  };
  // A Workspace taken away meanwhile can no longer be confirmed; the list shows again.
  const pending = asking !== null && resolveWorkspace(asking, workspaces) === asking ? asking : null;
  const asked = pending === null ? "" : workspaceTitle(locale, pending, workspaces);
  return (
    <>
      <WorkspaceChip name={workspaceTitle(locale, workspace, workspaces)} all={!workspace} open={open} onOpen={() => setOpen(true)} />
      {open && pending !== null && (
        <BottomSheet title={text(locale, `Switch to ${asked}?`, `Zu ${asked} wechseln?`)} onClose={close}>
          <p className="m-sheet-hint"><KnownText value={confirmText ?? ""} /></p>
          <div className="m-buttons">
            <button type="button" data-testid="m-workspace-stay" onClick={close}>
              {text(locale, "Stay here", "Hier bleiben")}
            </button>
            <button type="button" className="m-primary" data-testid="m-workspace-confirm" onClick={() => change(pending)}>
              {text(locale, "Switch", "Wechseln")}
            </button>
          </div>
        </BottomSheet>
      )}
      {open && pending === null && (
        <BottomSheet title={text(locale, "Workspace", "Arbeitsbereich")} onClose={close}>
          <WorkspaceList workspace={workspace} workspaces={workspaces} onChoose={choose} />
        </BottomSheet>
      )}
    </>
  );
}

function WorkspaceChip({ name, all, open, onOpen }: { name: string; all: boolean; open: boolean; onOpen: () => void }) {
  const locale = useLocale();
  return (
    <button
      type="button"
      className="m-ws-chip"
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-label={text(locale, `Workspace: ${name}. Change`, `Arbeitsbereich: ${name}. Wechseln`)}
      data-testid="m-workspace-chip"
      onClick={onOpen}
    >
      <span className={`m-ws-initials${all ? " m-ws-initials-all" : ""}`} aria-hidden="true">
        {all ? <Icon name="stack" size={14} /> : workspaceInitials(name)}
      </span>
      <span className="m-ws-text">
        <span className="m-ws-eyebrow">{text(locale, "Workspace", "Arbeitsbereich")}</span>
        <span className="m-ws-name">{name}</span>
      </span>
      <Icon name="chevronDown" size={16} />
    </button>
  );
}

function optionDetail(locale: Locale, item: WorkspaceRef): string {
  if (item.private) return text(locale, "Private · only you", "Privat · nur du");
  return item.isDefault ? text(locale, "Default", "Standard") : "";
}

function WorkspaceList({ workspace, workspaces, onChoose }: Pick<Props, "workspace" | "workspaces"> & { onChoose: (id: string) => void }) {
  const locale = useLocale();
  const count = workspaces.length;
  return (
    <>
      <p className="m-sheet-hint">
        {text(locale, "Shows the chats, runs and Work items of one Workspace, or of all of yours.",
          "Zeigt die Chats, Runs und Work Items eines Arbeitsbereichs oder aller deiner Arbeitsbereiche.")}
      </p>
      <ul className="m-choice-list" role="listbox" aria-label={text(locale, "Workspaces", "Arbeitsbereiche")}>
        <WorkspaceOption
          label={allWorkspacesText(locale)}
          detail={text(locale, `${count} ${count === 1 ? "workspace" : "workspaces"}`, `${count} ${count === 1 ? "Arbeitsbereich" : "Arbeitsbereiche"}`)}
          selected={workspace === ALL_WORKSPACES}
          onChoose={() => onChoose(ALL_WORKSPACES)}
        />
        {workspaces.map((item) => (
          <WorkspaceOption
            key={item.id}
            label={item.name}
            initials={workspaceInitials(item.name)}
            detail={optionDetail(locale, item)}
            selected={workspace === item.id}
            onChoose={() => onChoose(item.id)}
          />
        ))}
      </ul>
    </>
  );
}

function WorkspaceOption({
  label,
  initials,
  detail,
  selected,
  onChoose,
}: {
  label: string;
  initials?: string;
  detail: string;
  selected: boolean;
  onChoose: () => void;
}) {
  return (
    <li>
      <button type="button" role="option" aria-selected={selected} className="m-choice" onClick={onChoose}>
        <span className={`m-ws-initials m-ws-initials-lg${initials ? "" : " m-ws-initials-all"}`} aria-hidden="true">
          {initials ?? <Icon name="stack" size={18} />}
        </span>
        <span className="m-choice-text">
          <b>{label}</b>
          {detail && <span>{detail}</span>}
        </span>
        {selected && <Icon name="check" size={20} className="m-choice-check" />}
      </button>
    </li>
  );
}
