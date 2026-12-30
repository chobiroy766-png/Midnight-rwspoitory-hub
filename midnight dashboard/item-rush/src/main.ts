import { DiscordSDK } from '@discord/embedded-app-sdk';

type Player = { id: string; name: string; score: number; answered: boolean; last: number | null; active: boolean; streak: number };
type Result = { id: string; name: string; score: number; correct: number; best?: number };
type State = {
  version: number; now: number; phase: 'lobby' | 'countdown' | 'round' | 'reveal' | 'done';
  round: number; total: number; starts_at: number; ends_at: number; round_ms: number; level: number; levels: number;
  image: string | null; options: string[]; answer: number | null; item: string | null; item_game: string | null; item_rarity: string | null;
  mine: { choice: number; correct: boolean; points: number; streak: number } | null; first: string | null;
  players: Player[]; results: Result[] | null; rewards: Record<string, number> | null; chests: [number, number]; min_players: number;
};

const CLIENT_ID = import.meta.env.VITE_CLIENT_ID as string;
const RARITY: Record<string, string> = { common: '#9aa1b5', uncommon: '#3ddc84', rare: '#4aa8ff', epic: '#b76cff', legendary: '#ffcf4a', mythic: '#ff6bd5' };
const GAMES: Record<string, string> = { ASTD: 'All Star Tower Defense', AV: 'Anime Vanguards', AZ: 'Anime Zero', AOTR: 'Attack on Titan Revolution', AA: 'Anime Adventures', ACX: 'Anime Crusaders X', BF: 'Blox Fruits', DQR: 'Dungeon Quest Reborn', PS2: 'Project Slayers 2' };
const KEYS = ['A', 'B', 'C', 'D'];

const app = document.getElementById('app')!;
let session = '';
let me = '';
let instance = '';
let channel = '';
let state: State | null = null;
let offset = 0;
let view = '';
let shownImage = '';
let busy = false;
let muted = false;
try { muted = localStorage.getItem('rush-muted') === '1'; } catch {  }
let audio: AudioContext | null = null;
let lastTick = -1;
let lastPhase = '';
let lastMine = '';

function tone(freq: number, ms: number, type: OscillatorType = 'sine', gain = 0.08, delay = 0) {
  if (muted) return;
  try {
    audio = audio ?? new AudioContext();
    const t = audio.currentTime + delay / 1000;
    const osc = audio.createOscillator();
    const g = audio.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t);
    g.gain.setValueAtTime(gain, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + ms / 1000);
    osc.connect(g).connect(audio.destination);
    osc.start(t);
    osc.stop(t + ms / 1000 + 0.02);
  } catch {  }
}
const sfx = {
  tick: () => tone(880, 70, 'square', 0.03),
  good: () => { tone(660, 120, 'triangle'); tone(990, 180, 'triangle', 0.08, 110); },
  bad: () => tone(150, 260, 'sawtooth', 0.05),
  round: () => { tone(440, 90, 'sine', 0.05); tone(660, 120, 'sine', 0.05, 90); },
  win: () => [523, 659, 784, 1047].forEach((f, i) => tone(f, 220, 'triangle', 0.07, i * 130)),
};

const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);
const avatar = (id: string) => `/api/rush/avatar/${id}`;
const serverNow = () => Date.now() + offset;

async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/rush/${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-Rush-Session': session },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== 'token') {
    await login();
    return api(method, path, body);
  }
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data as T;
}

let sdk: DiscordSDK | null = null;

async function login() {
  if (!sdk) throw new Error('Not inside Discord');
  const { code } = await sdk.commands.authorize({ client_id: CLIENT_ID, response_type: 'code', state: '', prompt: 'none', scope: ['identify', 'guilds'] });
  const res = await fetch('/api/rush/token', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'Login failed');
  session = data.session;
  me = data.user.id;
  if (!(sdk as unknown as { _authed?: boolean })._authed) {
    await sdk.commands.authenticate({ access_token: data.access_token });
    (sdk as unknown as { _authed?: boolean })._authed = true;
  }
}

