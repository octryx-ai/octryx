// What React Flow says to a screen reader about the chart, in the chosen language and only what this canvas can do.
import { say } from "./canvasText";

const directionWord = (direction: string): string => {
  if (direction === "left") return say("left", "nach links");
  if (direction === "right") return say("right", "nach rechts");
  if (direction === "up") return say("up", "nach oben");
  return say("down", "nach unten");
};

export function canvasAria(movable: boolean) {
  const select = say("Press Enter or Space to select this box and open its settings, Escape to clear the selection.",
    "Mit Enter oder Leertaste wählen Sie diese Box und öffnen ihre Einstellungen, mit Escape heben Sie die Auswahl auf.");
  const move = say("The arrow keys move a selected box.", "Die Pfeiltasten verschieben eine gewählte Box.");
  const described = movable ? `${select} ${move}` : select;
  return {
    "node.a11yDescription.default": described,
    "node.a11yDescription.keyboardDisabled": described,
    "node.a11yDescription.ariaLiveMessage": ({ direction, x, y }: { direction: string; x: number; y: number }) =>
      say(`Moved the box ${directionWord(direction)}. New position: ${x}, ${y}.`,
        `Box ${directionWord(direction)} verschoben. Neue Position: ${x}, ${y}.`),
    "edge.a11yDescription.default": say("An arrow to the next box.", "Ein Pfeil zur nächsten Box."),
    "minimap.ariaLabel": say("Overview of the workflow", "Übersicht des Workflows"),
  };
}
