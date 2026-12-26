/* Exhaustive sensor dropout on a live branch. No writes to the score archive. */
const Omissions = (() => {
  'use strict';

  function changes(report, ids) {
    const {source,side,signals}=report;
    const byTick=new Map();
    for (const id of ids) {
      const {tick,port}=signals[id];
      if (port===7) {
        byTick.set(tick,{tick,side,kind:'receipt',value:0});
      } else {
        if (!byTick.has(tick)) {
          const raw=source.trace[side][tick][0];
          const value=[2,4,6].map(j=>parseInt(raw.slice(j,j+2),16)).map(v=>v===255?-1:v);
          byTick.set(tick,{tick,side,kind:'votes',value});
        }
        byTick.get(tick).value[port-1]=0;
      }
    }
    return source.edits.filter(e=>e.side!==side||!byTick.has(e.tick)).concat([...byTick.values()])
      .sort((a,b)=>a.tick-b.tick||a.side.localeCompare(b.side));
  }

  function scan(bank,config,edits,tick,side) {
    if (!['A','B'].includes(side)) throw Error('Choose A or B');
    const source=bank.export(config,edits,tick);
    const run=bank.run(config,edits), base=run[side];
    const {choices,hits,win}=base;
    const signals=[],trials=[];
    const report={schema:'LNT2-omissions/1',source,side,signals,blocked:0,baseline:{choices,hits,win},trials};
    const last=base.history.findLast(h=>h.action).tick;
    for (const h of base.history) {
      if (h.tick>=last) break;
      for (const port of [1,2,3,7]) {
        if (!h.frame[port]) continue;
        if (h.edit?.kind==='erase') {report.blocked++;continue;}
        signals.push({tick:h.tick,key:h.key,port,value:h.frame[port]===255?-1:1});
      }
    }
    const machine=bank.machine(config.fit,config[side]);
    function evaluate(drop) {
      const applied=changes(report,drop).filter(e=>e.side===side);
      let first=null,rerouted=false;
      const out=bank.simulate(run.scene,machine,applied,(t,m,action)=>{
        if (!action) return;
        const old=base.history[t];
        if (first===null && old.action!==action) first=t;
        if (old.key!==m.frame[0]) rerouted=true;
      });
      const flipped=out.win!==win;
      const minimal=flipped&&(drop.length===1||drop.every(k=>!trials[k].flipped));
      if (flipped && first===null) throw Error('Changed outcome without a changed command');
      trials.push({drop,choices:out.choices,hits:out.hits,win:out.win,first,rerouted,flipped,minimal});
    }
    for (let i=0;i<signals.length;i++) evaluate([i]);
    for (let i=0;i<signals.length;i++) for (let j=i+1;j<signals.length;j++) evaluate([i,j]);
    return report;
  }

  function open(bank,report,index) {
    const {source,side,signals}=report,row=report.trials[index];
    const other=side==='A'?'B':'A';
    const at=row.first??signals[row.drop[0]].tick;
    const edits=changes(report,row.drop);
    const next=bank.run(source.config,edits)[side];
    const replay=bank.export(source.config,edits,at);
    if (next.choices!==row.choices||next.hits!==row.hits||next.win!==row.win||
        JSON.stringify(replay.trace[other])!==JSON.stringify(source.trace[other])) {
      throw Error('Could not reproduce omission trial');
    }
    return replay;
  }
  return {scan,open};
})();
if (typeof module!=='undefined' && module.exports) module.exports=Omissions;
