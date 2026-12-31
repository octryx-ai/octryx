import type { Components } from "react-markdown";

import { WORKFLOW_RUNS_PATH } from "../workflowRun/workflowRunRequests";

// Model text over fetched pages or tickets can carry an injected image whose address carries data out on view: an
// image is its alt text and address, except the platform's own assets where a surface allows them.
export type MarkdownImages = "link" | "same-origin";

// Read-only, never-redirecting asset routes (chat_artifacts, chat_artifact_image, run screens, device job files) with
// only their own query: any other same-origin GET would run with the viewer's cookies.
const SEGMENT = "[^/%]+(?:%(?!2[fF]|5[cC])[0-9a-fA-F]{2}[^/%]*)*";
const ASSET_ROUTES: { path: RegExp; query: readonly string[] }[] = [
  { path: /^\/chat\/api\/artifact$/, query: ["path"] },
  { path: /^\/chat\/api\/artifact-image$/, query: ["path", "scale"] },
  { path: new RegExp(`^${WORKFLOW_RUNS_PATH}/${SEGMENT}/screens/${SEGMENT}$`), query: [] },
  { path: new RegExp(`^/api/v1/device-jobs/${SEGMENT}/files/${SEGMENT}/content$`), query: [] },
];

export function sameOriginAsset(src: string, origin: string | undefined = globalThis.location?.origin): boolean {
  if (!origin || !src || src.startsWith("//")) return false;
  let url: URL;
  try {
    url = new URL(src, origin);
  } catch {
    return false;
  }
  if (url.origin !== origin || (url.protocol !== "https:" && url.protocol !== "http:") || url.username) return false;
  const route = ASSET_ROUTES.find((candidate) => candidate.path.test(url.pathname));
  if (!route) return false;
  return Array.from(url.searchParams.keys()).every((key) => route.query.includes(key));
}

const imageAsLink: Components["img"] = ({ src, alt }) => {
  const address = typeof src === "string" ? src : "";
  return (
    <a href={address || undefined} target="_blank" rel="noopener noreferrer" data-testid="markdown-image-link">
      {alt ? `${alt} (${address})` : address}
    </a>
  );
};

const sameOriginImage: Components["img"] = (props) => {
  const address = typeof props.src === "string" ? props.src : "";
  if (!sameOriginAsset(address)) return imageAsLink(props);
  return <img src={address} alt={props.alt ?? ""} loading="lazy" />;
};

export function markdownImage(images: MarkdownImages): Components["img"] {
  return images === "same-origin" ? sameOriginImage : imageAsLink;
}
