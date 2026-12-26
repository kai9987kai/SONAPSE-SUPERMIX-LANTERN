/* A side-specific, reversible view over the ordinary replay format. */
'use strict';
function createLossPanel({bank,$,icon,pad,mark,jump,download,configure,get,pause}) {
  const modal=$('lossPanel'),size=4;
  let report,selected=null,page=0,rows=[],back=null;
  const fallback='Select a signal to see the trials that removed it.';
  const count=n=>n.toLocaleString('en-US');
  const letter=s=>'ABCDEF'[s.key];
  const port=s=>s.port===7?'receipt':'sensor '+s.port;
  const describe=s=>'Tick '+pad(s.tick)+' · key '+letter(s)+' · '+port(s)+' '+mark(s.value);
  const short=s=>'T'+pad(s.tick)+' · '+letter(s)+' · '+(s.port===7?'Receipt':'S'+s.port)+' '+mark(s.value);
  const hitCount=mask=>mask.toString(2).split('1').length-1;
  function hint() {
    $('lossHover').textContent=selected===null?fallback:'Filtering by '+describe(report.signals[selected]);
  }
  function plot() {
    const {signals,trials}=report;
    const singles=new Set(),pairs=new Set();
    for (const trial of trials) if (trial.minimal) {
      for (const n of trial.drop) (trial.drop.length===1?singles:pairs).add(n);
    }
    const ticks=new Map();
    signals.forEach((s,i)=>{
      if (!ticks.has(s.tick)) ticks.set(s.tick,new Map());
      ticks.get(s.tick).set(s.port,i);
    });
    let grid='<div class="loss-labels"><b>Tick</b><span>S1</span><span>S2</span><span>S3</span><span>R</span></div>';
    for (const [t,at] of ticks) {
      grid+='<div class="loss-column"><b>'+pad(t)+'</b>';
      for (const p of [1,2,3,7]) {
        const id=at.get(p);
        if (id===undefined) {grid+='<i></i>';continue;}
        const s=signals[id],type=singles.has(id)?'single':pairs.has(id)?'double':'neither';
        const title=describe(s)+' · '+({single:'One loss changes the outcome',double:'Only in a pair',neither:'No minimal change'})[type];
        grid+='<button data-signal="'+id+'" class="'+type+'" aria-pressed="false" title="'+title+
          '" aria-label="'+title+'">'+mark(s.value)+'</button>';
      }
      grid+='</div>';
    }
    $('lossGrid').innerHTML=grid;$('lossMap').hidden=!signals.length;
    $('lossGrid').scrollLeft=0;
  }
  function listing() {
    const {signals,trials}=report,kind=$('lossFilter').value;
    rows=[];
    trials.forEach((r,i)=>{
      if ((kind==='all'||r[kind])&&(selected===null||r.drop.includes(selected))) rows.push(i);
    });
    page=Math.max(0,Math.min(page,Math.ceil(rows.length/size)-1));
    const start=page*size,end=Math.min(start+size,rows.length);
    $('lossPrev').disabled=page===0;$('lossNext').disabled=end===rows.length;
    $('lossRange').textContent=rows.length?count(start+1)+'–'+count(end)+' of '+count(rows.length):'0 trials';
    $('lossClear').hidden=selected===null;
    for (const b of $('lossGrid').querySelectorAll('button')) b.setAttribute('aria-pressed',+b.dataset.signal===selected);
    hint();
    if (!rows.length) {
      const none=!signals.length?'No eligible inputs reached this controller.':
        kind==='minimal' && selected===null?'No single or paired loss changed this outcome. Try All trials to inspect the commands.':
        'No trials match this filter. Try All trials or choose a different signal.';
      $('lossRows').innerHTML='<p>'+none+'</p>';
      return;
    }
    $('lossRows').innerHTML=rows.slice(start,end).map(i=>{
      const r=trials[i],state=r.win?'Pass':'Fail';
      const detail=r.first===null?'Commands unchanged':'First change at tick '+r.first+(r.rerouted?' · route changed':'');
      return '<button data-trial="'+(i+1)+'"><span class="loss-id">#'+(i+1)+'</span>'+
        '<span class="loss-data"><strong>'+r.drop.map(n=>'<span>'+short(signals[n])+'</span>').join('')+'</strong>'+
        '<small>'+detail+'</small></span><span class="loss-result '+(r.flipped?'flip':'')+'">'+state+' · '+hitCount(r.hits)+'/4</span>'+
        icon('arrow')+'</button>';
    }).join('');
  }
  function load(side) {
    const {config,edits,tick}=get();
    report=Omissions.scan(bank,config,edits,tick,side);
    const {signals,trials,baseline,blocked}=report;
    const n=signals.length,one=trials.slice(0,n).filter(t=>t.flipped).length;
    const two=trials.slice(n).filter(t=>t.flipped).length;
    const both=trials.slice(n).filter(t=>t.minimal).length;
    selected=null;page=0;
    $('lossFilter').value='minimal';
    for (const b of $('lossSides').querySelectorAll('button')) b.setAttribute('aria-pressed',b.dataset.side===side);
    $('lossOverview').textContent=config[side]+(baseline.win?' passed':' failed')+' with '+hitCount(baseline.hits)+
      ' of 4 correct. Tested '+count(trials.length)+' ways to remove one or two of '+n+' signals.'+
      (blocked?' Manual erasures excluded '+blocked+' signals.':'');
    $('lossStats').innerHTML=[[one,n,'Single losses'],[two,trials.length-n,'Pair losses'],[both,null,'Require both']].map(
      ([v,total,title])=>'<div><b>'+count(v)+(total===null?'':' <small>/ '+count(total)+'</small>')+'</b><span>'+title+'</span></div>').join('');
    $('lossStats').setAttribute('aria-label','Trials that changed the outcome');
    plot();listing();
    if (modal.open) focusGrid();
  }
  function show() {
    modal.showModal();
    modal.scrollTop=0;
    focusGrid();
  }
  $('lossBtn').onclick=()=>{
    pause();
    const {config}=get();
    $('lossSides').innerHTML=['A','B'].map(s=>'<button data-side="'+s+'" class="'+s.toLowerCase()+'">'+s+' · '+config[s]+'</button>').join('');
    $('lossNotes').open=false;
    load('A');show();
  };
  $('lossSides').onclick=e=>{
    const s=e.target.closest('[data-side]')?.dataset.side;
    if (s&&s!==report.side) load(s);
  };
  $('lossSave').onclick=()=>{
    const {panel,family,index,fit}=report.source.config;
    download('lantern2-omissions-'+panel+'-'+family+'-'+index+'-'+fit+'-'+report.side+'.json',JSON.stringify(report));
  };
  const grid=$('lossGrid');
  function arrows() {
    const max=grid.scrollWidth-grid.clientWidth;
    $('lossScroll').hidden=max<=1;
    $('lossEarlier').disabled=grid.scrollLeft<=1;
    $('lossLater').disabled=grid.scrollLeft>=max-1;
  }
  function focusGrid() {
    const target=grid.querySelector('[aria-pressed="true"]')||grid.querySelector('.single')||grid.querySelector('.double');
    if (target && grid.scrollWidth>grid.clientWidth) {
      grid.scrollLeft+=target.getBoundingClientRect().left-grid.getBoundingClientRect().left-grid.clientWidth*.55;
    }
    arrows();
  }
  grid.onscroll=arrows;
  new ResizeObserver(arrows).observe(grid);
  $('lossEarlier').onclick=()=>{grid.scrollLeft-=grid.clientWidth-75;};
  $('lossLater').onclick=()=>{grid.scrollLeft+=grid.clientWidth-75;};
  grid.onclick=e=>{
    const button=e.target.closest('[data-signal]');
    if (!button) return;
    const n=+button.dataset.signal;
    selected=selected===n?null:n;page=0;
    if (selected!==null) $('lossFilter').value='all';
    listing();
  };
  grid.onpointerover=grid.onfocusin=e=>{
    const button=e.target.closest('[data-signal]');
    if (button) $('lossHover').textContent=button.title;
  };
  grid.onpointerleave=grid.onfocusout=hint;
  $('lossFilter').onchange=()=>{page=0;listing();};
  $('lossClear').onclick=()=>{selected=null;page=0;listing();};
  $('lossPrev').onclick=()=>{page--;listing();};
  $('lossNext').onclick=()=>{page++;listing();};
  $('lossRows').onclick=e=>{
    const b=e.target.closest('[data-trial]');
    if (!b) return;
    const number=+b.dataset.trial;
    const row=report.trials[number-1],replay=Omissions.open(bank,report,number-1);
    back={source:report.source,side:report.side,number,selected,page,filter:$('lossFilter').value};
    modal.close();
    configure(replay.config,replay.tick,replay.edits);
    const changes=row.drop.map(i=>{
      const s=report.signals[i];
      return jump(s.tick,'tick '+pad(s.tick))+' '+port(s)+' for key '+letter(s);
    });
    $('lossMessage').innerHTML='<strong>Trial #'+number+' · '+report.side+'</strong> Removed '+changes.join(' and ')+'. '+
      (row.first===null?'Commands unchanged.':'First changed command at '+jump(row.first)+'. ')+
      (row.rerouted?'The route changed. ':'')+(row.flipped?(row.win?'Fail → pass.':'Pass → fail.'):'Outcome unchanged.');
    $('lossBanner').hidden=false;
    $('lossBanner').scrollIntoView({block:'nearest'});
    $('lossBack').focus({preventScroll:true});
  };
  $('lossBack').onclick=()=>{
    const {config,tick,edits}=back.source;
    configure(config,tick,edits);load(back.side);
    selected=back.selected;page=back.page;$('lossFilter').value=back.filter;
    listing();show();
    $('lossRows').querySelector('[data-trial="'+back.number+'"]')?.focus();
  };
}
