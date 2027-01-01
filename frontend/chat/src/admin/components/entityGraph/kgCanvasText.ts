import type { AriaLabelConfig } from "@xyflow/react";
import type { Locale } from "../../../i18n/index";

type CanvasText = { canvas: string; minimap: string; flow: Partial<AriaLabelConfig> };

// Constants: React Flow compares the label object by identity.
export const CANVAS_TEXT: Record<Locale, CanvasText> = {
  en: {
    canvas: "Knowledge graph. Tab to an entity, Enter selects it, E loads its neighbourhood, Escape clears, plus and minus zoom, 0 fits, arrow keys pan.",
    minimap: "Overview of the graph",
    flow: {
      "node.a11yDescription.default": "Press Enter or Space to show the details, E to load the neighbourhood.",
      "node.a11yDescription.keyboardDisabled": "Press Enter or Space to show the details, E to load the neighbourhood.",
      "edge.a11yDescription.default": "A relationship between two entities.",
      "controls.ariaLabel": "Graph controls",
      "controls.zoomIn.ariaLabel": "Zoom in",
      "controls.zoomOut.ariaLabel": "Zoom out",
      "controls.fitView.ariaLabel": "Fit the graph to the view",
    },
  },
  de: {
    canvas: "Wissensgraph. Tab wechselt zu einer Entität, Enter wählt sie aus, E lädt ihre Umgebung, Escape hebt die Auswahl auf, Plus und Minus zoomen, 0 passt die Ansicht ein, Pfeiltasten verschieben.",
    minimap: "Übersicht des Graphen",
    flow: {
      "node.a11yDescription.default": "Enter oder Leertaste zeigt die Details, E lädt die Umgebung.",
      "node.a11yDescription.keyboardDisabled": "Enter oder Leertaste zeigt die Details, E lädt die Umgebung.",
      "edge.a11yDescription.default": "Eine Beziehung zwischen zwei Entitäten.",
      "controls.ariaLabel": "Steuerung des Graphen",
      "controls.zoomIn.ariaLabel": "Vergrößern",
      "controls.zoomOut.ariaLabel": "Verkleinern",
      "controls.fitView.ariaLabel": "Graph in die Ansicht einpassen",
    },
  },
};
