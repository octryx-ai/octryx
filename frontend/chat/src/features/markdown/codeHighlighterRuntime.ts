// The syntax highlighter for code blocks, loaded on first use with its themes and the registered languages.

import type { ComponentType, ReactNode } from "react";

export type SyntaxHighlighterComponent = ComponentType<{
  language?: string;
  style?: unknown;
  customStyle?: Record<string, string | number>;
  PreTag?: keyof JSX.IntrinsicElements | ComponentType<unknown>;
  children?: ReactNode;
}>;

export type CodeHighlighterRuntime = {
  SyntaxHighlighter: SyntaxHighlighterComponent;
  oneDark: unknown;
  oneLight: unknown;
};

// The names a code fence may use for a language, with the grammar they share.
const LANGUAGES: Array<[names: string[], load: () => Promise<{ default: unknown }>]> = [
  [["bash", "shell", "sh"], () => import("react-syntax-highlighter/dist/esm/languages/prism/bash")],
  [["css"], () => import("react-syntax-highlighter/dist/esm/languages/prism/css")],
  [["diff"], () => import("react-syntax-highlighter/dist/esm/languages/prism/diff")],
  [["docker", "dockerfile"], () => import("react-syntax-highlighter/dist/esm/languages/prism/docker")],
  [["go"], () => import("react-syntax-highlighter/dist/esm/languages/prism/go")],
  [["graphql"], () => import("react-syntax-highlighter/dist/esm/languages/prism/graphql")],
  [["java"], () => import("react-syntax-highlighter/dist/esm/languages/prism/java")],
  [["javascript", "js"], () => import("react-syntax-highlighter/dist/esm/languages/prism/javascript")],
  [["jsx"], () => import("react-syntax-highlighter/dist/esm/languages/prism/jsx")],
  [["json"], () => import("react-syntax-highlighter/dist/esm/languages/prism/json")],
  [["kotlin"], () => import("react-syntax-highlighter/dist/esm/languages/prism/kotlin")],
  [["markdown", "md"], () => import("react-syntax-highlighter/dist/esm/languages/prism/markdown")],
  [["powershell", "ps1"], () => import("react-syntax-highlighter/dist/esm/languages/prism/powershell")],
  [["python", "py"], () => import("react-syntax-highlighter/dist/esm/languages/prism/python")],
  [["rust", "rs"], () => import("react-syntax-highlighter/dist/esm/languages/prism/rust")],
  [["sql"], () => import("react-syntax-highlighter/dist/esm/languages/prism/sql")],
  [["tsx"], () => import("react-syntax-highlighter/dist/esm/languages/prism/tsx")],
  [["typescript", "ts"], () => import("react-syntax-highlighter/dist/esm/languages/prism/typescript")],
  [["xml", "html", "svg"], () => import("react-syntax-highlighter/dist/esm/languages/prism/xml-doc")],
  [["yaml", "yml"], () => import("react-syntax-highlighter/dist/esm/languages/prism/yaml")],
];

async function loadRuntime(): Promise<CodeHighlighterRuntime> {
  const [highlighter, styles, grammars] = await Promise.all([
    import("react-syntax-highlighter/dist/esm/prism-light"),
    import("react-syntax-highlighter/dist/esm/styles/prism"),
    Promise.all(LANGUAGES.map(([, load]) => load())),
  ]);
  const PrismLight = highlighter.default as SyntaxHighlighterComponent & {
    registerLanguage: (name: string, grammar: unknown) => void;
  };
  LANGUAGES.forEach(([names], index) => {
    for (const name of names) PrismLight.registerLanguage(name, grammars[index].default);
  });
  return { SyntaxHighlighter: PrismLight, oneDark: styles.oneDark, oneLight: styles.oneLight };
}

let codeHighlighterRuntimePromise: Promise<CodeHighlighterRuntime> | null = null;

export function loadCodeHighlighterRuntime() {
  codeHighlighterRuntimePromise ??= loadRuntime();
  return codeHighlighterRuntimePromise;
}
