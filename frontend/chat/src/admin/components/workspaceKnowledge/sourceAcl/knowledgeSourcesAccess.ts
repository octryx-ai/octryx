// Presentation only, every call keeps the server's check: the source-permissions switch GET is platform-admin only, so the switch is hidden for everyone else.
import { text, type Locale } from "../../../../i18n/index";

export type KnowledgeSourcesAccess = {
  workspaceVisibility: boolean;
  aclSwitch: boolean;
  aclNotice: "link" | "ask";
};

export function knowledgeSourcesAccess(isPlatformAdmin: boolean): KnowledgeSourcesAccess {
  return { workspaceVisibility: isPlatformAdmin, aclSwitch: isPlatformAdmin, aclNotice: isPlatformAdmin ? "link" : "ask" };
}

export const aclNoticeAsk = (locale: Locale) => text(locale, "Ask a platform admin to enforce source permissions in this Workspace.",
  "Bitten Sie einen Plattform-Admin, Quellberechtigungen in diesem Workspace durchzusetzen.");
