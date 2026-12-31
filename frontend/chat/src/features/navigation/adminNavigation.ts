import { createContext, useContext } from "react";
import type { AdminTab } from "../governance/adminPanelTypes.governance";

export type AdminNavigation = {
  openAdminTab: (tab: AdminTab) => void;
  /** Changes when the app navigates to the open page again; a page that keeps an item in the address then rereads it. */
  visit?: number;
};

export const AdminNavigationContext = createContext<AdminNavigation>({ openAdminTab: () => {} });

export function useAdminNavigation(): AdminNavigation {
  return useContext(AdminNavigationContext);
}
