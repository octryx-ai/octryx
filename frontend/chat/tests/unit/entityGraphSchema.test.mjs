import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { graph, harness } from "./entityGraphHarness.mjs";
const { act } = TestRenderer;

test("taxonomy and ontology share a lazy workspace-scoped schema with source examples", async()=>{
  const {Panel,requests}=harness(); let view;
  act(()=>{view=TestRenderer.create(createElement(Panel,{projectId:"workspace-a",query:"A & B"}));});
  await act(async()=>requests[0].resolve(graph("workspace-a","Entity A")));
  const press=name=>act(()=>view.root.findAllByType("button").find(b=>b.children[0]===name).props.onClick());
  assert.equal(requests.length,1);
  press("Taxonomy");
  assert.match(requests[1].url,/workspace-a\/knowledge\/graph\/schema\?query=A%20%26%20B$/);
  await act(async()=>requests[1].resolve({workspace_id:"workspace-a",query:"A & B",match_count:1,source_count:1,structured_sources:1,
    node_count:2,edge_count:1,sources:[{family:"document",count:1,formats:{"application/pdf":1}}],
    classes:[{type:"Chapter",layer:"manual",count:1,facets:[]}],
    relations:[{source:"Document",relation:"contains",target:"Chapter",count:1,
      example:{node_id:"example",from:"Guide",to:"Install",citation:"Guide p. 4"}}]}));
  assert.match(JSON.stringify(view.toJSON()),/application\/pdf/);
  press("Ontology");
  assert.match(JSON.stringify(view.toJSON()),/Guide p. 4/);
  assert.equal(requests.length,2);
  act(()=>view.unmount());
});

test("literal matches open grouped sources and keep the network accessible", async()=>{
  const {Panel,requests}=harness(); let view;
  act(()=>{view=TestRenderer.create(createElement(Panel,{projectId:"workspace-a",query:"term"}));});
  const payload=graph("workspace-a","term");
  Object.assign(payload.nodes[0],{layer:"evidence",node_type:"SearchTerm",matched:true});
  payload.stats.matching_sources=12;
  await act(async()=>requests[0].resolve(payload));
  assert.match(requests[1].url,/source-map\?query=term/);
  await act(async()=>requests[1].resolve({workspace_id:"workspace-a",groups:{jira:10,document:2},family:"jira",
    page:1,size:6,total:10,items:[{revision_id:"1",source_title:"OPS-11: Test",match:"term"}]}));
  assert.equal(view.root.findByType("mark").children[0],"term");
  const scope=()=>view.root.findByProps({className:"sm-scope"}).children.join("");
  assert.equal(scope(),"Each result shows the first text match in the current revision.");
  act(()=>view.root.findByProps({"aria-label":"Next page"}).props.onClick());
  assert.match(requests[2].url,/family=jira&title=&page=2/);
  act(()=>view.root.findAllByType("button").find(b=>b.children[0]==="Network").props.onClick());
  assert.equal(scope(),"Text matches are shown separately from entity relationships.");
  assert.equal(view.root.findByProps({id:"canvas"}).children[0],"term");
  act(()=>view.unmount());
});

test("an open schema discards late results when the search term changes", async()=>{
  const {Panel,requests}=harness(); let view;
  const panel=query=>createElement(Panel,{projectId:"workspace-a",query});
  act(()=>{view=TestRenderer.create(panel("old"));});
  act(()=>view.root.findAllByType("button").find(b=>b.children[0]==="Taxonomy").props.onClick());
  act(()=>view.update(panel("new")));
  const schema=q=>requests.find(r=>r.url.endsWith("/schema?query="+q));
  const answer=query=>({workspace_id:"workspace-a",query,source_count:1,match_count:0,node_count:0,
    edge_count:0,classes:[],relations:[],sources:[{family:query+"connector",count:1,formats:{}}]});
  await act(async()=>schema("new").resolve(answer("new")));
  await act(async()=>schema("old").resolve(answer("old")));
  assert.match(JSON.stringify(view.toJSON()),/Only text mentions found\./);
  assert.doesNotMatch(JSON.stringify(view.toJSON()),/Open Source map to/);
  assert.match(JSON.stringify(view.toJSON()),/Newconnector/);
  assert.doesNotMatch(JSON.stringify(view.toJSON()),/Oldconnector/);
  act(()=>view.unmount());
});

