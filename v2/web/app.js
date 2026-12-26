(() => {
'use strict';
const L=Lantern2, $=id=>document.getElementById(id);
const data=JSON.parse($('bank').textContent);
const armNames={S3:'3 slots',P4:'4 packed slots',P6:'6 packed slots',NOW:'Reactive',LAST:'Last sign',
  SUM:'Vote sum',LEAK:'Leaky buffer',TRUST:'Trust receipt',RULE:'Fixed rule',CUE:'Cue only',
  ECHO:'Learned credit',MUTE:'Muted credit',INVERT:'Inverted credit'};
const panels={primary:'Primary',confirmation:'Confirmation',stress:'Stress',valid:'Validation',practice:'Practice',sensitivity:'Reliability'};
const families={relay:'Relay',offset:'Offset',turntable:'Turntable',switchyard:'Switchyard'};
const modes={mixed:'Mixed',clean:'Clean',blackout:'Blackout',invert:'Reversed',burst:'Burst',volatile:'Volatile',silent:'Silent',permuted:'Renamed'};
for (let i=0;i<16;++i) {
  const flags=['none','1','2','both'];
  modes['mask'+String(i).padStart(2,'0')]='Shift '+flags[i&3]+' · flip '+flags[i>>2];
}
const cases={
  capacity:{panel:'primary',family:'turntable',mode:'mixed',load:4,index:18,fit:113,A:'P4',B:'S3'},
  credit:{panel:'primary',family:'switchyard',mode:'mixed',load:4,index:5,fit:113,A:'ECHO',B:'RULE'},
  burst:{panel:'stress',family:'turntable',mode:'burst',load:5,index:3,fit:113,A:'ECHO',B:'RULE'}
};
const initialTick={capacity:12,credit:30,burst:35};
const goals={
  relay:'The first two keys repeat. Get at least three of four commands right.',
  offset:'Both keys rotate two places. Get at least three of four commands right.',
  turntable:'The first two commands steer the last two requests. Get at least three right, including the final one.',
  switchyard:'Unlike commands cross the routes. Get both outputs and at least one input right.'
};
const armInfo={
  S3:'Three four-byte records. On overflow, evict the lowest priority score.',
  P4:'Four three-byte records. The key and signed reading share one byte.',
  P6:'Six two-byte records. Age stops at 15 and each key has room.',
  NOW:'Uses the current public frame. No persistent record.',
  LAST:'Keep the last nonzero majority sign for each key.',
  SUM:'Add signed votes by key, saturating at ±7.',
  LEAK:'Halve old evidence before each write. Keep the two newest signed keys.',
  TRUST:'Use the last confirmed sign when available, otherwise sum the votes.',
  RULE:'Add two votes for the confirmed sign to the evidence since that receipt.',
  CUE:'Learned cue-only weights. Ignores the returned reward.',
  ECHO:'Combine new evidence with a confirmed sign using weights fitted from public feedback.',
  MUTE:'Use ECHO weights with the feedback channel suppressed.',
  INVERT:'Use ECHO weights with the feedback sign reversed.'
};
let bank, c={...cases.capacity}, tick=12, edits=[], run, original, timer=null, toastTimeout, view='bench', results;
const icon=name=>'<svg aria-hidden="true"><use href="#i-'+name+'"/></svg>';
const keyName=i=>L.alphabet[i];
const num=n=>n>0?'+'+n:n<0?'−'+(-n):'0';
const mark=n=>n>0?'+':n<0?'−':'·';
const pad=n=>String(n).padStart(2,'0');
const label=a=>a+' · '+armNames[a];
function options(node, list, value) {
  node.replaceChildren(...list.map(([id,name])=>new Option(name,String(id))));
  node.value=String(value);
}
const filtered=(dict,names)=>names.map(k=>[k,dict[k]]);
const arms=()=>data.arms.map(a=>[a,label(a)]);
function toast(message) {
  clearTimeout(toastTimeout);
  $('toast').textContent=message; $('toast').hidden=false;
  toastTimeout=setTimeout(()=>$('toast').hidden=true,4300);
}
function setControls() {
  const decks=data.decks[c.panel], deck=decks[c.family];
  options($('panel'),Object.entries(panels),c.panel);
  options($('family'),filtered(families,Object.keys(decks)),c.family);
  options($('mode'),filtered(modes,Object.keys(deck.modes)),c.mode);
  $('mode').disabled=Object.keys(deck.modes).length===1;
  $('mode').parentElement.title=$('mode').disabled?'Choose Stress or Practice to change the signals':'Signal conditions';
  options($('fit'),data.fits.map(v=>[v,v]),c.fit);
  $('layout').max=deck.count-1; $('layout').value=c.index;
  $('lastLayout').textContent='0–'+(deck.count-1);
  $('loads').innerHTML=data.loads.map(n=>'<button data-load="'+n+'" aria-pressed="'+(c.load===n)+'"'+
    (deck.fixed && deck.fixed!==n?' disabled':'')+'>'+n+'</button>').join('');
  $('mode').title=modes[c.mode];
  for (const side of L.channels) options($('arm'+side),arms(),c[side]);
  for (const btn of $('examples').querySelectorAll('button')) {
    const example=cases[btn.dataset.preset];
    btn.setAttribute('aria-pressed',!edits.length&&Object.keys(example).every(k=>example[k]===c[k]));
  }
  $('path').textContent=(edits.length?'Edited branch':c.panel==='practice'?'Practice':'Verified replay')+
    '  /  '+families[c.family]+' '+String(c.index).padStart(3,'0');
  $('criterion').textContent=goals[c.family];
  $('configLabel').textContent=families[c.family]+' · '+c.load+' keys · '+(deck.fixed?'Reliability':modes[c.mode]);
  $('goResults').firstChild.textContent=deck.fixed?'See reliability map':'Compare all runs';
  $('undoAll').hidden=!edits.length;
  $('branchBar').hidden=!edits.length;
  const outcome=r=>r.win?'pass':'fail';
  if (edits.length) {
    const change=L.channels.map(s=>s+' '+outcome(original[s])+' → '+outcome(run[s])).join(' · ');
    $('branchBar').innerHTML=edits.map(e=>'<button data-jump="'+e.tick+'">'+e.side+' / '+pad(e.tick)+' '+e.kind+'</button>').join('')+
      '<span>Final outcome &nbsp; '+change+'</span>';
  }
}
function configure(next, at=tick, changes=[]) {
  const check=bank.run(next,changes);
  $('lossBanner').hidden=true;
  pause(); c={...next}; edits=changes; tick=at;
  run=check; original=changes.length?bank.run(next):run;
  setControls(); paint();
}
function adjust(fields) {
  const conf={...c,...fields};
  const decks=data.decks[conf.panel];
  if (!Object.hasOwn(decks,conf.family)) conf.family=Object.keys(decks)[0];
  const deck=decks[conf.family];
  if (!Object.hasOwn(deck.modes,conf.mode)) conf.mode=Object.keys(deck.modes)[0];
  if (deck.fixed) conf.load=deck.fixed;
  conf.index=Math.min(conf.index,deck.count-1);
  if (edits.length) toast('Changed the scenario and cleared its temporary edits.');
  configure(conf);
}
function answer(side,h) {
  const arm=c[side], s=L.sign(h.action);
  let glyph='·', main='Listening', note='Wait';
  if (h.action) {
    const correct=s===h.target;
    glyph=mark(s); main='Chose '+(s>0?'positive':'negative');
    note='<span class="'+(correct?'right':'wrong')+'">'+(correct?'Correct':'Missed')+'</span>';
    if (h.action!==h.proposal) main='Forced '+glyph;
  } else if (tick===39) {
    glyph=run[side].win?'✓':'×';main=run[side].win?'Mission passed':'Mission failed';
    note=run[side].hits.toString(2).split('1').length-1+' / 4 right';
  } else if (h.reply!==null) {
    const r=L.signed(h.frame[7]);
    glyph=mark(r);main=r?'Feedback '+num(r):'No receipt';note='For T'+pad(L.requests[h.reply]);
  } else if (h.frame[4]) {
    const v=L.signed(h.frame[1])+L.signed(h.frame[2])+L.signed(h.frame[3]);
    glyph=mark(v); main='Vote '+num(v);note=arm==='NOW'?'Reactive':v?'Write '+keyName(h.key):'No write';
  }
  $('answer'+side).innerHTML='<span class="glyph">'+glyph+'</span><strong>'+main+'</strong><small>'+note+'</small>';
}
function memory(side,h) {
  const arm=c[side], rows=L.rows(arm,h.state), keys=run.scene.keys;
  const slot=Object.hasOwn(L.slots,arm), credit=h.state.length===12&&!slot;
  $('bytes'+side).textContent=h.state.length+' B';
  let html='<div class="mem-title"><span>Key</span><span>Evidence</span><span>'+
    (slot?'Age / Prio':credit?'Credit':arm==='LEAK'?'Recency':'Memory')+'</span></div>';
  for (let k=0;k<6;k++) {
    const row=rows[k], active=keys.includes(k), focus=h.key===k, value=row?.m||0;
    let meta='—';
    if (active) {
      if (!row) meta=slot?'Absent':'None';
      else if (slot) meta=pad(row.age)+' / '+pad(row.priority);
      else if (credit) meta=row.pending?'sent '+mark(row.pending):row.ack?'ack '+mark(row.ack):'—';
      else if (arm==='LEAK') {
        const j=row.recent.findIndex(a=>Math.abs(a)===k+1);
        meta=j<0?'—':j?'previous':'latest';
      } else meta=value?'stored':'empty';
    }
    let bars='';
    for (let i=-7;i<=7;++i) {
      if (i===0) continue;
      const on=i*value>0 && Math.abs(i)<=Math.abs(value);
      bars+='<i'+(on?' class="lit"':'')+'></i>';
    }
    html+='<div class="mem-row'+(focus?' focus':'')+(active?'':' idle')+'"><span class="letter">'+keyName(k)+'</span>'+
      '<span aria-hidden="true" class="meter'+(active&&row?'':' empty')+'">'+bars+'</span>'+
      '<span class="value">'+(row&&active?num(value):'—')+'</span><span class="meta'+
      (focus&&slot&&!row?' missing':'')+'">'+meta+'</span></div>';
  }
  $('memory'+side).innerHTML=html;
  answer(side,h);
}
function signal(h) {
  const f=h.frame;
  if (h.action) return 'Request '+(h.requested+1);
  if (h.reply!==null) return 'Receipt '+(h.reply+1);
  return f[4]?'Sensor pulse':'Wait';
}
function orbit(a,b) {
  const same=a.key===b.key, active=run.scene.keys;
  const point=(r,deg)=>[177+Math.cos(deg*Math.PI/180)*r,145+Math.sin(deg*Math.PI/180)*r];
  const text=(x,y,txt,size,fill='#deedfa',weight=500,ls=0)=>
    '<text x="'+x+'" y="'+y+'" text-anchor="middle" fill="'+fill+'" font-size="'+size+'" font-weight="'+weight+'" letter-spacing="'+ls+'">'+txt+'</text>';
  let g='<svg viewBox="0 0 354 290"><defs>'+
    '<radialGradient id="glow"><stop stop-color="#235470"/><stop offset="1" stop-color="#15293f" stop-opacity="0"/></radialGradient>'+
    '<linearGradient id="wire"><stop stop-color="#65e9ce"/><stop offset="1" stop-color="#ffb273"/></linearGradient>'+
    '<radialGradient id="rim"><stop stop-color="#151f35"/><stop offset=".92" stop-color="#102035"/><stop offset="1" stop-color="#203d52"/></radialGradient></defs>'+
    '<circle cx="177" cy="145" r="144" fill="url(#glow)"/>'+
    '<circle cx="177" cy="145" r="117" stroke="#51819a" stroke-opacity=".6" stroke-dasharray="3 5" fill="none"/>'+
    '<circle cx="177" cy="145" r="99" stroke-width="1.5" stroke="#44738a" fill="none" opacity=".5"/>'+
    '<circle cx="177" cy="145" r="92" stroke-width="2" stroke="url(#wire)" stroke-dasharray="90 40 5 10 24 120" class="orbit-motion" fill="none"/>';
  for (let j=0;j<60;j++) {
    const deg=j*6-90, [x,y]=point(81,deg),[x2,y2]=point(j%5===0?88:84,deg);
    g+='<path d="M'+x+' '+y+'L'+x2+' '+y2+'" stroke="'+(j<=tick*1.5?'#a7e8eb':'#52768e')+'" stroke-width="'+(j%5===0?2:1)+'"/>';
  }
  for (let k=0;k<6;++k) {
    const angle=k*60-90, [x,y]=point(117,angle), [xa,ya]=point(76,angle);
    const live=active.includes(k), left=k===a.key, right=k===b.key, chosen=left||right;
    const color=chosen?(left&&right?'#f1fbff':left?'#67efd3':'#ffb673'):live?'#99bfd7':'#476073';
    if (chosen) {
      if (left) g+='<path d="M-8 145C56 145 '+(x-103)+' '+y+' '+x+' '+y+'" stroke="#66efd3" stroke-width="1.6" fill="none" stroke-dasharray="5 4"/>';
      if (right) g+='<path d="M362 145C298 145 '+(x+103)+' '+y+' '+x+' '+y+'" stroke="#ffb673" stroke-width="1.6" fill="none" stroke-dasharray="5 4"/>';
    }
    g+='<path d="M'+xa+' '+ya+' L'+x+' '+y+'" stroke="'+color+'" opacity=".6"/>';
    if (chosen) g+='<circle cx="'+x+'" cy="'+y+'" r="25" fill="'+color+'" opacity=".12"/>';
    g+='<circle cx="'+x+'" cy="'+y+'" r="'+(chosen?18:15)+'" fill="'+(chosen?color:'#12263c')+'" stroke="'+color+'"/>'+
       text(x,y+5,keyName(k),15,chosen?'#102237':color,680);
  }
  const title=tick===39?'FINISH':signal(a.frame[4]?a:b).toUpperCase();
  const core=same?keyName(a.key):keyName(a.key)+' / '+keyName(b.key);
  g+='<circle cx="177" cy="145" r="73" stroke="#4b7188" stroke-width="1" fill="url(#rim)"/>'+
     text(177,116,title,11,'#a8c8df',550,1.2)+text(177,same?170:162,core,same?57:30,'#f4fcff',650)+
     text(177,189,same?'KEY':'A  /  B',11,'#93b4ce',600,2.1)+'</svg>';
  $('ring').innerHTML=g;
  let message;
  if (a.action) message='<span class="'+(a.action===b.action?'same':'different')+'">'+(a.action===b.action?'Same command':'Different commands')+'</span>';
  else if (a.reply!==null) message='Receipt for tick '+pad(L.requests[a.reply]);
  else if (a.frame[4]||b.frame[4]) {
    const votes=h=>Array.from(h.frame.slice(1,4),x=>'<b>'+mark(L.signed(x))+'</b>').join('');
    message=votes(a)+(votes(a)===votes(b)?'':' / '+votes(b));
  } else message='No new signal';
  $('event').innerHTML=message;
}

function jump(n,title) { return '<button class="inline" data-jump="'+n+'">'+(title||'tick '+n)+'</button>'; }
function lastSeen(side,key) {
  const list=run[side].history;
  for (let j=tick-1;j>=0;--j) if (L.rows(c[side],list[j].state)[key]) return j;
  return -1;
}
function explain(a,b) {
  const k=a.key, name=keyName(k), same=k===b.key;
  const x=L.rows(c.A,a.state)[a.key], y=L.rows(c.B,b.state)[b.key];
  let title=signal(a)+' · Tick '+pad(tick), story='';
  const branch=edits.some(e=>e.tick===tick);
  if (tick===39) {
    title='Mission complete';
    story=L.channels.map(s=>'Controller '+s+' '+(run[s].win?'passed':'failed')+' with '+
      (run[s].hits.toString(2).split('1').length-1)+' of 4 correct.').join(' ')+' '+goals[c.family];
  } else if (a.action) {
    if (!same) {
      title='Routes diverged';
      story='Earlier commands sent A to key '+name+' and B to key '+keyName(b.key)+'. Compare their first two choices at '+jump(12)+' and '+jump(17)+'.';
    } else if (Boolean(x)!==Boolean(y) && Object.hasOwn(L.slots,x?c.B:c.A)) {
      const miss=x?'B':'A', have=x?'A':'B', prior=lastSeen(miss,k), row=x||y;
      title='Missing key · '+name;
      story=c[have]+' holds '+num(row.m)+' for key '+name+'. ';
      if (prior>=0) {
        const e=run[miss].history[prior+1];
        if (e.edit?.kind==='erase') story+=c[miss]+' lost it to a manual edit at '+jump(prior+1)+'. ';
        else story+=c[miss]+' evicted it for key '+keyName(e.key)+' at '+jump(prior+1)+'. ';
      } else story+=c[miss]+' has no record of that key. ';
      story+='The requested sign is '+mark(a.target)+'.';
    } else if (a.requested>=2 && (x?.ack||y?.ack)) {
      const prev=run[x?.ack?'A':'B'].history.slice(0,tick).reverse().find(h=>h.key===k && h.reply!==null);
      const row=x?.ack?x:y;
      title='Delayed feedback · '+name;
      story='The receipt'+(prev?' at '+jump(prev.tick):'')+' gave a sign of '+num(row.ack)+'. New votes total '+num(row.post)+
        '. The correct command is '+mark(a.target)+'.';
    } else {
      story='Both controllers must answer for key '+name+' without a new vote. The correct sign is '+mark(a.target)+'. ';
      story+=a.action===b.action?'They agree.':'They choose opposite signs.';
    }
    if (a.action!==a.proposal||b.action!==b.proposal) story+=' A manual command overrides the model.';
  } else if (a.reply!==null) {
    const when=L.requests[a.reply];
    title='Receipt '+(a.reply+1)+' · '+(tick-when)+' ticks later';
    story='The feedback belongs to the command at '+jump(when)+'. ';
    if (a.frame[7]||b.frame[7]) {
      story+='A received '+num(L.signed(a.frame[7]))+' for '+name+' and B received '+num(L.signed(b.frame[7]))+' for '+keyName(b.key)+'.';
      if (c.mode==='invert'||branch||c.panel==='sensitivity') story+=' This channel can be altered.';
    } else story+='No signed feedback reached either controller.';
  } else {
    const lost=[];
    for (const side of L.channels) {
      const h=run[side].history[tick], old=L.rows(c[side],h.pre), next=L.rows(c[side],h.state);
      if (Object.hasOwn(L.slots,c[side])) old.forEach((v,k)=>{
        if (v&&!next[k]) lost.push(c[side]+' replaced '+keyName(k)+' with '+keyName(h.key)+' in slot '+(v.slot+1)+'.');
      });
    }
    if (lost.length) {title='Eviction · Tick '+pad(tick);story=lost.join(' ');}
    else if (a.frame[4]||b.frame[4]) {
      const total=h=>L.signed(h.frame[1])+L.signed(h.frame[2])+L.signed(h.frame[3]);
      const sum=total(a);
      story='The available channels for '+name+' sum to '+num(sum)+'. ';
      if (sum!==total(b)) story='For key '+name+', the votes reaching A sum to '+num(sum)+
        '. The votes reaching B sum to '+num(total(b))+'.';
      else if (!sum) story+='Opposite votes cancel. No slot is written.';
      else story+='The meters show the resulting evidence, bounded from −7 to +7.';
    } else {
      const upcoming=L.requests.find(t=>t>tick);
      story='No votes arrived. Stored readings persist and occupied slots age.'+(upcoming?' The next decision is at '+jump(upcoming)+'.':' The final receipts are due.');
    }
  }
  $('moment').textContent=(branch?'Edited · ':'')+title;
  $('story').innerHTML=story;
}
function inspector(a,b) {
  if (!$('inspect').open) return;
  const fmt=bytes=>L.hex(bytes).match(/../g)?.join(' ')||'No persistent bytes';
  $('raw').innerHTML=[a,b].map((h,i)=>{
    const side=L.channels[i], arm=c[side], size=data.sizes[arm], row=L.rows(arm,h.state)[h.key];
    const details=!row?'No stored entry for this key.':Object.hasOwn(L.slots,arm)?
      'Slot '+(row.slot+1)+' · age '+row.age+' · priority '+row.priority+' · keep score '+row.keep:
      row.ack!==undefined?'Last sign '+num(row.last)+' · pending '+num(row.pending)+' · confirmed '+num(row.ack)+
        ' · new evidence '+num(row.post)+' · count '+row.count:
        'Counter '+num(row.m)+(row.recent?' · recent signed tags '+row.recent.join(', '):'');
    const forecast=Object.hasOwn(L.slots,arm)||['NOW','LEAK'].includes(arm)?
      ' · Q6 vote and reward dots '+h.forecast.join(', '):'';
    return '<article class="'+side.toLowerCase()+'"><h3>'+side+' / '+label(arm)+'</h3><p>'+armInfo[arm]+'</p>'+
      '<p>Public input</p><code>'+fmt(h.frame)+'</code><p>Before → after</p><code>'+fmt(h.pre)+'<br>'+fmt(h.state)+'</code>'+
      '<p>'+details+'</p><p>Raw score '+num(h.score)+forecast+'. '+(h.action?'Proposed '+mark(L.sign(h.proposal))+
      ' · issued '+mark(L.sign(h.action))+'.':'Wait is the only legal action.')+'</p>'+
      '<p>Native data '+size.total+' B · model '+size.model+' · state '+size.state+' · stack '+size.stack+
      ' · I/O and constants '+(size.io+size.constants)+'.</p></article>';
  }).join('');
}
function ledger() {
  $('decisions').innerHTML=L.requests.map((t,i)=>{
    let body='<div class="line"><b>0'+(i+1)+'</b><span>Tick '+pad(t)+'</span></div>';
    for (const side of L.channels) {
      const h=run[side].history[t], match=L.sign(h.action)===h.target, future=t>tick;
      body+='<div class="line '+side.toLowerCase()+'"><em>'+side+' · '+c[side]+'</em>'+
        (future?'<span>Pending</span>':'<b>'+keyName(h.key)+' '+mark(L.sign(h.action))+'</b><span class="'+(match?'':'bad')+'">'+(match?'Correct':'Missed')+'</span>')+'</div>';
    }
    return '<button data-jump="'+t+'" aria-pressed="'+(t===tick)+'" aria-label="Inspect decision '+(i+1)+' at tick '+t+'">'+body+'</button>';
  }).join('');
}
function paint() {
  const a=run.A.history[tick], b=run.B.history[tick];
  memory('A',a);memory('B',b);orbit(a,b);explain(a,b);inspector(a,b);ledger();
  $('scrub').value=tick;
  $('scrub').setAttribute('aria-valuetext','Tick '+tick+' of 39, '+signal(a.frame[4]?a:b));
  $('clock').innerHTML='<strong>'+pad(tick)+'</strong> / 39';
  $('prev').disabled=tick===0; $('next').disabled=tick===39;
  $('timeline').innerHTML=run.A.history.map((h,t)=>{
    const kind=h.action?'request':h.reply!==null?'receipt':h.frame[4]||run.B.history[t].frame[4]?'pulse':'blank';
    return '<i class="'+kind+(t===tick?' current':t<tick?' past':'')+(edits.some(e=>e.tick===t)?' edited':'')+'"></i>';
  }).join('');
}
function pause() {
  if (timer!==null) clearInterval(timer);
  timer=null; document.body.classList.remove('playing');
  $('play').innerHTML=icon('play'); $('play').setAttribute('aria-label','Play');
}
function start() {
  pause();
  if (tick===39) {tick=0;paint();}
  document.body.classList.add('playing');
  $('play').innerHTML=icon('pause');$('play').setAttribute('aria-label','Pause');
  timer=setInterval(()=>{ tick++;paint();if (tick>=39) pause(); },640/Number($('speed').value));
}
function toggle() {if (timer===null) start(); else pause();}
function go(t) {pause(); tick=Math.min(39,Math.max(0,t));paint();}
function nextDifference() {
  const options=L.requests.filter(t=>{
    const a=run.A.history[t],b=run.B.history[t];return a.key!==b.key||a.action!==b.action;
  });
  if (!options.length) {pause();toast('Both controllers chose the same commands and routes.');return;}
  go(options.find(t=>t>tick)??options[0]);
  if (options.length===1) toast('The only differing decision is at tick '+tick+'.');
}
function editRows() {
  const sides=Array.from($('editSide').value);
  const kinds=[];
  if (sides.every(s=>c[s]!=='NOW')) kinds.push(['erase','Clear a key before the tick']);
  if (L.requests.includes(tick)) kinds.push(['force','Force the issued command']);
  else if (L.receipts.includes(tick)) kinds.push(['receipt','Change the feedback']);
  else kinds.push(['votes','Replace the sensor votes']);
  const old=edits.find(e=>e.tick===tick&&e.side===sides[0]);
  const kind=kinds.some(([k])=>k===old?.kind)?old.kind:kinds[0][0];
  options($('editKind'),kinds,kind);
  editValues();
}
function editValues() {
  const kind=$('editKind').value, side=$('editSide').value[0];
  const h=run[side].history[tick], prev=edits.find(e=>e.side===side&&e.tick===tick&&e.kind===kind);
  const node=$('editValues');
  node.innerHTML='';
  if (kind==='votes') {
    const box=document.createElement('div'); box.className='votes';
    for (let j=0;j<3;++j) {
      const lab=document.createElement('label'), sel=document.createElement('select');
      lab.textContent='Channel '+(j+1);sel.id='vote'+j;lab.append(sel);box.append(lab);
      options(sel,[[-1,'−1'],[0,'Off'],[1,'+1']],L.signed(h.frame[1+j]));
    }
    node.append(box);
  } else {
    const lab=document.createElement('label'), sel=document.createElement('select');
    sel.id='editValue';lab.textContent=kind==='erase'?'Key':kind==='force'?'Command':'Feedback';
    lab.append(sel);node.append(lab);
    if (kind==='erase') options(sel,run.scene.keys.slice().sort().map(k=>[k,'Key '+keyName(k)]),prev?.value??h.key);
    if (kind==='force') options(sel,[[1,'Negative  −'],[2,'Positive  +']],prev?.value??(3-h.proposal));
    if (kind==='receipt') options(sel,[[0,'Drop this receipt'],[-1,'Reverse the sign']],prev?.value??0);
  }
  const hints={
    erase:'Clear only this key, including its pending credit or matching buffer entries. A new vote can immediately write the key again.',
    force:'The route, previous action and delayed feedback follow the issued command. The original model proposal remains visible in the inspector.',
    receipt:'Only the signed feedback changes. A missing receipt has no sign to reverse.',
    votes:'Replace the three public channel values. The presence mask is recomputed. Hidden answers stay fixed.'
  };
  $('editHint').textContent=hints[kind];
  $('removeEdit').disabled=!edits.some(e=>e.tick===tick&&$('editSide').value.includes(e.side));
}
function apply(clear=false) {
  const sides=Array.from($('editSide').value), kind=$('editKind').value;
  const changes=edits.filter(e=>e.tick!==tick||!sides.includes(e.side));
  if (!clear) {
    const value=kind==='votes'?[0,1,2].map(i=>Number($('vote'+i).value)):Number($('editValue').value);
    for (const side of sides) changes.push({tick,side,kind,value});
  }
  configure(c,tick,changes.sort((a,b)=>a.tick-b.tick||a.side.localeCompare(b.side)));
  $('editDialog').close();
  toast(clear?'Cleared the selected edit.':'Recomputed the branch through tick 39.');
}

function download(name,body,type='application/json') {
  const url=URL.createObjectURL(new Blob([body],{type}));
  const a=document.createElement('a');a.href=url;a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
async function changeView(name) {
  pause();view=name;
  for (const button of document.querySelectorAll('nav button')) {
    if (button.dataset.view===name) button.setAttribute('aria-current','page');
    else button.removeAttribute('aria-current');
  }
  $('main').hidden=name==='classic';
  $('classic').hidden=name!=='classic';$('bench').hidden=name!=='bench';$('evidence').hidden=name!=='evidence';
  for (const id of ['exportBtn','importBtn','guideBtn']) $(id).hidden=name==='classic';
  $('risk').hidden=name!=='risk';
  if (name==='evidence') results.enter(c);
  if (name==='classic'&&!$('classicFrame').hasAttribute('srcdoc')) {
    $('classicFrame').srcdoc=new TextDecoder().decode(await L.inflate(data.classic));
  }
  window.scrollTo({top:0,behavior:'instant'});
}
function wire() {
  $('configButton').onclick=()=>{
    const value=$('configButton').getAttribute('aria-expanded')!=='true';
    $('configButton').setAttribute('aria-expanded',value);
    $('configAction').textContent=value?'Done':'Configure';
  };
  document.querySelector('nav').addEventListener('click',event=>{
    const link=event.target.closest('[data-view]');if (link) changeView(link.dataset.view);
  });
  $('brand').onclick=e=>{e.preventDefault();changeView('bench');};
  $('examples').onclick=e=>{const k=e.target.closest('button')?.dataset.preset;if (k) configure(cases[k],initialTick[k]);};
  for (const id of ['panel','family','mode']) $(id).onchange=()=>adjust({[id]:$(id).value});
  $('fit').onchange=()=>adjust({fit:Number($('fit').value)});
  $('loads').onclick=e=>{if (e.target.dataset.load) adjust({load:Number(e.target.dataset.load)});};
  $('layout').onchange=()=>{
    const n=$('layout').valueAsNumber;
    if (!Number.isInteger(n)||n<0||n>Number($('layout').max)) {
      $('layout').value=c.index;toast('Choose a layout from 0 to '+$('layout').max+'.');
    } else adjust({index:n});
  };
  $('layout').onkeydown=e=>{if (e.key==='Enter') $('layout').blur();};
  $('random').onclick=()=>{const n=Number($('layout').max)+1; adjust({index:(c.index+1+Math.floor(Math.random()*(n-1)))%n});};
  for (const side of L.channels) $('arm'+side).onchange=()=>adjust({[side]:$('arm'+side).value});
  $('scrub').oninput=()=>go(Number($('scrub').value));
  $('speed').onchange=()=>{if (timer!==null) start();};
  $('play').onclick=toggle;$('reset').onclick=()=>go(0);$('next').onclick=()=>go(tick+1);$('prev').onclick=()=>go(tick-1);
  $('nextSplit').onclick=nextDifference;
  $('bench').onclick=e=>{const jump=e.target.closest('[data-jump]');if (jump) go(Number(jump.dataset.jump));};
  $('inspect').ontoggle=()=>inspector(run.A.history[tick],run.B.history[tick]);
  $('undoAll').onclick=()=>configure(c);
  $('branchBtn').onclick=()=>{
    pause();
    $('editHeading').textContent='Edit tick '+pad(tick);
    $('editText').textContent='Change one event, then rerun all later choices. Archived scores stay intact.';
    $('editSide').value=edits.find(e=>e.tick===tick)?.side||'A';editRows();$('editDialog').showModal();
  };
  $('editSide').onchange=editRows;$('editKind').onchange=editValues;
  $('editor').onsubmit=e=>{e.preventDefault();apply();};$('removeEdit').onclick=()=>apply(true);
  $('goResults').onclick=()=>changeView(c.panel==='sensitivity'?'risk':'evidence');
  $('guideBtn').onclick=()=>{pause();$('guide').showModal();};
  document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>$(b.dataset.close).close());
  $('exportBtn').onclick=()=>{
    pause();
    download('lantern2-'+c.panel+'-'+c.family+'-'+c.index+'.json',JSON.stringify(bank.export(c,edits,tick)));
    toast('Exported the current workbench and both 40-tick traces.');
  };
  $('importBtn').onclick=()=>{pause();$('importFile').click();};
  $('importFile').onchange=async()=>{
    const file=$('importFile').files[0];$('importFile').value='';
    if (!file) return;
    try {
      if (file.size>65536) throw Error('Replay exceeds 64 KiB.');
      const saved=bank.import(await file.text());
      configure(saved.config,saved.tick,saved.edits);await changeView('bench');
      toast('Replay verified against the embedded models.');
    } catch (e) {toast('Replay rejected. '+(e instanceof SyntaxError?'Invalid JSON.':e.message));}
  };
  document.addEventListener('visibilitychange',()=>{if (document.hidden) pause();});
  document.addEventListener('keydown',e=>{
    if (view!=='bench'||e.altKey||e.ctrlKey||e.metaKey||document.querySelector('dialog[open]')||
        e.target.closest('select,input,button,summary,a')) return;
    if (e.key==='ArrowRight') go(tick+1);
    else if (e.key==='ArrowLeft') go(tick-1);
    else if (e.key===' ') toggle();
    else if (e.key==='Home') go(0);
    else if (e.key==='End') go(39);
    else if (e.key.toLowerCase()==='d') nextDifference();
    else if (e.key.toLowerCase()==='e') $('branchBtn').click();
    else return;
    e.preventDefault();
  });
  $('guideBody').innerHTML='<p>Choose a guided case or select a panel, mechanism and load. Each key stands for an object that may require a positive or negative command. Both controllers start with empty memory. The lab executes all 40 ticks locally.</p>'+
    '<h3>Follow a mission</h3><p>The dial highlights the current key. A sends the mint command and B sends the amber one. Three sensors vote independently except for shared faults. A dot means no reading. Bars extend left for negative evidence and right for positive evidence.</p>'+
    '<p>The timeline runs from tick 0 through 39. Short marks are waits, taller blue marks are votes, amber marks are decisions and mint marks are receipts. Age counts ticks since writing. Priority is the saved weight for eviction. The lowest value of 2 × priority + absolute evidence − age is evicted first.</p>'+
    '<p>Each key can have one pending command. A positive receipt confirms the command. A negative one confirms the opposite sign when feedback is reliable. After tick 21 the correct signs can change.</p>'+
    '<h3>Try an intervention</h3><p>Choose a tick and select Edit this tick. Alter one or both sides. Each side accepts one change per tick. A dot above the timeline marks an edit. Changing a mission control clears its edits. Export saves the current workbench locally, including edits and both traces. Import recomputes them before display.</p>'+
    '<h3>Test signal loss</h3><p>Choose a controller to test every single and paired loss on its current branch. Select a vote or receipt to filter the trials. Open a result to jump to the first changed command. Restore &amp; return to scan recovers your earlier branch. Save report includes every trial for Python verification.</p>'+
    '<p>Choose Stress for exact matched variants or Practice for additional layouts. Primary, confirmation and validation have mixed signals only. Layout numbers start at zero and belong to their panel and mechanism. Results cover the archived, unedited runs.</p>'+
    '<h3>Controllers</h3><dl>'+data.arms.map(a=>'<dt>'+a+'</dt><dd>'+armInfo[a]+'</dd>').join('')+'</dl>'+
    '<h3>Keyboard</h3><p>Outside controls use Space to play or pause, ← and → to step, Home and End to jump, D for the next differing decision and E to edit. Escape closes a dialog.</p>';
}
async function init() {
  bank=await L.Bank.open(data);
  createLossPanel({bank,$,icon,pad,mark,jump,download,configure,pause,get:()=>({config:c,edits,tick})});
  results=createResults({bank,$,options,arms,label,panels,modes,families,filtered,icon,download,
    open:(cfg,at)=>{configure(cfg,at);changeView('bench');}});
  createRisk({bank,$,options,label,icon,open:(cfg,at)=>{configure(cfg,at);changeView('bench');}});
  $('archiveStatus').textContent=(data.summary.parity.episodes+data.risk.episodes).toLocaleString('en-US')+' runs · offline archive · '+data.lock.slice(0,10);
  configure(c);wire();$('loading').hidden=true;$('main').hidden=false;
}
init().catch(err=>{$('loading').hidden=true;$('fatal').hidden=false;
  $('fatal').textContent='The lab could not start. Use a current browser with WebAssembly and gzip support. '+err.message;
  console.error(err);});
})();
