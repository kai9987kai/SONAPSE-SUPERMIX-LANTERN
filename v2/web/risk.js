/* The surface is an exact weighted sum over 16 observed cells for a fixed sample. */
'use strict';
const Reliability=(()=>{
  function weight(mask,p,q) {
    const d=(mask&1)+((mask>>1)&1), e=((mask>>2)&1)+((mask>>3)&1);
    return p**d*(1-p)**(2-d)*q**e*(1-q)**(2-e);
  }
  function rate(risk,arm,p,q) {
    return risk.totals[arm].reduce((v,n,i)=>v+n*weight(i,p,q),0)/risk.n;
  }
  function roots(fn) {
    const c=fn(0),mid=fn(.5),end=fn(1),a=2*(end+c-2*mid),b=end-c-a;
    if (Math.abs(a)+Math.abs(b)+Math.abs(c)<1e-12) return null;
    let rs=[];
    if (Math.abs(a)<1e-12) {
      if (Math.abs(b)>1e-12) rs=[-c/b];
    } else if (b*b-4*a*c>=-1e-12) {
      const s=Math.sqrt(Math.max(0,b*b-4*a*c));
      rs=[(-b-s)/(2*a),(-b+s)/(2*a)];
    }
    return Array.from(new Set(rs.filter(v=>v>=-1e-12&&v<=1+1e-12)
      .map(v=>Number(Math.min(1,Math.max(0,v)).toFixed(10))))).sort((x,y)=>x-y);
  }
  return {weight,rate,roots};
})();
if (typeof module!=='undefined' && module.exports) module.exports=Reliability;

