import { CanvasPanel } from "./CanvasPanel";
import { WorkspacePrimaryHeader, WorkspaceRenameBar } from "./WorkspacePrimaryHeader";
import { ChatWorkspaceContextNotice } from "./workspace/ChatWorkspaceContextNotice";
import { renderWorkspacePrimaryContent } from "./workspacePrimaryContentRender";

type WorkspacePrimarySectionProps = any;

export function WorkspacePrimarySection(props: WorkspacePrimarySectionProps) {
  const { selectedSession, chatState, renameOpen, showCanvas } = props;
  return (
    <section className="workspace__main">
      <WorkspacePrimaryHeader {...props} />
      <ChatWorkspaceContextNotice selectedSession={selectedSession} projects={chatState?.projects ?? []}
        fallbackWorkspaceId={chatState?.selectedProjectId} />

      {renameOpen && selectedSession ? (
        <WorkspaceRenameBar
          renameValue={props.renameValue}
          setRenameValue={props.setRenameValue}
          handleRename={props.handleRename}
        />
      ) : null}

      {showCanvas && (
        <CanvasPanel
          activeTool={props.activeTool}
          setActiveTool={props.setActiveTool}
          activeColor={props.activeColor}
          setActiveColor={props.setActiveColor}
          setShowCanvas={props.setShowCanvas}
          canvasRef={props.canvasRef}
          canvasWsRef={props.canvasWsRef}
          isDrawingRef={props.isDrawingRef}
          lastPosRef={props.lastPosRef}
          drawElement={props.drawElement}
          clearCanvas={props.clearCanvas}
        />
      )}

      {renderWorkspacePrimaryContent(props)}
    </section>
  );
}
