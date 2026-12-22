'use strict';
// Web add-on of the Path of Exile 2 Atlas. It runs in the dashboard's sandboxed frame: it receives the files declared
// in addon.json through postMessage and draws them; it never calls the Manager or the network.

const $ = id => document.getElementById(id);
const int = new Intl.NumberFormat('it-IT', {maximumFractionDigits: 0});
const GEAR = {caster: 'Incantatore (bacchetta e focus)', minion: 'Minion (bacchetta e focus)', bow: 'Arco', crossbow: 'Balestra',
  spear: 'Lancia e scudo', quarterstaff: 'Bastone da guerra', sword: 'Spada a due mani', mace: 'Mazza a due mani',
  dagger: 'Pugnale e scudo', talisman: 'Talismano', shield_mace: 'Mazza e scudo', trap: 'Trappola (arma a due mani)'};
// Italian names of the Path of Building tags used as "Tipo"; other tags keep their English name.
const TAGS = {Trap: 'Trappole', Wyvern: 'Viverna', Bear: 'Orso', Werewolf: 'Lupo mannaro', Shapeshift: 'Trasformazioni',
  Minion: 'Minion', Undead: 'Non morti', Companion: 'Compagni', Fire: 'Fuoco', Cold: 'Freddo', Lightning: 'Fulmine',
  Chaos: 'Caos', Physical: 'Fisico', Projectile: 'Proiettili', Melee: 'Mischia', Slam: 'Schianti', Strike: 'Colpi',
  Grenade: 'Granate', Channelling: 'Canalizzate', Ammunition: 'Munizioni', Hazard: 'Pericoli a terra', Plant: 'Piante',
  Storm: 'Tempeste', Bone: 'Ossa', Nova: 'Nova', Chaining: 'Catena', Travel: 'Movimento', Warcry: 'Grida', Herald: 'Araldi',
  Orb: 'Sfere', Remnant: 'Residui', Detonator: 'Detonatori', Duration: 'Durata', AoE: 'Area', Sword: 'Spada'};
const tagName = t => TAGS[t] || t;
const STATUS = {ok: 'Corretto', fixed: 'Sistemata', excluded: 'Esclusa', doubtful: 'Dubbia'};
// sets: one Atlas per "points|type" (type "" = optimised for the total DPS, else for one damage type)
const TYPE_NAMES = {'': 'DPS totale', Elemental: 'danno elementale', Physical: 'danno fisico', Fire: 'danno da fuoco',
  Cold: 'danno da freddo', Lightning: 'danno da fulmine', Chaos: 'danno da caos'};
const setKey = (points, type) => `${points}|${type || ''}`;
const D = {meta: null, rows: [], sets: {}, points: 113, set: setKey(113, ''), cards: [], overview: null, view: 'map', skill: '', asc: '', card: '', signature: '',
  runs: [], progress: null};
const RUN_STATE = {running: 'In corso', finished: 'Concluso', failed: 'Fallito', stopped: 'Fermato', timeout: 'Tempo scaduto',
  interrupted: 'Interrotto (Manager chiuso)'};

function make(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}
function json(file) {
  try { return file && file.text ? JSON.parse(file.text) : null; } catch { return null; }
}
const gearName = g => GEAR[g] || g;

