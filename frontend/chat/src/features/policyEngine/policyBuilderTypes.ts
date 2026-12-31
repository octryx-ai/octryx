export type OutcomeKind = "block" | "mask" | "reroute" | "mask_reroute";

export type BuilderModel = {
  id: string; name: string; description: string; template: string; actions: string[];
  who: { mode: "everyone" | "users" | "roles" | "groups"; items: string[]; except_admins: boolean; session_profile: string; session_client: string };
  what: {
    families: string[]; tools: string[]; writes_only: boolean; reads_logs: boolean; models: string[]; model_mode: "except" | "only";
    remote_class_below: string; programs: string[]; prefixes: string[]; arguments: string[]; option_values: string[];
    unparseable: boolean; paths: string[]; client_tools: string[];
  };
  where: { workspaces: string[]; classification_at_least: string; classification_is: string[]; unclassified: boolean; connections: string[] };
  conditions: { unless_option_values: string[]; admission_unverified: boolean; seat_mode: string; governed_required: boolean; route: string };
  content: { detectors: string[]; sticky: boolean; incomplete: boolean };
  outcome: { kind: OutcomeKind; reroute_to: string; mask_style: string; approved_except: boolean };
};
