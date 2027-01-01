import type { ComponentType, ReactNode } from "react";

export type Scope = "workspace" | "global";
export type ViewContext = {
  workspaceId: string | null;
  capabilities: readonly string[];
  surface: "desktop" | "phone";
};
export type Contribution<P> = {
  id: string;
  version: 1;
  slot: string;
  scope: Scope | "both";
  requires: readonly string[];
  View: ComponentType<P & { context: ViewContext }>;
};
export type Slot<P> = {
  name: string;
  // The host determines the minimum access independently of module metadata.
  requires: readonly string[];
  scope: Scope | "both";
  contributions: readonly Contribution<P>[];
};
export type Column<Row> = {
  id: string;
  label: string;
  align?: "left" | "right";
  cell: (row: Row) => ReactNode;
};
export type ListSpec<Row> = {
  title: string;
  empty: string;
  keyOf: (row: Row) => string;
  columns: readonly Column<Row>[];
  searchText?: (row: Row) => string;
  searchLabel?: string;
  focusSearchOnMount?: boolean;
};
export type StandardListProps<Row> = {
  spec: ListSpec<Row>;
  rows: readonly Row[];
  loading?: boolean;
  error?: string;
  onRetry?: () => void;
};
