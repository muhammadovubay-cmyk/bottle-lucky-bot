const fs=require("node:fs");
const vm=require("node:vm");
const assert=require("node:assert/strict");
const html=fs.readFileSync("static/kabinet.html","utf8");
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const gameHtml=fs.readFileSync("static/index.html","utf8");
const adminStart=gameHtml.indexOf("function admAdmins(body) {");
const adminEnd=gameHtml.indexOf("// --- 💼 Xodimlar va EGA hisoboti",adminStart);
assert.ok(adminStart>=0&&adminEnd>adminStart,"Legacy admin panel source must exist");
const adminSource=gameHtml.slice(adminStart,adminEnd);
assert.ok(adminSource.includes('if(chief&&a.role==="admin")'),"Chief may only submit removal requests");
assert.ok(adminSource.includes('else if(owner){')&&adminSource.includes("/kabinet bo'limida amalga oshiriladi"),"Owner staff management must point to EGA cabinet");
assert.ok(!adminSource.includes('confirmBtn(x,()=>send("admin_del"'),"Owner must not remove staff from the game admin panel");
assert.ok(!adminSource.includes('CHIEF qilish'),"Owner must appoint chief only in EGA cabinet");
assert.ok(adminSource.includes('if(chief){')&&adminSource.includes('EGAga qo\'shish so\'rovi'),"Chief may submit approval requests only");

new vm.Script(script);
const source=script.split("// EGA_NAVIGATION_START")[1].split("// EGA_NAVIGATION_END")[0];
const create=vm.runInNewContext(source+";createCabinetNavigation");
function node(view,id){const attrs={};const classes=new Set();return {id,dataset:view?{view,panel:view}:{},hidden:false,attrs,classes,classList:{toggle:(k,on)=>on?classes.add(k):classes.delete(k)},setAttribute:(k,v)=>attrs[k]=v,removeAttribute:k=>delete attrs[k]};}
const keys=["overview","players","staff","limits","pending","history","economy"];
const ids={overview:["metrics","overview-quick","overview-summary"],players:["players-panel"],staff:["staff-panel"],limits:["limits-panel"],pending:["pending-panel"],history:["history-panel"],economy:["economy-panel"]};
function setup(){const buttons=keys.map(k=>{const n=node();n.dataset.view=k;return n});const panels=keys.flatMap(k=>ids[k].map(id=>{const n=node(k,id);delete n.dataset.view;return n}));const nav={querySelectorAll:()=>buttons,addEventListener:(e,fn)=>nav.click=fn};let calls=[];const c=create(nav,panels,{players:()=>calls.push("players"),economy:()=>calls.push("economy")});return {buttons,panels,nav,c,calls};}
const t=setup();assert.ok(t.c);assert.equal(t.c.show("overview"),true);assert.equal(t.c.getCurrent(),"overview");assert.equal(t.panels.filter(p=>!p.hidden).length,3);assert.equal(t.buttons.filter(b=>b.attrs["aria-current"]==="page").length,1);
for(const k of keys){assert.equal(t.c.show(k),true);assert.equal(t.c.getCurrent(),k);assert.ok(t.panels.filter(p=>!p.hidden).every(p=>p.dataset.panel===k));assert.equal(t.buttons.filter(b=>b.attrs["aria-current"]==="page").length,1);}
const before=t.calls.length;t.c.show("economy");assert.equal(t.calls.length,before);assert.equal(t.c.show("toString"),false);assert.equal(t.c.show("__proto__"),false);assert.equal(t.c.show(null),false);assert.equal(t.c.getCurrent(),"economy");
const player=t.buttons[1];t.nav.click({target:{closest:()=>player}});assert.equal(t.c.getCurrent(),"players");assert.equal(t.calls.at(-1),"players");
const missing=setup();missing.panels.pop();assert.equal(create(missing.nav,missing.panels,{}),null);
const duplicate=setup();duplicate.buttons[1].dataset.view="overview";assert.equal(create(duplicate.nav,duplicate.panels,{}),null);
assert.equal(t.buttons[0].attrs["aria-controls"],"metrics overview-quick overview-summary");
console.log("EGA navigation tests passed");

