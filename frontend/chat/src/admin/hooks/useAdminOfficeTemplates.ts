import { useRef, useState } from "react";
import type { AdminOfficeTemplateEntry } from "../types/adminPanelTypes.runtimeCorp";

type UseAdminOfficeTemplatesArgs = {
  sanitizeTemplateKey: (value: string) => string;
};

function newTemplateDraft(position: number): AdminOfficeTemplateEntry {
  return {
    key: `template-${position}`,
    name: "",
    doc_type: "pptx",
    path: "",
    description: "",
    is_default: false,
  };
}

/** The drafts with one patched; a new default takes the flag from the others of its document type. */
function patchTemplateDrafts(
  current: AdminOfficeTemplateEntry[],
  index: number,
  patch: Partial<AdminOfficeTemplateEntry>,
  sanitizeTemplateKey: (value: string) => string,
): AdminOfficeTemplateEntry[] {
  return current.map((item, itemIndex) => {
    if (itemIndex !== index) {
      if (!patch.is_default || item.doc_type !== current[index]?.doc_type) {
        return item;
      }
      return { ...item, is_default: false };
    }
    const next = { ...item, ...patch };
    if (patch.key != null) {
      next.key = sanitizeTemplateKey(String(patch.key));
    }
    return next;
  });
}

async function uploadErrorDetail(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: string };
    return payload.detail || response.statusText;
  } catch {
    // Keep status text fallback.
    return response.statusText;
  }
}

async function uploadTemplateFile(
  form: FormData,
): Promise<AdminOfficeTemplateEntry> {
  const response = await fetch(
    "/admin/chat/api/panel/office-templates/upload",
    {
      method: "POST",
      credentials: "same-origin",
      body: form,
    },
  );
  if (!response.ok) {
    const detail = await uploadErrorDetail(response);
    throw new Error(detail || "Template upload failed");
  }
  const payload = (await response.json()) as {
    template: AdminOfficeTemplateEntry;
  };
  return payload.template;
}

export function useAdminOfficeTemplates({
  sanitizeTemplateKey,
}: UseAdminOfficeTemplatesArgs) {
  const [runtimeOfficeTemplatesDraft, setRuntimeOfficeTemplatesDraft] =
    useState<AdminOfficeTemplateEntry[]>([]);
  const [runtimeOfficeTemplateUploadBusy, setRuntimeOfficeTemplateUploadBusy] =
    useState(false);
  const officeTemplateFileInputRef = useRef<HTMLInputElement | null>(null);

  const handleAddOfficeTemplateDraft = () => {
    setRuntimeOfficeTemplatesDraft((current) => [
      ...current,
      newTemplateDraft(current.length + 1),
    ]);
  };

  const handlePatchOfficeTemplateDraft = (
    index: number,
    patch: Partial<AdminOfficeTemplateEntry>,
  ) => {
    setRuntimeOfficeTemplatesDraft((current) =>
      patchTemplateDrafts(current, index, patch, sanitizeTemplateKey),
    );
  };

  const handleRemoveOfficeTemplateDraft = (index: number) => {
    setRuntimeOfficeTemplatesDraft((current) =>
      current.filter((_, itemIndex) => itemIndex !== index),
    );
  };

  const handleUploadOfficeTemplate = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    setRuntimeOfficeTemplateUploadBusy(true);
    try {
      const template = await uploadTemplateFile(form);
      setRuntimeOfficeTemplatesDraft((current) => [...current, template]);
    } finally {
      setRuntimeOfficeTemplateUploadBusy(false);
      if (officeTemplateFileInputRef.current) {
        officeTemplateFileInputRef.current.value = "";
      }
    }
  };

  return {
    handleAddOfficeTemplateDraft,
    handlePatchOfficeTemplateDraft,
    handleRemoveOfficeTemplateDraft,
    handleUploadOfficeTemplate,
    officeTemplateFileInputRef,
    runtimeOfficeTemplateUploadBusy,
    runtimeOfficeTemplatesDraft,
    setRuntimeOfficeTemplatesDraft,
  };
}
