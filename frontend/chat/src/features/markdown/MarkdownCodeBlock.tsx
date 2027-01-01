// Code in a markdown answer: inline code, reference lists, compact technical output and highlighted blocks.

import { useContext, useEffect, useState, type ReactNode } from "react";
import { InsidePreContext } from "./insidePreContext";
import { loadCodeHighlighterRuntime, type CodeHighlighterRuntime } from "./codeHighlighterRuntime";
import {
  extractLanguage,
  extractReferenceTitle,
  isTechnicalToken,
  normalizeCodeLines,
  referenceKindLabel,
  shouldRenderCompactCode,
  shouldRenderReferenceList,
} from "./codeBlockHeuristics";

function ReferenceList({ value }: { value: string }) {
  const entries = normalizeCodeLines(value);
  return (
    <div className="message-reference-list">
      {entries.map((entry) => (
        <div key={entry} className="message-reference-item">
          <div className="message-reference-item__main">
            <div className="message-reference-item__header">
              <div className="message-reference-item__title">
                {extractReferenceTitle(entry)}
              </div>
              <span className="message-reference-item__kind" aria-hidden="true">
                {referenceKindLabel(entry)}
              </span>
            </div>
            <div className="message-reference-item__path">{entry}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

function CompactCode({ value }: { value: string }) {
  const lines = normalizeCodeLines(value);
  const isSingleToken = lines.length === 1 && isTechnicalToken(lines[0] || "");
  return (
    <div className={`message-code-inline${isSingleToken ? " message-code-inline--token" : ""}`}>
      <code className="message-code-inline__value">{lines.join("\n")}</code>
    </div>
  );
}

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };
  return (
    <button type="button" className="message-code-block__copy" onClick={() => void copyCode()}>
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function PlainTextBlock({ value }: { value: string }) {
  return (
    <div className="message-code-block message-code-block--plain">
      <div className="message-code-block__toolbar message-code-block__toolbar--plain">
        <CopyButton value={value} />
      </div>
      <pre className="message-code-block__plain-body">{value}</pre>
    </div>
  );
}

function HighlightedBlock({ value, language, theme, runtime }: {
  value: string;
  language: string;
  theme: "dark" | "light";
  runtime: CodeHighlighterRuntime | null;
}) {
  return (
    <div className="message-code-block">
      <div className="message-code-block__toolbar">
        <span className="message-code-block__language">{language}</span>
        <CopyButton value={value} />
      </div>
      {runtime ? (
        <runtime.SyntaxHighlighter
          language={language}
          style={theme === "light" ? runtime.oneLight : runtime.oneDark}
          customStyle={{
            margin: 0,
            borderRadius: "0 0 var(--ds-radius-lg) var(--ds-radius-lg)",
            fontSize: "var(--ds-text-sm)",
          }}
          PreTag="div"
        >
          {value}
        </runtime.SyntaxHighlighter>
      ) : (
        <pre className="message-code-block__fallback">{value}</pre>
      )}
    </div>
  );
}

function useCodeHighlighter(enabled: boolean) {
  const [runtime, setRuntime] = useState<CodeHighlighterRuntime | null>(null);
  useEffect(() => {
    if (!enabled) {
      return undefined;
    }
    let cancelled = false;
    void loadCodeHighlighterRuntime().then((nextRuntime) => {
      if (!cancelled) {
        setRuntime(nextRuntime);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [enabled]);
  return runtime;
}

export function CodeBlock({ inline, className, children, theme }: {
  inline?: boolean;
  className?: string;
  children?: ReactNode;
  theme: "dark" | "light";
}) {
  const insidePre = useContext(InsidePreContext);
  const isInline = inline || !insidePre;
  const runtime = useCodeHighlighter(!isInline);
  if (isInline) {
    return <code className={className}>{children}</code>;
  }
  const value = String(children ?? "").replace(/\n$/, "");
  const language = extractLanguage(className);
  if (shouldRenderReferenceList(language, value)) {
    return <ReferenceList value={value} />;
  }
  if (shouldRenderCompactCode(language, value)) {
    return <CompactCode value={value} />;
  }
  if (["text", "txt", "plaintext"].includes(language)) {
    return <PlainTextBlock value={value} />;
  }
  return <HighlightedBlock value={value} language={language} theme={theme} runtime={runtime} />;
}
