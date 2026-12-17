import { W, H, layer, ready, rect } from './scene/paint.js';
import { createSky, daylight } from './scene/sky.js';
import { createForest, createValley } from './scene/valley.js';
import { createClearing } from './scene/clearing.js';

const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const terrain = document.querySelector('.terrain');
const label = document.getElementById('world-time-label');
const captions = { day: 'ДЕНЬ', dusk: 'ВЕЧЕР', night: 'НОЧЬ', dawn: 'РАССВЕТ' };
const clock = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/Moscow', hour: '2-digit', hourCycle: 'h23', minute: '2-digit', second: '2-digit'
});

export function moscowHour() {
  const [h, m, s] = clock.format(new Date()).split(':').map(Number);
  return h + m / 60 + s / 3600;
}

function updateLabel(hour) {
  const phase = hour >= 20 || hour < 6 ? 'night'
    : hour < 8 ? 'dawn' : hour < 17 ? 'day' : 'dusk';
  if (document.body.dataset.dayphase !== phase) {
    document.body.dataset.dayphase = phase;
    if (label) label.textContent = 'МСК / ' + captions[phase];
  }
}

function createWorld() {
  const ctx = terrain.querySelector('canvas').getContext('2d', { alpha: false });
  if (!ctx) throw new Error('Canvas unavailable');
  const land = layer();
  const pine = createForest();
  const sky = createSky();
  const valley = createValley(pine);
  const clearing = createClearing(pine);

  return (time, hour) => {
    const light = daylight(hour);
    sky(ctx, time, light);
    land.clearRect(0, 0, W, H);
    valley(land, time, light);
    clearing.draw(land, time);
    land.globalCompositeOperation = 'source-atop';
    land.globalAlpha = light.shade * .7;
    rect(land, light.tint, 0, 0, W, H);
    land.globalAlpha = 1;
    land.globalCompositeOperation = 'source-over';
    ctx.drawImage(land.canvas, 0, 0);
    clearing.illuminate(ctx, time, light);
  };
}

let render, visible = true, last = 0, time = 0, request;
let hour = moscowHour(), target = hour;
const smallScreen = matchMedia('(max-width: 760px)');
function frame(now) {
  request = requestAnimationFrame(frame);
  const interval = smallScreen.matches ? 50 : 1000 / 30;
  if (last && now - last < interval - 1) return;
  const dt = last ? Math.min(.1, (now - last) / 1000) : 0;
  time += dt;
  last = now;
  // Ease clock corrections after a suspended tab, taking the short route across midnight.
  const delta = (target - hour + 36) % 24 - 12;
  hour = (hour + delta * (1 - Math.exp(-dt * 1.6)) + 24) % 24;
  render(time, hour);
}

function sync() {
  target = moscowHour();
  updateLabel(target);
  cancelAnimationFrame(request);
  last = 0;
  if (!render || document.hidden || !visible || document.body.classList.contains('in-flight')) return;
  if (reduced.matches) {
    hour = target;
    render(time, hour);
  } else {
    request = requestAnimationFrame(frame);
  }
}

sync();
setInterval(() => {
  target = moscowHour();
  updateLabel(target);
  if (reduced.matches && render && visible && !document.hidden && !document.body.classList.contains('in-flight')) {
    hour = target;
    render(time, hour);
  }
}, 5000);
document.addEventListener('visibilitychange', sync);
document.addEventListener('flightchange', sync);
window.addEventListener('pageshow', sync);
reduced.addEventListener('change', sync);
if ('IntersectionObserver' in window) {
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  }).observe(terrain);
}
ready.then(() => {
  render = createWorld();
  sync();
}).catch(() => {
  render = null;
  terrain.classList.add('fallback');
});

(() => {
  const fox = document.querySelector('.fox');
  if (!fox) return;
  function resetFox(event) {
    if (event.animationName === 'fox-trip') fox.classList.remove('running');
  }
  fox.addEventListener('animationend', resetFox);
  fox.addEventListener('animationcancel', resetFox);
  fox.addEventListener('click', () => {
    if (reduced.matches) fox.classList.toggle('turned');
    else fox.classList.add('running');
  });
})();
