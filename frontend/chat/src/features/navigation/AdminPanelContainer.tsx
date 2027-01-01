import { useContext } from "react";
import { AdminPanelContext, type AdminPanelProps } from "./adminPanelContract";

// The composed admin panel. It loads on first use, so render it inside a Suspense boundary.
export function AdminPanelContainer(props: AdminPanelProps) {
  const AdminPanel = useContext(AdminPanelContext);
  if (!AdminPanel) throw new Error("No admin panel is composed into the app: provide AdminPanelContext.");
  return <AdminPanel {...props} />;
}
