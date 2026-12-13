import { W, H, layer, block, face, rect, glow, winter, randomStream } from '../scene/paint.js';
import { createForest } from '../scene/valley.js';
import { createSky } from '../scene/sky.js';
import { clamp, ease } from './run.js';

const { sin, cos, PI, floor, min, max, abs } = Math;

function mountains() {
  const rand = randomStream(133);
  const c = layer(W, 300);
  for (let x = 0; x < W; x += 8) {
    const peak = abs(x - W / 2) / W;
    const top = 242 - peak * 193 - abs(sin(x / 86)) * 87 + rand() * 15;
    for (let y = floor(top / 8) * 8; y < 300; y += 8) {
      const snow = y < top + 23 + rand() * 37;
      face(c, snow ? 0 : 1, x, y, 8, 8, sin(x / 43) > 0 ? '#3d437d83' : '#f8b9b332');
    }
  }
  return c.canvas;
}

function banks() {
  const rand = randomStream(1023);
  const pine = createForest();
  return Array.from({ length: 10 }, (_, i) => {
    const c = layer(380, 420);
    const top = winter ? 0 : 8;
    for (let j = 0; j < 5; j++) {
      const y = 225 + floor(rand() * 4) * 12;
      block(c, j * 69, y, 70, 190, 53, 1, top);
      block(c, j * 69, y, 70, winter ? 16 : 40, 53, winter ? 0 : 9, top);
    }
    pine(c, 0, 98, 239, 140 + rand() * 98);
    pine(c, 0, 254, 228, 90 + rand() * 140);
    if (i % 3 === 0) {
      block(c, 171, 152, 13, 93, 10, 3);
      block(c, 162, 124, 31, 32, 18, 6);
      block(c, 158, 118, 38, 7, 23, 3, top);
      glow(c, 178, 140, 62, '#ff962cda');
    }
    return c.canvas;
  });
}

// A sign is attached to the collision face, so the direction is legible from far away.
function warning(c, kind, size) {
  const unit = size / 13;
  c.save();
  c.scale(unit, unit);
  rect(c, '#35192f', -6, -6, 12, 12);
  rect(c, '#ff5943', -5, -5, 10, 10);
  rect(c, '#b72b36', -5, 3, 10, 2);
  if (kind === 'tower') {
    for (let j = -3; j <= 3; j++) {
      rect(c, '#fff3df', j - .8, j - .8, 1.6, 1.6);
      rect(c, '#fff3df', j - .8, -j - .8, 1.6, 1.6);
    }
  } else {
    if (kind === 'dive') c.scale(1, -1);
    for (let j = -3; j <= 3; j++) rect(c, '#fff9d8', j - .7, abs(j) - 3.4, 1.5, 2);
    rect(c, '#fff9d8', -1, -2, 2, 6);
  }
  c.restore();
}

function barrier(kind) {
  const c = layer(164, 360);
  if (kind === 'dive') {
    for (let i = 0; i < 4; i++) {
      const x = 12 + i * 32;
      block(c, x, 111, 32, 48, 23, 7, 0);
      block(c, x + 7, 156, 16, i % 2 ? 40 : 25, 10, 7);
    }
    block(c, 4, 97, 143, 17, 26, 0);
    block(c, 27, 74, 97, 23, 34, 1, 0);
    block(c, 46, 60, 58, 14, 24, 0);
  } else {
    const top = kind === 'tower' ? 45 : 168;
    for (let y = 345; y >= top; y -= 41) {
      for (let i = 0; i < 3; i++) {
        block(c, 16 + i * 41, y, 42, 42, 26, 12, 1, i === 2 ? '#0c103758' : '#2d0b302a');
      }
    }
    block(c, 8, top, 136, 27, 30, 12, winter ? 0 : 8);
    if (kind === 'tower') {
      for (const x of [9, 61, 113]) block(c, x, 24, 31, 24, 28, 12, winter ? 0 : 8);
    }
    for (const x of [20, 118]) {
      rect(c, '#701723', x, top + 10, 15, 135);
      rect(c, '#ff713e', x + 3, top + 10, 7, 135);
    }
  }
  return c.canvas;
}

