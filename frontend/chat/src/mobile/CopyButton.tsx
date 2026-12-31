import { useState } from "react";

/** Copies a command or code and says whether it worked; without a clipboard the text stays selectable. */
export function CopyButton({ value, label }: { value: string; label: string }) {
  const [result, setResult] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setResult("Copied");
    } catch {
      setResult("Not copied: select the text");
    }
  };
  return (
    <button type="button" className="m-secondary" aria-live="polite" onClick={() => void copy()}>
      {result || label}
    </button>
  );
}