function apply(next: State) {
  offset = next.now - Date.now();
  const prev = state;
  state = next;
  render();
  const mineKey = next.mine ? `${next.round}:${next.mine.correct}` : '';
  if (mineKey && mineKey !== lastMine) (next.mine!.correct ? sfx.good : sfx.bad)();
  lastMine = mineKey;
  const phaseKey = `${next.phase}:${next.round}`;
  if (phaseKey !== lastPhase) {
    if (next.phase === 'round') sfx.round();
    if (next.phase === 'done' && prev?.phase !== 'done' && next.results?.[0]?.id === me) sfx.win();
  }
  lastPhase = phaseKey;
}

async function poll() {
  for (;;) {
    try {
      const next = await api<State>('GET', `state?i=${encodeURIComponent(instance)}&v=${state?.version ?? 0}`);
      apply(next);
    } catch (e) {
      await new Promise((r) => setTimeout(r, 1500));
      try {
        apply(await api<State>('POST', 'join', { instance, channel }));
      } catch {  }
    }
  }
}

async function act(path: string, body: unknown) {
  if (busy) return;
  busy = true;
  try {
    apply(await api<State>('POST', `${path}?i=${encodeURIComponent(instance)}`, body));
  } catch (e) {
    toast((e as Error).message);
  } finally {
    busy = false;
  }
}

function toast(text: string) {
  const el = document.querySelector('.feedback');
  if (el) { el.textContent = text; el.className = 'feedback bad'; }
}

function chips(players: Player[], reveal: boolean) {
  return players.map((p) => `
    <div class="chip ${p.active ? '' : 'idle'} ${p.answered ? 'done' : ''}" title="${esc(p.name)}">
      <img class="av" src="${avatar(p.id)}" alt="" />
      <span>${esc(p.name)}</span>${p.streak >= 2 ? `<span title="${p.streak} in a row">🔥${p.streak}</span>` : ''}<span class="score">${p.score}</span>
      ${reveal && p.last ? `<span class="plus">+${p.last}</span>` : ''}
    </div>`).join('');
}

function lobby(s: State) {
  const enough = s.players.filter((p) => p.active).length >= s.min_players;
  return `
    <div class="center">
      <div class="logo">ITEM RUSH</div>
      <span class="tag">Guess the item before everyone else</span>
      <div class="rules">
        <div>🔎 A blurry item from the Midnight chests shows up and gets <b>sharper every few seconds</b>.</div>
        <div>⚡ Tap the right name. <b>Faster means more points</b>, the first right answer gets a bonus.</div>
        <div>🔥 Get several right in a row for a <b>streak bonus</b>. Tip: keys <b>1 to 4</b> answer too.</div>
        <div>🏆 ${s.total} rounds. The winner gets <b>${s.chests[0]} chests</b>, second place <b>${s.chests[1]}</b>${enough ? '' : ` (needs ${s.min_players}+ players)`}.</div>
      </div>
      <div class="players">${chips(s.players, false)}</div>
      <button class="btn" id="start">Start game</button>
      <p class="muted small">Everyone in this voice channel who opens the activity plays along.</p>
    </div>`;
}

function done(s: State) {
  const r = s.results ?? [];
  const order = [1, 0, 2].filter((i) => r[i]);
  const colors = ['#ffcf4a', '#cfd6e6', '#e39b62'];
  const heights = [118, 88, 66];
  const podium = order.map((i) => {
    const p = r[i];
    const prize = s.rewards?.[p.id];
    return `<div class="place" style="--c:${colors[i]};animation-delay:${0.15 * (2 - i)}s">
      <img class="av" src="${avatar(p.id)}" alt="" />
      <div class="nm">${esc(p.name)}</div>
      <div class="pts">${p.score} pts · ${p.correct}/${s.total}${(p.best ?? 0) >= 3 ? ` · 🔥${p.best}` : ''}</div>
      ${prize ? `<div class="prize">+${prize} chest${prize === 1 ? '' : 's'}</div>` : ''}
      <div class="block" style="height:${heights[i]}px">${i + 1}</div>
    </div>`;
  }).join('');
  const rest = r.slice(3).map((p, i) => `<div class="row"><b>#${i + 4}</b><img class="av" src="${avatar(p.id)}" alt="" /><span class="grow">${esc(p.name)}</span><b>${p.score}</b></div>`).join('');
  const mine = s.rewards?.[me];
  return `
    <div class="center">
      <div class="logo" style="font-size:clamp(28px,6vw,44px)">GAME OVER</div>
      ${mine ? `<span class="tag" style="color:#ffcf4a">You won ${mine} chest${mine === 1 ? '' : 's'}! Open them with /chest open</span>` : ''}
      <div class="podium">${podium}</div>
      ${rest ? `<div class="rest">${rest}</div>` : ''}
      <button class="btn" id="start">Play again</button>
    </div>`;
}