function createRisk({bank,$,options,label,icon,open}) {
  const d=bank.data, r=d.risk, deck=d.decks.sensitivity.switchyard;
  const pct=x=>(100*x).toFixed(2)+'%';
  const pp=x=>(Math.abs(x)<.00005?'':x<0?'−':'+')+(100*Math.abs(x)).toFixed(2)+' pp';
  const rate=(arm,p,q)=>Reliability.rate(r,arm,p,q);
  const gap=(ref,p,q)=>rate('ECHO',p,q)-rate(ref,p,q);
  const cases=new Map(), cursor=new Map();
  const flags=[[0,'Neither key'],[1,'First input'],[2,'Second input'],[3,'Both inputs']];
  options($('riskRef'),d.arms.filter(a=>a!=='ECHO').map(a=>[a,label(a)]),'MUTE');
  options($('driftKey'),flags,0);options($('errorKey'),flags,0);

  function heat(ref) {
    const text=(x,y,t)=>'<text x="'+x+'" y="'+y+'" text-anchor="middle">'+t+'</text>';
    let svg='<svg viewBox="0 0 544 352" role="img" aria-label="Expected difference by receipt error and sign change">'+
      text(290,348,'Receipt error (%)')+'<text transform="translate(13 163) rotate(-90)" text-anchor="middle">Sign changes (%)</text>';
    for (let i=0;i<11;i++) {
      svg+=text(36,28+i*27,i*10)+text(70+i*44,323,i*10);
      for (let j=0;j<11;j++) {
        const delta=gap(ref,i/10,j/10);
        const end=delta>0?[0,125,110]:[201,98,21], start=[238,242,247];
        const amount=Math.min(1,Math.sqrt(Math.abs(delta)/.34));
        const color=start.map((x,k)=>Math.round(x+amount*(end[k]-x)));
        const tip='Change '+i*10+'% · Error '+j*10+'% · '+pp(delta);
        svg+='<rect x="'+(49+j*44)+'" y="'+(11+i*27)+'" width="42" height="25" rx="3" fill="rgb('+color.join(',')+
          ')" data-p="'+(10*i)+'" data-q="'+(10*j)+'"><title>'+tip+'</title></rect>';
      }
    }
    $('heat').innerHTML=svg+'<circle id="crosshair" r="6" fill="#0f2037" stroke="white" stroke-width="2.5" pointer-events="none"/></svg>';
    $('mapCaption').textContent='ECHO minus '+ref+' · each square spans a 10-point step';
  }
  function inspect(p,q,ref) {
    const mask=Number($('driftKey').value)+4*Number($('errorKey').value);
    const mode='mask'+String(mask).padStart(2,'0'), id=mode+'/'+ref;
    const probability=Reliability.weight(mask,p,q);
    $('caseWeight').textContent=pct(probability)+' probability for this pattern';
    if (!cases.has(id)) {
      const result=[[],[]];
      for (let i=0;i<deck.count;i++) for (const fit of d.fits) {
        const c={panel:'sensitivity',family:'switchyard',mode,index:i,load:4,fit,A:'ECHO',B:ref};
        const a=bank.recorded(c,'ECHO'), b=bank.recorded(c,ref);
        if ((a[3]&1)!==(b[3]&1)) {
          const tick=Lantern2.requests[[1,2,4,8].findIndex(m=>(a[0]^b[0])&m)];
          result[(a[3]&1)?0:1].push({c,tick});
        }
      }
      cases.set(id,result);
    }
    const pair=cases.get(id);
    $('riskLinks').innerHTML=pair.map((list,j)=>'<button class="'+(j?'b':'a')+'" '+(!list.length?'disabled':'')+
      ' data-example="'+j+'">'+list.length+' '+(j?ref:'ECHO')+'-only wins '+icon('arrow')+'</button>').join('')+
      '<span>2,560 pairs across all five fits</span>';
    $('riskLinks').onclick=e=>{
      const key=e.target.closest('[data-example]')?.dataset.example;
      if (key===undefined||!pair[key].length) return;
      const next=cursor.get(id+'/'+key)||0, entry=pair[key][next%pair[key].length];
      cursor.set(id+'/'+key,next+1);
      open(entry.c,entry.tick);
    };
  }
  function update(rebuild=false) {
    const p=Number($('drift').value)/100,q=Number($('reversal').value)/100, ref=$('riskRef').value;
    if (rebuild) heat(ref);
    $('crosshair').setAttribute('cx',70+440*q);
    $('crosshair').setAttribute('cy',23.5+270*p);
    $('pValue').textContent=Math.round(100*p)+'%';$('qValue').textContent=Math.round(100*q)+'%';
    const delta=gap(ref,p,q);
    $('estimate').innerHTML='<div class="pair-delta '+(delta>=0?'a':'b')+'">'+pp(delta)+'</div>'+
      '<p>ECHO '+pct(rate('ECHO',p,q))+' · '+ref+' '+pct(rate(ref,p,q))+'</p>';
    const roots=Reliability.roots(x=>gap(ref,p,x));
    let message=roots===null?'The two rates match at every receipt error probability.':
      !roots.length?'There is no crossover on this row.':
      'Equal expected success at <b>'+roots.map(pct).join(' and ')+'</b> receipt error.';
    if (ref==='MUTE' && p===.21) {
      const ci=r.uncertainty.first_root_given_a_root;
      message+='<br>95% bootstrap range '+pct(ci[0])+' to '+pct(ci[2])+'.';
    }
    $('threshold').innerHTML=message+'<small>Descriptive estimate on these layouts.</small>';
    const comparison=Array.from(new Set(['ECHO',ref,'MUTE','RULE','CUE','TRUST','LEAK']));
    $('riskRates').innerHTML=comparison.map(arm=>{
      const x=rate(arm,p,q);
      return '<div class="'+(arm==='ECHO'?'a':arm===ref?'b':'')+'"><b>'+arm+'</b><span><i style="width:'+pct(x)+'"></i></span><strong>'+pct(x)+'</strong></div>';
    }).join('');
    inspect(p,q,ref);
  }
  $('drift').oninput=$('reversal').oninput=()=>update();
  $('riskRef').onchange=()=>update(true);
  $('driftKey').onchange=$('errorKey').onchange=()=>update();
  $('riskReset').onclick=()=>{
    $('drift').value=21;$('reversal').value=0;$('riskRef').value='MUTE';
    $('driftKey').value=$('errorKey').value=0;update(true);
  };
  $('heat').onclick=e=>{
    const {p,q}=e.target.dataset;
    if (p!==undefined) {$('drift').value=p;$('reversal').value=q;update();}
  };
  update(true);
}
