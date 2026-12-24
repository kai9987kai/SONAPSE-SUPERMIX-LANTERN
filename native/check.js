// Compare every state byte and action in LTV1 vectors against the actual WASM.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const mod = new WebAssembly.Module(fs.readFileSync(path.join(__dirname, 'build', 'lantern.wasm')));
assert.deepEqual(WebAssembly.Module.imports(mod), []);
const api = new WebAssembly.Instance(mod).exports;
assert.deepEqual(Object.keys(api).sort(),
    ['load','memory','model_size','reset','save','state_size','step','trace']);
assert.equal(api.memory.buffer.byteLength, 131072);
assert.throws(() => api.memory.grow(1), RangeError);
const ram = new Uint8Array(api.memory.buffer);
const bytes = fs.readFileSync(process.argv[2] || path.join(__dirname, 'reference.bin'));
let cursor = 0;
const take = n => {
    if (n < 0 || n > bytes.length - cursor) throw new Error('invalid vector length');
    const part = bytes.subarray(cursor, cursor+n);
    cursor += n;
    return part;
};
const read = () => take(4).readUInt32LE();
assert.equal(take(4).toString(), 'LTV1');
const count = read();
let total = 0;
for (let i = 0; i < count; ++i) {
    const n = read(), k = read(), ticks = read();
    assert.ok(n <= 6144 && k <= 32 && ticks >= 1 && ticks <= 65536);
    const m = 16384, s = 24576, f = 32768, save = 25000, out = 65536;
    const model = take(n), frames = take(8*ticks), expected = take(ticks*(k+1));
    ram.set(model, m);
    const args = [m, n, s, k];
    assert.equal(api.model_size(m,n), n);
    assert.equal(api.state_size(m,n), k);
    assert.equal(api.reset(...args), 0);
    ram[m+8] ^= 1;
    assert.equal(api.step(...args, f, 8), -1);
    ram[m+8] ^= 1;
    for (let j = 0; j < ticks; ++j) {
        ram.set(frames.subarray(j*8,j*8+8), f);
        const offset = j*(k+1);
        assert.equal(api.step(...args,f,8), expected[offset]);
        assert.ok(expected.subarray(offset+1,offset+1+k).equals(ram.subarray(s,s+k)));
        if (j === (ticks >> 1)) {
            assert.equal(api.save(...args, save, k), 0);
            assert.equal(api.reset(...args), 0);
            assert.equal(api.load(...args, save, k), 0);
            assert.ok(expected.subarray(offset+1,offset+1+k).equals(ram.subarray(s,s+k)));
        }
    }
    if (frames.length <= out-f && expected.length <= ram.length-out) {
        ram.set(frames, f);
        assert.equal(api.trace(...args,f,frames.length,out,expected.length), 0);
        assert.ok(expected.equals(ram.subarray(out,out+expected.length)));
    }
    total += ticks;
}
assert.equal(cursor, bytes.length);
console.log('WASM parity:', count, 'models,', total, 'frames, all actions and state bytes');
