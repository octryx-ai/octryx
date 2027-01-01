const loadCanvas = () => import("./KnowledgeGraphCanvas");
let canvasModule: ReturnType<typeof loadCanvas> | null = null;
// Start the canvas import alongside the graph request and share it with the lazy component.
export function preloadGraphCanvas() {
  canvasModule ??= loadCanvas();
  return canvasModule;
}
