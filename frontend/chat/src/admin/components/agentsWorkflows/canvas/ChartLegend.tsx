// What the chart's colours and marks mean, as the chart's two toolbars show it.
import { say } from "./canvasText";

export function LegendKeys() {
  return (
    <>
      <i className="aw-pcanvas__key aw-pcanvas__key--agent" />{say("Agent", "Agent")}
      <i className="aw-pcanvas__key aw-pcanvas__key--action" />{say("Platform", "Plattform")}
      <i className="aw-pcanvas__key aw-pcanvas__key--person" />{say("Person", "Person")}
      <i className="aw-pcanvas__key aw-pcanvas__key--check" />{say("Check", "Prüfung")}
      <span className="aw-pbadge aw-pbadge--loop">{say("↻ goes back", "↻ geht zurück")}</span>
    </>
  );
}
