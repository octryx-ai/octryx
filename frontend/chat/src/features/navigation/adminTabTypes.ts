import type { ReactNode } from "react";
import type { AdminTab } from "../governance/adminPanelTypes.governance";

export type AdminTabDef = {
  id: AdminTab;
  label: string;
  icon: ReactNode;
  children?: AdminTabDef[];
};

export type AdminTabGroup = {
  label: string;
  tabs: AdminTabDef[];
};
