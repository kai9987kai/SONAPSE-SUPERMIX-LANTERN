/* Verify the exact inline bank and browser engine against Python + native. */
const {readFileSync} = require('node:fs');
const {createHash} = require('node:crypto');
const {strict: assert} = require('node:assert');
const file = name => readFileSync(__dirname + '/' + name, 'utf8').replace(/\r\n/g, '\n');
const html = file('index.html');
for (const script of ['engine.js', 'style.css', 'app.js']) assert(html.includes(file(script)));
const bank = JSON.parse(html.match(/<script id="bank" type="application\/json">(.+?)<\/script>/)[1]);
const engine = require('./engine.js');
for (const part of [bank.wasm, ...bank.models]) {
  assert.equal(createHash('sha256').update(Buffer.from(part.data, 'base64')).digest('hex'), part.sha256);
}
const machines = engine.machines(bank);
const digest = createHash('sha256');
let runs = 0, steps = 0;
for (const family of Object.values(bank.practice)) {
  for (const tree of family) {
    for (const machine of machines) {
      const session = new engine.Run(tree, machine);
      while (!session.result) {
        const {frame, action, state} = session.step();
        digest.update(Buffer.from([...frame, action, ...state]));
        steps++;
      }
      assert.equal(session.log.length, bank.steps);
      const {success, reward, failure} = session.result;
      digest.update(Buffer.from([+success, reward & 255]));
      digest.update(failure + '\0');
      runs++;
    }
  }
}
const actual = digest.digest('hex');
assert.equal(actual, bank.reference);
console.log(JSON.stringify({runs, steps, reference:actual}));
