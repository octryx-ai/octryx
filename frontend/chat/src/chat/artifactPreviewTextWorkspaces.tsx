// Inline previews of text and generated HTML artifacts, each loaded on open.
import { useEffect, useMemo, useState } from "react";
import type { ToolArtifact } from "../chatThreadTypes";
import { artifactOpenUrl, officePreviewUrl } from "./artifactPreviewUtils";

type PreviewSetters = {
  setContent: (content: string) => void;
  setError: (error: string) => void;
  setLoading: (loading: boolean) => void;
};

// Starts one preview request and returns its cleanup; an answer that arrives after the cleanup is dropped.
function loadPreview(
  href: string,
  fallbackError: string,
  { setContent, setError, setLoading }: PreviewSetters,
) {
  let cancelled = false;
  setLoading(true);
  setContent("");
  setError("");
  fetch(href, { credentials: "same-origin" })
    .then(async (response) => {
      if (!response.ok) {
        throw new Error(`Preview failed (${response.status})`);
      }
      return response.text();
    })
    .then((payload) => {
      if (!cancelled) {
        setContent(payload);
        setLoading(false);
      }
    })
    .catch((reason) => {
      if (!cancelled) {
        setError(reason instanceof Error ? reason.message : fallbackError);
        setLoading(false);
      }
    });
  return () => {
    cancelled = true;
  };
}

function PreviewEmpty({ title, copy }: { title: string; copy: string }) {
  return (
    <div className="artifact-preview__empty">
      <div className="artifact-preview__empty-title">{title}</div>
      <div className="artifact-preview__empty-copy">{copy}</div>
    </div>
  );
}

export function TextWorkspace({ artifact }: { artifact: ToolArtifact }) {
  const [content, setContent] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(
    () =>
      loadPreview(artifactOpenUrl(artifact), "Failed to load text preview", {
        setContent,
        setError,
        setLoading,
      }),
    [artifact],
  );

  if (loading) {
    return (
      <PreviewEmpty
        title="Loading text preview"
        copy="Fetching artifact contents…"
      />
    );
  }
  if (error) {
    return <PreviewEmpty title="Text preview unavailable" copy={error} />;
  }
  return (
    <section className="artifact-preview__body">
      <div className="artifact-preview__panel">
        <div className="artifact-preview__panel-title">Artifact contents</div>
        <div className="artifact-preview__panel-copy">
          Inline text rendering for workspace artifacts.
        </div>
        <pre className="artifact-preview__pre artifact-preview__pre--text">
          {content || "(empty file)"}
        </pre>
      </div>
    </section>
  );
}

export function HtmlWorkspace({ artifact }: { artifact: ToolArtifact }) {
  const [html, setHtml] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const htmlPreviewHref = useMemo(() => officePreviewUrl(artifact), [artifact]);

  useEffect(
    () =>
      loadPreview(htmlPreviewHref, "Failed to load HTML preview", {
        setContent: setHtml,
        setError,
        setLoading,
      }),
    [htmlPreviewHref],
  );

  if (loading) {
    return (
      <PreviewEmpty
        title="Loading HTML preview"
        copy="Rendering the generated HTML artifact…"
      />
    );
  }
  if (error) {
    return <PreviewEmpty title="HTML preview unavailable" copy={error} />;
  }
  return (
    <section className="artifact-preview__body artifact-preview__body--html">
      <div className="artifact-preview__panel artifact-preview__panel--html">
        <iframe
          className="artifact-preview__frame artifact-preview__frame--html"
          srcDoc={html}
          title={artifact.name}
          // Generated HTML: an opaque origin, never the platform's (no allow-same-origin).
          sandbox="allow-scripts"
        />
      </div>
    </section>
  );
}
