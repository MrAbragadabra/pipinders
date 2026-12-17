import { W, H, sin, cos, PI, min, round, randomStream, winter, glow, rect, layer, block } from './paint.js';

// Moscow hour, zenith, horizon, mountain haze, terrain tint, tint opacity, starlight.
const keys = [
  [0,    0x03082c, 0x303eba, 0x42479c, 0x10205f, .55, 1],
  [5,    0x060e3d, 0x4b57ca, 0x575ca9, 0x182668, .5, 1],
  [6,    0x363581, 0xea8b99, 0x946fb2, 0x493881, .37, .5],
  [7,    0x798cde, 0xffd497, 0xf2abc5, 0xff8395, .2, .06],
  [9,    0x2d90eb, 0xc3ebff, 0x99c3f6, 0xffbd76, .07, 0],
  [13,   0x116cda, 0xb5eeff, 0x80b9f4, 0xffffce, .01, 0],
  [16,   0x4788e0, 0xffe6b8, 0xb2b8ea, 0xffac5b, .09, 0],
  [17.6, 0x5452bb, 0xff9132, 0xe39289, 0xff6a23, .23, .04],
  [18.6, 0x48168d, 0xff5718, 0xa45591, 0x82295d, .3, .24],
  [20,   0x101953, 0x8550a8, 0x534389, 0x281964, .49, .9],
  [24,   0x03082c, 0x303eba, 0x42479c, 0x10205f, .55, 1]
];

export function daylight(hour) {
  const i = keys.findIndex(key => key[0] > hour);
  const a = keys[i - 1], b = keys[i];
  const u = (hour - a[0]) / (b[0] - a[0]);
  const smooth = u * u * (3 - 2 * u);
  const mix = (x, y) => x + (y - x) * smooth;
  const color = j => {
    const channel = shift => round(mix(a[j] >> shift & 255, b[j] >> shift & 255));
    return 'rgb(' + channel(16) + ',' + channel(8) + ',' + channel(0) + ')';
  };
  return { hour, top: color(1), horizon: color(2), haze: color(3), tint: color(4),
    shade: mix(a[5], b[5]), night: mix(a[6], b[6]) };
}

function cloud(rand) {
  const c = layer(275, 94);
  for (let row = 0; row < 3; row++) {
    for (let i = row; i < 7 - row; i++) {
      const h = 9 + round(rand() * 18);
      block(c, 3 + i * 32, 71 - row * 17 - h, 33, h, 35, '#f5faff', '#ffffff');
      rect(c, '#768adc4a', 3 + i * 32, 71 - row * 17 - h * .33, 33, h * .33);
    }
  }
  return c.canvas;
}

function aurora(c, t, opacity) {
  c.save();
  c.globalCompositeOperation = 'lighter';
  for (let x = 0; x < W; x += 5) {
    const y = 74 + 39 * sin(x * .007 + t * .18) + 14 * sin(x * .019 + t * .34);
    const g = c.createLinearGradient(0, y - 93, 0, y + 22);
    g.addColorStop(0, 'transparent');
    g.addColorStop(.64, '#127995');
    g.addColorStop(.82, '#27efae');
    g.addColorStop(1, 'transparent');
    c.globalAlpha = opacity * (.47 + .10 * sin(x * .19 + t) + .22 * sin(x * .057 + t * .8));
    rect(c, g, x, y - 93, 5, 115);
  }
  c.restore();
}

function orb(c, hour, moon) {
  const p = moon ? ((hour + 6) % 24) / 12 : (hour - 6) / 12;
  if (p < 0 || p > 1) return;
  const x = 420 + p * 485, y = 260 - sin(PI * p) * 186;
  const r = moon ? 17 : 23;
  c.globalAlpha = min(1, Math.max(0, sin(p * PI) * 7));
  glow(c, x, y, moon ? 99 : 228, moon ? '#7ddaffaa' : '#ffba31cc');
  glow(c, x, y, r * 2.8, moon ? '#d0efffcc' : '#ffff92');
  rect(c, moon ? '#eaffff' : '#fffddb', x - r, y - r, r * 2, r * 2);
  if (moon) {
    rect(c, '#bbe1f9', x - 12, y - 5, 9, 9);
    rect(c, '#bbe1f9', x + 3, y + 3, 10, 7);
    rect(c, '#cceafa', x, y - 14, 6, 5);
  }
  c.globalAlpha = 1;
}