function star(c, x, y, size, t) {
  c.save();
  c.translate(x, y);
  glow(c, 0, 0, size * 1.7, '#ffae20be');
  c.scale(size / 10 * (.72 + .28 * cos(t * 5)), size / 10);
  for (const [offset, color] of [[2, '#c9660a'], [0, '#ffcb2c']]) {
    c.fillStyle = color;
    c.beginPath();
    for (let i = 0; i < 10; i++) {
      const r = i % 2 ? 5.3 : 10;
      c.lineTo(sin(i * PI / 5) * r, offset - cos(i * PI / 5) * r);
    }
    c.fill();
  }
  rect(c, '#fffce1', -3, -3, 3, 3);
  c.restore();
}

function woodland() {
  const rand = randomStream(72);
  const c = layer(960, 254);
  for (let row = 0; row < 7; row++) {
    const y = 55 + row * 30;
    for (let x = 0; x < 960; x += 14 + row) {
      const h = 19 + rand() * 37 + row * 6;
      const base = y + sin(x / 60) * 13 + rand() * 9;
      for (let i = 0; i < 6; i++) {
        const w = h * (.09 + .041 * i);
        const top = base - h + h * .14 * i;
        rect(c, winter ? '#233266' : '#134357', x - w, top, w * 2, h * .24);
        rect(c, winter ? '#949dd0' : '#669d72', x - w, top, w * 2, h * .065);
      }
    }
  }
  return c.canvas;
}

function guideLights(c, distance, center, lane, horizonY, h, scale) {
  for (let j = 36; j >= -2; j--) {
    const s = scale(j * 3.5 - distance % 3.5);
    const y = horizonY + h * .55 * s;
    if (y > h + 24) continue;
    for (const x of [-1.46, -.5, .5, 1.46]) {
      const side = abs(x) > 1;
      const px = center + x * s * lane;
      if (side) glow(c, px, y, 17 * s, '#5fefffa8');
      c.fillStyle = side ? '#a4ffff' : '#ccfaff8a';
      const length = h * .04 * s * s;
      const slope = x * lane / (h * .55);
      c.beginPath();
      c.moveTo(px - 2 * s, y);
      c.lineTo(px + 2 * s, y);
      c.lineTo(px + slope * length + 2 * s, y + length);
      c.lineTo(px + slope * length - 2 * s, y + length);
      c.fill();
    }
  }
}

