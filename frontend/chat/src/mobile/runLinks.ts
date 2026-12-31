// Where the run page and its sections lead: a chat of the run, and its Work item.
export type RunLinks = {
  onOpenChat: (sessionId: string, title: string, projectId: string) => void;
  onOpenWorkItem: (item: { id: string; key: string; title: string; state: string; projectId: string }) => void;
};
