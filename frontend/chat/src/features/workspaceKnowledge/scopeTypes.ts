export type ReleaseSectionBlock = { title: string; issue_types: string[]; labels: string[] };

export type ReleasesBlock = {
  products: Record<string, string>;
  version_name_prefixes: string[];
  sections: ReleaseSectionBlock[];
  blocker_priorities: string[];
};

export type ReleaseSyncState = {
  state: "off" | "active" | "needs_configuration";
  reason?: string;
  products?: Record<string, string>;
};

export type PageTree = { space_key: string; root_page_id: string };
