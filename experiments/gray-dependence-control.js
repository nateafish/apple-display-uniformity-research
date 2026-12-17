// Synthetic only. Run: node experiments/gray-dependence-control.js
// R,L denote black-level-subtracted camera RAW channels from matched same-frame ROIs.
// Lens shading and local dimming are not removed by this algebra.
const R = [0.08, 0.16, 0.28, 0.42, 0.60, 0.76, 0.90];
const cases = [
  ["fixed gain", R.map(x => 0.94*x)],
  ["gain + fixed offset", R.map(x => 0.94*x + 0.009)],
  ["gray-linked effective slope", R.map(x => 0.94*x - 0.060*x*x)]
];
const sum = xs => xs.reduce((a,b)=>a+b,0);
const mean = xs => sum(xs)/xs.length;
function fit(X, Y, offset) {
  const mx = offset ? mean(X) : 0, my = offset ? mean(Y) : 0;
  const slope = sum(X.map((x,i)=>(x-mx)*(Y[i]-my))) /
    sum(X.map(x=>(x-mx)**2));
  return x => slope*x + my - slope*mx;
}
function metrics(Y) {
  const ratios = Y.map((l,i) => l/R[i]);
  const error = mode => Math.sqrt(mean(R.slice(1,-1).map((x,k) => {
    const i = k+1; // test only interpolation, not extrapolation
    const trainX = R.filter((_,j)=>i!==j), trainY = Y.filter((_,j)=>i!==j);
    const a = (x-R[i-1]) / (R[i+1]-R[i-1]);
    const p = mode===2 ? (1-a)*Y[i-1]+a*Y[i+1] : fit(trainX,trainY,mode===1)(x);
    return (p-Y[i])**2;
  })));
  return [100*(Math.max(...ratios)-Math.min(...ratios)), error(0), error(1), error(2)];
}
const rows = cases.map(([scenario, Y])=>({scenario, values:metrics(Y)}));
const [fixed, additive, gray] = rows.map(r=>r.values);
if (!(fixed.every(n=>Math.abs(n)<1e-12) &&
      additive[0]>10 && additive[1]>0.004 && additive[2]<1e-12 && additive[2]<1e-12 &&
      gray[0]>4 && gray[3] < gray[2] && gray[2] < gray[1]))
  throw Error("unexpected synthetic control");
console.log("Synthetic: ratio range (pp), held-out RMSE (through-origin, affine, local linear)");
for (const {scenario,values} of rows) console.log(scenario, values.map(v=>v.toFixed(6)).join("  "));
