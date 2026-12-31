import { createContext } from "react";

/** The Workspace of the chat or run on screen; the remedy applies there. */
export const RemedyWorkspaceContext = createContext<string | null>(null);