export function createCourse() {
  const sky = createSky();
  const peaks = mountains();
  const trees = banks();
  const forest = woodland();
  const obstacles = { tower: barrier('tower'), rise: barrier('rise'), dive: barrier('dive') };
  const backdrop = layer(W, H);

  let lastSky = -1;
  function horizon(c, t, light, w, h, pan) {
    if (t < lastSky || t - lastSky > .06) {
      lastSky = t;
      sky(backdrop, t, light);
      backdrop.globalAlpha = .67 - light.night * .37;
      backdrop.drawImage(peaks, 0, 0);
      backdrop.globalAlpha = 1;
      const fog = backdrop.createLinearGradient(0, 151, 0, 300);
      fog.addColorStop(0, 'transparent');
      fog.addColorStop(1, light.haze);
      rect(backdrop, fog, 0, 151, W, 150);
    }
    const width = max(w * 1.22, h * 4.65);
    c.drawImage(backdrop.canvas, 0, 0, W, 300, (w - width) / 2 + pan * w * .09, 0, width, h + 1);
  }

  return function draw(c, size, run, frame) {
    const { w, h, lane, horizonY, center, travelY, lift } = size;
    const { t, light, launch, distance, reduced } = frame;
    const scale = z => 18 / (18 + z);
    horizon(c, t, light, w, horizonY, 1 - launch - run.x * .27);
    const river = c.createLinearGradient(0, horizonY, 0, h);
    river.addColorStop(0, light.haze);
    river.addColorStop(.33, winter ? '#599adb' : '#258ba4');
    river.addColorStop(1, winter ? '#203d82' : '#14375b');
    rect(c, river, 0, horizonY, w, h);
    c.save();
    c.translate(center, horizonY);
    c.scale(lane * 1.6, h);
    glow(c, 0, .38, .52, '#76dfef70');
    c.restore();
    // Flow lines, the two banks and guide lights have different parallax.
    for (let i = 0; i < 280; i++) {
      const z = (i * 13.79 + 150 - distance % 150) % 150 - 9;
      const s = scale(z);
      const x = center + sin(i * 19) * lane * 2 * s;
      const y = horizonY + h * .64 * s;
      rect(c, i % 2 ? '#c7ffff4d' : '#132c6133', x, y, (18 + i % 9 * 10) * s, 3 * s);
    }
    for (const dir of [-1, 1]) {
      c.save();
      c.translate(center, horizonY);
      c.scale(dir, 1);
      c.beginPath();
      c.rect(lane * .26, -h * .06, w, h * .38);
      c.clip();
      const shift = distance * .85 % w;
      c.globalAlpha = .38;
      for (let i = -1; i < 2; i++) {
        c.drawImage(forest, lane * .28 + shift + w * i, -h * .036, w, h * .32);
      }
      c.restore();
    }
    const mist = c.createLinearGradient(0, horizonY - 38, 0, horizonY + 120);
    mist.addColorStop(0, 'transparent');
    mist.addColorStop(.24, light.haze);
    mist.addColorStop(1, 'transparent');
    c.globalAlpha = .83;
    rect(c, mist, 0, horizonY - 38, w, 158);
    c.globalAlpha = 1;
    for (let i = 25; i >= -2; i--) {
      const z = i * 5 - distance % 5;
      const s = scale(z);
      const index = i + floor(distance / 5) + 10;
      const span = max(lane * 2.15, h * .54);
      const dx = lane * (1.69 + .24 * sin(index * 2)) * s;
      const y = horizonY + h * .61 * s;
      const height = min(h, span * 1.38) * (.8 + .17 * sin(index * 4)) * s;
      c.globalAlpha = clamp((158 - z) / 110);
      for (const dir of [-1, 1]) {
        const x = center + dir * dx;
        if (x < -w * .08 || x > w * 1.08) continue;
        const tile = trees[(index + dir) % trees.length];
        const behind = x + dir * span * .75 * s;
        const ridge = height * (1.3 + .35 * sin(index * .62 + dir));
        c.drawImage(trees[(index + 3) % trees.length], dir > 0 ? behind : behind - span * 1.8 * s,
          y - ridge * .91, span * 1.8 * s, ridge);
        c.drawImage(tile, dir > 0 ? x : x - span * s, y - height * .59, span * s, height);
      }
    }
    c.globalAlpha = light.shade * .77;
    const grading = c.createLinearGradient(0, horizonY - 43, 0, horizonY + 47);
    grading.addColorStop(0, 'transparent');
    grading.addColorStop(1, light.tint);
    rect(c, grading, 0, horizonY - 43, w, h - horizonY + 43);
    c.globalAlpha = 1;
    guideLights(c, distance, center, lane, horizonY, h, scale);
    for (let j = run.objects.length - 1; j >= 0; j--) {
      const item = run.objects[j];
      const z = item.at - distance;
      if (item.hit || z < -6 || z > 145) continue;
      const s = scale(z);
      const x = center + lane * item.lane * s;
      const y = horizonY + travelY * s;
      const width = min(lane * .94, h * .28) * s;
      c.globalAlpha = ease((145 - z) / 59) * ease((z + 6) / 6);
      if (item.kind === 'star') {
        star(c, x, y + sin(t * 3 + item.at) * 4 * s, width * .135, t + item.at);
      } else {
        const height = min(h * .48 * s, width * 2.63);
        const dy = item.kind === 'rise' ? .067 : item.kind === 'dive' ? -.067 : 0;
        c.drawImage(obstacles[item.kind], x - width / 2, y - height / 2, width, height);
        c.save();
        c.translate(x, y + height * dy * 2.1);
        const size = min(width * .65, max(21, width * .42));
        glow(c, 0, 0, size, '#ff3c23bb');
        warning(c, item.kind, size);
        c.restore();
      }
    }
    c.globalAlpha = 1;
    if (!reduced && winter && !document.body.classList.contains('winter-snow-off')) {
      for (let i = 0; i < 96; i++) {
        const s = (i * .71 + distance * .012) % 1;
        rect(c, '#ffffffad', center + sin(i * 37) * s * w, horizonY + cos(i * 37) * s * h, 4 * s, 4 * s);
      }
    }
    for (const p of run.particles) {
      c.globalAlpha = clamp(1 - p.age / .55);
      for (let n = 0; n < 16; n++) {
        const r = lane * (.12 + p.age * 1.5);
        rect(c, p.gold ? '#ffde5c' : '#ff6045', center + lane * p.x + cos(n * 2) * r,
          horizonY + travelY - lift * p.y + sin(n * 2) * r + 100 * p.age ** 2, 6, 6);
      }
    }
    c.globalAlpha = 1;
  };
}