const metricsSource=script.split("// EGA_OVERVIEW_START")[1].split("// EGA_OVERVIEW_END")[0];
const metrics=vm.runInNewContext(metricsSource+";overviewMetrics");
assert.deepEqual(Array.from(metrics().values),[null,null,null,null]);
assert.equal(metrics().share,null);
assert.equal(metrics({users:0,active_24h:0,hearts:0,admins:0}).label,"O'yinchilar hali yo'q");
assert.equal(metrics({users:10,active_24h:4}).share,40);
assert.equal(metrics({users:3,active_24h:1}).share,100/3);
assert.equal(metrics({users:2,active_24h:3}).share,null);
assert.equal(metrics({users:2,active_24h:3}).values[1],null);
for(const bad of [-1,1.5,"4",NaN,Infinity,Number.MAX_SAFE_INTEGER+1])assert.equal(metrics({users:bad,active_24h:0}).share,null);
assert.equal(metrics({users:5,active_24h:5}).share,100);
assert.ok(script.includes("try{\n  initOverview();\n  const d=await api(\"data\")"));
console.log("EGA overview tests passed");

const quickSource=script.slice(script.indexOf("function bindOverviewQuickActions"),script.indexOf('bindOverviewQuickActions($'));
const bindQuick=vm.runInNewContext(quickSource+";bindOverviewQuickActions");
const root={addEventListener:(name,fn)=>root.click=fn,contains:b=>b.inside!==false};
let selected=[];const context={document:{getElementById:id=>({querySelector:()=>({focus:()=>selected.push("focus:"+id)})})}};
const bound=vm.runInNewContext(quickSource+";bindOverviewQuickActions",context);
bound(root,v=>{selected.push(v);return true});
root.click({target:{closest:()=>({dataset:{quickView:"pending"}})}});
assert.equal(selected[0],"pending");assert.equal(selected[1],"focus:pending-panel");
root.click({target:{closest:()=>({dataset:{quickView:"__proto__"}})}});
root.click({target:{closest:()=>({inside:false,dataset:{quickView:"players"}})}});
assert.equal(selected.length,2);
for(const view of ["players","pending","history","limits"])assert.ok(html.includes('data-quick-view="'+view+'"'));
assert.ok(html.includes('$("quickPending").hidden=pending.length===0'));
console.log("EGA quick actions tests passed");

const gateSource=script.split("// EGA_REQUEST_GATE_START")[1].split("// EGA_REQUEST_GATE_END")[0];
const makeGate=vm.runInNewContext(gateSource+";createOverviewGate");
const gate=makeGate(),first=gate.begin();
assert.ok(gate.current(first));assert.equal(gate.begin(),null);
gate.finish(first);const second=gate.begin();assert.ok(gate.current(second));assert.equal(gate.current(first),false);
gate.finish(first);assert.equal(gate.begin(),null);
gate.invalidate();assert.equal(gate.current(second),false);assert.equal(gate.begin(),null);
assert.ok(script.includes("endOwnerSession();message(\"Sessiya tugagan."));
console.log("EGA session gate tests passed");

