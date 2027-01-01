/** A load that failed: what is missing and, unless a retry cannot help (a refusal), the way to try again. */
export function LoadProblem({ text, onRetry }: { text: string; onRetry?: () => unknown }) {
  return (
    <div className="m-banner m-banner-problem m-load-problem">
      <p role="alert">{text}</p>
      {onRetry && (
        <button type="button" className="m-secondary" onClick={() => void onRetry()}>
          Try again
        </button>
      )}
    </div>
  );
}
