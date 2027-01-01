import { createContext, type ComponentType } from "react";
import type { ProjectOption } from "../../chatOptionTypes";
import type { ChatState } from "../../types";
import type { AdminTab } from "../governance/adminPanelTypes.governance";
import type { AdminExternalNavEntry } from "./AdminExternalNav";
import type { AdminAreaKey } from "./adminPanelAreas";

export type AdminPanelProps = {
  area?: AdminAreaKey;
  onClose?: () => void;
  branding?: ChatState["branding"];
  initialTab?: AdminTab;
  // Changes with every navigation, so asking for the same `initialTab` again opens it again.
  visit?: number;
  projects: ProjectOption[];
  currentUserId?: string;
  isAdmin?: boolean;
  // Opens a page that lives in another area; same-area pages switch locally.
  onOpenAdminTab?: (tab: AdminTab) => void;
  onApprovalStateChanged?: (sessionId?: string | null) => void;
  externalNav?: AdminExternalNavEntry[];
};

// The admin panel the app is composed with (main.tsx); the app shell renders it without knowing the admin area.
export const AdminPanelContext = createContext<ComponentType<AdminPanelProps> | null>(null);