/* ---------- data from the dashboard ---------- */
addEventListener('message', event => {
  if (event.source !== parent || event.data?.type !== 'asm-addon-data') return;
  const data = event.data;
  document.documentElement.dataset.theme = data.theme === 'dark' ? 'dark' : 'light';
  const files = (data.files || []).map(f => ({...f, path: f.path.replaceAll('\\', '/')}));
  D.runs = Array.isArray(data.runs) ? data.runs : [];
  D.progress = json(files.find(f => f.path.endsWith('atlas/data/progress.json')));
  renderCompute();
  const signature = files.map(f => f.path + f.modified + f.size).join('|') + data.theme;
  if (signature === D.signature) return;
  D.signature = signature;
  D.meta = json(files.find(f => f.path.endsWith('/web/meta.json')));
  // one Atlas for every number of passive points and damage type optimised for: atlas_<class>.json (113, total DPS),
  // punti<points>_<class>.json and punti<points>-<type>_<class>.json
  D.sets = {};
  for (const f of files.filter(f => /\/web\/(atlas|punti\d+(-[a-z]+)?)_[^/]*\.json$/.test(f.path))) {
    const c = json(f);
    if (!c) continue;
    const points = c.points || Number((f.path.match(/punti(\d+)/) || [])[1]) || 113;
    (D.sets[setKey(points, c.optimized_for)] ||= []).push(...c.rows.map(r => ({...r, c: c.class})));
  }
  const keys = Object.keys(D.sets).sort((a, b) => {
    const [pa, ta] = a.split('|'), [pb, tb] = b.split('|');
    return (Number(pb) === 113) - (Number(pa) === 113) || Number(pb) - Number(pa) || (ta > tb) - (ta < tb);
  });
  if (!D.sets[D.set]) D.set = D.sets[setKey(113, '')] ? setKey(113, '') : keys[0] || setKey(113, '');
  selectSet(D.set);
  $('pointsView').hidden = keys.length < 2;
  $('vPoints').replaceChildren(...keys.map(k => {
    const [p, type] = k.split('|');
    return new Option(`${p} punti (livello ${p - 23}), ${type ? 'ottimizzato per il ' + TYPE_NAMES[type] : 'DPS totale'}`, k, false, k === D.set);
  }));
  D.cards = files.filter(f => /(^|\/)scheda_[^/]*\.md$/.test(f.path)).sort((a, b) => a.path.localeCompare(b.path));
  D.overview = files.find(f => f.path.endsWith('atlas_panoramica.md'));
  const truncated = files.filter(f => f.text == null).length;
  $('updated').textContent = (D.meta ? 'Dati aggiornati.' : 'Nessun dato dell\'Atlante: esegui il calcolo o il comando export del tool atlas.') +
    (truncated ? ` ${truncated} file troppo grandi non sono stati letti.` : '');
  render();
});
let received = false;
addEventListener('message', event => { if (event.data?.type === 'asm-addon-data') received = true; });
$('updated').textContent = 'Pagina avviata: in attesa dei dati dalla dashboard…';
setTimeout(() => {
  if (received) return;
  $('updated').textContent = parent === window
    ? 'Questa pagina riceve i dati dalla dashboard: aprila dalla scheda Atlante PoE2 della dashboard.'
    : 'Nessun dato ricevuto dalla dashboard dopo 8 secondi: ricarica la dashboard con Ctrl+F5.';
}, 8000);
parent.postMessage({type: 'asm-addon-ready'}, '*');
setInterval(() => parent.postMessage({type: 'asm-addon-refresh'}, '*'), 60000);

for (const tab of document.querySelectorAll('.tabs button')) {
  tab.addEventListener('click', () => showView(tab.dataset.view));
}
function showView(view) {
  D.view = view;
  for (const tab of document.querySelectorAll('.tabs button')) tab.setAttribute('aria-selected', String(tab.dataset.view === view));
  for (const section of document.querySelectorAll('.view')) section.hidden = section.id !== 'view-' + view;
  render();
}