function gameShell() {
  return `
    <div class="top"><span class="round" id="round"></span><div class="bar"><i id="bar"></i></div><span class="time" id="time"></span></div>
    <div class="stage">
      <div class="frame" id="frame"></div>
      <div id="reveal"></div>
      <div class="options" id="options"></div>
      <div class="feedback" id="feedback"></div>
    </div>
    <div class="players" id="players"></div>`;
}

function setImage(url: string | null) {
  const frame = document.getElementById('frame');
  if (!frame || !url || url === shownImage) return;
  shownImage = url;
  const img = new Image();
  img.alt = '';
  img.style.opacity = '0';
  img.onload = () => {
    frame.appendChild(img);
    requestAnimationFrame(() => { img.style.opacity = '1'; });
    setTimeout(() => { while (frame.children.length > 1) frame.removeChild(frame.firstChild!); }, 500);
  };
  img.src = `${url}&s=${encodeURIComponent(session)}`;
}

function updateGame(s: State) {
  const reveal = s.phase === 'reveal';
  document.getElementById('round')!.textContent = `Round ${s.round}/${s.total}`;
  document.getElementById('frame')!.classList.toggle('reveal', reveal && !!s.mine?.correct);
  setImage(s.image);
  const opts = document.getElementById('options')!;
  const key = `${s.round}:${s.options.join('|')}`;
  if (opts.dataset.key !== key) {
    opts.dataset.key = key;
    opts.innerHTML = s.options.map((o, i) => `<button class="opt" data-i="${i}"><span class="k">${KEYS[i]}</span><span>${esc(o)}</span></button>`).join('');
    opts.querySelectorAll<HTMLButtonElement>('.opt').forEach((b) => b.addEventListener('click', () => {
      if (!state || state.phase !== 'round' || state.mine) return;
      b.classList.add('picked');
      act('answer', { round: state.round, choice: Number(b.dataset.i) });
    }));
  }
  opts.querySelectorAll<HTMLButtonElement>('.opt').forEach((b) => {
    const i = Number(b.dataset.i);
    b.disabled = !!s.mine || reveal;
    b.classList.toggle('picked', s.mine?.choice === i && !reveal);
    b.classList.toggle('good', (reveal && s.answer === i) || (!!s.mine && s.mine.correct && s.mine.choice === i));
    b.classList.toggle('bad', !!s.mine && !s.mine.correct && s.mine.choice === i);
    b.classList.toggle('dim', reveal && s.answer !== i && s.mine?.choice !== i);
  });
  const fb = document.getElementById('feedback')!;
  if (s.mine) {
    fb.className = `feedback ${s.mine.correct ? 'good' : 'bad'}`;
    fb.textContent = s.mine.correct ? `Right! +${s.mine.points} points${s.first === me ? ' · fastest!' : ''}${s.mine.streak >= 2 ? ` · 🔥 ${s.mine.streak} in a row` : ''}` : 'Wrong, wait for the next round';
  } else if (reveal) {
    fb.className = 'feedback bad';
    fb.textContent = 'Too slow!';
  } else {
    fb.className = 'feedback';
    fb.textContent = '';
  }
  const rv = document.getElementById('reveal')!;
  rv.innerHTML = reveal && s.item
    ? `<div class="reveal-name">${esc(s.item)} <span class="rarity" style="background:${RARITY[s.item_rarity ?? ''] ?? '#555'}33;color:${RARITY[s.item_rarity ?? ''] ?? '#ccc'}">${esc(s.item_rarity ?? '')}</span></div>
       <div class="muted small" style="text-align:center">${esc(GAMES[s.item_game ?? ''] ?? s.item_game ?? '')}</div>`
    : '';
  document.getElementById('players')!.innerHTML = chips(s.players, reveal);
}

