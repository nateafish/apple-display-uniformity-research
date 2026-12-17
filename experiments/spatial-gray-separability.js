#!/usr/bin/env node
// Synthetic only. Tests a separable model for response slopes, not for raw camera ratios.
"use strict";
const assert = require("node:assert/strict");
const sq = x => x*x;
const gray = [.12,.27,.46,.63,.83];
const spatial = [.94,1.02,.99,1.04];
const cases = {
  fixed: (g,s) => spatial[s],
  shared: (g,s) => spatial[s]*(1+.12*g),
  local: (g,s) => spatial[s]*(1+(.12-.09*s)*g),
};
function compare(f) {
  let sums=[0,0], n=0;
  // For each held-out location×gray cell use its row+column without that cell.
  // Log slopes turn a positive product into an additive model.
  const delta=gray.map(g=>spatial.map((_,s)=>Math.log(f(g,s))));
  for (let i=0;i<gray.length;i++) for (let j=0;j<spatial.length;j++) {
    const row=[],col=[],rest=[];
    delta.forEach((rv,a)=>rv.forEach((v,b)=>{
      if(a===i && b!==j) row.push(v);
      if(a!==i && b===j) col.push(v);
      if(a!==i && b!==j) rest.push(v);
    }));
    const mean=x=>x.reduce((a,b)=>a+b,0)/x.length;
    sums[0]+=sq(delta[i][j]-mean(col));
    sums[1]+=sq(delta[i][j]-(mean(col)+mean(row)-mean(rest)));
    n++;
  }
  return sums.map(x=>Math.sqrt(x/n));
}
const out=Object.fromEntries(Object.entries(cases).map(([k,f])=>[k,compare(f)]));
assert(out.fixed[0]<1e-12 && out.fixed[1]<1e-12);
assert(out.shared[0]>.01 && out.shared[1]<1e-12);
assert(out.local[1]>.02);
console.log(JSON.stringify({columns:["fixed","separable"],rmseLogSlope:out},null,2));