function streak(c, meteor, progress) {
  c.save();
  c.translate(meteor.x - progress * 209, 12 + progress * 112);
  c.rotate(-.49);
  c.globalAlpha = sin(progress * PI);
  const g = c.createLinearGradient(0, 0, 105, 0);
  g.addColorStop(0, '#fff9db');
  g.addColorStop(1, 'transparent');
  rect(c, g, 0, -1, 105, 2);
  glow(c, 0, 0, 13, '#97dcff');
  rect(c, '#ffffff', -2, -2, 4, 4);
  c.restore();
}

// Short, quiet bursts above the holiday tree. Idle between volleys.
function fireworks(c, t, night) {
  const age = t % 21;
  if (age < 2 || age > 6) return;
  c.save();
  c.globalCompositeOperation = 'lighter';
  for (let burst = 0; burst < 3; burst++) {
    const p = (age - 2 - burst * .72) / 2.2;
    if (p <= 0 || p >= 1) continue;
    const x = 611 + burst * 78, y = 142 - (burst % 2) * 58;
    const color = ['#ffab40','#ff667a','#72ddff'][burst];
    c.globalAlpha = night * (1 - p);
    glow(c, x, y, 35, color);
    for (let i = 0; i < 24; i++) {
      const a = i * PI / 12;
      const r = (1 - (1 - p) ** 3) * (i % 2 ? 31 : 48);
      const px = x + cos(a) * r, py = y + sin(a) * r + 39 * p * p;
      rect(c, color, px, py, 3, 3);
      rect(c, '#fff3cc', px, py, 2, 2);
    }
  }
  c.restore();
}

export function createSky() {
  const rand = randomStream(1987);
  const stars = Array.from({ length: 330 }, () => ({
    x: rand() * W, y: rand() * 278, size: 1 + rand() ** 4 * 3, speed: .8 + rand() * 2
  }));
  const clouds = Array.from({ length: 13 }, (_, i) => ({
    sprite: cloud(rand), x: i * 143 + 43 * sin(i * 5), y: 30 + rand() * 155, scale: .22 + rand() * .5
  }));
  let meteor;
  return (c, t, light) => {
    const { top, horizon, night, hour, shade } = light;
    const g = c.createLinearGradient(0, 0, 0, 305);
    g.addColorStop(0, top);
    g.addColorStop(1, horizon);
    rect(c, g, 0, 0, W, H);
    if (night > 0) {
      if (winter) aurora(c, t, night);
      for (const { x, y, size, speed } of stars) {
        const shine = .58 + .41 * sin(t * speed + x);
        c.globalAlpha = shine * night;
        rect(c, '#fff8df', x, y, size, size);
        if (size > 3 && shine > .65) {
          const r = (shine - .65) * 22;
          rect(c, '#e0edff', x + 1, y - r, 1, 2 * r);
          rect(c, '#e0edff', x - r, y + 1, 2 * r, 1);
        }
      }
      c.globalAlpha = 1;
    }
    if (hour < 6 || hour >= 20) {
      if (winter) fireworks(c, t, night);
      if (!meteor || t > meteor.start + 1) {
        const delay = meteor ? 28 + Math.random() * 45 : 7 + Math.random() * 12;
        meteor = { start: t + delay, x: 665 + Math.random() * 178 };
      }
      if (t >= meteor.start) streak(c, meteor, t - meteor.start);
    } else meteor = null;
    orb(c, hour, false);
    orb(c, hour, true);
    for (const { sprite, x, y, scale } of clouds) {
      const left = (x + t * (6 + scale * 15)) % (W + 280) - 280;
      c.globalAlpha = min(.92, .42 + scale) * (1 - shade * 1.4);
      c.drawImage(sprite, left, y, sprite.width * scale, sprite.height * scale);
    }
    c.globalAlpha = 1;
  };
}