test("network counts separate text matches and preserve the source page on return", async () => {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "workspace-a", query: "term" })); });
  const payload = graph("workspace-a", "term");
  Object.assign(payload.nodes[0], { layer: "evidence", node_type: "SearchTerm", matched: true });
  payload.nodes.push({ ...payload.nodes[0], id: "source", node_type: "Source", matched: false });
  payload.edges.push({ id: "edge", layer: "evidence", source: "source", target: "term", edge_type: "mentions_text" });
  Object.assign(payload.stats, { matching_sources: 12, total_nodes: 700, total_edges: 500 });
  const press = name => act(() => view.root.findAllByType("button").find(b => b.children[0] === name).props.onClick());
  await act(async () => requests[0].resolve(payload));
  const page = number => ({ workspace_id: "workspace-a", groups: { document: 12 }, family: "document",
    page: number, size: 6, total: 12, items: [{ revision_id: number.toString(), source_title: "Guide", match: "term" }] });
  await act(async () => requests[1].resolve(page(1)));
  act(() => view.root.findByProps({ "aria-label": "Next page" }).props.onClick());
  await act(async () => requests[2].resolve(page(2)));
  press("Network");
  const summary = view.root.findByProps({ className: "kg-bar__count" }).children.join("");
  assert.equal(summary, "1 source");
  const heading = () => view.root.findByProps({ className: "sm-top" }).findByType("strong").children.join("");
  assert.equal(heading(), "Sources mentioning “term”");
  assert.match(JSON.stringify(view.toJSON()), /Partial view/, "eleven matching sources are not loaded");
  assert.doesNotMatch(JSON.stringify(view.toJSON()), /700|500/);
  press("Source map");
  assert.equal(heading(), "12 sources mentioning “term”");
  assert.match(requests.at(-1).url, /family=document&title=&page=2/);
  act(() => view.unmount());
});

test("sources filtered to one type are still counted as sources when the view groups by connection", async () => {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "workspace-a", query: "term", onlyType: "Source" })); });
  const payload = graph("workspace-a", "term");
  const [base] = payload.nodes;
  payload.nodes = [{ ...base, layer: "evidence", node_type: "SearchTerm", matched: true },
    ...["one", "two"].map(id => ({ ...base, id, display_name: id, layer: "evidence", node_type: "Source" }))];
  payload.stats = { ...payload.stats, matching_sources: 2, node_types: { SearchTerm: 1, Source: 2 } };
  await act(async () => requests[0].resolve(payload));
  assert.equal(view.root.findByProps({ className: "kg-bar__count" }).children.join(""), "2 sources");
  assert.match(JSON.stringify(view.toJSON()), /one type \(Source\)/, "the note names the filtered type");
  assert.doesNotMatch(JSON.stringify(view.toJSON()), /Partial view/);
  act(() => view.unmount());
});

test("the schema without a search shows no overall workspace totals", async () => {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "workspace-a" })); });
  await act(async () => requests[0].resolve(graph("workspace-a", "Entity A")));
  act(() => view.root.findAllByType("button").find(b => b.children[0] === "Taxonomy").props.onClick());
  await act(async () => requests[1].resolve({ workspace_id: "workspace-a", query: "", match_count: 0, source_count: 611,
    structured_sources: 422, node_count: 733, edge_count: 944, classes: [], relations: [],
    sources: [{ family: "document", count: 5, formats: {} }] }));
  const shown = JSON.stringify(view.toJSON());
  assert.match(shown, /Document/);
  assert.doesNotMatch(shown, /611|422|733|944/);
  act(() => view.unmount());
});

test("a term shows record categories and cited patterns without inventing a matching entity", async()=>{
  const {Panel,requests}=harness(); let view;
  act(()=>{view=TestRenderer.create(createElement(Panel,{projectId:"workspace-a",query:"term"}));});
  await act(async()=>requests[0].resolve(graph("workspace-a","Entity A")));
  const press=name=>act(()=>view.root.findAllByType("button").find(b=>b.children[0]===name).props.onClick());
  press("Taxonomy");
  const relation={source:"Request",relation:"belongs_to",target:"Group",count:2};
  await act(async()=>requests[1].resolve({
    workspace_id:"workspace-a",query:"term",match_count:0,source_count:2,structured_sources:2,
    node_count:0,edge_count:0,sources:[],classes:[],relations:[],
    taxonomy:{basis:"source_evidence",distinct:1,pairs:[{
      parent:"Request",child:"Access",count:2,status:"suggested",ambiguous:false,example:{citation:"Request A"},
    }]},
    term_evidence:{node_count:2,edge_count:2,ontology:{checks:[{...relation,status:"observed"}]},
      relations:[{...relation,example:{node_id:"id",from:"Request A",to:"Group B",citation:"Evidence B"}}]},
  }));
  assert.match(JSON.stringify(view.toJSON()),/Categories of matching records/);
  assert.match(JSON.stringify(view.toJSON()),/Suggested/);
  press("Ontology");
  assert.match(JSON.stringify(view.toJSON()),/Evidence B/);
  assert.match(JSON.stringify(view.toJSON()),/Observed/);
  assert.match(JSON.stringify(view.toJSON()),/The search text itself is not an endpoint/);
  assert.doesNotMatch(JSON.stringify(view.toJSON()),/Expand a row/);
  assert.doesNotMatch(JSON.stringify(view.toJSON()),/Only text mentions/);
  act(()=>view.unmount());
});
