'use strict';
const ROUNDS = 5;
const $ = id => document.getElementById(id);
const COLORS = { 0:'#555', 1:'#5555ff', 2:'#00aa00', 3:'#00aaaa', 4:'#d23b3b', 5:'#c04bc0', 6:'#ffaa00', 7:'#aaaaaa',
                 8:'#77777f', 9:'#7b7bff', a:'#55ff55', b:'#55ffff', c:'#ff6b6b', d:'#ff7bff', e:'#ffff55', f:'#ffffff' };
const STYLES = { l:'b', o:'i', n:'u', m:'s' };
let deck = [], item, round = 0, wins, errors;

// Minecraft text: § plus a letter switches colour or style.
function minecraftLine(text) {
  const line = document.createElement('div');
  let color = '', styles = new Set();
  text.split('§').forEach((part, i) => {
    if (i) {
      const code = part[0]?.toLowerCase();
      part = part.slice(1);
      if (code in COLORS) { color = COLORS[code]; styles = new Set(); }
      else if (code === 'r') { color = ''; styles = new Set(); }
      else if (code === 'k') styles.add('hidden');
      else if (code in STYLES) styles.add(STYLES[code]);
    }
    if (!part || styles.has('hidden')) return;   // §k is scrambled text; skip it
    const span = document.createElement('span');
    span.textContent = part;
    span.style.color = color;
    span.className = [...styles].join(' ');
    line.append(span);
  });
  return line;
}

function parseCoins(text) {
  const match = text.trim().toLowerCase().replace(/[, _]/g, '').match(/^(\d+\.?\d*|\.\d+)(k|m|b)?$/);
  const coins = match && parseFloat(match[1]) * ({ k:1e3, m:1e6, b:1e9 }[match[2]] || 1);
  return coins >= 1 && coins <= 1e12 ? coins : null;
}

function coins(n) {
  for (const [size, unit] of [[1e9, 'b'], [1e6, 'm'], [1e3, 'k']])
    if (n >= size * .9995) return +(n / size).toPrecision(3) + unit;
  return String(Math.round(n));
}

const ratio = (guess, sold) => Math.abs(Math.log(guess / sold));   // so half and double count as equally wrong
function off(guess, sold) {
  const percent = (guess / sold - 1) * 100;
  if (Math.abs(percent) < .5) return 'spot on';
  if (percent >= 900) return Math.round(guess / sold) + '× over';
  return Math.round(Math.abs(percent)) + '% ' + (percent > 0 ? 'over' : 'under');
}

function show() {
  item = deck[round];
  const title = minecraftLine(item.name + (item.count > 1 ? ` §8x${item.count}` : ''));
  title.className = 'title';
  $('tip').replaceChildren(title, ...item.lore.map(minecraftLine));
  $('round').textContent = `Round ${round + 1} of ${ROUNDS}`;
  $('tally').textContent = `You ${wins.you} · Model ${wins.model}`;
  $('result').hidden = true;
  $('guess').hidden = false;
  $('price').value = '';
  $('price').disabled = false;
  echo();
}

function echo() {
  const text = $('price').value, value = parseCoins(text);
  $('submit').disabled = !value;
  $('echo').className = 'echo' + (text.trim() && !value ? ' bad' : '');
  $('echo').textContent = value ? Math.round(value).toLocaleString('en') + ' coins'
    : text.trim() ? 'Type a price like 2.5m, 800k or 1200000.' : 'Use k, m or b for thousands, millions or billions.';
}

function row(kind, label, value, note) {
  const div = document.createElement('div'), dot = document.createElement('i'), dt = document.createElement('dt');
  dot.className = kind;
  dt.textContent = label;
  div.append(dot, dt, ...[value, note].map((text, i) => {
    const dd = document.createElement('dd');
    dd.textContent = text;
    if (i) dd.className = 'off';
    return dd;
  }));
  return div;
}

function reveal(guess) {
  const you = ratio(guess, item.sold), model = ratio(item.model, item.sold);
  const winner = Math.abs(you - model) < .005 ? 'tie' : you < model ? 'you' : 'model';
  if (winner !== 'tie') wins[winner]++;
  errors.push([you, model]);
  $('tally').textContent = `You ${wins.you} · Model ${wins.model}`;
  $('verdict').textContent = { you:'You were closer.', model:'The model was closer.', tie:'Too close to call.' }[winner];

  // A log scale, centred on the sale price.
  const reach = Math.max(you, model, .1) * 1.05;
  const at = price => 50 + 50 * Math.log(price / item.sold) / reach + '%';
  $('scale').replaceChildren(...[['sold', item.sold], ['model', item.model], ['you', guess]].map(([kind, price]) => {
    const mark = document.createElement('i');
    mark.className = kind;
    mark.style.left = at(price);
    return mark;
  }));
  $('numbers').replaceChildren(
    row('sold', 'Sold for', coins(item.sold), ''),
    row('you', 'You', coins(guess), off(guess, item.sold)),
    row('model', 'Model', coins(item.model), off(item.model, item.sold)));

  if (round === ROUNDS - 1) finish();
  else $('next').textContent = 'Next item';
  $('guess').hidden = true;
  $('result').hidden = false;
  $('verdict').focus({ preventScroll:true });
  if ($('result').getBoundingClientRect().bottom > innerHeight) $('result').scrollIntoView({ block:'nearest', behavior:'smooth' });
}

function finish() {
  const middle = i => errors.map(e => e[i]).sort((a, b) => a - b)[Math.floor(ROUNDS / 2)];
  const miss = i => { const times = Math.exp(middle(i)); return times < 2 ? Math.round((times - 1) * 100) + '%' : +times.toPrecision(2) + '×'; };
  const { you, model } = wins;
  $('verdict').textContent += you > model ? ` You beat the model ${you}–${model}!` : you < model ? ` It wins ${model}–${you}.` : ` A draw, ${you}–${model}.`;
  $('numbers').append(row('', 'Typical miss', `You ${miss(0)}`, `Model ${miss(1)}`));
  $('next').textContent = 'Play again';
}

function start(items) {
  round = 0; wins = { you:0, model:0 }; errors = [];
  deck = [];
  const pool = [...items];
  while (deck.length < ROUNDS) deck.push(...pool.splice(Math.floor(Math.random() * pool.length), 1));
  show();
}

fetch('items.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(items => {
  start(items);
  $('price').addEventListener('input', echo);
  $('guess').addEventListener('submit', event => {
    event.preventDefault();
    const guess = parseCoins($('price').value);
    if (guess) reveal(guess);
  });
  $('next').addEventListener('click', () => {
    if (++round < ROUNDS) show(); else start(items);
    if (matchMedia('(hover:hover)').matches) $('price').focus();
    else $('tip').scrollIntoView({ block:'start', behavior:'smooth' });
  });
}).catch(() => { $('tip').textContent = 'The items did not load. Refresh the page to try again.'; });
