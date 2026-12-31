import { BrainIcon, ExportIcon } from "../ChatShellIcons";
import type { HeaderCopy } from "./headerText";
import type { SessionPoolItem } from "./useSessionPool";
import {
  WorkspaceHeaderOverflowMenu,
  type WorkspaceHeaderMenuItem,
} from "./WorkspaceHeaderOverflowMenu";

export function buildHandOverItems(poolItem: SessionPoolItem | null): WorkspaceHeaderMenuItem[] {
  return poolItem ? [{ key: "pool", label: poolItem.label, icon: <ExportIcon />, onSelect: poolItem.onSelect, disabled: poolItem.disabled }] : [];
}

export function buildLessonsItems(lessonsItem: SessionPoolItem | null): WorkspaceHeaderMenuItem[] {
  return lessonsItem ? [{ key: "lessons", label: lessonsItem.label, icon: <BrainIcon />, onSelect: lessonsItem.onSelect,
    disabled: lessonsItem.disabled }] : [];
}

export function buildExportItems({ onExportEvidencePdf, onExportAnalysisJson, hasSelectedSession }: {
  onExportEvidencePdf: () => void;
  onExportAnalysisJson: () => void;
  hasSelectedSession: boolean;
}, copy: HeaderCopy): WorkspaceHeaderMenuItem[] {
  return [
    {
      key: "export-pdf",
      label: copy.exportPdf,
      icon: <ExportIcon />,
      onSelect: onExportEvidencePdf,
      disabled: !hasSelectedSession,
    },
    {
      key: "export-analysis",
      label: copy.exportAnalysis,
      icon: <BrainIcon />,
      onSelect: onExportAnalysisJson,
      disabled: !hasSelectedSession,
    },
  ];
}

// Desktop: Hand over and Lessons as labelled menus of their own, each only when it has an entry.
export function renderSessionMenus(handOverItems: WorkspaceHeaderMenuItem[], lessonsItems: WorkspaceHeaderMenuItem[], copy: HeaderCopy) {
  return (
    <>
      {handOverItems.length ? (
        <WorkspaceHeaderOverflowMenu
          items={handOverItems}
          trigger={{ label: copy.handOver, ariaLabel: copy.handOverChat, icon: <ExportIcon /> }}
        />
      ) : null}
      {lessonsItems.length ? (
        <WorkspaceHeaderOverflowMenu
          items={lessonsItems}
          trigger={{ label: copy.lessons, ariaLabel: copy.lessonsFromChat, icon: <BrainIcon /> }}
        />
      ) : null}
    </>
  );
}
