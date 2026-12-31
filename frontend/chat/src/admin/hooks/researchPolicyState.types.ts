// The research policies tab's state: its values and their setters, shared by the state hook and its sub-hooks.
import type { Dispatch, SetStateAction } from "react";
import type {
  ResearchPolicyListPayload,
  WorkspaceResearchPolicyPayload,
} from "../types/researchPolicyTypes";

type Setter<T> = Dispatch<SetStateAction<T>>;

export type ResearchPolicyState = {
  payload: ResearchPolicyListPayload;
  setPayload: Setter<ResearchPolicyListPayload>;
  workspacePolicy: WorkspaceResearchPolicyPayload | null;
  setWorkspacePolicy: Setter<WorkspaceResearchPolicyPayload | null>;
  selectedProfileId: string;
  setSelectedProfileId: Setter<string>;
  selectedVersionId: string;
  setSelectedVersionId: Setter<string>;
  editingProfileId: string;
  setEditingProfileId: Setter<string>;
  selectedProjectId: string;
  setSelectedProjectId: (workspaceId: string) => void;
  specDraft: string;
  setSpecDraft: Setter<string>;
  newProfileKey: string;
  setNewProfileKey: Setter<string>;
  newProfileName: string;
  setNewProfileName: Setter<string>;
  newVersionNotes: string;
  setNewVersionNotes: Setter<string>;
  createAsPublished: boolean;
  setCreateAsPublished: Setter<boolean>;
  showCreateProfile: boolean;
  setShowCreateProfile: Setter<boolean>;
  loading: boolean;
  setLoading: Setter<boolean>;
  saving: boolean;
  setSaving: Setter<boolean>;
  error: string | null;
  setError: Setter<string | null>;
  notice: string | null;
  setNotice: Setter<string | null>;
};
