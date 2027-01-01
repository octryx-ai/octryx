import * as providerPresentation from "../../src/providers/presentation.ts";
import fs from "node:fs";
import vm from "node:vm";
import { createRequire } from "node:module";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import * as presentation from "../../src/admin/components/entityGraph/entityGraphPresentation.ts";
import * as matches from "../../src/admin/components/entityGraph/entityGraphMatches.ts";
import * as types from "../../src/admin/components/entityGraph/entityGraphTypes.ts";
import * as trail from "../../src/admin/components/entityGraph/entityGraphFocusTrail.ts";
import * as noise from "../../src/admin/components/entityGraph/entityGraphNoise.ts";
import * as kgView from "../../src/admin/components/entityGraph/kgView.ts";
import * as kgExpand from "../../src/admin/components/entityGraph/kgExpand.ts";
import * as kgCommunities from "../../src/admin/components/entityGraph/kgCommunities.ts";
import * as sourceMapRequest from "../../src/admin/components/entityGraph/sourceMapRequest.ts";
const require = createRequire(import.meta.url);
const ts = require("typescript");
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const DIR = new URL("../../src/admin/components/entityGraph/", import.meta.url);

function transpile(file, exports, context) {
  const source=fs.readFileSync(new URL(file, DIR),"utf8");
  vm.runInNewContext(ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText, {exports, ...context});
  return exports;
}

// Pure modules, loaded once by Node; the locale store must be the one the tests switch.
const PURE = {index:i18n, entityGraphPresentation:presentation, entityGraphMatches:matches, entityGraphTypes:types,
  entityGraphFocusTrail:trail, entityGraphNoise:noise, kgView, kgExpand, kgCommunities, sourceMapRequest};

function stageStub({nodes,onFocus,onExpand,freshIds,legend}) {
  return createElement("div",{id:"canvas"},
    nodes.map(node=>node.display_name).join(","),
    createElement("button",{id:"focus-first",onClick:()=>onFocus(nodes[nodes.length-1].id)},"focus"),
    createElement("button",{id:"expand-first",onClick:()=>onExpand(nodes[0].id)},"expand"),
    createElement("span",{id:"fresh"},[...(freshIds||[])].join(",")),legend);
}

// The graph's own search field (Advanced also holds a checkbox).
const searchInput=(view)=>view.root.find((node)=>node.type==="input"&&node.props.type==="search");

function harness() {
  const requests=[];
  const layouts=[];
  const loaded=new Map();
  const context={URLSearchParams, Error, Set, Map, window:{setTimeout:()=>0,clearTimeout(){}}, require:resolve};
  const stubs={
    ...PURE, presentation: providerPresentation,
    adminPanelHelpers:{readJson:url=>new Promise((resolve,reject)=>requests.push({url,resolve,reject}))},
    kgLayout:{layoutGraph:nodes=>{
      layouts.push(nodes.length);
      return {nodes:new Map(nodes.map(node=>[node.id,{x:10,y:10,r:10}])),clusters:[]};
    }, egoLayout:(centre,others)=>new Map([centre,...others].map(node=>[node.id,{x:10,y:10,r:10}]))},
    kgCanvasLoader:{preloadGraphCanvas(){}},
    EntityGraphCanvas:{EntityGraphCanvas:stageStub},
    EntityGraphKindFilter:{EntityGraphKindFilter:()=>null},
    EntityGraphRelationships:{EntityGraphRelationships:()=>null},
    EntityGraphCitation:{EntityGraphCitation:()=>null},
  };
  // Everything that is not stubbed is the real module of the folder, run once per harness.
  function resolve(name) {
    if(name.endsWith(".css")) return {};
    if(!name.startsWith(".")) return require(name);
    const key=name.split("/").pop();
    if(Object.hasOwn(stubs,key)) return stubs[key];
    if(loaded.has(key)) return loaded.get(key);
    const file=[`${key}.tsx`,`${key}.ts`].find(candidate=>name===`./${key}`&&fs.existsSync(new URL(candidate, DIR)));
    if(!file) throw new Error(`The graph harness does not know ${name}`);
    const exports={};
    loaded.set(key,exports);
    return transpile(file, exports, context);
  }
  const {AdminEntityGraphPanel}=resolve("./AdminEntityGraphPanel");
  const views=transpile("AdminEntityGraphViews.tsx", {}, {require(name) {
    if(name.endsWith("AdminEntityGraphPanel")) return {AdminEntityGraphPanel};
    if(name.endsWith("KnowledgeSearchPanel")) throw new Error("The graph page must not embed a second search surface.");
    return require(name);
  }});
  return {Panel:AdminEntityGraphPanel,Views:views.AdminEntityGraphViews,requests,layouts};
}
function graph(workspace,name) {
  return {store:"extracted_graph",workspace_id:workspace,state:"ok",truncated:false,
    nodes:[{id:name,display_name:name,node_type:"entity",description:"",degree:0,trust_level:"extracted"}],edges:[],
    stats:{shown_nodes:1,shown_edges:0,node_types:{entity:1},scope:"project",total_nodes:null,total_edges:null,total_claims:null,total_communities:null}};
}

export { graph, harness, searchInput };
