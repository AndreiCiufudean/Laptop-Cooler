'use strict';
const $ = id => document.getElementById(id);
const SETUPS = {
  desk: { name: 'Flat on the desk', color: '--s1' },
  lifted: { name: 'Lifted about 3 cm', color: '--s2' },
  'fans-off': { name: 'On the cooler, fans off', color: '--s3' },
  'fans-on': { name: 'On the cooler, fans on', color: '--s4' },
  other: { name: 'Something else', color: '--s5' },
};
const MODES = { quiet: 'Quiet', balanced: 'Balanced', performance: 'Performance' };
// Columns in samples.csv, in the order of Store.Columns
const COL = { t: 0, stage: 1, cpuTemp: 5, gpuTemp: 6, cpuPower: 8, gpuPower: 9, cpuClock: 10, gpuClock: 12, cpuWork: 16, gpuWork: 17 };
const CHARTS = [
  ['CPU temperature', 'cpuTemp', '°C'], ['GPU temperature', 'gpuTemp', '°C'],
  ['CPU clock', 'cpuClock', 'MHz'], ['GPU clock', 'gpuClock', 'MHz'],
  ['CPU power', 'cpuPower', 'W'], ['GPU power', 'gpuPower', 'W'],
  ['CPU work done', 'cpuWork', 'GFLOPS'], ['GPU work done', 'gpuWork', 'GFLOPS'],
];
const ROWS = [ // label, column, unit, decimals, which direction is better (0: neither)
  ['CPU temperature', 'cpu_temp_c', '°C', 1, -1], ['GPU temperature', 'gpu_temp_c', '°C', 1, -1],
  ['CPU highest temperature', 'cpu_temp_c', '°C', 1, -1, 'max'], ['GPU highest temperature', 'gpu_temp_c', '°C', 1, -1, 'max'],
  ['CPU work done', 'cpu_work_gflops', 'GFLOPS', 0, 1], ['GPU work done', 'gpu_work_gflops', 'GFLOPS', 0, 1],
  ['CPU clock', 'cpu_clock_mhz', 'MHz', 0, 1], ['GPU clock', 'gpu_clock_mhz', 'MHz', 0, 1],
  ['CPU power', 'cpu_power_w', 'W', 1, 0], ['GPU power', 'gpu_power_w', 'W', 1, 0],
];

