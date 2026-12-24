// Verify every state byte and action in a transient shard against the pinned WASM.
"use strict";
const fs = require("node:fs");
const assert = require("node:assert/strict");
const moduleWasm = new WebAssembly.Module(fs.readFileSync("native/portable.wasm"));
assert.deepEqual(WebAssembly.Module.imports(moduleWasm), []);
const w = new WebAssembly.Instance(moduleWasm).exports;
const ram = Buffer.from(w.memory.buffer);
assert.equal(ram.length,131072);
assert.throws(()=>w.memory.grow(1));
const data = fs.readFileSync(process.argv[2]);
let pos=0;
function take(n) {
  assert(pos+n<=data.length);
  pos+=n;
  return data.subarray(pos-n,pos);
}
const num=take(1)[0], models=[];
for (let i=0;i<num;i++) {
  const model=take(take(2).readUInt16LE());
  model.copy(ram,16384);
  const size=w.state_size(16384,model.length);
  assert(size>=0);
  models.push([model,size]);
}
let records=0, steps=0;
while (pos<data.length) {
  const [id,ticks]=take(2);
  const [model,size]=models[id];
  const frames=take(8*ticks), expected=take((1+size)*ticks);
  model.copy(ram,16384);
  frames.copy(ram,32768);
  assert.equal(w.trace(16384,model.length,24576,size,32768,frames.length,49152,expected.length),0);
  if (!expected.equals(ram.subarray(49152,49152+expected.length)))
    throw Error("WASM parity mismatch on record "+records);
  steps+=ticks;
  records++;
}
process.stdout.write(JSON.stringify({records,steps}));