/* ---------- computation: a long run of the atlas tool, started through the dashboard ---------- */
// The page only asks: the dashboard shows what the Manager would run and starts it after the user confirms.
for (let n = 1; n <= 6; n++) $('cJobs').append(new Option(String(n), String(n), n === 4, n === 4));
$('cClass').addEventListener('change', () => { fillAscendancies(); estimate(); });
for (const id of ['cAsc', 'cJobs', 'cSkill', 'cRedo', 'cForce', 'cPoints', 'cType']) $(id).addEventListener('change', estimate);
$('cPoints').addEventListener('input', estimate);
$('vPoints').addEventListener('change', () => { selectSet($('vPoints').value); render(); });
function selectSet(key) {
  D.set = key;
  const [points, type] = key.split('|');
  D.points = Number(points); D.type = type; D.rows = D.sets[key] || [];
  $('typeNote').hidden = !type;
  $('typeNote').textContent = type ? `Atlante ottimizzato per il ${TYPE_NAMES[type]}: il DPS mostrato è solo quello di questo tipo; ` +
    'l\'ottimizzatore ha scelto conversioni e supporti per massimizzarlo, anche se una build di altro tipo farebbe più danno in totale.' : '';
}
// the passive points of the computation: an integer from 24 (level 1) to 123 (level 100)
function chosenPoints() {
  const value = Math.round(Number($('cPoints').value));
  return Number.isFinite(value) && value >= 24 && value <= 123 ? value : null;
}
for (const id of ['cGear', 'cTag']) $(id).addEventListener('change', () => { fillSkills(); estimate(); });
// The skills that match the chosen weapon and type
function chosenSkills() {
  return damageSkills().filter(s => (!$('cGear').value || s.g === $('cGear').value) &&
    (!$('cTag').value || s.t.split(',').map(x => x.trim()).includes($('cTag').value)) &&
    (!$('cSkill').value || s.s === $('cSkill').value));
}
function fillSkills() {
  const list = damageSkills().filter(s => (!$('cGear').value || s.g === $('cGear').value) &&
    (!$('cTag').value || s.t.split(',').map(x => x.trim()).includes($('cTag').value)));
  fillSelect($('cSkill'), list.map(s => ({value: s.s, label: s.s})).sort((a, b) => a.label.localeCompare(b.label)), 'Tutte');
}
// How many combinations the choice computes, without the ones already done, and about how long
function estimate() {
  const classes = D.meta?.classes || [];
  const ascs = classes.filter(c => !$('cClass').value || c.name === $('cClass').value).flatMap(c => c.ascendancies)
    .filter(a => !$('cAsc').value || a === $('cAsc').value);
  const skills = chosenSkills();
  const points = chosenPoints();
  if (!points) {
    $('computeEstimate').textContent = 'Punti passivi: un numero da 24 (livello 1) a 123 (livello 100).';
    $('cStart').disabled = true;
    return;
  }
  const done = new Set((D.sets[setKey(points, $('cType').value)] || []).map(r => r.a + '|' + r.s));
  const todo = ascs.flatMap(a => skills.map(s => a + '|' + s.s)).filter(k => $('cForce').checked || $('cRedo').checked || !done.has(k)).length;
  const total = ascs.length * skills.length;
  // about 90 s per combination for one engine; this PC has 4 fast cores, so more than 4 engines barely helps
  const minutes = todo * 90 / 60 / Math.min(4, Number($('cJobs').value || 4));
  const time = minutes >= 90 ? `circa ${Math.round(minutes / 60)} ore` : `circa ${Math.max(1, Math.round(minutes))} minuti`;
  $('computeEstimate').textContent = !total ? 'Nessuna combinazione con queste scelte.' :
    `${int.format(total)} combinazioni (${int.format(skills.length)} abilità × ${ascs.length} ascendenze) a ${points} punti (livello ${points - 23}), ` +
    ($('cType').value ? `ottimizzate per il ${TYPE_NAMES[$('cType').value]}, ` : '') +
    (todo ? `${int.format(todo)} da calcolare, ${time}.` : 'già tutte calcolate.');
  $('cStart').disabled = !todo || D.runs[0]?.state === 'running';
}
// A click, not a form submit: the page runs in a sandbox without allow-forms, where the browser blocks submitting.
$('cStart').addEventListener('click', () => {
  parent.postMessage({type: 'asm-addon-action', action: 'compute', options: {
    class: $('cClass').value, ascendancy: $('cAsc').value, gear: $('cGear').value, tag: $('cTag').value,
    skill: $('cSkill').value, jobs: Number($('cJobs').value), redo: $('cRedo').checked, force: $('cForce').checked, points: chosenPoints(),
    optimized_for: $('cType').value}}, '*');
});
$('cStop').addEventListener('click', () => parent.postMessage({type: 'asm-addon-stop'}, '*'));
function fillAscendancies() {
  const classes = D.meta?.classes || [];
  const chosen = $('cAsc').value;
  const list = classes.filter(c => !$('cClass').value || c.name === $('cClass').value).flatMap(c => c.ascendancies);
  $('cAsc').replaceChildren(new Option('Tutte', ''), ...list.map(a => new Option(a, a, false, a === chosen)));
}
let fastRefresh = null;
function renderCompute() {
  const classes = D.meta?.classes || [];
  if ($('cClass').options.length !== classes.length + 1) {
    $('cClass').replaceChildren(new Option('Tutte', ''), ...classes.map(c => new Option(c.name, c.name)));
    fillAscendancies();
  }
  fillSelect($('cGear'), gearOptions().map(g => ({value: g, label: gearName(g)})), 'Tutte');
  fillSelect($('cTag'), tagOptions().map(({t, n}) => ({value: t, label: `${tagName(t)} (${n})`})), 'Tutti');
  fillSkills();
  const run = D.runs[0];
  const running = run?.state === 'running';
  $('runState').textContent = run ? (RUN_STATE[run.state] || run.state) : 'Mai avviato';
  $('runState').className = 'state-pill ' + (run?.state || '');
  estimate();
  if (running) $('cStart').disabled = true;
  $('cStop').hidden = !running;
  const p = D.progress;
  $('progressBox').hidden = !p;
  if (p) {
    const share = p.total ? p.done / p.total : (p.state === 'finished' ? 1 : 0);
    $('progressFill').style.width = (100 * share) + '%';
    const filters = [p.filters?.class, p.filters?.ascendancy, p.filters?.gear && gearName(p.filters.gear),
      p.filters?.tag && tagName(p.filters.tag), p.filters?.skills, p.filters?.points && p.filters.points !== 113 && `${p.filters.points} punti`,
      p.filters?.damage_type && `per il ${TYPE_NAMES[p.filters.damage_type]}`]
      .filter(Boolean).join(' / ') || 'tutte le classi';
    const left = running && p.minutes_left != null ? `, circa ${p.minutes_left >= 90 ? Math.round(p.minutes_left / 60) + ' ore' : Math.round(p.minutes_left) + ' minuti'} rimasti` : '';
    $('progressText').textContent = `${int.format(p.done)} di ${int.format(p.total)} combinazioni (${filters})${left}` +
      (p.last ? ` · ultima: ${p.last}` : '');
  }
  $('outputBox').hidden = !run?.output;
  $('runOutput').textContent = (run?.output || '').split('\n').slice(-40).join('\n');
  // while a run is in progress, ask the dashboard for fresh data every 10 s instead of every minute
  if (running && !fastRefresh) fastRefresh = setInterval(() => parent.postMessage({type: 'asm-addon-refresh'}, '*'), 10000);
  if (!running && fastRefresh) { clearInterval(fastRefresh); fastRefresh = null; }
}

