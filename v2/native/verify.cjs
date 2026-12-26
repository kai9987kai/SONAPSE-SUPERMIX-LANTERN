/* Batch host for public-frame parity. Input frames and models only. */
'use strict';
const fs = require('node:fs'), crypto = require('node:crypto');
const binary = fs.readFileSync(process.argv[2]);
const module2 = new WebAssembly.Module(binary);
if (WebAssembly.Module.imports(module2).length) throw Error('unexpected imports');
const api = new WebAssembly.Instance(module2, {}).exports;
const mem = new Uint8Array(api.memory.buffer);
if (mem.length !== 131072) throw Error('memory');
const M = 12288, S = M+128, F = M+256, O = 40960;
const stream = fs.readFileSync(0);
const hash = crypto.createHash('sha256');
let cursor=0, episodes=0, steps=0;
while (cursor < stream.length) {
  const header = stream[cursor++], n = header & 127, single = header & 128;
  const count = stream.readUInt32LE(cursor);
  cursor += 4;
  if (!n || n>70 || cursor+n>stream.length) throw Error('bad model length');
  mem.set(stream.subarray(cursor,cursor+n), M);
  cursor += n;
  const k = api.state_size(M,n);
  if (k<0 || !count || count>3300) throw Error('bad state size or tick count');
  const len = count*8, size = count*(k+13);
  if (single) {
    if (count!==1 || cursor+k>stream.length) throw Error('invalid intervention');
    mem.set(stream.subarray(cursor,cursor+k), S);
    cursor += k;
    if (api.load(M,n,S,k,S,k)!==0) throw Error('invalid snapshot');
  }
  if (cursor+len>stream.length || F+len>O || O+size>mem.length) throw Error('record size');
  mem.set(stream.subarray(cursor,cursor+len),F);
  cursor += len;
  if (single) {
    const action = api.step(M,n,S,k,F,len,O+1+k,12);
    if (action<0) throw Error('step failed');
    mem[O] = action;
    mem.copyWithin(O+1,S,S+k);
  } else if (api.trace(M,n,S,k,F,len,O,size)!==0) throw Error('trace failed');
  hash.update(mem.subarray(O,O+size));
  episodes++;
  steps += count;
}
process.stdout.write(JSON.stringify({episodes, steps, sha256:hash.digest('hex')}));
