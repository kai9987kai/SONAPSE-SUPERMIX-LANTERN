/* Shared by the standalone lab and the Node integration check. */
const Lantern = (() => {
  const decode = text => Uint8Array.from(atob(text), ch => ch.charCodeAt(0));
  const unhex = text => Uint8Array.from(text.match(/../g), h => parseInt(h, 16));
  const hex = raw => Array.from(raw, x => x.toString(16).padStart(2, '0')).join('');
  const signed = v => v > 127 ? v - 256 : v;
  const modelPtr = 16384, statePtr = 24576, framePtr = 32768;
  class Machine {
    constructor(wasm, model) {
      this.model = model;
      this.api = new WebAssembly.Instance(wasm, {}).exports;
      this.bytes = new Uint8Array(this.api.memory.buffer);
      this.bytes.set(decode(model.data), modelPtr);
      const n = model.bytes, k = this.api.state_size(modelPtr, n);
      if (k < 0 || k !== model.size.state || n > 6144) throw Error('Invalid model');
      this.args = [modelPtr, n, statePtr, k];
      this.kind = this.bytes[modelPtr + 4];
      this.reset();
    }
    reset() {
      if (this.api.reset(...this.args) !== 0) throw Error('Reset failed');
    }
    step(frame) {
      this.bytes.set(frame, framePtr);
      const action = this.api.step(...this.args, framePtr, frame.length);
      if (action < 0) throw Error('Policy rejected the frame');
      return action;
    }
    state() {
      return this.bytes.slice(statePtr, statePtr + this.args[3]);
    }
  }
  class Run {
    constructor(tree, machine = null) {
      this.machine = machine;
      if (machine) machine.reset();
      this.log = [];
      this.result = null;
      this.enter(tree);
    }
    enter(node) {
      this.node = node;
      this.frames = unhex(node[0]);
      this.cursor = 0;
    }
    peek() {
      return this.frames.slice(this.cursor, this.cursor + 8);
    }
    step(choice) {
      if (this.result) throw Error('Finished run');
      const frame = this.peek();
      const action = this.machine ? this.machine.step(frame) : choice;
      if (![0,1,2].includes(action) || !(frame[5] & (1 << action))) throw Error('Illegal command');
      const state = this.machine ? Array.from(this.machine.state()) : [];
      const entry = {frame: Array.from(frame), action, state};
      this.log.push(entry);
      this.cursor += 8;
      if (this.cursor === this.frames.length) {
        if (action) this.enter(this.node[action]);
        else {
          const [, success, reward, failure] = this.node;
          this.result = {success, reward, failure};
        }
      }
      return entry;
    }
  }
  function machines(bank) {
    const wasm = new WebAssembly.Module(decode(bank.wasm.data));
    if (WebAssembly.Module.imports(wasm).length) throw Error('Unexpected WASM imports');
    return bank.models.map(model => new Machine(wasm, model));
  }
  return {machines, Run, signed, hex};
})();
if (typeof module !== 'undefined') module.exports = Lantern;