/* ---------- derived data ---------- */
function ascendancies() {
  return (D.meta?.classes || []).flatMap(c => c.ascendancies.map(a => ({a, c: c.name})));
}
function bySkill() {
  const map = new Map();
  for (const r of D.rows) {
    if (!map.has(r.s)) map.set(r.s, []);
    map.get(r.s).push(r);
  }
  return map;
}
function skillTags(skill) {
  const text = D.meta?.skills.find(s => s.s === skill)?.t || '';
  return text.split(',').map(x => x.trim()).filter(Boolean);
}
// Weapons and types of every damage skill in the catalogue, not only of the computed ones.
function damageSkills() { return (D.meta?.skills || []).filter(s => s.d > 0); }
function gearOptions() {
  return [...new Set(damageSkills().map(s => s.g))].sort((a, b) => gearName(a).localeCompare(gearName(b)));
}
function tagOptions() {
  const count = new Map();
  for (const s of damageSkills()) for (const t of s.t.split(',').map(x => x.trim()).filter(Boolean)) count.set(t, (count.get(t) || 0) + 1);
  // the named types first, by name; then the others
  return [...count.keys()].sort((a, b) => (!TAGS[a] - !TAGS[b]) || tagName(a).localeCompare(tagName(b)))
    .map(t => ({t, n: count.get(t)}));
}
function fillSelect(select, options, allLabel) {
  const chosen = select.value;
  const signature = options.map(o => o.value).join('|');
  if (select.dataset.signature === signature) return;
  select.dataset.signature = signature;
  select.replaceChildren(new Option(allLabel, ''), ...options.map(o => new Option(o.label, o.value, false, o.value === chosen)));
}
function skillGear(skill) {
  return D.meta?.skills.find(s => s.s === skill)?.g || D.rows.find(r => r.s === skill)?.g || '';
}

/* ---------- views ---------- */
function render() {
  renderCompute();
  if (!D.meta) return;
  const groups = bySkill();
  const reviews = D.meta.reviews || {};
  $('tCombos').textContent = int.format(D.rows.length);
  $('tCombosNote').textContent = 'su ' + int.format(D.meta.skills.filter(s => s.d > 0).length * ascendancies().length) + ' possibili';
  $('tSkills').textContent = int.format(groups.size);
  $('tAsc').textContent = int.format(ascendancies().length);
  $('tClasses').textContent = (D.meta.classes || []).length + ' classi';
  const counts = Object.values(reviews).reduce((m, r) => (m[r.status] = (m[r.status] || 0) + 1, m), {});
  $('tReviews').textContent = int.format(Object.keys(reviews).length);
  $('tReviewsNote').textContent = Object.entries(counts).map(([k, v]) => `${v} ${(STATUS[k] || k).toLowerCase()}`).join(', ') || 'nessuna';
  ({map: renderMap, skill: renderSkill, asc: renderAsc, best: renderBest, cards: renderCards, reviews: renderReviews})[D.view](groups);
}

