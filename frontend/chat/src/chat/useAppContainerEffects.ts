import { useEffect } from "react";
import type { Dispatch, SetStateAction } from "react";

type UseAppContainerEffectsArgs = {
  selectedSessionId: string | null;
  chatTheme: "dark" | "light";
  chatThemeStorageKey: string;
  setStatsOpen: Dispatch<SetStateAction<boolean>>;
};

export function useAppContainerEffects({
  selectedSessionId,
  chatTheme,
  chatThemeStorageKey,
  setStatsOpen,
}: UseAppContainerEffectsArgs) {
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", chatTheme);
    window.localStorage.setItem(chatThemeStorageKey, chatTheme);
  }, [chatTheme, chatThemeStorageKey]);

  useEffect(() => {
    setStatsOpen(false);
  }, [selectedSessionId, setStatsOpen]);
}
