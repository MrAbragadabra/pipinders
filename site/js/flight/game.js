import { moscowHour } from '../world.js?v=5';
import { ready, rect } from '../scene/paint.js';
import { daylight } from '../scene/sky.js';
import { Run, clamp, ease } from './run.js';
import { createCourse } from './course.js';

const trigger = document.querySelector('.flight-trigger');
const party = document.querySelector('.hovering');
const dialog = document.getElementById('flight');
const canvas = dialog.querySelector('canvas');
const ctx = canvas.getContext('2d');
const hud = dialog.querySelector('.flight-hud');
const help = dialog.querySelector('#flight-help');
const hearts = dialog.querySelector('.hearts');
const meter = dialog.querySelector('.flight-distance strong');
const record = dialog.querySelector('.flight-distance small');
const stars = dialog.querySelector('.star-count b');
const pause = dialog.querySelector('.flight-pause');
const close = dialog.querySelector('.flight-close');
const overlay = dialog.querySelector('.flight-overlay');
const resume = dialog.querySelector('.flight-resume');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const bestKey = 'pipinders-sky-best';
let best = 0;
try { best = Number(localStorage.getItem(bestKey)) || 0; } catch {}

let state = 'idle', run, artwork, course, light, origin, swipe;
let request, last, progress, w, h, introTime;
const mix = (a, b, p) => a + (b - a) * p;
const directions = {
  ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down',
  KeyA: 'left', KeyD: 'right', KeyW: 'up', KeyS: 'down'
};

// The first 72 frames orbit the original rig. The last 24 are a seamless rear flight loop.
async function loadFrames() {
  const sheets = await Promise.all([0, 1, 2, 3].map(async i => {
    const image = new Image();
    image.src = '/assets/images/sky-run/turn-' + i + '.webp';
    await image.decode();
    return image;
  }));
  await ready;
  return sheets;
}

// Do not retain decoded turn sheets indefinitely after a hover or a flight.
let loading, releaseTimer;
function releaseLater() {
  clearTimeout(releaseTimer);
  releaseTimer = setTimeout(() => {
    if (state === 'idle') loading = artwork = course = null;
  }, 45000);
}

function preload() {
  releaseLater();
  if (!loading) loading = loadFrames().catch(() => { loading = null; return null; });
  return loading;
}

// Keep the riders and DOM HUD sharp even when lowering the valley resolution.
let quality, samples, elapsed;
function resize() {
  const dpr = quality * Math.min(1.6, devicePixelRatio || 1, 1440 / dialog.clientWidth,
    Math.sqrt(1100000 / Math.max(1, dialog.clientWidth * dialog.clientHeight)));
  w = dialog.clientWidth;
  h = dialog.clientHeight;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  ctx.setTransform(canvas.width / w, 0, 0, canvas.height / h, 0, 0);
  origin = party.getBoundingClientRect();
}

function score() {
  return Math.floor(run.distance) + run.stars * 10;
}

function updateHud() {
  meter.textContent = Math.floor(run.distance) + ' м';
  stars.textContent = run.stars;
  record.textContent = 'Счёт ' + score();
  hearts.setAttribute('aria-label', 'Осталось жизней — ' + run.lives);
  Array.from(hearts.children).forEach((heart, i) => heart.classList.toggle('lost', i >= run.lives));
}