function renderMap(groups) {
  const select = $('mapGear'), tagSelect = $('mapTag');
  fillSelect(select, gearOptions().map(g => ({value: g, label: gearName(g)})), 'Tutte');
  fillSelect(tagSelect, tagOptions().map(({t, n}) => ({value: t, label: `${tagName(t)} (${n})`})), 'Tutti');
  select.onchange = tagSelect.onchange = () => renderMap(bySkill());
  const asc = ascendancies();
  const table = make('table');
  const head = make('tr');
  head.append(make('th'));
  let lastClass = '';
  for (const {a, c} of asc) {
    const th = make('th', c !== lastClass ? 'class-start' : '', a);
    th.title = `${a} (${c})`;
    lastClass = c;
    head.append(th);
  }
  const thead = make('thead');
  thead.append(head);
  table.append(thead);
  const body = table.appendChild(make('tbody'));
  const skills = [...groups.keys()].filter(s => (!select.value || skillGear(s) === select.value) &&
    (!tagSelect.value || skillTags(s).includes(tagSelect.value)));
  skills.sort((x, y) => gearName(skillGear(x)).localeCompare(gearName(skillGear(y))) || x.localeCompare(y));
  let lastGear = null;
  for (const skill of skills) {
    const gear = skillGear(skill);
    if (gear !== lastGear) {
      const tr = make('tr', 'group');
      const th = make('th', '', gearName(gear));
      th.colSpan = asc.length + 1;
      tr.append(th);
      body.append(tr);
      lastGear = gear;
    }
    const rows = groups.get(skill);
    const best = Math.max(...rows.map(r => r.d), 0);
    const tr = make('tr');
    const th = make('th', '', skill);
    th.addEventListener('click', () => { D.skill = skill; showView('skill'); });
    tr.append(th);
    for (const {a} of asc) {
      const r = rows.find(x => x.a === a);
      const td = make('td');
      if (!r || !r.ok || best <= 0) {
        td.className = 'none';
        td.title = `${skill} + ${a}: non calcolata`;
      } else {
        const share = r.d / best;
        td.style.background = `color-mix(in srgb, var(--series-1) ${Math.round(6 + 94 * share * share)}%, var(--surface))`;
        td.title = `${skill} + ${a}: ${int.format(r.d)} DPS, ${Math.round(100 * share)}% della migliore, EHP ${int.format(r.e)}. Clic: la build`;
        td.className = 'cell';
        td.tabIndex = 0;
        if (D.picked === a + '|' + skill) td.classList.add('picked');
        const pick = () => { D.picked = a + '|' + skill; D.scrollBuild = true; renderMap(bySkill()); };
        td.addEventListener('click', pick);
        td.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
      }
      tr.append(td);
    }
    body.append(tr);
  }
  $('heat').replaceChildren(skills.length ? table : make('p', 'note', 'Nessuna combinazione calcolata.'));
  // the build picked in the grid, shown again with the data of the Atlas now chosen
  const picked = D.picked && D.rows.find(r => r.a + '|' + r.s === D.picked && r.ok);
  if (picked) {
    const best = Math.max(...D.rows.filter(r => r.s === picked.s && r.ok).map(r => r.d), 0);
    showBuild(picked, best > 0 ? Math.round(100 * picked.d / best) : null);
  } else { $('mapBuild').hidden = true; D.picked = ''; }
}

// The build of a cell of the grid: numbers, damage types, supports, notables and the passive tree on poeplanner.com.
function showBuild(r, share) {
  const box = $('mapBuild');
  const head = make('div', 'build-head');
  head.append(make('h3', '', `${r.s} · ${r.a}`), make('span', 'sub', `${r.c}, ${gearName(r.g)}`));
  const close = make('button', 'link', 'Chiudi');
  close.type = 'button';
  close.addEventListener('click', () => { D.picked = ''; box.hidden = true; renderMap(bySkill()); });
  head.append(close);
  const facts = make('div', 'build-facts');
  const fact = (label, value) => { const f = make('div', 'fact'); f.append(make('span', 'k', label), make('b', '', value)); facts.append(f); };
  fact(D.type ? `DPS ${TYPE_NAMES[D.type]}` : 'DPS', int.format(r.d));
  if (D.type && r.dd) fact('DPS totale', int.format(r.dd));
  if (share != null) fact('Rispetto alla migliore', share + '%');
  fact('EHP', int.format(r.e));
  fact('Vita', int.format(r.l));
  if (r.es) fact('Scudo energetico', int.format(r.es));
  const lines = make('div', 'detail');
  const row = (label, value) => { lines.append(make('b', '', label + ': ')); typeof value === 'string' ? lines.append(document.createTextNode(value)) : lines.append(value); lines.append(make('br')); };
  row('Tipi di danno', typeBar(r));
  row('Supporti', (r.sp || []).join(', ') || '—');
  row('Notable', (r.n || []).join(', ') || '—');
  row('Albero e ascendenza su poeplanner', r.pp ? plannerLink(r.pp) : 'link non esportato: il comando build del tool lo scrive');
  if (r.w) row('Avvisi del calcolo', String(r.w));
  const review = D.meta?.reviews?.[r.s];
  if (review) row('Revisione', `${STATUS[review.status] || review.status}: ${review.note}`);
  box.replaceChildren(head, facts, lines);
  box.hidden = false;
  if (D.scrollBuild) { D.scrollBuild = false; box.scrollIntoView({block: 'nearest'}); }
}

