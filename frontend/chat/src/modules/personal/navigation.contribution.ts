import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "personal.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "personal.profile", area: "personal", params: { tab: "profile" }, label: { en: "My profile", de: "Mein Profil" },
      keywords: { en: ["account", "linked accounts", "settings"], de: ["Konto", "verknüpfte Konten", "Einstellungen"] } },
    { id: "personal.devices", area: "personal", params: { tab: "devices" }, label: { en: "My devices", de: "Meine Geräte" },
      keywords: { en: ["computer", "phone", "settings"], de: ["Computer", "Telefon", "Einstellungen"] } },
    { id: "personal.notifications", area: "personal", params: { tab: "notifications" },
      label: { en: "My notifications", de: "Meine Benachrichtigungen" },
      keywords: { en: ["alerts", "settings"], de: ["Hinweise", "Einstellungen"] } },
  ],
};
