/* Independent host for the actual browser source. Check the archive, then replay it. */
'use strict';
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const read=name=>fs.readFileSync(path.join(__dirname,name));
const json=name=>JSON.parse(read(name));
const L=require('./engine.js');
const digest=x=>createHash('sha256').update(x).digest('hex');
const all=process.argv.includes('--full');

async function main() {
  let data;
  {
    const html=read('index.html').toString('utf8');
    for (const file of ['style.css','risk.html','engine.js','charts.js','risk.js','omissions.js','loss-panel.js','app.js'])
      assert(html.includes(read(file).toString('utf8')), 'stale embedded '+file);
    const match=html.match(/<script id="bank" type="application\/json">(.+?)<\/script>/);
    assert(match,'missing bank');
    data=JSON.parse(match[1]);
  }
  const lock=json('../freeze.json'), refs={...lock.validation,...json('../evidence/receipts.json')};
  const map=json('../reliability/map.json');
  assert.equal(data.risk.lock,digest(read('../reliability/map.json')));
  assert.deepEqual(data.risk.totals,map.by_mask);
  assert.deepEqual(data.risk.uncertainty,json('../reliability/uncertainty.json'));
  for (const [mode,ref] of Object.entries(map.traces)) refs['sensitivity-switchyard-'+mode+'-0000']=ref;
  assert.equal(data.lock,digest(read('../freeze.json')));
  assert.deepEqual(data.summary,json('../evidence/summary.json'));
  assert.deepEqual(Buffer.from(data.wasm,'base64'),read('../native/portable.wasm'));
  assert.deepEqual(Buffer.from(await L.inflate(data.classic)),read('../../web/index.html'));
  const bank=await L.Bank.open(data);
  const risk=require('./risk.js');
  for (const [key,row] of Object.entries(map.examples)) {
    const [p,q]=key.split(',').map(x=>Number(x)/100);
    for (const arm of data.arms) assert(Math.abs(row[arm]-risk.rate(data.risk,arm,p,q))<1e-12);
  }
  for (let i=0;i<=100;++i) {
    const crossing=risk.roots(q=>risk.rate(data.risk,'ECHO',i/100,q)-risk.rate(data.risk,'MUTE',i/100,q));
    assert.deepEqual(crossing,map.crossings[i]);
  }
  for (const [key,b64] of Object.entries(data.blobs)) {
    assert.deepEqual(Buffer.from(b64,'base64'),read('../models/'+key+'.bin'));
  }
  let steps=0, episodes=0, batches=0, checks=0;
  const encoded=Buffer.alloc(40*25), inputs=Buffer.alloc(320);
  // Re-encode the Python trace and the public-only input, including the model header.
  function onTick(t,m,action) {
    const pos=t*(m.k+13);
    inputs.set(m.frame,8*t);
    encoded[pos]=action;
    encoded.set(m.state,pos+1);
    encoded.set(m.diag,pos+1+m.k);
  }
  for (const [name,ref] of Object.entries(refs).sort()) {
    const [panel,family,mode,start]=name.split('-');
    const loads=panel==='sensitivity'?[4]:data.loads;
    const n=ref.traces.episodes/(loads.length*5*13);
    const hashes={input:createHash('sha256'),sha256:createHash('sha256'),scores:createHash('sha256')};
    const view=Buffer.alloc(4);
    for (let index=+start;index<+start+(all?n:1);index++) {
      for (const load of loads) {
        const config={panel,family,mode,index,load,fit:113,A:'P4',B:'S3'};
        const scene=bank.project(config);
        for (const fit of data.fits) {
          config.fit=fit;
          for (const arm of data.arms) {
            const m=bank.machine(fit,arm);
            const run=bank.simulate(scene,m,[],onTick);
            const archived=bank.recorded(config,arm);
            let flag=Number(run.win);
            if (arm==='P4' && load===4 && panel!=='sensitivity') {
              const key=inputs[8*35], edit={side:'A',tick:35,kind:'erase',value:key};
              const counter=bank.simulate(scene,m,[edit]);
              flag|=((counter.choices^run.choices)>>3)<<1;
              flag|=Number(counter.win)<<2;
              ++checks;
            }
            if (run.choices!==archived[0] || run.hits!==archived[1] ||
                run.present!==archived[2] || flag!==archived[3]) {
              throw Error('outcome mismatch '+[name,index,load,fit,arm].join('/'));
            }
            view[0]=run.choices; view[1]=run.hits; view[2]=run.present; view[3]=flag;
            hashes.scores.update(view);
            hashes.sha256.update(encoded.subarray(0,40*(m.k+13)));
            hashes.input.update(Buffer.from([m.blob.length,40,0,0,0])).update(m.blob).update(inputs);
            steps+=40;
            episodes++;
          }
        }
      }
    }
    if (all) {
      assert.equal(hashes.sha256.digest('hex'),ref.traces.sha256,name+' actions, bytes or diagnostics');
      assert.equal(hashes.input.digest('hex'),ref.traces.input,name+' public inputs');
      assert.equal(hashes.scores.digest('hex'),ref.scores,name+' archived score order');
    }
    batches++;
    if (batches%10===0 && all) console.log(batches+' shards, '+steps.toLocaleString('en-US')+' ticks');
  }
  if (all) assert.equal(steps,data.summary.parity.steps+map.steps);
  const c={panel:'primary',family:'turntable',mode:'mixed',index:18,load:4,fit:113,A:'P4',B:'S3'};
  const original=bank.run(c);
  assert.equal(original.A.win,true);
  assert.equal(original.B.win,false);
  const om=require('./omissions.js'), r=om.scan(bank,c,[],12,'A');
  assert.equal(r.trials.length,406);
  assert.deepEqual(r.trials.flatMap((row,i)=>row.flipped?[i+1]:[]),[271]);
  const trial=om.open(bank,r,270);
  assert.equal(trial.tick,17);
  assert.deepEqual(trial.edits,[{side:'A',tick:8,kind:'votes',value:[0,0,0]}]);
  const text=JSON.stringify(trial);
  assert.deepEqual(bank.import(JSON.stringify(trial,null,2)),trial);
  assert.throws(()=>bank.import('{"t\\u0069ck":0,'+text.slice(1)),/Duplicate JSON key/);
  assert.throws(()=>bank.import(text.replace('"tick":17','"tick":17.0')),/integer replay/);
  const altered=bank.run(c,[{side:'A',tick:12,kind:'erase',value:0}]);
  assert.equal(altered.A.history[12].action,2);
  assert.notEqual(altered.A.choices,original.A.choices);
  assert.deepEqual(altered.B,original.B);
  for (const arm of data.arms) {
    c.A=arm;
    const edits=[{side:'A',tick:1,kind:'votes',value:[1,0,-1]},
                 {side:'B',tick:17,kind:'force',value:1},
                 {side:'A',tick:20,kind:'receipt',value:-1}];
    if (arm!=='NOW') edits.push({side:'A',tick:21,kind:'erase',value:0});
    const saved=bank.export(c,edits,12);
    assert.deepEqual(bank.import(JSON.stringify(saved)),saved);
    saved.trace.A[2][1]=9;
    assert.throws(()=>bank.import(JSON.stringify(saved)), /trace/);
  }
  c.A='ECHO';
  const forced=bank.run(c,[{side:'A',tick:12,kind:'force',value:2}]);
  assert.equal(L.rows('ECHO',forced.A.history[12].state)[0].pending,1);
  assert.equal(forced.A.history[13].frame[6],2);
  for (const invalid of [{panel:'__proto__'},{mode:'constructor'},{A:'toString'},{index:1.5},
                         {fit:42},{load:0},{index:1024}]) assert.throws(()=>bank.run({...c,...invalid}));
  assert.throws(()=>bank.run(c,[{side:'A',tick:0,kind:'force',value:2}]));
  assert.throws(()=>bank.import('x'.repeat(65537)));
  console.log(JSON.stringify({full:all,shards:batches,episodes,steps,deletionTests:checks,
    draws:data.draws.hash,scores:data.scores.hash,classic:data.classic.hash,wasm:digest(Buffer.from(data.wasm,'base64'))}));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