const latestSource=script.split("// EGA_REQUEST_GATE_START")[1].split("// EGA_REQUEST_GATE_END")[0];
const gateFactories=vm.runInNewContext(latestSource+";({createLatestRead,createOverviewGate})");
const sharedGate=gateFactories.createOverviewGate();
const listA=gateFactories.createLatestRead(()=>sharedGate.active()),listB=gateFactories.createLatestRead(()=>sharedGate.active());
const a1=listA.begin(),b1=listB.begin(),a2=listA.begin();
assert.equal(listA.current(a1),false);assert.equal(listA.current(a2),true);assert.equal(listB.current(b1),true);
sharedGate.invalidate();assert.equal(listA.current(a2),false);assert.equal(listB.current(b1),false);
const econSource=script.slice(script.indexOf("async function loadEconomy("),script.indexOf("let systemEconomyOffset"));
const sysSource=script.slice(script.indexOf("async function loadSystemEconomy("),script.indexOf("function exportSystemEconomy"));
const fields=Object.fromEntries(["ecoUid","ecoSource","ecoFrom","ecoTo","ecoSystemSource"].map(id=>[id,{value:""}]));
const pendingReads=[],shown=[],errors=[];const session={active:true};
const mk=gateFactories.createLatestRead;
const apiRead=url=>new Promise((resolve,reject)=>pendingReads.push({url,resolve,reject}));
const build=new Function("api","$","message","renderEconomy","renderSystemEconomy","economyRead","systemEconomyRead",`let economyOffset=0,systemEconomyOffset=0;const ECONOMY_LIMIT=30,SYSTEM_ECONOMY_LIMIT=30;${econSource}${sysSource};return {loadEconomy,loadSystemEconomy}`);
const reads=build(apiRead,id=>fields[id],m=>errors.push(m),d=>shown.push(["economy",d]),d=>shown.push(["system",d]),mk(()=>session.active),mk(()=>session.active));
(async()=>{
 fields.ecoSource.value="first";const p1=reads.loadEconomy();fields.ecoSource.value="second";const p2=reads.loadEconomy();
 assert.match(pendingReads[1].url,/second/);pendingReads[1].resolve("new");await p2;pendingReads[0].resolve("old");await p1;
 assert.deepEqual(shown,[["economy","new"]]);
 const p3=reads.loadEconomy(),p4=reads.loadEconomy(),pSys=reads.loadSystemEconomy();pendingReads[4].resolve("system");await pSys;pendingReads[3].resolve("new");await p4;pendingReads[2].reject(Error("stale"));await p3;
 assert.deepEqual(shown,[["economy","new"],["system","system"],["economy","new"]]);assert.equal(errors.length,0);
 const p5=reads.loadEconomy();fields.ecoUid.value="invalid";await reads.loadEconomy();pendingReads[5].resolve("invalidated");await p5;
 assert.equal(shown.length,3);assert.equal(errors.length,1);fields.ecoUid.value="";
 const p6=reads.loadSystemEconomy();session.active=false;pendingReads[6].reject(Error("ended"));await p6;
 assert.equal(errors.length,1);assert.equal(shown.length,3);
 console.log("EGA latest economy request tests passed");

(async()=>{
 const loadSource=script.slice(script.indexOf("async function loadEconomy("),script.indexOf("let systemEconomyOffset"));
 assert.ok(loadSource.includes(`if(from&&to&&from>to){message("Sana oralig'i noto'g'ri.",true);return}`),"Economy filters must reject inverted dates");
 const fields={ecoUid:{value:""},ecoSource:{value:""},ecoFrom:{value:"2026-12-20"},ecoTo:{value:"2026-12-10"}};
 const notices=[],requests=[];
 const load=new Function("economyRead","$","message","api","renderEconomy",
  "let economyOffset=0;const ECONOMY_LIMIT=30;\n"+loadSource+"\nreturn loadEconomy;"
 )({begin:()=>1,current:()=>true},id=>fields[id],(text,error)=>notices.push([text,error]),
  async url=>{requests.push(url);return {items:[],total:0}},()=>{});
 await load(true);
 assert.deepEqual(requests,[],"Invalid date range must not reach the API");
 assert.deepEqual(notices,[["Sana oralig'i noto'g'ri.",true]]);
 console.log("EGA economy date-range validation tests passed");
})().catch(e=>{console.error(e);process.exitCode=1});

})().catch(e=>{console.error(e);process.exitCode=1});


{
 const start=script.indexOf("let ownerUserSeq=0;"),end=script.indexOf("let ownerProfileSeq=",start);
 assert.ok(start>=0&&end>start);
 const source=script.slice(start,end);
 const session={active:true},pending=[],messages=[],rendered=[];
 const fields={userQuery:{value:"a"},userResults:{replaceChildren(){},append(){}}};
 const el=(tag,cls,text)=>({tag,cls,text,append(){}});
 const api=url=>new Promise((resolve,reject)=>pending.push({url,resolve,reject}));
 const fn=new Function("ownerSessionReadActive","api","$","el","renderUsers","message",source+";return searchUsers");
 const search=fn(()=>session.active,api,id=>fields[id],el,users=>rendered.push(users),(...args)=>messages.push(args));
 (async()=>{
  const first=search();fields.userQuery.value="b";const second=search();
  pending[1].resolve({users:["new"],total:1});await second;
  pending[0].reject(Error("old"));await first;
  assert.deepEqual(rendered,[["new"]]);assert.equal(messages.length,1);
  const third=search();session.active=false;pending[2].resolve({users:["late"]});await third;
  assert.deepEqual(rendered,[["new"]]);assert.equal(messages.length,1);
  await search();assert.equal(pending.length,3);
  console.log("Owner search session tests passed");
 })().catch(e=>{console.error(e);process.exitCode=1});
}


