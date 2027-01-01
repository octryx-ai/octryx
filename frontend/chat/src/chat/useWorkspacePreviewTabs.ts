import { useEffect, useMemo, useState, type Dispatch, type SetStateAction } from "react";

import type { WorkspaceFileEntry } from "../chatWorkspaceTypes";

type UseWorkspacePreviewTabsArgs = {
  workspaceRootPath?: string;
  files: WorkspaceFileEntry[];
};

type UseWorkspacePreviewTabsResult = {
  activePreviewEntry: WorkspaceFileEntry | null;
  activePreviewPath: string;
  openPreviewEntries: WorkspaceFileEntry[];
  openPreviewFile: (entry: WorkspaceFileEntry) => void;
  selectPreviewPath: (relativePath: string) => void;
  closePreviewPath: (relativePath: string) => void;
  closeActivePreview: () => void;
};

type PreviewTabs = {
  filesByRelativePath: Map<string, WorkspaceFileEntry>;
  activePreviewPath: string;
  setOpenPreviewPaths: Dispatch<SetStateAction<string[]>>;
  setActivePreviewPath: Dispatch<SetStateAction<string>>;
};

function isPreviewableFile(
  entry: WorkspaceFileEntry | undefined,
): entry is WorkspaceFileEntry {
  return Boolean(entry && entry.kind !== "directory" && entry.url);
}

// Keeps the tabs valid: none after a workspace change, none for a file that is gone, and one active while any is open.
function usePreviewTabUpkeep(
  workspaceRootPath: string | undefined,
  { filesByRelativePath, activePreviewPath, setOpenPreviewPaths, setActivePreviewPath }: PreviewTabs,
) {
  useEffect(() => {
    setOpenPreviewPaths([]);
    setActivePreviewPath("");
  }, [workspaceRootPath, setOpenPreviewPaths, setActivePreviewPath]);

  useEffect(() => {
    setOpenPreviewPaths((current) =>
      current.filter((relativePath) =>
        isPreviewableFile(filesByRelativePath.get(relativePath)),
      ),
    );
    setActivePreviewPath((current) =>
      isPreviewableFile(filesByRelativePath.get(current)) ? current : "",
    );
  }, [filesByRelativePath, setOpenPreviewPaths, setActivePreviewPath]);

  useEffect(() => {
    if (activePreviewPath) {
      return;
    }
    setOpenPreviewPaths((current) => {
      if (!current.length) {
        return current;
      }
      const nextActivePath = current[current.length - 1] ?? "";
      if (nextActivePath) {
        setActivePreviewPath(nextActivePath);
      }
      return current;
    });
  }, [activePreviewPath, setOpenPreviewPaths, setActivePreviewPath]);
}

function previewTabActions({
  filesByRelativePath,
  activePreviewPath,
  setOpenPreviewPaths,
  setActivePreviewPath,
}: PreviewTabs) {
  const openPreviewFile = (entry: WorkspaceFileEntry) => {
    if (!isPreviewableFile(entry)) {
      return;
    }
    setOpenPreviewPaths((current) =>
      current.includes(entry.relativePath)
        ? current
        : [...current, entry.relativePath],
    );
    setActivePreviewPath(entry.relativePath);
  };

  const selectPreviewPath = (relativePath: string) => {
    if (!isPreviewableFile(filesByRelativePath.get(relativePath))) {
      return;
    }
    setActivePreviewPath(relativePath);
  };

  const closePreviewPath = (relativePath: string) => {
    setOpenPreviewPaths((current) => {
      const next = current.filter((path) => path !== relativePath);
      setActivePreviewPath((currentActivePath) =>
        currentActivePath === relativePath
          ? neighbourOf(current.indexOf(relativePath), next)
          : currentActivePath,
      );
      return next;
    });
  };

  const closeActivePreview = () => {
    if (!activePreviewPath) {
      return;
    }
    closePreviewPath(activePreviewPath);
  };

  return { openPreviewFile, selectPreviewPath, closePreviewPath, closeActivePreview };
}

/** The tab that takes over when the one at `closingIndex` closes. */
function neighbourOf(closingIndex: number, remaining: string[]) {
  return (
    remaining[Math.min(closingIndex, remaining.length - 1)] ??
    remaining[remaining.length - 1] ??
    ""
  );
}

export function useWorkspacePreviewTabs({
  workspaceRootPath,
  files,
}: UseWorkspacePreviewTabsArgs): UseWorkspacePreviewTabsResult {
  const [openPreviewPaths, setOpenPreviewPaths] = useState<string[]>([]);
  const [activePreviewPath, setActivePreviewPath] = useState("");

  const filesByRelativePath = useMemo(
    () => new Map(files.map((entry) => [entry.relativePath, entry])),
    [files],
  );
  const tabs = {
    filesByRelativePath,
    activePreviewPath,
    setOpenPreviewPaths,
    setActivePreviewPath,
  };

  usePreviewTabUpkeep(workspaceRootPath, tabs);

  const openPreviewEntries = useMemo(
    () =>
      openPreviewPaths
        .map((relativePath) => filesByRelativePath.get(relativePath))
        .filter(isPreviewableFile),
    [filesByRelativePath, openPreviewPaths],
  );

  const activePreviewEntry = useMemo(
    () => filesByRelativePath.get(activePreviewPath) ?? null,
    [activePreviewPath, filesByRelativePath],
  );

  return {
    activePreviewEntry,
    activePreviewPath,
    openPreviewEntries,
    ...previewTabActions(tabs),
  };
}