function render() {
  const p = progress;
  const motion = !reduced.matches;
  const launch = ease((p - .23) / .77);
  const approach = ease((p - .11) / .83);
  const t = run.time + introTime;
  const distance = run.distance - 18 * (1 - launch);
  const lane = Math.min(w * .267, h * .342);
  const center = w / 2 - run.x * lane * .12;
  const horizonY = h * (.29 + (1 - launch) * .19);
  const travelY = h * .365;
  const lift = h * .18;
  const playerH = Math.min(h * .258, lane * 1.14);
  const x = center + run.x * lane;
  const y = horizonY + travelY - run.altitude * lift;
  const fade = ease((p - .04) / .68);
  if (state !== 'playing' || canvas.style.opacity !== '1') {
    canvas.style.opacity = fade;
    document.body.style.setProperty('--page-fade', 1 - ease(p / .44));
  }
  ctx.clearRect(0, 0, w, h);
  ctx.save();
  if (motion) {
    ctx.translate(w / 2, h / 2);
    const bank = Math.sin(p * Math.PI) * .061 + run.bank * .049;
    ctx.rotate(bank);
    const zoom = 1 + Math.abs(bank) * Math.max(w / h, h / w);
    ctx.scale(zoom, zoom);
    ctx.translate(-w / 2, -h / 2);
  }
  course(ctx, { w, h, lane, horizonY, center, travelY, lift }, run,
    { t, light, launch, distance, reduced: !motion });
  ctx.restore();
  if (run.shield > 1.35) {
    ctx.globalAlpha = clamp((run.shield - 1.35) / .3) * .35;
    rect(ctx, '#ff3427', 0, 0, w, h);
    ctx.globalAlpha = 1;
  }
  const shade = ctx.createLinearGradient(0, 0, 0, h * .29);
  shade.addColorStop(0, '#05081d9c');
  shade.addColorStop(1, '#05081d00');
  rect(ctx, shade, 0, 0, w, h * .29);

  // The rider layer stays opaque while the page dissolves into the valley.
  const orbit = motion ? ease(p) : 1;
  const i = p === 1 ? 72 + Math.floor(run.time * 16) % 24 : Math.round(orbit * 72);
  const tile = i % 24;
  const arc = motion ? Math.sin(Math.PI * p) : 0;
  const height = mix(origin.height, playerH, approach) + arc * Math.min(.25 * h, .24 * w);
  const cx = mix(origin.left + origin.width / 2, x, ease(p * 1.25));
  const cy = mix(origin.top + origin.height / 2, y, approach) - arc * .084 * h;
  const bob = motion ? Math.sin(t * 3.8) * playerH * .019 * launch : 0;
  rider.style.width = height * 4 / 3 + 'px';
  rider.style.height = height + 'px';
  rider.style.transform = 'translate3d(' + (cx - height * 2 / 3) + 'px,' + (cy + bob - height / 2) +
    'px,0) rotate(' + (motion ? run.bank * .49 - arc * .052 : 0) + 'rad)';
  rider.style.opacity = run.shield > .05 && motion ? .8 + .2 * Math.cos(run.time * 17) : 1;
  body.clearRect(0, 0, 480, 360);
  body.drawImage(artwork[Math.floor(i / 24)], tile % 6 * 480, Math.floor(tile / 6) * 360,
    480, 360, 0, 0, 480, 360);
  hud.style.opacity = ease((p - .72) / .25);
  help.style.opacity = ease((p - .76) / .24) * (1 - ease((run.time - 4.1) / .65));
}

const rider = document.createElement('canvas');
rider.width = 480;
rider.height = 360;
rider.className = 'flight-rider';
rider.setAttribute('aria-hidden', 'true');
canvas.after(rider);
const body = rider.getContext('2d');

function saveRecord() {
  best = Math.max(best, score());
  try { localStorage.setItem(bestKey, String(best)); } catch {}
}

function finishExit() {
  cancelAnimationFrame(request);
  state = 'idle';
  document.body.classList.remove('in-flight');
  document.body.style.removeProperty('--page-fade');
  releaseLater();
  document.dispatchEvent(new Event('flightchange'));
  dialog.close();
  trigger.focus({ preventScroll: true });
  run = null;
  canvas.width = 1;
}

function exit() {
  if (state === 'idle' || state === 'leaving') return;
  if (state === 'loading') {
    state = 'idle';
    trigger.removeAttribute('aria-busy');
    trigger.firstElementChild.textContent = 'Лететь';
    return;
  }
  saveRecord();
  overlay.hidden = true;
  state = 'leaving';
  last = 0;
  cancelAnimationFrame(request);
  request = requestAnimationFrame(tick);
}

function showPanel(ended) {
  cancelAnimationFrame(request);
  swipe = null;
  state = ended ? 'ended' : 'paused';
  const improved = score() > best;
  if (ended) saveRecord();
  overlay.querySelector('h2').textContent = ended ? (improved ? 'Новый рекорд!' : 'Приземлились!') : 'Пауза';
  overlay.querySelector('.flight-summary').textContent =
    Math.floor(run.distance) + ' м · Звёзд ' + run.stars + '\nСчёт ' + score() + ' · Рекорд ' + best;
  resume.textContent = ended ? 'Ещё полёт' : 'Продолжить';
  hud.inert = true;
  overlay.hidden = false;
  resume.focus({ preventScroll: true });
}

function play() {
  if (state === 'ended') {
    run = new Run();
    updateHud();
  }
  state = 'playing';
  hud.inert = false;
  pause.tabIndex = 0;
  overlay.hidden = true;
  dialog.focus({ preventScroll: true });
  last = 0;
  request = requestAnimationFrame(tick);
}

