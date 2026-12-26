/* Shared browser and Node simulator. The controller receives exactly eight public bytes. */
const Lantern2 = (() => {
  'use strict';
  const requests = [12,17,30,35], receipts = [20,21,37,39];
  const slots = {S3:4,P4:3,P6:2};
  const alphabet = 'ABCDEF', channels = ['A','B'];
  const signed = x => x < 128 ? x : x-256;
  const signed4 = x => (x&7)-(x&8);
  const sign = x => x ? 2*x-3 : 0;
  const base64 = str => Uint8Array.from(atob(str),c=>c.charCodeAt(0));
  const hex = raw => Array.from(raw, x=>x.toString(16).padStart(2,'0')).join('');
  const ok = (test, message) => { if (!test) throw Error(message); };
  const int = (n, min, max) => Number.isInteger(n) && n>=min && n<=max;
  const exact = (x, names) => x && typeof x==='object' && !Array.isArray(x) &&
    Object.keys(x).sort().join('|')===names.slice().sort().join('|') &&
    names.every(key=>Object.hasOwn(x,key));

  async function inflate(packed) {
    const stream = new Blob([base64(packed.data)]).stream().pipeThrough(new DecompressionStream('gzip'));
    const raw = new Uint8Array(await new Response(stream).arrayBuffer());
    ok(raw.length===packed.size, 'Archive size mismatch');
    if (globalThis.crypto?.subtle) {
      const hash = await globalThis.crypto.subtle.digest('SHA-256',raw);
      ok(hex(new Uint8Array(hash))===packed.hash, 'Archive digest mismatch');
    }
    return raw;
  }

  function rows(arm, state) {
    const result = Array(6).fill(null);
    if (Object.hasOwn(slots,arm)) {
      const width = slots[arm];
      for (let j=0; j<12; j+=width) {
        const x=state[j], y=state[j+1], tag=width===4?x:x&7;
        if (!tag) continue;
        const m=width===4?signed(y):signed4(x>>3);
        const age=width===2?(x>>7)|((y&7)<<1):state[j+width-2];
        const priority=width===2?y>>3:state[j+width-1];
        result[tag-1]={slot:j/width,m,age,priority,keep:2*priority+Math.abs(m)-age};
      }
    } else if (arm!=='NOW') {
      for (let k=0; k<6; ++k) {
        if (state.length===12) {
          const x=state[k*2], y=state[k*2+1];
          result[k]={m:signed4(x),post:signed4(x>>4),last:sign(y&3),pending:sign((y>>2)&3),
                     ack:sign((y>>4)&3),count:y>>6};
        } else {
          result[k]={m:signed(state[k])};
          if (arm==='LEAK') result[k].recent=[signed(state[6]), signed(state[7])];
        }
      }
    }
    return result;
  }

  function erase(arm, state, key) {
    const copy = state.slice();
    if (Object.hasOwn(slots,arm)) {
      const row=rows(arm,state)[key];
      if (row) copy.fill(0, row.slot*slots[arm],(row.slot+1)*slots[arm]);
    } else if (arm!=='NOW') {
      if (state.length===12) copy.fill(0,2*key,2*key+2);
      else {
        copy[key]=0;
        for (let i=6; i<copy.length; ++i) if (Math.abs(signed(copy[i]))===key+1) copy[i]=0;
      }
    }
    return copy;
  }

  class Machine {
    constructor(wasm, blob, arm) {
      this.api = new WebAssembly.Instance(wasm,{}).exports;
      this.mem = new Uint8Array(this.api.memory.buffer);
      this.arm = arm;
      this.blob = blob;
      this.mem.set(blob,16384);
      this.k = this.api.state_size(16384,blob.length);
      ok(this.k>=0 && this.k<=12 && this.mem.length===131072, 'Invalid model or memory size');
      this.args=[16384,blob.length,16640,this.k];
      this.state=this.mem.subarray(16640,16640+this.k);
      this.frame=this.mem.subarray(16704,16712);
      this.diag=this.mem.subarray(16736,16748);
      this.view=new DataView(this.mem.buffer,16736,12);
      this.spare=this.mem.subarray(16800,16800+this.k);
    }
    reset() { ok(this.api.reset(...this.args)===0,'Reset failed'); }
    load(raw) {
      ok(raw.length===this.k,'Snapshot length');
      this.spare.set(raw);
      ok(this.api.load(...this.args,16800,this.k)===0,'Snapshot rejected');
    }
    step() {
      const action=this.api.step(...this.args,16704,8,16736,12);
      ok(action>=0,'Controller rejected a frame');
      return action;
    }
  }

  function route(family,n,x,y) {
    if (family==='relay') return [0,1];
    if (family==='offset') return [2%n,3%n];
    if (family==='turntable') {
      const first=(1+x)%n;
      return [first,(first+y+n)%n];
    }
    if (family==='switchyard') return x===y?[0,1]:[1,0];
    throw Error('Unknown mechanism');
  }

  function success(family,hits) {
    if (family==='switchyard') return (hits&12)===12 && (hits&3)!==0;
    const three=[7,11,13,14,15].includes(hits);
    return three && (family!=='turntable' || (hits&8)!==0);
  }

  class Bank {
    static async open(data) {
      const [draws,scores] = await Promise.all([inflate(data.draws),inflate(data.scores)]);
      return new Bank(data,draws,scores);
    }
    constructor(data,draws,scores) {
      this.data=data;
      this.draws=draws;
      this.scores=scores;
      this.wasm=new WebAssembly.Module(base64(data.wasm));
      this.cache=new Map();
      ok(!WebAssembly.Module.imports(this.wasm).length, 'Unexpected runtime imports');
    }
    machine(fit,arm) {
      const id=fit+'/'+arm;
      if (!this.cache.has(id)) this.cache.set(id,new Machine(this.wasm,base64(this.data.blobs[id]),arm));
      return this.cache.get(id);
    }
    validate(c,edits=[]) {
      const d=this.data;
      ok(exact(c,['panel','family','mode','load','fit','index','A','B']),'Scenario fields');
      ok(typeof c.panel==='string' && Object.hasOwn(d.decks,c.panel) &&
         typeof c.family==='string' && Object.hasOwn(d.decks[c.panel],c.family),'Unknown scenario');
      const deck=d.decks[c.panel][c.family];
      ok(!deck.fixed || c.load===deck.fixed,'Unsupported key count for this panel');
      ok(int(c.index,0,deck.count-1) && typeof c.mode==='string' && Object.hasOwn(deck.modes,c.mode) &&
         d.loads.includes(c.load) && d.fits.includes(c.fit) && d.arms.includes(c.A) &&
         d.arms.includes(c.B),'Invalid layout, load, mode, fit or controller');
      ok(Array.isArray(edits) && edits.length<=80,'Too many interventions');
      const used=new Set();
      for (const e of edits) {
        ok(exact(e,['tick','side','kind','value']) && int(e.tick,0,39) &&
           channels.includes(e.side),'Invalid intervention');
        const key=e.tick+'/'+e.side;
        ok(!used.has(key),'Duplicate intervention');
        used.add(key);
        const valid = (e.kind==='erase' && int(e.value,0,5) && c[e.side]!=='NOW') ||
          (e.kind==='votes' && !requests.includes(e.tick) && !receipts.includes(e.tick) &&
           Array.isArray(e.value) && e.value.length===3 && e.value.every(x=>int(x,-1,1))) ||
          (e.kind==='force' && requests.includes(e.tick) && [1,2].includes(e.value)) ||
          (e.kind==='receipt' && receipts.includes(e.tick) && [0,-1].includes(e.value));
        ok(valid,'Intervention not valid at that tick');
      }
    }
    offset(c) {
      const deck=this.data.decks[c.panel][c.family],base=deck.modes[c.mode];
      if (base<0) return -1;
      const position=deck.fixed?c.index:c.index*5+c.load-2;
      return base+(position*5+this.data.fits.indexOf(c.fit))*this.data.arms.length*4;
    }
    recorded(c,arm) {
      const off=this.offset(c);
      if (off<0) return null;
      const i=off+4*this.data.arms.indexOf(arm);
      return this.scores.subarray(i,i+4);
    }
    project(c) {
      const {panel,family,mode,index,load}=c;
      const start=this.data.decks[panel][family].draw+index*368;
      const d=this.draws.subarray(start,start+368);
      const view=new DataView(d.buffer,d.byteOffset,d.length);
      const keys=[], before=[], after=[], tape=new Uint8Array(320);
      const mask=panel==='sensitivity'?Number(mode.slice(4)):null;
      for (let k=0;k<load;k++) {
        keys.push(mode==='permuted' ? (5*d[k]+3)%6 : d[k]);
        before.push(signed(d[6+k]));
        const drift=mask!==null&&k<2?(mask&(1<<k)?0:999):view.getUint16(12+k*2,true);
        after.push(before[k]*(drift<(mode==='clean'?0:mode==='volatile'?700:210)?-1:1));
      }
      for (let t=0;t<40;++t) {
        tape[t*8]=keys[d[324+t]%load];
        tape[t*8+5]=1;
      }
      const draw=(i,j)=>view.getUint16(44+14*i+2*j,true);
      for (let i=0;i<20;++i) {
        const o=d[24+i];
        if (o>=load) continue;
        const t=i<12?i:i+10, j=t*8;
        const truth=(t<20?before:after)[o];
        const shared=mode==='burst'?draw(i<6?0:i<12?6:12,6)<375:draw(i,6)<85;
        tape[j]=keys[o];
        for (let ch=0;ch<3;++ch) {
          let v=0;
          if (mode==='clean') v=truth;
          else if (mode!=='silent' && draw(i,2*ch)>=300) {
            v=truth*((shared!==(draw(i,2*ch+1)<[85,155,245][ch]))?-1:1);
          }
          tape[j+ch+1]=v;
          if (v) tape[j+4]|=1<<ch;
        }
      }
      const link=mode==='blackout'||mode==='silent'?0:mode==='invert'?-1:1;
      return {family,keys,before,after,tape,link,ack:d.slice(364,368),mask};
    }

    simulate(scene,machine,edits=[],sink=null) {
      const {family,keys,before,after,tape,ack,link}=scene;
      const m=machine, f=m.frame, addresses=[0,1], history=[];
      const changed=edits.length?new Map(edits.map(e=>[e.tick,e])):null;
      let prev=0, choices=0, hits=0, present=0, di=0, ri=0;
      m.reset();
      for (let t=0;t<40;++t) {
        const isChoice=t===requests[di], isReceipt=t===receipts[ri];
        let requested=null, target=null, reply=null;
        f.set(tape.subarray(8*t,8*t+8));
        f[6]=prev;
        if (isChoice) {
          requested=di;
          f[0]=keys[addresses[di]];
          f[5]=6;
          target=(di<2?before:after)[addresses[di]];
        } else if (isReceipt) {
          reply=ack[ri++];
          f[0]=keys[addresses[reply]];
          f[7]=link*((hits>>reply)&1?1:-1);
          if (scene.mask!==null && reply<2 && (scene.mask&(4<<reply))) f[7]=-signed(f[7]);
        }
        const edit=changed?.get(t);
        if (edit) {
          if (edit.kind==='erase') m.load(erase(m.arm,m.state,edit.value));
          if (edit.kind==='receipt') f[7]=signed(f[7])*edit.value;
          if (edit.kind==='votes') {
            f.set(edit.value,1);
            f[4]=Math.abs(edit.value[0])+2*Math.abs(edit.value[1])+4*Math.abs(edit.value[2]);
          }
        }
        if (isChoice && Object.hasOwn(slots,m.arm)) {
          const stride=slots[m.arm];
          for (let j=0;j<12;j+=stride) if ((m.state[j]&7)===f[0]+1) present |= 1<<di;
        }
        const pre=sink?null:m.state.slice();
        const proposal=m.step();
        const action=edit?.kind==='force'?edit.value:proposal;
        ok(isChoice ? action===1||action===2 : action===0,'Illegal action');
        if (action!==proposal && m.k===12 && !Object.hasOwn(slots,m.arm)) {
          // The actual issued sign, not the proposal, is pending for delayed credit.
          const revised=m.state.slice(), idx=f[0]*2+1;
          revised[idx]=(revised[idx]&243)|(action<<2);
          m.load(revised);
        }
        if (isChoice) {
          choices|=(action-1)<<di;
          if (sign(action)===target) hits |= 1<<di;
          if (++di===2) addresses.push(...route(family,keys.length,(choices&1)?1:-1,sign(action)));
        }
        if (sink) sink(t,m,action);
        else history.push({tick:t,key:f[0],frame:f.slice(),pre,state:m.state.slice(),action,proposal,
          score:m.view.getInt32(0,true),forecast:[m.view.getInt32(4,true),m.view.getInt32(8,true)],
          requested,reply,target,hits,choices,edit});
        prev=action;
      }
      return {history,choices,hits,present,win:success(family,hits)};
    }
    run(c,edits=[]) {
      this.validate(c,edits);
      const scene=this.project(c);
      const output={scene};
      for (const side of channels) {
        const machine=this.machine(c.fit,c[side]);
        const applied=edits.filter(e=>e.side===side);
        const run=this.simulate(scene,machine,applied);
        const row=this.recorded(c,c[side]);
        if (!applied.length && row) ok(run.choices===row[0] && run.hits===row[1] &&
          run.present===row[2] && Number(run.win)===(row[3]&1),'Live run disagrees with archived scores');
        output[side]=run;
      }
      return output;
    }
    export(c,edits,tick) {
      ok(int(tick,0,39),'Invalid tick');
      const run=this.run(c,edits);
      const trace={};
      for (const side of channels) {
        trace[side]=run[side].history.map(h=>[hex(h.frame),h.proposal,h.action,hex(h.state),h.score,...h.forecast]);
      }
      const lock=c.panel==='sensitivity'?this.data.risk.lock:this.data.lock;
      return {schema:'LNT2-replay/1',lock,config:c,edits,tick,trace};
    }
    import(raw) {
      ok(typeof raw==='string' && raw.length<=65536, 'Replay exceeds 64 KiB');
      const obj=JSON.parse(raw);
      // Keep the same JSON contract as the offline Python verifier. A duplicate
      // name loses one property during parsing. Ignore punctuation in strings.
      const shape=s=>s.replace(/"(?:\\.|[^"\\])*"/g,'""');
      const input=shape(raw);
      ok(!/\d[.eE]/.test(input),'Use integer replay values');
      ok(input.split(':').length===shape(JSON.stringify(obj)).split(':').length,'Duplicate JSON key');
      ok(exact(obj,['schema','lock','config','edits','tick','trace']) &&
         obj.schema==='LNT2-replay/1','Unknown replay version');
      const fresh=this.export(obj.config,obj.edits,obj.tick);
      ok(obj.lock===fresh.lock,'Unknown study');
      ok(exact(obj.trace,channels) && channels.every(s=>JSON.stringify(fresh.trace[s])===JSON.stringify(obj.trace[s])),
         'Replay changed. The recorded trace did not match recomputation.');
      return fresh;
    }
  }
  return {Bank,rows,erase,alphabet,sign,signed,requests,receipts,slots,channels,inflate,hex,success};
})();
if (typeof module!=='undefined' && module.exports) module.exports=Lantern2;