// The poeplanner.com link of a build (passive tree and ascendancy). The frame cannot open other sites: Apri asks the
// dashboard, which opens it in a new tab because addon.json declares poeplanner.com in "links". Copia copies it.
function plannerLink(url) {
  const box = make('span', 'planner');
  const open = make('button', 'link', 'Apri');
  open.type = 'button'; open.title = 'Apri l\'albero passivo su poeplanner.com in una nuova scheda';
  open.addEventListener('click', () => parent.postMessage({type: 'asm-addon-open', url}, '*'));
  const copy = make('button', 'link', 'Copia');
  copy.type = 'button'; copy.title = 'Copia il link';
  copy.addEventListener('click', () => {
    const field = make('textarea');
    field.value = url; field.className = 'offscreen';
    document.body.append(field);
    field.select();
    let done = false;
    try { done = document.execCommand('copy'); } catch { done = false; }
    field.remove();
    copy.textContent = done ? 'Copiato' : 'Non copiato';
    setTimeout(() => { copy.textContent = 'Copia'; }, 2500);
  });
  box.append(open, copy);
  return box;
}

/* ---------- best builds by damage type ---------- */
// dt in each row: the share in percent of Physical, Fire, Cold, Lightning, Chaos (null for rows computed before).
const DAMAGE = [['Physical', 'Fisico'], ['Fire', 'Fuoco'], ['Cold', 'Freddo'], ['Lightning', 'Fulmine'], ['Chaos', 'Caos']];
const ELEMENTAL = ['Fire', 'Cold', 'Lightning'];
function typeShare(row, kind) {
  if (!row.dt) return null;
  const kinds = kind === 'Elemental' ? ELEMENTAL : [kind];
  return kinds.reduce((sum, k) => sum + row.dt[DAMAGE.findIndex(([d]) => d === k)], 0);
}
function typeBar(row) {
  const bar = make('span', 'types');
  if (!row.dt) { bar.textContent = '—'; bar.title = 'Ripartizione non calcolata'; return bar; }
  bar.title = DAMAGE.map(([, name], i) => `${name} ${row.dt[i]}%`).filter((_, i) => row.dt[i] > 0).join(', ');
  bar.setAttribute('aria-label', bar.title);
  DAMAGE.forEach(([kind], i) => {
    if (row.dt[i] <= 0) return;
    const part = make('span', 'type-' + kind.toLowerCase());
    part.style.width = row.dt[i] + '%';
    bar.append(part);
  });
  return bar;
}
function renderBest() {
  const tags = tagOptions().filter(o => o.t !== 'Elemental');
  fillSelect($('bTag'), [{label: 'Elementale (fuoco, freddo, fulmine)', value: 'Elemental'},
    ...tags.map(o => ({label: `${tagName(o.t)} (${o.n})`, value: o.t}))], 'Tutti');
  fillSelect($('bAsc'), ascendancies().map(({a, c}) => ({label: `${a} (${c})`, value: a})), 'Tutte');
  for (const id of ['bTag', 'bType', 'bShare', 'bAsc']) $(id).onchange = renderBest;
  $('bShare').disabled = !$('bType').value;
  const tag = $('bTag').value, kind = $('bType').value, min = Number($('bShare').value), asc = $('bAsc').value;
  const wanted = tag === 'Elemental' ? ELEMENTAL : tag ? [tag] : [];
  let unknown = 0;
  const rows = D.rows.filter(r => {
    if (!r.ok || !(r.d > 0) || (asc && r.a !== asc)) return false;
    if (wanted.length && !skillTags(r.s).some(t => wanted.includes(t))) return false;
    if (!kind) return true;
    const share = typeShare(r, kind);
    if (share == null) { unknown++; return false; }
    return share >= min;
  }).sort((a, b) => b.d - a.d).slice(0, 100);
  $('bLegend').replaceChildren(...DAMAGE.map(([kind, name]) => {
    const item = make('span', 'legend-item');
    item.append(make('span', 'swatch type-' + kind.toLowerCase()), document.createTextNode(name));
    return item;
  }));
  const body = $('bestTable').tBodies[0];
  body.replaceChildren(...rows.map((r, i) => {
    const tr = make('tr');
    const skill = make('td');
    const button = make('button', 'link', r.s);
    button.addEventListener('click', () => { D.skill = r.s; showView('skill'); });
    skill.append(button);
    const types = make('td'); types.append(typeBar(r));
    const tree = make('td'); if (r.pp) tree.append(plannerLink(r.pp));
    tr.append(make('td', 'num', String(i + 1)), make('td', '', r.a), skill, make('td', '', gearName(r.g)),
      make('td', 'num', int.format(r.d)), types, make('td', 'small', (r.sp || []).join(', ')), tree);
    return tr;
  }));
  $('bestNote').textContent = (rows.length ? '' : 'Nessuna build con questi filtri. ') +
    (unknown ? `${unknown} build non hanno ancora la ripartizione per tipo e sono escluse.` : '') +
    (rows.length === 100 ? ' Mostrate le prime 100.' : '');
}

