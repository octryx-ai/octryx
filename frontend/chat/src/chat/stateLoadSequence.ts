// Latest wins: a late "New chat" answer reset the selected thread after a send, so superseded answers are dropped.

export type StateLoadSequence = {
  latest: number;
  // The running load the user asked for (0: none), as opposed to a background refresh.
  opening: number;
};

export function createStateLoadSequence(): StateLoadSequence {
  return { latest: 0, opening: 0 };
}

export function beginStateLoad(sequence: StateLoadSequence, opensChat = false): number {
  sequence.latest += 1;
  if (opensChat) sequence.opening = sequence.latest;
  return sequence.latest;
}

export function endStateLoad(sequence: StateLoadSequence, ticket: number) {
  if (sequence.opening === ticket) sequence.opening = 0;
}

/** True while a load the user asked for runs and nothing newer has replaced it. */
export function isOpeningChat(sequence: StateLoadSequence): boolean {
  return sequence.opening !== 0 && sequence.opening === sequence.latest;
}

export function supersedeStateLoads(sequence: StateLoadSequence) {
  sequence.latest += 1;
}

export function isLatestStateLoad(sequence: StateLoadSequence, ticket: number): boolean {
  return ticket === sequence.latest;
}
