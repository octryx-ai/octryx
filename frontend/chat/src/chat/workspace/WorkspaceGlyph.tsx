export function WorkspaceGlyph({ path, className }: { path: string; className: string }) {
  return <svg className={className} viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d={path} /></svg>;
}