function render() {
  const s = state;
  if (!s) return;
  let next = s.phase === 'round' || s.phase === 'reveal' ? 'game' : s.phase;
  if (next === 'countdown') next = `countdown`;
  if (next !== view || next === 'lobby' || next === 'done') {
    view = next;
    shownImage = '';
    if (next === 'lobby') app.innerHTML = lobby(s);
    else if (next === 'done') app.innerHTML = done(s);
    else if (next === 'countdown') app.innerHTML = `<div class="center"><span class="tag">Get ready</span><div class="count" id="count">3</div><div class="players">${chips(s.players, false)}</div></div>`;
    else app.innerHTML = gameShell();
    document.getElementById('start')?.addEventListener('click', () => act('start', {}));
  }
  if (view === 'game') updateGame(s);
}

function frame() {
  const s = state;
  if (s && view === 'game') {
    const left = Math.max(0, s.ends_at - serverNow());
    const bar = document.getElementById('bar');
    const time = document.getElementById('time');
    if (bar && time) {
      const pct = s.phase === 'round' ? (left / s.round_ms) * 100 : 0;
      bar.style.width = `${pct}%`;
      bar.style.backgroundPosition = `${pct}% 0`;
      const secs = Math.ceil(left / 1000);
      time.textContent = s.phase === 'round' ? String(secs) : '';
      if (s.phase === 'round' && !s.mine && secs <= 3 && secs > 0 && secs !== lastTick) sfx.tick();
      lastTick = secs;
    }
  } else if (s && view === 'countdown') {
    const el = document.getElementById('count');
    const n = String(Math.max(1, Math.ceil((s.starts_at - serverNow()) / 1000)));
    if (el && el.textContent !== n) {
      el.textContent = n;
      el.style.animation = 'none';
      void el.offsetWidth;
      el.style.animation = '';
    }
  }
  requestAnimationFrame(frame);
}

function muteButton() {
  const b = document.createElement('button');
  b.className = 'mute';
  const label = () => { b.textContent = muted ? '🔇' : '🔊'; b.title = muted ? 'Sound off' : 'Sound on'; };
  label();
  b.addEventListener('click', () => {
    muted = !muted;
    try { localStorage.setItem('rush-muted', muted ? '1' : '0'); } catch {  }
    label();
  });
  document.body.appendChild(b);
}

window.addEventListener('keydown', (e) => {
  const i = ['1', '2', '3', '4'].indexOf(e.key) >= 0 ? ['1', '2', '3', '4'].indexOf(e.key) : ['a', 'b', 'c', 'd'].indexOf(e.key.toLowerCase());
  if (i < 0 || !state || state.phase !== 'round' || state.mine) return;
  document.querySelector<HTMLButtonElement>(`.opt[data-i="${i}"]`)?.click();
});

function fatal(text: string) {
  app.innerHTML = `<div class="center"><div class="logo" style="font-size:40px">ITEM RUSH</div><p class="error">${esc(text)}</p><p class="muted small">Close the activity and open it again.</p></div>`;
}

async function boot() {
  const params = new URLSearchParams(location.search);
  if (!params.get('frame_id')) {
    fatal('Open Item Rush from a voice channel in Discord (the rocket button).');
    return;
  }
  sdk = new DiscordSDK(CLIENT_ID);
  await sdk.ready();
  instance = sdk.instanceId;
  channel = sdk.channelId ?? '';
  await login();
  apply(await api<State>('POST', 'join', { instance, channel }));
  muteButton();
  requestAnimationFrame(frame);
  poll();
}

boot().catch((e) => fatal((e as Error).message || 'Something went wrong'));