let tests = [], runs = [], state = null;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
}
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const fmt = (v, digits = 0) => v == null ? '–' : v.toLocaleString('en', { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: v >= 10000 });
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const minutes = s => s % 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s / 60} min`;
const time = iso => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const day = iso => new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

async function api(path, body) {
  const answer = await fetch('/api/' + path, body === undefined ? {} : { method: 'POST', headers: { 'X-Cooler-Test': '1' }, body: JSON.stringify(body) });
  const data = await answer.json();
  if (!answer.ok) throw new Error(data.error || 'The program reported an error');
  return data;
}

// ---------- charts ----------
/** lines: [{ label, color: css variable, dashed }], data: [times, ...values], bands: [{ start, end }] */
function chart(host, title, unit, lines, data, { bands = [], sync = null, noData = '' } = {}) {
  const legend = el('div', { className: 'legend' });
  const plot = el('div');
  host.append(el('div', { className: 'chart' }, el('div', { className: 'top' }, el('h3', { textContent: `${title}, ${unit}` }), legend), plot));
  if (!data.slice(1).some(s => s.some(v => v != null)) && noData) { plot.append(el('p', { className: 'empty', textContent: noData })); return null; }

  const showLegend = (u, index) => legend.replaceChildren(...lines.map((line, i) => {
    const key = el('span', { className: 'key' + (line.dashed ? ' dashed' : '') });
    key.style.borderTopColor = css(line.color);
    const value = index == null ? null : u.data[i + 1][index];
    return el('span', {}, key, line.label + (value == null ? '' : ` ${fmt(value)}`));
  }), ...(index == null ? [] : [el('span', { textContent: `at ${clock(u.data[0][index])}` })]));

  const axis = { stroke: () => css('--soft'), grid: { stroke: () => css('--grid'), width: 1 }, ticks: { show: false }, font: '12px "Segoe UI", system-ui, sans-serif' };
  const u = new uPlot({
    width: plot.clientWidth || 420, height: 190,
    legend: { show: false },
    cursor: { sync: sync ? { key: sync } : undefined, drag: { x: true, y: false }, points: { size: 8 } },
    scales: { x: { time: false }, y: { range: (_, lo, hi) => { if (lo == null) return [0, 1]; const pad = Math.max((hi - lo) * 0.08, hi * 0.01, 0.5); return [Math.max(0, lo - pad), hi + pad]; } } },
    axes: [{ ...axis, size: 28, values: (_, v) => v.map(clock), incrs: [10, 30, 60, 120, 300, 600, 1200] }, { ...axis, size: 48 }],
    series: [{}, ...lines.map(l => ({ stroke: () => css(l.color), width: 2, dash: l.dashed ? [6, 4] : undefined, points: { show: false }, spanGaps: false }))],
    hooks: {
      drawClear: [u => {
        for (const b of bands) {
          const from = Math.max(u.valToPos(b.start, 'x', true), u.bbox.left), to = Math.min(u.valToPos(b.end, 'x', true), u.bbox.left + u.bbox.width);
          if (to > from) { u.ctx.fillStyle = css('--band'); u.ctx.fillRect(from, u.bbox.top, to - from, u.bbox.height); }
        }
      }],
      setCursor: [u => showLegend(u, u.cursor.left >= 0 ? u.cursor.idx : null)],
    },
  }, data, plot);
  showLegend(u, null);
  const resize = new ResizeObserver(() => { if (plot.isConnected && plot.clientWidth) u.setSize({ width: plot.clientWidth, height: 190 }); });
  resize.observe(plot);
  u.hooks.destroy = [() => resize.disconnect()];
  return u;
}

// ---------- running a test ----------
function loadShape(test) {
  // A small picture of the load over time
  const points = ['0,26'];
  let start = 0;
  const y = v => 26 - v * 24, x = t => (t / test.seconds * 300).toFixed(1);
  for (const s of test.stages) {
    for (let t = 0; t < s.seconds;) {
      const on = !s.burstOn || t % (s.burstOn + s.burstOff) < s.burstOn;
      const length = Math.min(s.burstOn ? (on ? s.burstOn : s.burstOff) : s.seconds, s.seconds - t);
      const level = Math.max(0.03, on ? Math.max(s.cpu, s.gpu) : Math.max(s.restCpu, s.restGpu));
      points.push(`${x(start + t)},${y(level)}`, `${x(start + t + length)},${y(level)}`);
      t += length;
    }
    start += s.seconds;
  }
  points.push('300,26');
  return `<svg viewBox="0 0 300 26" preserveAspectRatio="none" aria-hidden="true"><polygon points="${points.join(' ')}"/></svg>`;
}

function buildForm() {
  $('tests').append(...tests.map(t => {
    const card = el('label', { className: 'test' }, el('input', { type: 'radio', name: 'test', value: t.id, checked: t.id === 'quick' }),
      el('b', {}, t.name, el('span', { textContent: minutes(t.seconds) })), el('p', { textContent: t.description }));
    card.insertAdjacentHTML('beforeend', loadShape(t));
    return card;
  }));
  $('setups').append(...Object.entries(SETUPS).map(([id, s]) =>
    el('label', {}, el('input', { type: 'radio', name: 'setup', value: id, required: true }), s.name)));
  for (const id of ['room', 'mode']) {
    $(id).value = localStorage.getItem('cooler-' + id) || '';
    $(id).addEventListener('change', () => localStorage.setItem('cooler-' + id, $(id).value));
  }
  $('setup').addEventListener('submit', async e => {
    e.preventDefault();
    const form = new FormData($('setup'));
    $('start').disabled = true;
    try {
      await api('start', { test: form.get('test'), setup: form.get('setup'), roomTemp: $('room').value === '' ? null : +$('room').value, powerMode: $('mode').value, notes: $('notes').value });
      await refresh();
    } catch (error) { $('start').disabled = false; alertBanner = error.message; showBanners(); }
  });
  $('stop').addEventListener('click', async () => { await api('stop', {}); await refresh(); });
}

let alertBanner = null, bannerKey = null;
function showBanners() {
  const list = [];
  if (state?.simulated) list.push('<b>Simulation.</b> All numbers are made up. They only show how the program works.');
  if (state?.problem === 'pawnio-missing') list.push('<b>One thing to install first.</b> Windows needs the free PawnIO driver before any program can read the CPU temperature. Open PowerShell, run <code>winget install --id namazso.PawnIO -e --source winget</code>, then close this program and open it again. Without winget, get the installer from <a href="https://github.com/namazso/PawnIO.Setup/releases" target="_blank" rel="noopener">the PawnIO releases page</a>.');
  else if (state?.problem) list.push(state.problem);
  if (state?.gpuLoadProblem) list.push(`<b>The graphics card cannot be loaded.</b> Tests will only load the CPU. Updating the NVIDIA driver usually fixes this.`);
  if (state?.onCharger === false) list.push('<b>The laptop is on battery.</b> Plug in its charger, or it will run slower and the results will not compare.');
  const key = JSON.stringify([list, alertBanner]);
  if (key === bannerKey) return;
  bannerKey = key;
  $('banners').replaceChildren(...list.map(html => el('div', { className: 'banner', innerHTML: html })), ...(alertBanner ? [el('div', { className: 'banner', textContent: alertBanner })] : []));
}

function showNow() {
  const n = state.now;
  const part = (name, temp, watts, mhz, load) => el('div', { className: 'chip-now' }, el('h3', { textContent: name }),
    el('span', { className: 'big', textContent: `${fmt(temp)} °C` }), el('span', { textContent: `${fmt(watts)} W` }),
    el('span', { textContent: `${fmt(mhz)} MHz` }), el('span', { textContent: `${fmt(load)} % busy` }));
  $('now').replaceChildren(part('CPU', n.cpuTemp, n.cpuPower, n.cpuClock, n.cpuLoad), part('GPU', n.gpuTemp, n.gpuPower, n.gpuClock, n.gpuLoad));
}

let live = null;
function showRunning() {
  const run = state.run;
  $('setup').hidden = !!run;
  $('running').hidden = !run;
  if (!run) { live?.charts.forEach(c => c?.destroy()); live = null; return; }

  const test = tests.find(t => t.id === run.test);
  if (live?.id !== run.id) {
    live?.charts.forEach(c => c?.destroy());
    $('live').replaceChildren();
    live = { id: run.id, rows: [], charts: [] };
    const both = [{ label: 'CPU', color: '--s1' }, { label: 'GPU', color: '--s2' }];
    for (const [title, unit] of [['Temperature', '°C'], ['Power', 'W'], ['Clock', 'MHz']])
      live.charts.push(chart($('live'), title, unit, both, [[], [], []], { sync: 'live' }));
    $('track').replaceChildren(...test.stages.map(s => {
      const box = el('div', { title: s.name }, el('i'), el('span', { textContent: s.name }));
      box.style.flex = `${s.seconds} 1 0`;
      return box;
    }));
  }
  if (run.after === live.rows.length) live.rows.push(...run.rows);
  const times = live.rows.map(r => r[COL.t]);
  [['cpuTemp', 'gpuTemp'], ['cpuPower', 'gpuPower'], ['cpuClock', 'gpuClock']].forEach((cols, i) =>
    live.charts[i].setData([times, ...cols.map(c => live.rows.map(r => r[COL[c]]))]));

  $('running-name').textContent = `${run.name}: ${SETUPS[run.setup].name.toLowerCase()}`;
  $('running-stage').textContent = `${run.stage}, ${clock(run.stageLeft)} left in this part. ${clock(Math.max(0, run.total - run.elapsed))} left in total.`;
  [...$('track').children].forEach((box, i) => {
    const done = i < run.stageIndex ? 1 : i > run.stageIndex ? 0 : 1 - run.stageLeft / test.stages[i].seconds;
    box.firstChild.style.width = `${done * 100}%`;
  });
  document.title = `${clock(Math.max(0, run.total - run.elapsed))} · Laptop cooler test`;
}

let wasRunning = null, refreshing = false;
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    state = await api(`state?run=${live?.id ?? ''}&after=${live?.rows.length ?? 0}`);
    if (alertBanner === OFFLINE) alertBanner = null;
    $('hardware').textContent = `${state.cpu} · ${state.gpu}`;
    showNow(); showRunning(); showBanners();
    const resting = state.minutesSinceLast != null && state.minutesSinceLast < 10;
    $('start').disabled = !!state.problem;
    $('start-note').textContent = resting
      ? `The last test ended ${Math.floor(state.minutesSinceLast)} min ago. Let the laptop idle for 10 minutes between tests for a fair comparison.`
      : 'Close games, browsers and other sensor programs such as iCUE first, and charge the battery fully. The laptop will get hot and loud, and may feel slow until the test ends.';
    if (wasRunning && !state.run) {
      document.title = 'Laptop cooler test';
      await loadRuns(wasRunning);
      const ended = runs.find(r => r.id === wasRunning);
      alertBanner = ended?.status === 'aborted' ? ended.stopReason : null;
      showBanners();
      show('results');
    }
    wasRunning = state.run?.id ?? null;
  } catch (e) {
    console.error(e);
    if (e instanceof TypeError) { alertBanner = OFFLINE; showBanners(); }
  } finally { refreshing = false; }
}
const OFFLINE = 'The test program is not answering. It may have been closed. Open CoolerTest.exe again.';

// ---------- results ----------
const picked = new Set();
const samples = new Map();
let resultCharts = [];

const sameTest = () => runs.filter(r => r.testId === $('filter-test').value);
const chosen = () => sameTest().filter(r => picked.has(r.id)).sort((a, b) => a.started.localeCompare(b.started));
const label = run => SETUPS[run.setup]?.name ?? run.setup;

async function loadRuns(focus) {
  runs = (await api('runs')).runs.filter(r => r.status !== 'running');
  const used = tests.filter(t => runs.some(r => r.testId === t.id));
  const current = runs.find(r => r.id === focus)?.testId ?? ($('filter-test').value || runs[0]?.testId);
  $('filter-test').replaceChildren(...used.map(t => el('option', { value: t.id, textContent: t.name })));
  $('filter-test').value = current ?? '';
  if (focus) picked.add(focus);
  pickTest();
}

function pickTest() {
  const list = sameTest();
  // Start with the newest finished run of each setup
  for (const setup of Object.keys(SETUPS)) {
    if (list.some(r => r.setup === setup && picked.has(r.id))) continue;
    const newest = list.find(r => r.setup === setup && r.status === 'finished');
    if (newest) picked.add(newest.id);
  }
  const test = tests.find(t => t.id === $('filter-test').value);
  const stages = (test?.stages ?? []).map((s, i) => ({ ...s, i })).filter(s => !['idle', 'cooldown'].includes(s.kind));
  $('filter-stage').replaceChildren(...stages.map(s => el('option', { value: s.i, textContent: s.name })));
  if (stages.length) $('filter-stage').value = (stages.find(s => s.kind === 'high') ?? stages[0]).i;
  $('runs').replaceChildren(...(list.length ? list.map(r => {
    const details = [day(r.started) + (r.ended ? ` to ${time(r.ended)}` : ''), r.roomTemp == null ? null : `room ${r.roomTemp} °C`, MODES[r.powerMode], r.status === 'finished' ? null : r.status].filter(Boolean).join(' · ');
    const before = runs.filter(o => o.ended && o.id !== r.id && o.started < r.started).map(o => (new Date(r.started) - new Date(o.ended)) / 60000);
    const gap = before.length ? Math.max(0, Math.min(...before)) : null;
    const rest = gap == null || gap > 120 ? null : `started ${Math.floor(gap)} min after the previous test`;
    const box = el('input', { type: 'checkbox', checked: picked.has(r.id) });
    box.addEventListener('change', () => { box.checked ? picked.add(r.id) : picked.delete(r.id); compare(); });
    return el('label', { className: 'run' }, box, el('div', {}, el('b', { textContent: label(r) }), el('small', { textContent: details }), rest ? el('small', { textContent: rest }) : null, r.notes ? el('small', { textContent: r.notes }) : null));
  }) : [el('p', { textContent: 'None yet.' })]));
  compare();
}

const stageOf = (run, index) => run.stages.find(s => s.index === index);
/** Difference from the baseline. Temperatures are corrected for the room when both runs have it. */
function difference(run, base, index, column, kind = 'average') {
  const a = stageOf(run, index)?.[kind][column], b = stageOf(base, index)?.[kind][column];
  if (a == null || b == null) return null;
  const room = column.includes('_temp_') && run.roomTemp != null && base.roomTemp != null ? run.roomTemp - base.roomTemp : 0;
  return a - b - room;
}

function verdict(run, base, index) {
  const cpu = difference(run, base, index, 'cpu_temp_c'), gpu = difference(run, base, index, 'gpu_temp_c');
  const share = c => { const d = difference(run, base, index, c), b = stageOf(base, index)?.average[c]; return d == null || !b ? null : d / b * 100; };
  const kind = tests.find(t => t.id === run.testId)?.stages[index].kind;
  const parts = [];
  for (const [name, temp, work] of [['CPU', kind === 'gpu' ? null : cpu, share('cpu_work_gflops')], ['GPU', kind === 'cpu' ? null : gpu, share('gpu_work_gflops')]]) {
    if (temp == null) continue;
    const t = Math.abs(temp) < 0.05 ? 'the same temperature' : `${fmt(Math.abs(temp), 1)} °C ${temp < 0 ? 'cooler' : 'hotter'}`;
    const w = work == null || Math.abs(work) < 1 ? 'the same speed' : `${fmt(Math.abs(work), 0)} % ${work > 0 ? 'faster' : 'slower'}`;
    // Light load never needs full speed, so only temperature counts there
    const faster = kind !== 'low' && work >= 3, slower = kind !== 'low' && work <= -3;
    const good = (temp <= -3 && !slower) || (faster && temp <= 1), bad = (temp >= 3 && !faster) || (slower && temp >= -1);
    parts.push({ text: `${name} ${t}, ${w}`, good, bad });
  }
  if (!parts.length) return null;
  const good = parts.some(p => p.good), bad = parts.some(p => p.bad);
  const word = good && bad ? 'Mixed' : good ? 'Better' : bad ? 'Worse' : 'No clear difference';
  return `${word}: ${parts.map(p => p.text).join('. ')}.`;
}

let drawing = 0;
async function compare() {
  const turn = ++drawing;
  const list = chosen(), host = $('comparison');
  const keep = $('filter-base').value;
  $('filter-base').replaceChildren(...list.map(r => el('option', { value: r.id, textContent: `${label(r)}, ${day(r.started)}` })));
  $('filter-base').value = (list.find(r => r.id === keep) ?? list.find(r => r.setup === 'desk') ?? list[0])?.id ?? '';
  const base = list.find(r => r.id === $('filter-base').value), index = +$('filter-stage').value;

  await Promise.all(list.filter(r => !samples.has(r.id)).map(async r => { try { samples.set(r.id, await api('samples?id=' + r.id)); } catch { samples.set(r.id, []); } }));
  if (turn !== drawing) return;
  resultCharts.forEach(c => c?.destroy()); resultCharts = [];
  host.replaceChildren();
  if (!list.length) {
    host.append(el('p', { className: 'empty', textContent: runs.length ? 'Tick one or more runs on the left.' : 'No results yet. Run the same test once in each setup, then compare them here.' }));
    return;
  }

  // The answer in words
  const others = list.filter(r => r !== base);
  const box = el('div', { className: 'verdict' });
  if (others.length) {
    box.append(el('h2', { textContent: `Compared with ${label(base).toLowerCase()}` }));
    for (const r of others) box.append(el('p', {}, el('b', { textContent: label(r) + '. ' }), verdict(r, base, index) ?? 'This part of the test was not completed.'));
    box.append(el('p', { className: 'notes', textContent: 'Less than 3 °C and 3 % counts as no clear difference, because two runs of the same setup can differ by that much.' }));
  } else box.append(el('h2', { textContent: label(base) }), el('p', { textContent: 'Tick another run of this test to compare.' }));
  const notes = list.flatMap(r => [...r.warnings, r.status !== 'finished' ? r.stopReason ?? 'The run was cut short.' : null].filter(Boolean).map(w => `${label(r)}, ${day(r.started)}: ${w}`));
  if (others.length && list.some(r => r.roomTemp == null)) notes.push('Some runs have no room temperature, so a warmer or colder room is not corrected for.');
  if (new Set(list.map(r => r.powerMode)).size > 1) notes.push('These runs used different power modes, which changes speed and heat.');
  if (new Set(list.map(r => r.loadVersion)).size > 1) notes.push('Some of these runs were made with an older version of this program, which loaded the graphics card less. Compare only runs from the same version.');
  const watts = list.map(r => [r, stageOf(r, index)?.average]).filter(([, a]) => a?.cpu_power_w);
  for (const [r, a] of watts) {
    const other = watts.find(([, b]) => a.cpu_power_w < 0.75 * b.cpu_power_w && a.cpu_temp_c < b.cpu_temp_c - 5);
    if (other) notes.push(`${label(r)}: the CPU used much less power (${fmt(a.cpu_power_w)} W) than in "${label(other[0]).toLowerCase()}" (${fmt(other[1].cpu_power_w)} W), so its lower temperature does not come from better cooling.`);
  }
  notes.forEach(n => box.append(el('p', { className: 'notes', textContent: n })));
  host.append(box);

  // The numbers
  const stage = tests.find(t => t.id === base.testId).stages[index];
  const measured = list.map(r => stageOf(r, index)).find(Boolean);
  if (!measured) {
    host.append(el('p', { className: 'notes', textContent: `The part "${stage.name}" was not completed, so there are no averages for it.` }));
  }
  const head = el('tr', {}, el('th', { textContent: '' }), ...list.map(r => el('th', { scope: 'col' }, label(r), el('small', { textContent: r === base && others.length ? 'compared against' : day(r.started) }))));
  const body = ROWS.map(([name, column, unit, digits, better, kind = 'average']) => el('tr', {}, el('th', { scope: 'row', textContent: `${name}, ${unit}` }),
    ...list.map(r => {
      const value = stageOf(r, index)?.[kind][column], cell = el('td', { textContent: fmt(value, digits) });
      if (r !== base) {
        let d = difference(r, base, index, column, kind);
        if (d != null) {
          const rounded = +d.toFixed(digits);
          const clear = unit === '°C' ? Math.abs(d) >= 3 : Math.abs(d) >= 0.03 * stageOf(base, index).average[column];
          cell.append(el('small', { className: better && clear ? (d * better > 0 ? 'good' : 'bad') : '', textContent: rounded === 0 ? 'same' : `${rounded > 0 ? '+' : '−'}${fmt(Math.abs(rounded), digits)}` }));
        }
      }
      return cell;
    })));
  const corrected = list.length > 1 && list.every(r => r.roomTemp != null) && new Set(list.map(r => r.roomTemp)).size > 1;
  if (measured) host.append(el('div', { className: 'tablebox' }, el('table', {},
    el('caption', { textContent: `${stage.name}: average ${stage.burstOn ? 'during the full-load moments ' : ''}from ${clock(measured?.measuredFrom ?? 0)} to ${clock(measured?.measuredTo ?? 0)}.${corrected ? ' Temperature differences are corrected for the room temperature.' : ''}` }),
    el('thead', {}, head), el('tbody', {}, ...body))));

  // The curves
  const seen = {};
  const lines = list.map(r => { const n = seen[r.setup] = (seen[r.setup] ?? 0) + 1; return { label: label(r) + (n > 1 ? ` (${day(r.started)})` : ''), color: (SETUPS[r.setup] ?? SETUPS.other).color, dashed: n > 1 }; });
  const grid = el('div', { className: 'charts' });
  host.append(grid);
  const times = [...new Set(list.flatMap(r => samples.get(r.id).map(s => Math.round(s[COL.t]))))].sort((a, b) => a - b);
  const byTime = list.map(r => new Map(samples.get(r.id).map(s => [Math.round(s[COL.t]), s])));
  const bands = measured ? [{ start: measured.measuredFrom, end: measured.measuredTo }] : [];
  for (const [title, column, unit] of CHARTS) {
    const values = byTime.map(m => times.map(t => m.has(t) ? m.get(t)[COL[column]] : undefined)); // undefined: bridge a missed second
    resultCharts.push(chart(grid, title, unit, lines, [times, ...values], { bands, sync: 'results', noData: 'This sensor gave no readings.' }));
  }
  host.append(el('p', { className: 'notes', textContent: 'The shaded part is what the table averages. Drag across a chart to zoom in, double-click to zoom out.' }));
}

// ---------- page ----------
function show(page) {
  for (const p of ['run', 'results']) {
    $('page-' + p).hidden = p !== page;
    $('tab-' + p).setAttribute('aria-selected', p === page);
  }
  if (page === 'results') loadRuns().catch(console.error);
}
$('tab-run').addEventListener('click', () => show('run'));
$('tab-results').addEventListener('click', () => show('results'));
$('filter-test').addEventListener('change', pickTest);
$('filter-stage').addEventListener('change', compare);
$('filter-base').addEventListener('change', compare);
$('open-folder').addEventListener('click', () => api('open-folder', {}));
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { live?.charts.forEach(c => c.redraw()); resultCharts.forEach(c => c?.redraw()); });

(async () => {
  tests = await api('tests');
  buildForm();
  await refresh();
  setInterval(refresh, 1000);
})();
