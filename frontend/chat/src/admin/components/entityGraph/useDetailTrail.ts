import { useEffect, useState } from "react";

type Step = { id: string; name: string };
type Trail = { at: string; steps: Step[] };

const EMPTY: Trail = { at: "", steps: [] };
const MAX_STEPS = 20;

/** The entities followed from one detail pane to the next; a selection made anywhere else starts afresh. */
export function useDetailTrail(selectedId: string, selectedName: string, onSelect: (id: string) => void) {
  const [trail, setTrail] = useState<Trail>(EMPTY);
  useEffect(() => { setTrail((held) => (held.at === selectedId ? held : EMPTY)); }, [selectedId]);
  const steps = selectedId && trail.at === selectedId ? trail.steps : [];
  const previous = steps.length ? steps[steps.length - 1] : null;

  const follow = (id: string) => {
    if (id === selectedId) return;
    setTrail({ at: id, steps: [...steps, { id: selectedId, name: selectedName }].slice(-MAX_STEPS) });
    onSelect(id);
  };
  const back = () => {
    if (!previous) return;
    setTrail({ at: previous.id, steps: steps.slice(0, -1) });
    onSelect(previous.id);
  };
  return { previous, follow, back };
}
