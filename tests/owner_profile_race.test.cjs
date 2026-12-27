const fs = require('node:fs');
const assert = require('node:assert/strict');
const html = fs.readFileSync('static/kabinet.html','utf8');
const open = html.slice(html.indexOf('let ownerProfileSeq='),html.indexOf('async function runUserAction'));
const pending=[], messages=[];
const detail={replaceChildren(){},append(){}};
const el=()=>({style:{},append(){},scrollIntoView(){}});
const api=()=>new Promise((resolve,reject)=>pending.push({resolve,reject}));
const fn=new Function('api','$','el','number','date','message',open+';return {openUser,getSelected:()=>ownerSelectedUserId}');
const t=fn(api,()=>detail,el,String,String,(...x)=>messages.push(x));
const row=id=>({user:{id,name:'Test',hearts:0,xp:0,level:1,rank:1,spins:0,picked:0,created:0,last_seen:0,banned:false,muted_left:0,wheel_left:0}});
(async()=>{
 const a=t.openUser(1),b=t.openUser(2);pending[1].resolve(row(2));await b;pending[0].resolve(row(1));await a;assert.equal(t.getSelected(),'2');
 const c=t.openUser(3),d=t.openUser(4);pending[3].resolve(row(4));await d;pending[2].reject(Error('old'));await c;assert.equal(t.getSelected(),'4');assert.equal(messages.length,0);
 const e=t.openUser(5);pending[4].resolve(row(6));await e;assert.equal(t.getSelected(),null);
 console.log('Owner profile race tests passed');
})().catch(e=>{console.error(e);process.exitCode=1});
