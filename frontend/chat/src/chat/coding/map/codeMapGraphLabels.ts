// The short names a code map node carries in the graph and in its jump list.
import type { ImpactNode } from "./api";
import { nodeLabel, placeLabel } from "./codeMapModel";

export function graphLabel(node: ImpactNode) {
  return node.node_type === "file" ? node.path.split("/").pop() || nodeLabel(node) : nodeLabel(node);
}

export function shortPlace(node: ImpactNode) {
  const parts = node.path.split("/");
  const file = parts.pop() || node.path;
  return node.node_type === "file" ? parts.slice(-2).join("/") : placeLabel(file, node.line_start);
}