function renderSkill(groups) {
  const select = $('skillSelect');
  const skills = [...groups.keys()].sort();
  if (!D.skill || !groups.has(D.skill)) D.skill = skills[0] || '';
  select.replaceChildren(...skills.map(s => new Option(s, s, false, s === D.skill)));
  select.onchange = () => { D.skill = select.value; renderSkill(bySkill()); };
  const rows = (groups.get(D.skill) || []).filter(r => r.ok).sort((a, b) => b.d - a.d);
  $('skillTitle').textContent = D.skill ? `${D.skill}: le ascendenze a confronto` : 'Abilità';
  $('skillNote').textContent = D.skill ? `Equipaggiamento: ${gearName(skillGear(D.skill))}. Barre: DPS; a destra DPS ed EHP (vita effettiva).` : '';
  const best = rows[0]?.d || 0;
  const bars = $('skillBars');
  bars.replaceChildren();
  rows.forEach((r, i) => {
    const name = make('span', 'name', `${r.a}`);
    name.title = r.c;
    const track = make('div', 'track');
    const fill = make('div', 'fill');
    fill.style.width = (best ? 100 * r.d / best : 0) + '%';
    track.append(fill);
    const value = make('span', 'value', `${int.format(r.d)} DPS · EHP ${int.format(r.e)}`);
    for (const n of [name, track, value]) { if (i === 0) n.classList.add('row-best'); bars.append(n); }
  });
  const detail = $('skillDetail');
  detail.replaceChildren();
  for (const r of rows.slice(0, 3)) {
    const box = make('div', 'detail');
    box.append(make('b', '', `${r.a} (${r.c})`), document.createTextNode(` — ${int.format(r.d)} DPS, vita ${int.format(r.l)}, scudo energetico ${int.format(r.es)}`));
    box.append(make('br'), make('b', '', 'Supporti: '), document.createTextNode(r.sp.join(', ') || '—'));
    box.append(make('br'), make('b', '', 'Notable: '), document.createTextNode(r.n.join(', ') || '—'));
    if (r.pp) box.append(make('br'), make('b', '', 'Albero su poeplanner: '), plannerLink(r.pp));
    detail.append(make('h3', '', 'Build ' + (rows.indexOf(r) + 1)), box);
  }
  const review = D.meta.reviews?.[D.skill];
  if (review) detail.append(make('h3', '', 'Revisione'), make('div', 'detail', `${STATUS[review.status] || review.status}: ${review.note}`));
}

