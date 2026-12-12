import { W, H, sin, abs, round, randomStream, winter, rect, face, layer, block, wind } from './paint.js';

// The ridges are rows of terraced stone. Each column has a snowline and a shaded face.
function ridge(peaks, step, rand) {
  const c = layer();
  for (let x = 0; x < W; x += step) {
    const i = peaks.findIndex(([end]) => end > x);
    const [x0, y0] = peaks[i - 1], [x1, y1] = peaks[i];
    const y = y0 + (y1 - y0) * (x - x0) / (x1 - x0);
    const top = step * round(y / step + .8 * sin(x / 23) + rand() * .95);
    const shade = y1 < y0;
    for (let j = top; j < 375; j += step) {
      const ice = j < top + (winter ? 38 : 17) + 24 * sin(x * .042) + rand() * 26;
      const tint = shade !== (rand() > .83) ? '#27377988' : '#f6d4df24';
      face(c, ice ? 0 : 1, x, j, step, step, tint);
    }
    rect(c, '#eaf2ff84', x, top, step, 2);
  }
  return c.canvas;
}

// A spruce has a trunk and distinct, independently hinged whorls of branches.
function bough(rand) {
  const c = layer(180, 62);
  for (let row = 0; row < 3; row++) {
    for (let i = row; i < 7 - row; i++) {
      const h = 13 + round(rand() * 10);
      const x = 3 + 22 * i + round(rand() * 4);
      const y = 33 - 11 * row + round(rand() * 5);
      block(c, x, y, 23, h, 22, winter ? 15 : 2, winter ? 0 : 8, row ? null : '#151a343a');
      if (winter) rect(c, '#f5f4ff99', x, y, 22, 3);
      else rect(c, '#93ca2061', x, y, 22, 6);
    }
  }
  return c.canvas;
}

export function createForest() {
  const rand = randomStream(2811);
  const foliage = Array.from({ length: 5 }, () => bough(rand));
  function pine(c, t, x, ground, h, decorate) {
    c.save();
    c.translate(x, ground);
    c.scale(h / 250, h / 250);
    block(c, -10, -208, 17, 208, 12, 3);
    const push = wind(t, x) * 5;
    for (let i = 0; i < 7; i++) {
      const k = 1 - .12 * i;
      const y = -58 - 28 * i;
      const swing = push * (.3 + i / 5) + sin(i + t * 3) * .85;
      c.save();
      c.translate(swing, y);
      c.rotate(swing * .009);
      c.drawImage(foliage[i % foliage.length], -90 * k, -26, 180 * k, 55 - i * 1.4);
      if (decorate) decorate(c, k, i);
      c.restore();
    }
    c.restore();
  }
  return pine;
}

function lake(c, t, light) {
  const g = c.createLinearGradient(0, 330, 0, H);
  g.addColorStop(0, light.horizon);
  g.addColorStop(.38, '#39a8ce');
  g.addColorStop(1, '#28519e');
  rect(c, g, 0, 327, W, H - 327);
  for (let i = 0; i < 160; i++) {
    const x = 818 + i * 114.7 % 630 + sin(t + i) * 11;
    const y = 332 + i * 58.2 % 242;
    c.globalAlpha = .2 + .17 * sin(t * 2 + i);
    rect(c, light.horizon, x, y, 6 + (y - 320) * .13, 1 + i % 2);
  }
  c.globalAlpha = 1;
}

// Instanced small pines form the shores. Large trees are drawn branch by branch.
export function createValley(pine) {
  const rand = randomStream(908);
  const far = ridge([[0,201],[176,137],[344,238],[466,155],[640,269],[751,194],
    [938,256],[1161,128],[1289,210],[1440,146]], 7, rand);
  const near = ridge([[0,218],[125,268],[295,115],[376,199],[419,178],[577,292],
    [733,250],[906,310],[1069,231],[1144,271],[1328,152],[1440,260]], 11, rand);
  const distant = layer(45, 70);
  rect(distant, '#392541', 20, 29, 5, 41);
  for (let i = 5; i >= 0; i--) {
    const w = 20 - i * 3;
    const y = 52 - i * 9;
    rect(distant, '#0f3446', 22 - w, y, w * 2, 11);
    rect(distant, winter ? '#6779aa' : '#1c6558', 22 - w, y - 3, w * 2, 6);
    rect(distant, winter ? '#a7b6e4' : '#769945', 22, y - 3, w, 4);
    rect(distant, '#111e4190', 22 - w, y + 1, w * .76, 4);
  }
  const woods = [];
  for (let row = 0; row < 14; row++) {
    const y = 329 + row * 21;
    const size = 24 + row * 6;
    const bend = 1110 + 131 * sin(row * .62);
    for (let x = -32; x < W + 64; x += size * .29) {
      if (row > 0 && abs(x - bend) < 20 + row * 15) continue;
      const h = size * (.8 + rand() * .56);
      if (row > 6 && x > 400 && x < 820) continue;
      woods.push({ x, y: y + rand() * 16, h });
    }
  }
  const pines = [[38,437,396],[151,444,312],[269,474,247],[364,439,166],
    [425,384,112],[856,396,136],[905,475,155],[1373,494,268],
    [29,622,392],[198,617,264],[299,624,217],[950,643,211],[1315,622,182],[1434,641,323]];
  return (c, t, light) => {
    c.drawImage(far, 0, 0);
    c.globalCompositeOperation = 'source-atop';
    c.globalAlpha = .74;
    rect(c, light.haze, 0, 0, W, H);
    c.globalAlpha = 1;
    c.globalCompositeOperation = 'source-over';
    c.drawImage(near, 0, 0);
    c.globalCompositeOperation = 'source-atop';
    const mist = c.createLinearGradient(0, 110, 0, 340);
    mist.addColorStop(0, 'transparent');
    mist.addColorStop(1, light.haze);
    rect(c, mist, 0, 0, W, H);
    c.globalCompositeOperation = 'source-over';
    lake(c, t, light);
    for (const { x, y, h } of woods) {
      const sway = sin(t * 2 - x / 62 + y) * h * .02;
      rect(c, winter ? '#57679b' : '#275751', x - h * .21, y - h * .14, h * .42, h * .17);
      c.drawImage(distant.canvas, x - h * .32 + sway, y - h, h * .64, h);
    }
    const fog = c.createLinearGradient(0, 246, 0, 476);
    fog.addColorStop(0, 'transparent');
    fog.addColorStop(.42, light.haze);
    fog.addColorStop(1, 'transparent');
    c.globalAlpha = .67;
    rect(c, fog, 0, 246, W, 230);
    c.globalAlpha = 1;
    for (const tree of pines) pine(c, t, ...tree);
  };
}
