import { UiModules } from "./features/extensions/UiModules";
import React from "react";
import ReactDOM from "react-dom/client";
import { AppContainer as App } from "./AppContainer";
import { startStartupRequests } from "./chat/startupRequests";
import { AdminPanelContext } from "./features/navigation/adminPanelContract";
import { initLocale } from "./i18n/index";
import { installStaleBuildReload } from "./staleBuild";
import "./styles.css";

// The admin area is its own chunk, loaded when one of its pages opens.
const AdminPanel = React.lazy(async () => {
  const module = await import("./admin/AdminPanelContainer");
  return { default: module.AdminPanelContainer };
});

initLocale();
installStaleBuildReload();
startStartupRequests();

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <AdminPanelContext.Provider value={AdminPanel}>
      <UiModules><App /></UiModules>
    </AdminPanelContext.Provider>
  </React.StrictMode>,
);
