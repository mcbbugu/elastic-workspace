// EW-010 / E06a: finite state simulation; run node experiments/e06a.js
function experiment(){
  const objs=[{id:"A",size:2,csize:1,fold:30,unzip:10,write:20,read:10,regen:40},{id:"B",size:3,csize:2,fold:70,unzip:20,write:30,read:20,regen:150},{id:"C",size:2,csize:1,fold:20,unzip:10,write:20,read:10,regen:30},{id:"U",size:3,csize:2,fold:60,unzip:20,write:30,read:20,regen:null}];
  const modes=["R","C","D","G"], initial="GGGD";
  const traces={mixed:"ABCUABACUBCA",shift:"AAABBBUUUCCC",cycle:"ABCABCABCABC",shared_prefix_A:"ABCUABAAAAAA",shared_prefix_U:"ABCUABUUUUUU"};
  const budgets=[{name:"normal",steady:5,peak:7,disk:5},{name:"tight",steady:4,peak:5,disk:3}];
  const totals=s=>s.split("").reduce((a,m,i)=>[a[0]+(m==="R"?objs[i].size:m==="C"?objs[i].csize:0),a[1]+(m==="D"?objs[i].size:0)],[0,0]);
  const hold=s=>{const [m,d]=totals(s);return 2*m+d};
  function graph(b,biased=false){
    const states=[];
    for(const a of modes)for(const c of modes)for(const d of modes)for(const u of ["R","C","D"]){let s=a+c+d+u;const [m,k]=totals(s);if(m<=b.peak&&k<=b.disk)states.push(s);}
    const idx=new Map(states.map((s,i)=>[s,i])),N=states.length;
    function edge(s,i,t){
      const f=s[i],o=objs[i],[m,d]=totals(s);let p=m,q=d,w;
      if(f===t)return null;
      if(t==="G"&&o.regen!==null)w=1;
      else if(f==="R"&&t==="C"){p+=o.csize+1;w=o.fold;}
      else if(f==="R"&&t==="D"){p+=1;q+=o.size;w=o.write;}
      else if(t==="R"&&f==="C"){p+=o.size+1;w=o.unzip;}
      else if(t==="R"&&f==="D"){p+=o.size;w=o.read;}
      else if(t==="R"&&f==="G"&&o.regen!==null){p+=o.size;w=biased&&i===1?15:o.regen;}
      else return null;
      const dst=s.slice(0,i)+t+s.slice(i+1);
      if(p>b.peak||q>b.disk||!idx.has(dst))return null;
      return {to:idx.get(dst),cost:w,peakMem:p,peakDisk:q};
    }
    const adj=states.map(s=>objs.flatMap((_,i)=>modes.map(t=>edge(s,i,t)).filter(Boolean)));
    const dist=[],prev=[];
    for(let k=0;k<N;k++){
      const dd=Array(N).fill(Infinity),pp=Array(N).fill(-1),done=Array(N).fill(false);dd[k]=0;
      for(let n=0;n<N;n++){
        let j=-1;for(let v=0;v<N;v++)if(!done[v]&&(j<0||dd[v]<dd[j]))j=v;
        if(j<0||!Number.isFinite(dd[j]))break;
        done[j]=true;for(const e of adj[j])if(dd[j]+e.cost<dd[e.to]){dd[e.to]=dd[j]+e.cost;pp[e.to]=j;}
      }
      dist.push(dd);prev.push(pp);
    }
    const ends=objs.map((_,i)=>states.map((s,j)=>[s,j]).filter(([s])=>s[i]==="R"&&totals(s)[0]<=b.steady).map(x=>x[1]));
    function path(i,j){if(!Number.isFinite(dist[i][j]))throw Error("unreachable");let p=[j];while(j!==i){j=prev[i][j];if(j<0||p.length>N)throw Error("bad path");p.push(j)}return p.reverse();}
    return {states,idx,adj,dist,ends,path};
  }
  function oracle(g,trace){
    let dp=Array(g.states.length).fill(Infinity);dp[g.idx.get(initial)]=0;const hist=[];
    for(const ch of trace){const i=objs.findIndex(o=>o.id===ch),next=Array(dp.length).fill(Infinity),pred=Array(dp.length).fill(-1);
      for(let a=0;a<dp.length;a++)if(Number.isFinite(dp[a]))for(const b of g.ends[i]){
        const c=dp[a]+g.dist[a][b]+hold(g.states[b]);if(c<next[b]){next[b]=c;pred[b]=a;}
      }dp=next;hist.push(pred);
    }
    let k=dp.indexOf(Math.min(...dp));if(!Number.isFinite(dp[k]))return null;
    const cost=dp[k],ends=[];for(let t=hist.length-1;t>=0;t--){ends.push(k);k=hist[t][k];}return {cost,ends:ends.reverse()};
  }
  function replay(g,trace,ends,planning){
    let cur=g.idx.get(initial),cost=0,transition=0,retention=0,peakM=0,peakD=0;const steps=[];
    for(let t=0;t<trace.length;t++){
      const j=ends[t],req=objs.findIndex(o=>o.id===trace[t]),path=planning.path(cur,j);
      if(!g.ends[req].includes(j))throw Error("bad requested state");
      let step=0;
      for(let l=1;l<path.length;l++){const e=g.adj[path[l-1]].find(e=>e.to===path[l]);if(!e)throw Error("illegal transition");step+=e.cost;peakM=Math.max(peakM,e.peakMem);peakD=Math.max(peakD,e.peakDisk);}
      const h=hold(g.states[j]);const [m,d]=totals(g.states[j]);peakM=Math.max(peakM,m);peakD=Math.max(peakD,d);transition+=step;retention+=h;cost+=step+h;
      steps.push({request:trace[t],states:path.map(i=>g.states[i]),transition:step,retention:h});cur=j;
    }return {cost,transition,retention,peakM,peakD,steps};
  }
  function online(g,plan,trace,kind){
    let cur=g.idx.get(initial);const count=objs.map(()=>1),ends=[];
    const penalty=(s,i)=>{const o=objs[i];return s[i]==="R"?0:s[i]==="C"?o.unzip:s[i]==="D"?o.read:(kind==="biased"&&i===1?15:o.regen);};
    for(const ch of trace){const i=objs.findIndex(o=>o.id===ch);count[i]++;let j=-1,best=Infinity;
      for(const v of plan.ends[i]){
        const h=kind==="myopic"?0:objs.reduce((z,_,k)=>z+count[k]/count.reduce((a,b)=>a+b,0)*penalty(plan.states[v],k),0)*3;
        const val=plan.dist[cur][v]+hold(plan.states[v])+h;if(val<best){best=val;j=v;}
      }
      if(j<0)return null;ends.push(j);cur=j;
    }return replay(g,trace,ends,plan);
  }
  const rows=[],checks=[];
  for(const b of budgets){
    const g=graph(b),bad=graph(b,true);
    for(const [name,trace] of Object.entries(traces)){
      const opt=oracle(g,trace);if(!opt)throw Error("no oracle");
      const exact=replay(g,trace,opt.ends,g);if(exact.cost!==opt.cost)throw Error("DP replay mismatch");
      const runs={offline:exact,myopic:online(g,g,trace,"myopic"),history:online(g,g,trace,"history"),biased:online(g,bad,trace,"biased")};
      for(const [policy,x] of Object.entries(runs)){
        if(!x||x.cost<opt.cost||x.peakM>b.peak||x.peakD>b.disk||x.steps.some(s=>s.states.some(v=>v[3]==="G")))throw Error("constraint failed");
        rows.push({budget:b.name,trace:name,policy,...x});
      }
    }
    // Independent enumeration of all feasible endpoint pairs for the two-request prefix.
    const start=g.idx.get(initial);let brute=Infinity;
    for(const a of g.ends[0])for(const u of g.ends[3])brute=Math.min(brute,g.dist[start][a]+hold(g.states[a])+g.dist[a][u]+hold(g.states[u]));
    checks.push({budget:b.name,states:g.states.length,bruteAU:brute,dpAU:oracle(g,"AU").cost,pass:brute===oracle(g,"AU").cost});
  }
  const impossible=graph({steady:2,peak:2,disk:3});
  const refused=oracle(impossible,"U")===null&&online(impossible,impossible,"U","history")===null;
  if(!refused||checks.some(c=>!c.pass))throw Error("negative test failed");
  const summary=rows.map(({budget,trace,policy,cost,transition,retention,peakM,peakD})=>({budget,trace,policy,cost,transition,retention,peakM,peakD}));
  return {schema:1,model:{objects:objs,initial,traces,budgets,unit:"abstract weighted cost units, not ms; hold=2*RAM slots+disk slots per request",historyHeuristic:"3 times observed frequency weighted immediate restoration estimate",biased:"B regeneration estimated 15, actual 150"},checks,refused,summary,rows};
}
console.log(JSON.stringify(experiment(), null, 2));
