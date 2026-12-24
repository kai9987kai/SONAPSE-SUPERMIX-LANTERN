'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const fail = message => {
    $('error').hidden = false;
    $('error').textContent = 'The offline lab could not continue. ' + message;
    $('status').textContent = 'Stopped';
  };
  window.addEventListener('error', e => fail(e.message));
  const data = JSON.parse($('bank').textContent);
  const machines = Lantern.machines(data);
  const {signed, Run} = Lantern;
  const letters = 'ABCD';
  const sign = n => n < 0 ? '−' : n > 0 ? '+' : '·';
  const num = n => n === 0 ? '0' : sign(n) + Math.abs(n);
  const sum = f => signed(f[1]) + signed(f[2]) + signed(f[3]);
  const goals = {
    fork:'Pick a route, then the exit on that branch. Both choices must work.',
    switch:'Activate the same object twice. Its polarity can change after the first choice.',
    sensor:'Establish and retain a link as the most reliable sensor changes.',
    binding:'Remember both objects in order. The lock replies after the second choice.',
    resource:'Collect charge and pay the toll. Keep one unit and discharge with your original command.',
    async:'Send two requests. Delayed replies identify the object to retry or confirm.'
  };
  const titles = {C1:'LANTERN', B5:'Summary + buffer', B2:'Last sign'};
  const pauseIcon = '<svg viewBox="0 0 18 18"><path d="M6 3v12M12 3v12"/></svg>';
  const playIcon = '<svg viewBox="0 0 18 18"><path d="M5 3v12l10-6Z"/></svg>';
  let runs, timer, selected;
  for (let i = 0; i < data.count; i++)
    $('seed').add(new Option(String(i + 1).padStart(2, '0'), String(i)));
  const setup = () => ({
    family:$('family').value, mode:$('mode').value,
    index:Number($('seed').value) + 1,
    seed:String(BigInt(data.offset) + BigInt($('seed').value))
  });
  const getTree = config => data.practice[config.family + '/' + config.mode][config.index - 1];
  const length = () => runs[0].log.length;
  const end = () => Boolean(runs[0].result);
  const compact = s => s ? (letters[Math.abs(s)-1] + sign(s)) : '—';
  const reason = result => result.success ? 'Mission complete' : ({
    dead_end:'Dead end', missed_exit:'Exit missed', initial_rule:'First switch missed',
    final_rule:'Final switch missed', no_link:'No link', link_lost:'Link lost',
    wrong_binding:'Wrong binding', lock_closed:'Lock closed', power_exhausted:'Power exhausted',
    polarity_mismatch:'Wrong polarity', unserved_object:'Request outstanding',
    commit_rejected:'Commit rejected'
  })[result.failure] || result.failure;
  function sensor(frame, action) {
    const votes = frame.slice(1,4).map(n => sign(signed(n))).join(' ');
    const command = action === null ? '?' : ['WAIT', '−', '+'][action];
    return '<div class="reading"><div><span class="micro">Object</span>' + letters[frame[0]] +
      '</div><div><span class="micro">Sensors</span><span class="sensors">' + votes +
      '</span></div><div><span class="micro">Reward</span>' + num(signed(frame[7])) +
      '</div><div><span class="micro">Command</span><span class="' + (frame[5] === 6 ? 'choice' : '') + '">' +
      command + '</span></div></div>';
  }
  function meter(key, amount, desc) {
    const width = 50 * Math.abs(amount) / 7;
    return '<div class="line"><span class="tag">' + key +
      '</span><div class="meter"><i style="width:' + width + '%;left:' +
      (amount < 0 ? 50-width : 50) + '%"></i></div><span class="val">' + num(amount) +
      '</span><span class="detail">' + desc + '</span></div>';
  }
  function memory(machine, current, prev) {
    const {frame, state} = current, key = frame[0], incoming = Math.sign(sum(frame));
    const prior = prev ? prev.state : [];
    let before = 0, rows = '', title, extra = '';
    if (machine.kind === 6) {
      let count = 0;
      for (let i=0; i<12; i+=4) {
        if (prior[i] === key + 1) before = signed(prior[i+1]);
        const tag = state[i];
        if (tag) count++;
        if (tag === key + 1 && incoming && prior[i] && prior[i] !== tag)
          extra = ' · replaced ' + letters[prior[i]-1];
        rows += meter(tag ? letters[tag-1] : '—', signed(state[i+1]),
          tag ? 'age ' + state[i+2] + ' · priority ' + state[i+3] : 'unused');
      }
      title = 'Evidence slots · ' + count + ' / 3';
    } else {
      before = signed(prior[key] || 0);
      rows = '<div class="line">' + Array.from(letters, (k,i) =>
        '<span class="tag">' + k + ' ' + num(signed(state[i])) + '</span>').join('') + '</div>';
      rows += meter(letters[key], signed(state[key]), 'current object');
      rows += '<div class="line"><span class="micro">Recent</span><span class="tag">' +
        compact(signed(state[4] || 0)) + '</span><span class="tag">' +
        compact(signed(state[5] || 0)) + '</span></div>';
      title = 'Evidence by object';
    }
    const clash = before * incoming < 0;
    const note = (!incoming ? 'No write' : clash ? 'Conflict on ' + letters[key] :
      'Updated ' + letters[key]) + extra;
    return {html:'<div class="micro">' + title + '</div><div class="memory">' + rows + '</div>', note};
  }
  function card(run) {
    const machine = run.machine, model = machine.model, arm = model.arm;
    const entry = run.log[selected];
    const mem = memory(machine, entry, run.log[selected-1]);
    const result = selected === length()-1 ? run.result : null;
    const label = result ? (result.success ? 'Success' : 'Failed') + ' · ' + num(result.reward) :
      'Total ' + num(run.log.slice(0,selected+1).reduce((a,s) => a + signed(s.frame[7]), 0));
    const detail = result ? reason(result) : mem.note;
    return '<article class="card"><div class="titlebar"><h2><span class="arm">' + arm +
      '</span>' + (titles[arm] || model.label) + '</h2><span class="bytes">' + model.size.total +
      ' B / 6 KiB</span></div>' + sensor(entry.frame, entry.action) + mem.html +
      '<div class="summary"><span class="note">' + detail + '</span><span class="outcome ' +
      (result ? result.success ? 'ok' : 'fail' : '') + '">' + label + '</span></div></article>';
  }
  function timeline(run, i) {
    let cells = '';
    for (let t=0; t<data.steps; t++) {
      const e = run.log[t];
      if (!e) {
        cells += '<button class="cell" disabled>' + (t+1) + '</button>';
        continue;
      }
      const key = letters[e.frame[0]], label = key + sign(sum(e.frame));
      const title = 'Tick ' + (t+1) + ', ' + label + ', ' + ['wait','choose minus','choose plus'][e.action];
      cells += '<button title="' + title + '" aria-label="' + title + '" data-pos="' + t +
        '" class="cell' + (e.action ? ' turn' : '') + (t === selected ? ' active' : '') + '">' +
        label + '</button>';
    }
    return '<div class="rail lane' + i + '"><b>' + run.machine.model.arm + '</b>' + cells + '</div>';
  }
  function draw() {
    const review = selected !== length()-1;
    $('status').classList.toggle('review',review);
    $('status').textContent = review ? 'Trace review' : end() ? 'Run complete' :
      timer ? 'Live · WASM' : 'Paused · WASM';
    $('cards').innerHTML = runs.map(card).join('');
    $('track').innerHTML = runs.map(timeline).join('');
    const active = $('track').querySelector('.active'), track = $('track');
    const delta = active.getBoundingClientRect().left - track.getBoundingClientRect().left;
    if (delta < 10 || delta + active.offsetWidth > track.clientWidth-5)
      track.scrollLeft += delta - track.clientWidth * .68;
    $('tick').textContent = 'Tick ' + (selected+1) + ' / ' + data.steps;
    $('latest').hidden = !review;
    $('step').disabled = end() && !review;
    $('play').innerHTML = timer ? pauseIcon + 'Pause' : playIcon + (review ? 'Review' : end() ? 'Again' : 'Run');
  }
  function stop() {
    clearInterval(timer); timer = null;
  }
  function advance() {
    if (selected < length()-1) {
      selected++;
      if (selected === length()-1) stop();
    } else if (!end()) {
      runs.forEach(r => r.step()); selected++;
      if (end()) stop();
    }
    draw();
  }
  function reset() {
    stop();
    const config = setup(), tree = getTree(config);
    const unseen = ['resource','async'].includes(config.family);
    $('split').textContent = unseen ? 'Unseen · practice' : 'Development';
    $('split').classList.toggle('unseen', unseen);
    $('goal').textContent = goals[config.family];
    $('source').textContent = 'Practice seed ' + config.seed + ' · WASM ' + data.wasm.bytes +
      ' bytes · ' + machines[0].bytes.length + ' bytes of linear memory per instance. ' +
      data.models.map(m => m.arm + ' SHA-256 ' + m.sha256.slice(0,12) + '…').join(' · ');
    runs = machines.map(m => new Run(tree,m));
    selected = -1;
    advance();
  }
  function play() {
    if (timer) stop();
    else {
      if (end() && selected === length()-1) reset();
      timer = setInterval(advance, Number($('speed').value));
    }
    draw();
  }
  $('track').onclick = e => {
    if (!e.target.hasAttribute('data-pos')) return;
    stop(); selected = Number(e.target.dataset.pos); draw();
  };
  $('latest').onclick = () => {stop(); selected = length()-1; draw();};
  $('play').onclick = play;
  $('step').onclick = () => {stop(); advance();};
  $('reset').onclick = reset;
  $('speed').onchange = () => {if (timer) {stop(); play();}};
  for (const id of ['seed','family','mode']) $(id).onchange = reset;
  function download(config, sessions, type) {
    const item = {
      format:'lantern-practice-1', type, ...config, trainingSeed:data.trainingSeed,
      wasm:data.wasm.sha256, sources:data.sources,
      runs:sessions.map(s => ({
        arm:s.machine ? s.machine.model.arm : 'human',
        model:s.machine ? s.machine.model.sha256 : null, log:s.log, result:s.result
      }))
    };
    const url = URL.createObjectURL(new Blob([JSON.stringify(item,null,2)], {type:'application/json'}));
    const a = document.createElement('a');
    a.href = url;
    a.download = ['lantern', type, config.family, config.mode, config.index].join('-') + '.json';
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  $('export').onclick = () => download(setup(), runs, 'replay');

  // Independent instances preserve the paused lab throughout a challenge.
  let human, opponents, challenge, deadline, interval, next;
  function clearChallenge() {
    clearInterval(interval); clearTimeout(next); interval = next = null;
  }
  $('challenge').onclick = () => {
    stop(); draw(); clearChallenge();
    challenge = setup();
    challenge.index = challenge.index % data.count + 1;
    challenge.seed = String(BigInt(data.offset) + BigInt(challenge.index - 1));
    $('peer-goal').textContent = goals[challenge.family] + ' Practice seed ' + challenge.index +
      ', ' + $('mode').selectedOptions[0].textContent.toLowerCase() + '.';
    $('peer-body').innerHTML = '<p>Remember the sensor votes for each object. A dot means no reading. ' +
      'Waits advance automatically. At each choice, select − or + within the shared 60 seconds. ' +
      'Your first goal is to finish the mission. Compare rewards with both controllers at the end.</p>';
    $('begin').hidden = false; $('countdown').textContent = '60 s';
    $('minus').hidden = $('plus').hidden = $('peer-export').hidden = true;
    $('peer').showModal();
  };
  $('peer').onclose = clearChallenge;
  $('exit').onclick = () => $('peer').close();
  function finish(timeout) {
    clearChallenge();
    $('minus').hidden = $('plus').hidden = true;
    $('peer-export').hidden = false;
    $('countdown').textContent = timeout ? 'Time up' : 'Complete';
    $('peer-body').innerHTML = [human,...opponents].map(s => {
      const name = s.machine ? s.machine.model.arm : 'You';
      return '<p><strong>' + name + '</strong> · ' + (s.result ?
        reason(s.result) + ' · reward ' + num(s.result.reward) : 'Time expired') + '</p>';
    }).join('');
  }
  function present() {
    if (performance.now() >= deadline) return finish(true);
    if (human.result) return finish(false);
    const frame = human.peek(), choice = frame[5] === 6;
    $('peer-body').innerHTML = sensor(frame, choice ? null : 0) + '<p>Tick ' +
      (human.log.length + 1) + ' / ' + data.steps + ' · ' + (choice ? 'Your choice' : 'Observing') + '</p>';
    $('minus').hidden = $('plus').hidden = !choice;
    if (!choice) next = setTimeout(() => respond(0), 850);
  }
  function respond(action) {
    if (!interval) return;
    if (performance.now() >= deadline) return finish(true);
    human.step(action); present();
  }
  $('begin').onclick = () => {
    $('begin').hidden = true;
    const tree = getTree(challenge);
    human = new Run(tree);
    opponents = Lantern.machines(data).map(machine => new Run(tree, machine));
    opponents.forEach(bot => {while (!bot.result) bot.step();});
    deadline = performance.now() + 60000;
    interval = setInterval(() => {
      const sec = Math.ceil((deadline - performance.now()) / 1000);
      if (sec <= 0) return finish(true);
      $('countdown').textContent = sec + ' s';
    }, 200);
    present();
  };
  $('minus').onclick = () => respond(1);
  $('plus').onclick = () => respond(2);
  $('peer-export').onclick = () => download(challenge, [human,...opponents], 'challenge');
  reset();
})();
