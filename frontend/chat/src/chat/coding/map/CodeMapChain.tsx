import { text, useLocale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import type { ImpactNode, ImpactPath, WorkspaceImpact } from "./api";
import { chainSteps, nodeLabel, placeLabel, shortRevision, testsOfNode, type ChainStep, type ImpactMap } from "./codeMapModel";
import { levelTone, levelWord, relationWord, testReasonWord, typeWord } from "./codeMapWords";

type RepositoryName = (id: string) => string;

/** Why one item is affected: the path from the start of the change to it, with the evidence of every step. */
export function CodeMapChain({ map, impact, path, repositoryName, onFollow }: {
  map: ImpactMap; impact: WorkspaceImpact; path: ImpactPath; repositoryName: RepositoryName; onFollow: (node: ImpactNode) => void;
}) {
  const locale = useLocale();
  const node = map.nodes[path.node_id];
  const start = map.nodes[path.node_ids[0]];
  const steps = chainSteps(map, impact.edges, path);
  const tests = testsOfNode(impact.test_candidates, path.node_id);
  return (
    <div className="code-map__chain" role="region" data-testid="code-map-chain"
      aria-label={text(locale, `Why ${nodeLabel(node)} is affected`, `Warum ${nodeLabel(node)} betroffen ist`)}>
      <h4>{text(locale, `Why ${nodeLabel(node)} is affected`, `Warum ${nodeLabel(node)} betroffen ist`)}</h4>
      <ol className="code-map__path">
        {start ? <li><PathNode node={start} repositoryName={repositoryName} /></li> : null}
        {steps.map((step) => (
          <li key={step.edgeId}>
            <PathLink step={step} />
            <PathNode node={step.dependent} repositoryName={repositoryName} crossing={step.dependent.repository !== step.target.repository} />
          </li>
        ))}
      </ol>
      <h5>{text(locale, "Linked tests", "Verknüpfte Tests")}</h5>
      {tests.length ? (
        <ul className="code-map__list">
          {tests.map((test) => (
            <li key={test.node_id}><code>{placeLabel(test.path, test.line)}</code>{" "}
              <span className="code-map__muted">{testReasonWord(locale, test.reason)}</span></li>
          ))}
        </ul>
      ) : <p className="code-map__muted">{text(locale, "No test is linked to this item in the index.",
        "Mit diesem Element ist im Index kein Test verknüpft.")}</p>}
      <button type="button" className="code-map__button" onClick={() => onFollow(node)}>
        {text(locale, `Follow the impact from ${nodeLabel(node)}`, `Auswirkung ab ${nodeLabel(node)} verfolgen`)}
      </button>
    </div>
  );
}

function PathNode({ node, repositoryName, crossing = false }: { node: ImpactNode; repositoryName: RepositoryName; crossing?: boolean }) {
  const locale = useLocale();
  return (
    <div className={`code-map__node${crossing ? " is-crossing" : ""}`}>
      <span className="code-map__muted">
        {typeWord(locale, node.node_type)} · {repositoryName(node.repository)} · <code title={node.revision}>{shortRevision(node.revision)}</code>
      </span>
      <strong>{nodeLabel(node)}</strong>
      <code>{placeLabel(node.path, node.line_start)}</code>
      {crossing ? <span>{text(locale, "Another repository", "Anderes Repository")}</span> : null}
    </div>
  );
}

function PathLink({ step }: { step: ChainStep }) {
  const locale = useLocale();
  return (
    <div className="code-map__link">
      <span>{nodeLabel(step.dependent)} <strong>{relationWord(locale, step.relation)}</strong> {nodeLabel(step.target)}</span>
      <StatusLabel label={levelWord(locale, step.level)} tone={levelTone(step.level)} />
      <span className="code-map__muted">
        {step.evidenceLine
          ? <>{text(locale, "Evidence:", "Beleg:")} <code>{placeLabel(step.evidencePath, step.evidenceLine)}</code></>
          : text(locale, "The index recorded no line for this step.", "Der Index hat für diesen Schritt keine Zeile erfasst.")}
      </span>
      {step.contract ? <span className="code-map__muted">{text(locale, "Declared contract, matched in both repositories. Runtime usage is unknown.",
        "Vertrag in beiden Repositorys abgeglichen. Nutzung zur Laufzeit unbekannt.")}</span> : null}
    </div>
  );
}
