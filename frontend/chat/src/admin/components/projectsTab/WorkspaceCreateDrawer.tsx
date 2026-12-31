import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { StandardForm, type FormSpec, type FormValues } from "../../../foundry/StandardForm";
import { SidePanel, trappedIndex } from "../../../layout/SidePanel";

// "Create workspace" in the side panel over the dimmed list (design system: forms only in the side panel). The panel
// stays open and busy until the list shows the new Workspace, so nobody creates it twice. A draft is never lost
// silently: closing the panel or leaving the page asks first.

type WorkspaceCreateDrawerProps = {
  name: string;
  description: string;
  error: string | null;
  creating: boolean;
  setName: (value: string) => void;
  setDescription: (value: string) => void;
  onSubmit: (event: FormEvent) => void | Promise<void>;
  onClose: () => void;
};

const workspaceForm = (locale: Locale): FormSpec => ({
  title: t(locale, "Workspace details", "Details zum Arbeitsbereich"),
  cancelLabel: t(locale, "Cancel", "Abbrechen"),
  submitLabel: t(locale, "Create workspace", "Arbeitsbereich erstellen"),
  fields: [
    { kind: "text", id: "name", label: "Name", required: true, placeholder: t(locale, "e.g. Project team", "z. B. Projektteam") },
    {
      kind: "text", id: "description", label: t(locale, "Description", "Beschreibung"), multiline: true,
      placeholder: t(locale, "Who uses this workspace and for what", "Wer nutzt diesen Arbeitsbereich und wofür?"),
    },
  ],
});

function useLeaveGuard(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return undefined;
    const guard = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);
}

// While the confirmation is open, Tab cycles through its buttons only. Listens in the capture phase, so the panel's
// own trap (which spans the whole sheet) never sees the key. Focus returns after the form stopped being inert:
// an inert field cannot take focus.
function useConfirmFocus(open: boolean) {
  const confirmRef = useRef<HTMLDivElement | null>(null);
  const returnTo = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!open) {
      returnTo.current?.focus?.();
      returnTo.current = null;
      return undefined;
    }
    const onTab = (event: KeyboardEvent) => {
      if (event.key !== "Tab") return;
      event.preventDefault();
      event.stopPropagation();
      const buttons = Array.from(confirmRef.current?.querySelectorAll<HTMLElement>("button:not([disabled])") ?? []);
      const index = buttons.indexOf(document.activeElement as HTMLElement);
      buttons[trappedIndex(buttons.length, index, event.shiftKey)]?.focus();
    };
    document.addEventListener("keydown", onTab, true);
    return () => document.removeEventListener("keydown", onTab, true);
  }, [open]);
  return { confirmRef, returnTo };
}

function changeDraft({ name, description, setName, setDescription }: Pick<
  WorkspaceCreateDrawerProps, "name" | "description" | "setName" | "setDescription"
>) {
  return (values: FormValues) => {
    if (typeof values.name === "string" && values.name !== name) setName(values.name);
    if (typeof values.description === "string" && values.description !== description) setDescription(values.description);
  };
}

export function WorkspaceCreateDrawer({
  name,
  description,
  error,
  creating,
  setName,
  setDescription,
  onSubmit,
  onClose,
}: WorkspaceCreateDrawerProps) {
  const locale = useLocale();
  const spec = workspaceForm(locale);
  const [confirming, setConfirming] = useState(false);
  // StandardForm hands over values; the parent's handler takes the form event, caught here on its way down.
  const submitEvent = useRef<FormEvent | null>(null);
  const asking = confirming && !creating;
  const { confirmRef, returnTo } = useConfirmFocus(asking);
  const dirty = name !== "" || description !== "";
  useLeaveGuard(dirty);

  const change = changeDraft({ name, description, setName, setDescription });
  const submit = async () => {
    if (submitEvent.current) await onSubmit(submitEvent.current);
  };
  const requestClose = () => {
    if (creating || asking) return;
    if (!dirty) {
      onClose();
      return;
    }
    returnTo.current = document.activeElement as HTMLElement | null;
    setConfirming(true);
  };
  const keepEditing = () => setConfirming(false);
  const discard = () => {
    setName("");
    setDescription("");
    onClose();
  };

  return (
    <SidePanel title={spec.submitLabel} onClose={requestClose} testId="workspace-create-panel">
      {/* React 18 has no inert prop: the empty string sets the attribute, a boolean would be dropped. */}
      <div {...(asking ? { inert: "" } : {})} onSubmitCapture={(event) => { submitEvent.current = event; }}>
        <StandardForm spec={spec} values={{ name, description }} onChange={change} onSubmit={submit}
          onCancel={requestClose} pending={creating} error={error ?? undefined} />
      </div>
      {asking ? (
        <div ref={confirmRef} data-testid="workspace-discard-confirm">
          <ConfirmDialog title={t(locale, "Discard this draft?", "Entwurf verwerfen?")}
            confirmLabel={t(locale, "Discard draft", "Entwurf verwerfen")} onConfirm={discard} onCancel={keepEditing}>
            <p>{t(locale, "The workspace has not been created. Cancel to keep editing.",
              "Der Arbeitsbereich wurde noch nicht erstellt. Mit Abbrechen kannst du ihn weiter bearbeiten.")}</p>
          </ConfirmDialog>
        </div>
      ) : null}
    </SidePanel>
  );
}