function renderAsc(groups) {
  const select = $('ascSelect');
  const asc = ascendancies();
  if (!D.asc) D.asc = asc[0]?.a || '';
  select.replaceChildren(...asc.map(({a, c}) => new Option(`${a} (${c})`, a, false, a === D.asc)));
  select.onchange = () => { D.asc = select.value; renderAsc(bySkill()); };
  $('ascTitle').textContent = D.asc ? `${D.asc}: le abilità` : 'Ascendenza';
  const items = [];
  for (const [skill, rows] of groups) {
    const ranked = rows.filter(r => r.ok).sort((a, b) => b.d - a.d);
    const mine = ranked.findIndex(r => r.a === D.asc);
    if (mine < 0) continue;
    items.push({skill, rank: mine + 1, of: ranked.length, share: ranked[0].d ? ranked[mine].d / ranked[0].d : 0, r: ranked[mine]});
  }
  items.sort((x, y) => x.rank - y.rank || y.share - x.share);
  const body = $('ascTable').tBodies[0];
  body.replaceChildren(...items.map(it => {
    const tr = make('tr');
    const link = make('td');
    const button = make('button', 'link', it.skill);
    button.addEventListener('click', () => { D.skill = it.skill; showView('skill'); });
    link.append(button);
    tr.append(link, make('td', '', gearName(skillGear(it.skill))), make('td', 'num', `${it.rank} di ${it.of}`),
      make('td', 'num', Math.round(100 * it.share) + '%'), make('td', 'num', int.format(it.r.d)), make('td', 'num', int.format(it.r.e)));
    const tree = make('td');
    if (it.r.pp) tree.append(plannerLink(it.r.pp));
    tr.append(tree);
    return tr;
  }));
}

function renderCards() {
  const list = $('cardList');
  const cards = [...D.cards, ...(D.overview ? [D.overview] : [])];
  $('cardsNote').textContent = cards.length ? 'Scritte dagli agenti redattori a partire dai numeri dell\'Atlante.' : 'Nessuna scheda ancora: le scrivono gli agenti redattori.';
  if (!cards.some(c => c.path === D.card)) D.card = cards[0]?.path || '';
  list.replaceChildren(...cards.map(c => {
    const li = make('li');
    const name = c.path.split('/').pop().replace(/^scheda_/, '').replace(/\.md$/, '').replaceAll('_', ' ');
    const button = make('button', '', name === 'atlas panoramica' ? 'Panoramica' : name);
    button.setAttribute('aria-current', String(c.path === D.card));
    button.addEventListener('click', () => { D.card = c.path; renderCards(); });
    li.append(button);
    return li;
  }));
  const card = cards.find(c => c.path === D.card);
  $('cardBody').replaceChildren(...(card ? markdown(card.text || '') : []));
}

function renderReviews() {
  const reviews = Object.entries(D.meta.reviews || {}).sort((a, b) => a[0].localeCompare(b[0]));
  $('reviewTable').tBodies[0].replaceChildren(...reviews.map(([skill, r]) => {
    const tr = make('tr');
    tr.append(make('td', '', skill), make('td', 'status ' + r.status, STATUS[r.status] || r.status), make('td', '', r.note));
    return tr;
  }));
}

/* ---------- minimal Markdown: headings, lists, tables, bold, code; text only, never HTML ---------- */
function inline(text) {
  const out = [];
  for (const part of text.split(/(\*\*[^*]+\*\*|`[^`]+`)/)) {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) out.push(make('strong', '', part.slice(2, -2)));
    else if (part.startsWith('`') && part.endsWith('`') && part.length > 2) out.push(make('code', '', part.slice(1, -1)));
    else if (part) out.push(document.createTextNode(part));
  }
  return out;
}
function markdown(text) {
  const nodes = [];
  const lines = text.replace(/\r/g, '').split('\n');
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const heading = line.match(/^(#{1,3})\s+(.*)/);
    if (heading) { nodes.push(make('h' + heading[1].length, '', heading[2])); continue; }
    if (/^\s*[-*]\s+/.test(line)) {
      const ul = make('ul');
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { const li = make('li'); li.append(...inline(lines[i].replace(/^\s*[-*]\s+/, ''))); ul.append(li); i++; }
      i--; nodes.push(ul); continue;
    }
    if (line.trim().startsWith('|')) {
      const table = make('table');
      const cells = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      const head = make('tr');
      for (const c of cells(line)) { const th = make('th'); th.append(...inline(c)); head.append(th); }
      const thead = make('thead');
      thead.append(head);
      table.append(thead);
      const body = table.appendChild(make('tbody'));
      i++;
      if (i < lines.length && /^\s*\|?\s*:?-/.test(lines[i])) i++;
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        const tr = make('tr');
        for (const c of cells(lines[i])) { const td = make('td'); td.append(...inline(c)); tr.append(td); }
        body.append(tr); i++;
      }
      i--; nodes.push(table); continue;
    }
    if (line.trim()) { const p = make('p'); p.append(...inline(line)); nodes.push(p); }
  }
  return nodes;
}
