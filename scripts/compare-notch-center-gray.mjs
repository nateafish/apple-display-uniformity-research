// Offline replay of the 03:30–04:00 notes. No display or camera access.
// From repo root: node scripts/compare-notch-center-gray.mjs [tiles.csv]
import {readFileSync} from 'node:fs';
function compare(text) {
  const required = ["white", "gray75", "gray50", "green", "blue", "green50", "blue50"];
  const [header, ...lines] = text.trim().split(/\r?\n/);
  if (header !== "dx_start_px,y_start_px,pairs,state,tone,frame,q") throw Error("Unexpected CSV columns");
  const tiles = new Map(), seen = new Set();
  for (const line of lines) {
    const [dx, y, , state, tone, frame, value] = line.split(",");
    if (!required.includes(tone)) continue;
    const x = Number(dx), y0 = Number(y), q = Number(value), pos = x + "/" + y0;
    if (![x, y0, q].every(Number.isFinite) || !["A","B"].includes(frame) ||
        !["ctrl","cal"].includes(state)) throw Error("Invalid row");
    const key = [pos, state, tone, frame].join("/");
    if (seen.has(key)) throw Error("Duplicate " + key);
    seen.add(key);
    if (!tiles.has(pos)) tiles.set(pos, {x, y:y0, ctrl:{A:{},B:{}}, cal:{A:{},B:{}}});
    tiles.get(pos)[state][frame][tone] = q;
  }
  const obs = [...tiles.values()];
  for (const t of obs) for (const s of ["ctrl","cal"]) for (const f of ["A","B"]) {
    if (!required.every(k => Object.hasOwn(t[s][f], k))) throw Error("Incomplete measurement");
  }
  if (obs.length !== 72) throw Error("Expected 72 fixed tile pairs");
  const ab = [["A","B"],["B","A"]];
  const mean = a => a.reduce((s,x)=>s+x,0)/a.length;
  const loss = (a,b) => Math.max(...a.map((x,i)=>Math.abs(x-b[i])));
  const medrange = a => (Math.max(...a)+Math.min(...a))/2;
  function color(data,suffix) {
    const names = ["green"+suffix,"blue"+suffix];
    return mean(data.flatMap(r=>ab.map(([i,j])=>{
      const x=names.map(t=>r.cal[i][t]), y=names.map(t=>r.cal[j][t]), c=mean(x);
      return loss([c,c],y)-loss(x,y);
    })));
  }
  const roiSensitivity = [];
  for (const maxX of [120,180,240]) for (const maxY of [276,336,396]) {
    const data=obs.filter(r=>r.x<maxX&&r.y<maxY);
    roiSensitivity.push({maxX,maxY,n:data.length,full:color(data,""),half:color(data,"50")});
  }
  const near=obs.filter(r=>r.x<180&&r.y<336);
  const center=x=>x.x<120&&x.y<276;
  const tones=["white","gray75","gray50"];
  const region={};
  for (const [name,data] of [["center",near.filter(center)],["surround",near.filter(x=>!center(x))]]) {
    const neutral={};
    for(const state of ["ctrl","cal"]) neutral[state]=Object.fromEntries(tones.map(t=>{
      const m=data.map(r=>mean([r[state].A[t],r[state].B[t]]));
      return [t,{q:mean(m),absQ:mean(m.map(Math.abs)),
        bothRight:data.filter(r=>r[state].A[t]<0&&r[state].B[t]<0).length}];
    }));
    const errors=ab.flatMap(([i,j])=>{
      const train=data.map(r=>tones.map(t=>r.cal[i][t]));
      const one=medrange(train.flat()), three=tones.map((_,k)=>mean(train.map(x=>x[k])));
      return data.map((r,k)=>{
        const [white,,gray]=train[k], y=tones.map(t=>r.cal[j][t]);
        return [[0,0,0],[one,one,one],three,[white,(white+gray)/2,gray]].map(p=>loss(p,y));
      });
    });
    const benchmark=Object.fromEntries(["unchanged","singleOffset","perToneShared","twoAnchorsEachTile"].map((s,i)=>[s,mean(errors.map(e=>e[i]))]));
    region[name]={n:data.length,neutral,benchmark};
  }
  return {units:"100 ln(left/right), percentage points",roiSensitivity,region};
}
const path=process.argv[2]??'evidence/local/2026-12-20/tiles.csv';
console.log(JSON.stringify(compare(readFileSync(path,'utf8')),null,2));