(async()=>{
 const line=script.split("\n").find(x=>x.startsWith("async function api("));
 assert.ok(line,"API source missing");
 const state={active:true},requests=[],notices=[];
 const gate={active:()=>state.active};
 const stop=()=>{state.active=false};
 const fetchMock=()=>new Promise(resolve=>requests.push(resolve));
 const apiFn=new Function("overviewGate","endOwnerSession","message","fetch",line+";return api")(gate,stop,(...x)=>notices.push(x),fetchMock);
 const response=(status,data={})=>({status,ok:status===200,json:async()=>data});
 const a=apiFn("data"),b=apiFn("users");
 requests[0](response(401));await assert.rejects(a,/Sessiya tugagan/);
 requests[1](response(401));await assert.rejects(b,/Sessiya tugagan/);
 assert.equal(notices.length,1);assert.equal(state.active,false);
 console.log("Concurrent session expiration tests passed");
})().catch(e=>{console.error(e);process.exitCode=1});


(async()=>{
 const line=script.split("\n").find(x=>x.startsWith("async function api("));assert.ok(line);
 let active=false,calls=0;
 const apiFn=new Function("overviewGate","endOwnerSession","message","fetch",line+";return api")({active:()=>active},()=>{},()=>{},async()=>{calls++;return {status:200,ok:true,json:async()=>({ok:true})}});
 await assert.rejects(apiFn("limits",{method:"POST"}),/Sessiya tugagan/);
 assert.equal(calls,0,"Inactive session must not send API requests");
 active=true;let resolveFetch;
 const pending=new Promise(resolve=>{resolveFetch=resolve});
 const apiPending=new Function("overviewGate","endOwnerSession","message","fetch",line+";return api")({active:()=>active},()=>{},()=>{},()=>pending);
 const request=apiPending("limits",{method:"POST"});active=false;
 resolveFetch({status:200,ok:true,json:async()=>({ok:true})});
 await assert.rejects(request,/Sessiya tugagan/);
 console.log("Inactive session API guard tests passed");
})().catch(e=>{console.error(e);process.exitCode=1});


{
 const messageLine=script.split("\n").find(x=>x.startsWith("function message("));
 assert.ok(messageLine&&messageLine.includes('if(!node)return'),"Notice updates must tolerate logged-out DOM");
 assert.match(script,/function exportEconomy\(\)\{\s*if\(!overviewGate\.active\(\)\)return;/,"Economy export must stop after logout");
 assert.match(script,/function exportSystemEconomy\(\)\{\s*if\(!overviewGate\.active\(\)\)return;/,"System economy export must stop after logout");
 console.log("Post-logout UI and export guard tests passed");
}

{
 const reasonLabel=script.match(/const reasonLabel=el\("label","","Amal sababi \(majburiy\)"\)/);
 assert.ok(reasonLabel,"Dynamic action reason must have a visible label");
 assert.match(script,/reasonLabel\.htmlFor\s*=\s*"actionReason"/,"Reason label must be associated with its input");
assert.match(html,/@media\(max-width:380px\)\{\s*\.nav-btn\{flex-basis:62px;font-size:9px\}/,"Very small-screen navigation labels must remain readable");
assert.match(html,/@media\(max-width:760px\)\{\s*main\{grid-template-columns:minmax\(0,1fr\);padding-bottom:calc\(112px/,"Tablet-width mobile layout must use one content column");
assert.match(html,/\.nav-panel\{grid-column:1\/-1\}/,"Floating navigation panels must span the available mobile width");
assert.match(html,/\.limits\{grid-template-columns:repeat\(2,minmax\(0,1fr\)\)\}\.limits \.btn/,"Mobile limits columns must not expand to fit intrinsic input widths");
 assert.match(script,/const field=\(label,id,value\)=>\{[^}]*l\.htmlFor=id;/,"Generated numeric input labels must be associated with their inputs");
 console.log("EGA dynamic form accessibility checks passed");
}