function tick(now) {
  const dt = last ? Math.min((now - last) / 1000, .065) : 0;
  last = now;
  if (dt && quality > .7) {
    samples++;
    elapsed += dt;
    if (samples === 12) {
      if (elapsed > .32) {
        quality *= .8;
        resize();
      }
      elapsed = samples = 0;
    }
  }
  if (state === 'leaving') {
    progress = reduced.matches ? 0 : Math.max(0, progress - dt / 1.64);
    if (!progress) return finishExit();
  } else if (state === 'entering') {
    introTime += dt;
    progress = reduced.matches ? 1 : Math.min(1, progress + dt / 2.45);
    if (progress === 1) {
      state = 'playing';
      pause.tabIndex = 0;
    }
  } else if (state === 'playing') {
    const meters = Math.floor(run.distance);
    const lives = run.lives;
    const count = run.stars;
    run.step(dt);
    if (Math.floor(run.distance) !== meters || lives !== run.lives || count !== run.stars) updateHud();
  }
  render();
  if (!run.lives && state === 'playing') return showPanel(true);
  request = requestAnimationFrame(tick);
}

async function start() {
  if (state !== 'idle') return;
  swipe = null;
  state = 'loading';
  trigger.setAttribute('aria-busy', 'true');
  trigger.firstElementChild.textContent = 'Взлёт…';
  artwork = await preload();
  if (state !== 'loading') return;
  trigger.removeAttribute('aria-busy');
  trigger.firstElementChild.textContent = 'Лететь';
  if (!artwork || document.hidden) {
    state = 'idle';
    releaseLater();
    if (!artwork) window.showToast?.('Не удалось загрузить полёт. Попробуй ещё раз.');
    return;
  }
  course ??= createCourse();
  light = daylight(moscowHour());
  state = 'entering';
  quality = 1;
  samples = elapsed = 0;
  progress = last = introTime = 0;
  run = new Run();
  updateHud();
  pause.tabIndex = -1;
  hud.inert = false;
  dialog.showModal();
  dialog.focus({ preventScroll: true });
  document.body.classList.add('in-flight');
  document.dispatchEvent(new Event('flightchange'));
  resize();
  render();
  request = requestAnimationFrame(tick);
}

if (ctx && body && dialog.showModal) {
  trigger.hidden = false;
  trigger.addEventListener('pointerenter', preload);
  trigger.addEventListener('focus', preload);
  trigger.addEventListener('click', start);
}
// Some touch browsers suppress the synthetic click immediately after a swipe.
// Handle releases on the original button only and suppress a second activation.
dialog.addEventListener('touchend', event => {
  const button = event.target.closest('button');
  if (!button || event.touches.length || event.changedTouches.length !== 1) return;
  const touch = event.changedTouches[0];
  if (!button.contains(document.elementFromPoint(touch.clientX, touch.clientY))) return;
  event.preventDefault();
  button.click();
}, { passive: false });

close.addEventListener('click', exit);
dialog.querySelector('.flight-return').addEventListener('click', exit);
dialog.addEventListener('cancel', event => { event.preventDefault(); exit(); });
resume.addEventListener('click', play);
pause.addEventListener('click', () => { if (state === 'playing') showPanel(false); });
window.addEventListener('resize', () => {
  if (!dialog.open) return;
  resize();
  render();
});
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) return;
  if (state === 'playing') showPanel(false);
  if (state === 'loading') exit();
  last = 0;
});
window.addEventListener('keydown', event => {
  if (state === 'idle' || event.altKey || event.metaKey || event.ctrlKey) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    exit();
  } else if (directions[event.code] && (state === 'playing' || state === 'entering')) {
    event.preventDefault();
    if (!event.repeat) run.steer(directions[event.code]);
  } else if (event.code === 'KeyP' || (event.code === 'Space' && !event.target.closest('button'))) {
    event.preventDefault();
    if (event.repeat) return;
    if (state === 'paused') play();
    else if (state === 'playing') showPanel(false);
  }
});

canvas.addEventListener('pointerdown', event => {
  if ((state !== 'playing' && state !== 'entering') || !event.isPrimary) return;
  canvas.setPointerCapture(event.pointerId);
  swipe = { x: event.clientX, y: event.clientY };
});
function gesture(event) {
  if (!swipe || !event.isPrimary || (state !== 'playing' && state !== 'entering')) return;
  const x = event.clientX - swipe.x, y = event.clientY - swipe.y;
  if (Math.max(Math.abs(x), Math.abs(y)) < 22) return;
  run.steer(Math.abs(x) > Math.abs(y) ? (x > 0 ? 'right' : 'left') : (y > 0 ? 'down' : 'up'));
  swipe = null;
}
canvas.addEventListener('pointermove', gesture);
canvas.addEventListener('pointerup', event => { gesture(event); swipe = null; });
canvas.addEventListener('pointercancel', () => { swipe = null; });
