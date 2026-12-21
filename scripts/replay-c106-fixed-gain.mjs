// Offline replay. No display, camera, or hardware access.
// From repo root: node scripts/replay-c106-fixed-gain.mjs [tiles.csv]
// A/B are layouts from the same session, not independent devices.
// perGray is an unconstrained per-tone oracle-style comparator with the training layout, not a deployable algorithm.
import {readFileSync} from 'node:fs';
function evaluateFixedGain(csv) {
  const tones=["white","gray75","gray50"];
  const [header,...lines]=csv.trim().split(/\r?\n/);
  if(header!=="dx_start_px,y_start_px,pairs,state,tone,frame,q")throw Error("Unexpected CSV header");
  const tiles=new Map();
  for(const line of lines){
    const [dx,y,,state,tone,frame,q]=line.split(",");
    if(!tones.includes(tone))continue;
    if(!["ctrl","cal"].includes(state)||!["A","B"].includes(frame)||![dx,y,q].every(v=>v!==""&&Number.isFinite(Number(v))))throw Error("Invalid row");
    const id=dx+":"+y;
    if(!tiles.has(id))tiles.set(id,{x:+dx,y:+y,ctrl:{A:{},B:{}},cal:{A:{},B:{}}});
    const src=tiles.get(id)[state][frame];
    if(Object.hasOwn(src,tone))throw Error("Duplicate row: "+id);
    src[tone]=+q;
  }
  if(tiles.size!==72)throw Error("Expected exactly 72 tiles");
  const data=[...tiles.values()];
  const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
  const loss=(a,k=0)=>Math.max(...a.map(x=>Math.abs(x-k)));
  const mid=a=>(Math.max(...a)+Math.min(...a))/2;
  const center=t=>t.x<120&&t.y<276;
  const broaderNear=t=>t.x<180&&t.y<336;
  const result={};
  for(const [name,g] of Object.entries({all:data,center:data.filter(center),otherNear:data.filter(t=>broaderNear(t)&&!center(t))})){
    result[name]={nTiles:g.length};
    for(const s of ["ctrl","cal"]){
      const scores=g.flatMap(t=>[["A","B"],["B","A"]].map(([a,b])=>{
        const obs=f=>tones.map(key=>{const v=t[s][f][key];if(!Number.isFinite(v))throw Error("Missing tone");return v;});
        const train=obs(a),test=obs(b);
        const sharedLoss=peers=>{
          const included=peers.filter(p=>p!==t);
          if(!included.length)throw Error("Shared tone model requires another tile");
          const shared=tones.map(key=>mean(included.map(p=>p[s][a][key]-p[s][a].white)));
          const offset=mid(train.map((v,i)=>v-shared[i]));
          return loss(test.map((v,i)=>v-shared[i]),offset);
        };
        return {baseline:loss(test),fixed:loss(test,mid(train)),sharedAll:sharedLoss(data),sharedGroup:sharedLoss(g),oracleFixed:loss(test,mid(test)),perGray:loss(test.map((v,i)=>v-train[i]))};
      }));
      result[name][s]={...Object.fromEntries(Object.keys(scores[0]).map(key=>[key,mean(scores.map(r=>r[key]))])),improved:scores.filter(r=>r.fixed<r.baseline).length,nSplits:scores.length};
    }
  }
  return result;
}
const file=process.argv[2]??'evidence/local/2026-12-20/tiles.csv';
console.log(JSON.stringify(evaluateFixedGain(readFileSync(file,'utf8')),null,2));
