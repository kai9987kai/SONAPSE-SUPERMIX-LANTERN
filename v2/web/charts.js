/* All interactive comparisons are descriptive and paired on the archived layout and fit. */
'use strict';
function createResults({bank,$,options,arms,label,panels,modes,families,filtered,icon,download,open}) {
  const d=bank.data, summary=d.summary;
  const fmt=n=>n.toLocaleString('en-US');
  const pct=n=>(100*n).toFixed(2)+'%';
  const pp=n=>(n>0?'+':n<0?'−':'')+(100*Math.abs(n)).toFixed(2)+' pp';
  const armIndex=a=>d.arms.indexOf(a);
  const selected=q=>q.load==='all'?0:Number(q.load)-1;
  let q, buckets, current, lastCfg;
  const cursors=new Map();

  function enter(c) {
    const key=JSON.stringify(c);
    if (key!==lastCfg) {
      lastCfg=key;
      q={panel:['practice','sensitivity'].includes(c.panel)?'primary':c.panel,family:'all',mode:c.panel==='stress'?c.mode:'mixed',
         fit:'all',load:String(c.load),A:c.A,B:c.B};
    }
    arrange(); redraw();
  }
  function arrange() {
    const decks=d.decks[q.panel], names=Object.keys(decks);
    if (q.family!=='all' && !names.includes(q.family)) q.family='all';
    const choices=Object.keys(decks[names[0]].modes);
    if (!choices.includes(q.mode)) q.mode='mixed';
    options($('resPanel'),filtered(panels,['primary','confirmation','stress','valid']),q.panel);
    options($('resFamily'),[['all','Both'],...filtered(families,names)],q.family);
    options($('resMode'),filtered(modes,choices),q.mode);
    $('resMode').disabled=choices.length===1;
    options($('resFit'),[['all','All fits'],...d.fits.map(n=>[n,n])],q.fit);
    for (const s of ['A','B']) options($('res'+s),arms(),q[s]);
    $('resLoad').value=q.load;
  }
  function build() {
    const decks=d.decks[q.panel], ai=armIndex(q.A), bi=armIndex(q.B);
    const lists=Array.from({length:6},()=>({n:0,total:d.arms.map(()=>0),rescues:[],losses:[],joint:0}));
    for (const [family,deck] of Object.entries(decks)) {
      if (q.family!=='all' && q.family!==family) continue;
      for (let i=0;i<deck.count;i++) for (const load of d.loads) for (let f=0;f<5;f++) {
        if (q.fit!=='all' && d.fits[f]!==Number(q.fit)) continue;
        const pos=deck.modes[q.mode]+((i*5+load-2)*5+f)*d.arms.length*4;
        if (pos<0||pos+d.arms.length*4>bank.scores.length) throw Error('Invalid score range');
        const a=bank.scores[pos+ai*4+3]&1,b=bank.scores[pos+bi*4+3]&1;
        const row=lists[load-1];row.n++;
        for (let j=0;j<d.arms.length;++j) row.total[j]+=bank.scores[pos+j*4+3]&1;
        if (a!==b) {
          const diff=bank.scores[pos+ai*4]^bank.scores[pos+bi*4];
          const decision=[1,2,4,8].findIndex(mask=>diff&mask);
          const example={index:i,load,fit:d.fits[f],family,tick:Lantern2.requests[decision]};
          (a?row.rescues:row.losses).push(example);
        } else row.joint+=a;
      }
    }
    const all=lists[0];
    for (const row of lists.slice(1)) {
      all.n+=row.n;all.joint+=row.joint;
      for (let j=0;j<d.arms.length;++j) all.total[j]+=row.total[j];
      all.rescues.push(...row.rescues);all.losses.push(...row.losses);
    }
    if (['primary','confirmation'].includes(q.panel) && q.fit==='all' && q.family==='all') {
      const panel=summary.panels[q.panel];
      if (all.n!==panel.n || d.arms.some((name,j)=>all.total[j]!==panel.totals[name]))
        throw Error('Totals disagree with the archived panel');
    }
    return lists;
  }
  function graph() {
    const pos=i=>51+110*i, y=fraction=>207-fraction*180;
    let svg='<svg viewBox="0 0 523 246" role="img" aria-label="Success rates by active key count">';
    for (const v of [0,.25,.5,.75,1]) {
      svg+='<path d="M51 '+y(v)+'H501" stroke="#dce4ec" stroke-dasharray="4 4"/>'+
        '<text x="40" y="'+(y(v)+4)+'" text-anchor="end">'+v*100+'%</text>';
    }
    if (q.load!=='all') svg+='<rect x="'+(pos(Number(q.load)-2)-20)+'" y="12" width="40" height="207" rx="9" fill="#365b9812"/>';
    for (const s of ['B','A']) {
      const a=armIndex(q[s]), color=s==='A'?'#007d6e':'#ac5314';
      const pts=buckets.slice(1).map((r,i)=>[pos(i),y(r.total[a]/r.n),pct(r.total[a]/r.n)]);
      svg+='<path d="M'+pts.map(t=>t[0]+','+t[1]).join(' L')+'" fill="none" stroke="'+color+
        '" stroke-width="'+(s==='A'?3:3.5)+'" stroke-linejoin="round" '+(s==='B'?'stroke-dasharray="7 5"':'')+'/>';
      for (const [x,v,p] of pts) svg+='<circle cx="'+x+'" cy="'+v+'" r="'+(s==='A'?4.5:7)+'" fill="white" stroke="'+color+'" stroke-width="2.5"><title>'+s+' · '+q[s]+' '+p+'</title></circle>';
    }
    for (let i=0;i<5;++i) svg+='<text x="'+pos(i)+'" y="234" text-anchor="middle">'+(2+i)+'</text>'+
      '<rect x="'+(pos(i)-38)+'" y="10" width="76" height="230" fill="transparent" data-load="'+(i+2)+'"><title>'+
      (i+2)+' keys · '+['A','B'].map(s=>q[s]+' '+pct(buckets[i+1].total[armIndex(q[s])]/buckets[i+1].n)).join(' · ')+'</title></rect>';
    $('chart').innerHTML=svg+'</svg><div class="chart-key"><span class="a">A · '+q.A+'</span><span class="b">B · '+q.B+'</span><span>Active keys</span></div>';
  }
  function comparison() {
    const r=current, x=r.rescues.length, y=r.losses.length, a=r.total[armIndex(q.A)], b=r.total[armIndex(q.B)];
    const bars=[[x,'#0d907f'],[r.joint,'#a2b0c4'],[r.n-x-y-r.joint,'#d9e1ec'],[y,'#d07731']];
    const title=q.load==='all'?'All key counts':q.load+' active keys';
    $('pair').innerHTML='<div class="tag">'+title+' · '+fmt(r.n)+' pairs</div>'+
      '<h2>'+q.A+' versus '+q.B+'</h2><div class="pair-delta">'+pp((a-b)/r.n)+'</div>'+
      '<div class="rates"><b class="a">A &nbsp; '+pct(a/r.n)+'</b><b class="b">B &nbsp; '+pct(b/r.n)+'</b></div>'+
      '<div class="outcome-bars">'+bars.map(([n,col])=>'<span style="width:'+(100*n/r.n)+'%;background:'+col+'"></span>').join('')+'</div>'+
      '<p>Both passed '+fmt(r.joint)+' · Both failed '+fmt(r.n-x-y-r.joint)+'</p>'+
      '<div class="open-examples"><button data-case="rescues" class="a" '+(!x?'disabled':'')+'>'+fmt(x)+' A-only wins '+icon('arrow')+'</button>'+
      '<button data-case="losses" class="b" '+(!y?'disabled':'')+'>'+fmt(y)+' B-only wins '+icon('arrow')+'</button></div>'+
      '<p class="small">Open a win at the first different command. Return to cycle through cases.</p>';
  }
  function table() {
    const r=current, base=r.total[armIndex(q.B)];
    const rows=d.arms.map((arm,i)=>({arm,w:r.total[i],...d.sizes[arm],...d.timing.profiles[arm]})).sort((a,b)=>b.w-a.w||a.total-b.total);
    $('cohort').textContent=panels[q.panel]+' · '+(q.family==='all'?'Both mechanisms':families[q.family])+
      ' · '+modes[q.mode]+' · '+fmt(r.n)+' missions each. Choose an arm to compare it as A.';
    $('leaderboard').innerHTML='<table><thead><tr><th>Controller</th><th>Success</th><th>Wins</th><th>vs B</th><th>State</th><th>Native data</th><th>Median</th></tr></thead><tbody>'+
      rows.map(row=>'<tr class="'+(row.arm===q.A?'a':row.arm===q.B?'b':'')+'"><th><button data-arm="'+row.arm+'">'+label(row.arm)+'</button></th>'+
      '<td>'+pct(row.w/r.n)+'</td><td>'+fmt(row.w)+'</td><td>'+pp((row.w-base)/r.n)+'</td><td>'+row.state+' B</td><td>'+
      row.total+' B</td><td>'+row.median_ns.toFixed(1)+' ns</td></tr>').join('')+'</tbody></table>';
    return rows;
  }
  function findings() {
    const p=summary.panels.primary.intervals.macro, c=summary.panels.confirmation.intervals.macro;
    const item=(name,left,right)=>'<article><h3>'+name+'</h3><b>'+pp(left.delta)+'</b><span>Primary</span><b>'+pp(right.delta)+'</b><span>Confirmation</span></article>';
    $('findings').innerHTML=item('4 vs 3 slots · capacity interaction',p.capacity,c.capacity)+item('ECHO vs RULE · all loads',p.feedback,c.feedback)+
      '<article><h3>Where ECHO lost</h3><b>'+pp(summary.stress.burst.feedback.delta)+'</b><span>vs RULE on burst</span>'+
      '<button class="inline" id="burstResults">Inspect the stress screen</button></article>';
    $('burstResults').onclick=()=>{
      q={panel:'stress',mode:'burst',family:'all',fit:'all',load:'all',A:'ECHO',B:'RULE'};arrange();redraw();
    };
    const labels={capacity:'Capacity interaction',presence:'Key availability',feedback:'ECHO − RULE',credit:'ECHO − MUTE'};
    let body='<p>The three headline findings stay fixed when you filter. The controls above give descriptive paired counts. The intervals below use both held families and all five fits.</p>'+
      '<h3>Predeclared comparisons</h3><div class="table-wrap"><table><thead><tr><th>Panel</th><th>Contrast</th><th>Difference</th><th>95% interval</th><th>Adjusted lower</th></tr></thead><tbody>';
    for (const panel of ['primary','confirmation']) for (const [key,title] of Object.entries(labels)) {
      const r=summary.panels[panel].intervals.macro[key];
      body+='<tr><th>'+panels[panel]+'</th><td>'+title+'</td><td>'+pp(r.delta)+'</td><td>'+pp(r.low)+' to '+pp(r.high)+'</td><td>'+pp(r.adjusted_low)+'</td></tr>';
    }
    $('methodBody').innerHTML=body+'</tbody></table></div><p>The capacity interaction subtracts the three-key P4 minus S3 gap from the four-key gap. Their actions matched exactly through three keys. Availability counts a stored target at the last request. The selected baseline won validation. Its fixed rule adds two votes for the confirmed sign to new evidence.</p>'+
      '<h3>How to read these numbers</h3><p>16,384 crossed bootstrap samples preserve paired layouts, loads and shared fit labels. The one-sided lower bounds use 0.05 divided by eight. The named mechanisms have equal weight. Repeated fits and conditions share layouts. Stress results are descriptive. Correlated faults and stale feedback remain limitations.</p>'+
      '<p>Native data counts weights, persistent state, bounded stack, numeric constants and input/output buffers on the recorded GCC build. Median nanoseconds per step use 100 batches of 960 public frames on fit 113. Browser memory is separate. All results are internal and synthetic.</p>';
  }
  function redraw() { buckets=build();current=buckets[selected(q)];graph();comparison();table(); }
  $('chart').onclick=e=>{
    const load=e.target.closest('[data-load]')?.dataset.load;
    if (load) {q.load=load;$('resLoad').value=load;redraw();}
  };
  $('leaderboard').onclick=e=>{
    const arm=e.target.closest('[data-arm]')?.dataset.arm;
    if (arm) {q.A=arm;$('resA').value=arm;redraw();}
  };
  $('pair').onclick=e=>{
    const key=e.target.closest('[data-case]')?.dataset.case;
    if (!key || !current[key].length) return;
    const token=JSON.stringify(q)+key, cursor=cursors.get(token)||0;
    const {tick,...params}=current[key][cursor%current[key].length];
    cursors.set(token,cursor+1);
    const cfg={...q,...params};
    lastCfg=JSON.stringify(cfg);
    open(cfg,tick);
  };
  for (const field of ['panel','mode','family','fit','A','B','load']) {
    const el=$('res'+field[0].toUpperCase()+field.slice(1));
    el.onchange=()=>{q[field]=el.value;arrange();redraw();};
  }
  $('downloadCsv').onclick=()=>{
    const out=['panel,family,mode,fit,load,controller,wins,trials,success_fraction,reference,wins_minus_reference,state_bytes,total_bytes,median_ns'];
    for (const row of table()) out.push([q.panel,q.family,q.mode,q.fit,q.load,row.arm,row.w,current.n,row.w/current.n,
      q.B,row.w-current.total[armIndex(q.B)],row.state,row.total,row.median_ns].join(','));
    download('lantern2-'+q.panel+'-'+q.mode+'.csv',out.join('\n')+'\n','text/csv');
  };
  findings();
  return {enter};
}
